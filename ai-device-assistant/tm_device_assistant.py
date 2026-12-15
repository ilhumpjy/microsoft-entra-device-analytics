"""
TM Device AI Assistant
======================
Analytics chatbot for an Entra/Intune device export.

How it works:
    Your question -> Ollama picks a matching "tool" -> pandas computes the real answer
    -> Ollama explains the result in the language you asked in.
Ollama never does the math itself, so the numbers stay accurate. Everything runs locally.

One-time setup:
    pip install pandas requests
    ollama pull qwen2.5:7b
    (make sure Ollama is running)

Run:
    python tm_device_assistant.py
"""

import inspect
import json
import re
import sys
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

# =====================================================================
# CONFIG - edit here only
# =====================================================================
FILE_PATH = str(Path(__file__).resolve().parent / "data" / "synthetic_device_inventory_2026-10-31.csv")

MODEL = "qwen2.5:7b"
OLLAMA_URL = "http://localhost:11434"

STALE_DAYS_DEFAULT = 90      # a device is "stale" if it has not signed in for more than this many days
MAX_ROWS_TO_LLM = 20         # maximum table rows sent to the model
SHOW_DEBUG = True            # print the chosen tool and the raw data before the AI answer

STAFF_PREFIXES = ["TM", "TS", "B", "K", "S", "R", "V", "XL", "GN", "YP", "A", "W", "M", "N"]
REQUIRE_DIGIT_AFTER_PREFIX = True   # True: "S12345" is staff, "Samsung" is not

REQUIRED_COLUMNS = [
    "displayName", "owner", "upnName", "mdm", "profileType",
    "operatingSystem", "registrationDateTime", "approximateLastSignInDateTime",
]

CTX = {"reference_date": None}   # reference date for stale calculations (set at load time)


# =====================================================================
# LOAD + CLEAN (mirrors the Power Query logic)
# =====================================================================
def _parse_dt(series: pd.Series) -> pd.Series:
    try:
        out = pd.to_datetime(series, errors="coerce", utc=True, format="mixed")
    except (TypeError, ValueError):
        out = pd.to_datetime(series, errors="coerce", utc=True)
    return out.dt.tz_localize(None)


def _extract_staff_id(display_name: str) -> str:
    if not display_name:
        return ""
    head = display_name.split("-", 1)[0].strip()
    return head if head else display_name


OS_CATEGORY_MAP = {
    "android": "Android", "androidenterprise": "Android", "androidforwork": "Android",
    "ios": "iOS", "iphone": "iOS", "ipad": "iOS",
    "macos": "macOS", "macmdm": "macOS",
    "windows": "Windows",
}


def reference_date_from_filename(path: str) -> pd.Timestamp:
    """Use the date in the file name (e.g. exportDevices_2026-9-14.csv) as the export date."""
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", Path(path).name)
    if m:
        try:
            return pd.Timestamp(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    return pd.Timestamp.today().normalize()


def load_data(path: str) -> pd.DataFrame:
    # dtype=str + keep_default_na=False keeps empty cells as "" (same as Power Query)
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns in CSV: {missing}\nAvailable columns: {list(df.columns)}")

    for c in df.columns:
        df[c] = df[c].str.strip()

    for col in ("registrationDateTime", "approximateLastSignInDateTime"):
        df[col] = _parse_dt(df[col])

    for col in ("isManaged", "isCompliant", "accountEnabled"):
        if col in df.columns:
            df[col] = df[col].str.lower().map({"true": True, "false": False})

    # mdm: blank or "N/A" -> "None"
    df["mdm"] = df["mdm"].where(~df["mdm"].str.upper().isin(["", "N/A"]), "None")
    # profileType: blank -> "Pending Register"
    df["profileType"] = df["profileType"].replace("", "Pending Register")

    df["ownerStatus"] = (df["owner"] == "").map({True: "Missing Owner", False: "Has Owner"})
    df["upnStatus"] = (df["upnName"] == "").map({True: "Missing UPN", False: "Has UPN"})
    df["managedStatus"] = (df["mdm"].str.lower() == "none").map({True: "Unmanaged", False: "Managed"})
    df["osCategory"] = df["operatingSystem"].str.lower().map(OS_CATEGORY_MAP).fillna("Unknown")

    df["staffID"] = df["displayName"].apply(_extract_staff_id)
    prefix_pattern = "^(?:" + "|".join(re.escape(p) for p in STAFF_PREFIXES) + ")"
    if REQUIRE_DIGIT_AFTER_PREFIX:
        prefix_pattern += r"\d"
    df["staffIDType"] = (
        df["staffID"].str.contains(prefix_pattern, case=False, regex=True)
        .map({True: "Staff ID", False: "Non Staff"})
    )
    return df


# =====================================================================
# TOOLS - all calculations are done by pandas, not by the model
# =====================================================================
TOOLS = {}


def tool(desc: str, args: str = ""):
    """Register a function as a tool the router can choose."""
    def wrap(fn):
        TOOLS[fn.__name__] = {"fn": fn, "desc": desc, "args": args}
        return fn
    return wrap


def make_result(title, facts=None, table=None):
    return {"title": title, "facts": facts or {}, "table": table}


def _int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _norm_os(value) -> Optional[str]:
    if not value:
        return None
    return OS_CATEGORY_MAP.get(str(value).strip().lower())


def _with_os(df: pd.DataFrame, os_value):
    canon = _norm_os(os_value)
    return (df[df["osCategory"] == canon], canon) if canon else (df, None)


def _cols(df: pd.DataFrame, wanted):
    return [c for c in wanted if c in df.columns]


def _date_range(series: pd.Series) -> str:
    s = series.dropna()
    if s.empty:
        return "no date data"
    return f"{s.min():%Y-%m-%d} to {s.max():%Y-%m-%d}"


@tool("Overall dataset summary (totals, registered, pending, managed, unmanaged, missing owner/UPN, compliance, staff).")
def overview(df):
    total = len(df)
    facts = {
        "total_devices": total,
        "registered_devices": int((df["profileType"].str.contains("Registered", case=False)).sum()),
        "pending_registration": int((df["profileType"] == "Pending Register").sum()),
        "managed": int((df["managedStatus"] == "Managed").sum()),
        "unmanaged": int((df["managedStatus"] == "Unmanaged").sum()),
        "missing_owner": int((df["ownerStatus"] == "Missing Owner").sum()),
        "missing_upn": int((df["upnStatus"] == "Missing UPN").sum()),
        "staff_id_devices": int((df["staffIDType"] == "Staff ID").sum()),
        "non_staff_devices": int((df["staffIDType"] == "Non Staff").sum()),
        "registration_date_range": _date_range(df["registrationDateTime"]),
    }
    if "isCompliant" in df.columns:
        facts["non_compliant"] = int(df["isCompliant"].eq(False).sum())
    if total:
        facts["unmanaged_percent"] = f"{facts['unmanaged'] / total:.1%}"
        facts["pending_percent"] = f"{facts['pending_registration'] / total:.1%}"
    table = df["osCategory"].value_counts().rename("devices").rename_axis("osCategory").reset_index()
    return make_result("Overview", facts, table)


@tool("Owners with the most devices. Can be filtered by OS.", "n (default 10), os (Android|iOS|macOS|Windows)")
def top_owners(df, n=10, os=None):
    n = _int(n, 10)
    sub, canon = _with_os(df, os)
    sub = sub[sub["owner"] != ""]
    table = (sub.groupby("owner").size().sort_values(ascending=False)
             .head(n).rename("devices").reset_index())
    facts = {"os_filter": canon or "all", "devices_with_owner": len(sub)}
    return make_result(f"Top {n} device owners", facts, table)


@tool("Number of devices registered. Can be filtered by month and/or year.", "month (1-12), year (e.g. 2026)")
def registrations(df, month=None, year=None):
    month, year = _int(month), _int(year)
    reg = df["registrationDateTime"]
    mask = reg.notna()
    if year:
        mask &= reg.dt.year.eq(year)
    if month:
        mask &= reg.dt.month.eq(month)
    sub = df[mask]
    facts = {
        "matching_devices": len(sub),
        "month_filter": month or "all",
        "year_filter": year or "all",
        "registration_date_range_in_data": _date_range(reg),
    }
    if sub.empty:
        facts["note"] = "No matching records. Check the date range of the data above."
        return make_result("Registrations", facts)
    if month and year:
        cols = _cols(sub, ["displayName", "owner", "upnName", "osCategory", "registrationDateTime"])
        table = sub.sort_values("registrationDateTime", ascending=False)[cols]
    else:
        table = (sub.groupby(sub["registrationDateTime"].dt.strftime("%Y-%m")).size()
                 .rename("devices").rename_axis("month").reset_index().tail(24))
    return make_result("Registrations", facts, table)


@tool("Unmanaged devices (no MDM). Can be filtered by OS.", "os (Android|iOS|macOS|Windows)")
def unmanaged_devices(df, os=None):
    sub, canon = _with_os(df, os)
    un = sub[sub["managedStatus"] == "Unmanaged"]
    facts = {"os_filter": canon or "all", "unmanaged_devices": len(un), "total_in_scope": len(sub)}
    table = un["osCategory"].value_counts().rename("devices").rename_axis("osCategory").reset_index()
    return make_result("Unmanaged devices", facts, table)


@tool("Device counts by OS category and by managed status.")
def os_breakdown(df):
    table = (df.groupby(["osCategory", "managedStatus"]).size()
             .rename("devices").reset_index())
    return make_result("OS breakdown", {"total_devices": len(df)}, table)


@tool("Devices with no sign-in for N days (stale), including those that never signed in.", "days (default 90), os")
def stale_devices(df, days=STALE_DAYS_DEFAULT, os=None):
    days = _int(days, STALE_DAYS_DEFAULT)
    sub, canon = _with_os(df, os)
    ref = CTX["reference_date"]
    cutoff = ref - pd.Timedelta(days=days)
    last = sub["approximateLastSignInDateTime"]
    stale = sub[last < cutoff]
    never = sub[last.isna()]
    facts = {
        "os_filter": canon or "all",
        "stale_threshold_days": days,
        "reference_date": f"{ref:%Y-%m-%d} (export date)",
        "stale_devices": len(stale),
        "never_signed_in_or_blank": len(never),
        "total_in_scope": len(sub),
    }
    cols = _cols(stale, ["displayName", "owner", "osCategory", "approximateLastSignInDateTime"])
    table = stale.sort_values("approximateLastSignInDateTime")[cols]
    return make_result("Stale devices", facts, table)


@tool("Devices with a missing owner or missing UPN.", "field (owner|upn)")
def missing_info(df, field="owner"):
    if str(field).lower().startswith("upn"):
        sub, label = df[df["upnStatus"] == "Missing UPN"], "Missing UPN"
    else:
        sub, label = df[df["ownerStatus"] == "Missing Owner"], "Missing Owner"
    facts = {"check": label, "devices": len(sub), "total_devices": len(df)}
    cols = _cols(sub, ["displayName", "owner", "upnName", "osCategory", "profileType"])
    return make_result(label, facts, sub[cols])


@tool("Devices that are not compliant.")
def noncompliant_devices(df):
    if "isCompliant" not in df.columns:
        return make_result("Non-compliant", {"note": "The isCompliant column is not in the CSV."})
    sub = df[df["isCompliant"].eq(False)]
    facts = {"non_compliant_devices": len(sub), "total_devices": len(df)}
    table = sub["osCategory"].value_counts().rename("devices").rename_axis("osCategory").reset_index()
    return make_result("Non-compliant devices", facts, table)


@tool("Find devices belonging to a person (matches owner, UPN or displayName).", "name (required)")
def owner_lookup(df, name=None):
    if not name:
        return make_result("Owner lookup", {"note": "No name was given."})
    pat = re.escape(str(name))
    mask = (df["owner"].str.contains(pat, case=False, regex=True)
            | df["upnName"].str.contains(pat, case=False, regex=True)
            | df["displayName"].str.contains(pat, case=False, regex=True))
    sub = df[mask]
    facts = {"search_term": name, "matching_devices": len(sub)}
    cols = _cols(sub, ["displayName", "owner", "upnName", "osCategory", "managedStatus", "profileType"])
    return make_result("Owner lookup", facts, sub[cols])


@tool("Breakdown by profileType (Registered / Pending Register / other).")
def profile_breakdown(df):
    table = df["profileType"].value_counts().rename("devices").rename_axis("profileType").reset_index()
    return make_result("Profile type breakdown", {"total_devices": len(df)}, table)


@tool("Staff ID vs Non Staff device breakdown (based on the displayName prefix).")
def staff_breakdown(df):
    table = df["staffIDType"].value_counts().rename("devices").rename_axis("staffIDType").reset_index()
    return make_result("Staff vs Non Staff", {"total_devices": len(df)}, table)

@tool("Count duplicate devices based on StaffID")
def duplicate_devices(df):

    dup = df[
        (df["operatingSystem"] == "Windows")
        &
        (df["staffIDType"] == "Staff ID")
    ].copy()

    dup["Device Count"] = (
        dup.groupby("staffID")["staffID"]
        .transform("count")
    )

    duplicate_records = dup[
        dup["Device Count"] > 1
    ]

    facts = {
        "duplicate_device_records": len(duplicate_records),
        "unique_staff_with_duplicates":
        duplicate_records["staffID"].nunique()
    }

    table = (
        duplicate_records[
            ["staffID", "Device Count"]
        ]
        .drop_duplicates()
        .sort_values(
            "Device Count",
            ascending=False
        )
        .head(20)
    )

    return make_result(
        "Duplicate Devices",
        facts,
        table
    )

def run_tool(df, name: str, args: dict) -> dict:
    """Call a tool, passing only the arguments it actually accepts."""
    fn = TOOLS[name]["fn"]
    params = inspect.signature(fn).parameters
    clean = {k: v for k, v in (args or {}).items()
             if k in params and k != "df" and v not in (None, "", "null")}
    return fn(df, **clean)


def result_to_text(res: dict) -> str:
    lines = [f"[{res['title']}]"]
    for k, v in res["facts"].items():
        lines.append(f"- {k}: {v}")
    table = res.get("table")
    if table is not None and not table.empty:
        shown = table.head(MAX_ROWS_TO_LLM)
        lines.append("")
        lines.append(shown.to_string(index=False))
        if len(table) > len(shown):
            lines.append(f"(showing {len(shown)} of {len(table)} rows)")
    return "\n".join(lines)


# =====================================================================
# OLLAMA
# =====================================================================
def ollama_generate(prompt: str, json_mode: bool = False) -> str:
    payload = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "keep_alive": "30m",
        "options": {"temperature": 0},
    }
    if json_mode:
        payload["format"] = "json"
    r = requests.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=300)
    r.raise_for_status()
    return r.json()["response"].strip()


def check_ollama():
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        r.raise_for_status()
    except requests.RequestException as e:
        sys.exit(f"Cannot connect to Ollama at {OLLAMA_URL}: {e}\n"
                 "Make sure Ollama is running (open the Ollama app, or run 'ollama serve').")
    names = [m.get("name", "") for m in r.json().get("models", [])]
    if not any(n == MODEL or n.startswith(MODEL + ":") for n in names):
        sys.exit(f"Model '{MODEL}' is not installed. Run: ollama pull {MODEL}\nInstalled models: {names}")


# The Malay examples below are intentional: they help the router understand Malay questions.
# You can delete them if you only plan to ask in English.
ROUTER_PROMPT = """You are a router for a device-analytics assistant.
Pick the ONE tool that best answers the user's question and reply with JSON only:
{"tool": "<tool name>", "args": {<arguments>}}
Use {"tool": "none", "args": {}} only if no tool is relevant.
Only use argument names listed for the tool. Leave out arguments the user did not mention.
The user may write in English or Bahasa Malaysia.

Tools:
{TOOLS}

Examples:
Q: who has the most devices -> {"tool": "top_owners", "args": {"n": 10}}
Q: how many devices were registered in October 2026 -> {"tool": "registrations", "args": {"month": 10, "year": 2026}}
Q: unmanaged android devices -> {"tool": "unmanaged_devices", "args": {"os": "Android"}}
Q: devices with no sign-in for 6 months -> {"tool": "stale_devices", "args": {"days": 180}}
Q: devices without an owner -> {"tool": "missing_info", "args": {"field": "owner"}}
Q: find devices for Ahmad -> {"tool": "owner_lookup", "args": {"name": "Ahmad"}}
Q: give me an overview -> {"tool": "overview", "args": {}}
Q: android yang tak diurus -> {"tool": "unmanaged_devices", "args": {"os": "Android"}}
Q: berapa device didaftar bulan september 2026 -> {"tool": "registrations", "args": {"month": 9, "year": 2026}}
Q: device yang takde owner -> {"tool": "missing_info", "args": {"field": "owner"}}
Q: how many duplicate devices-> {"tool": "duplicate_devices", "args": {}}
Q: duplicate device count-> {"tool": "duplicate_devices", "args": {}}
Q: berapa duplicate device-> {"tool": "duplicate_devices", "args": {}}
Q: duplicate devices-> {"tool": "duplicate_devices", "args": {}}

Q: {QUESTION}
"""


def route(question: str) -> dict:
    tools_doc = "\n".join(
        f"- {n}({t['args']}): {t['desc']}" if t["args"] else f"- {n}(): {t['desc']}"
        for n, t in TOOLS.items()
    )
    prompt = ROUTER_PROMPT.replace("{TOOLS}", tools_doc).replace("{QUESTION}", question)
    raw = ollama_generate(prompt, json_mode=True)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(m.group(0)) if m else {}
    if not isinstance(data, dict):
        return {"tool": "none", "args": {}}
    if not isinstance(data.get("args"), dict):
        data["args"] = {}
    return data


ANSWER_PROMPT = """You are a senior IT governance analyst.
Answer the user's question using ONLY the data below. Never invent numbers, causes or recommendations.
If the data does not answer the question, say so clearly.
Reply in the same language as the question (English or Bahasa Malaysia). Be concise.
Use bullet points only when listing several items.

Question: {QUESTION}

Data:
{DATA}
"""


def explain(question: str, data_text: str) -> str:
    prompt = ANSWER_PROMPT.replace("{QUESTION}", question).replace("{DATA}", data_text)
    return ollama_generate(prompt)


# =====================================================================
# CHAT
# =====================================================================
EXAMPLES = [
    "give me an overview",
    "who has the most devices?",
    "how many devices were registered in September 2026?",
    "how many Android devices are unmanaged?",
    "devices with no sign-in for more than 90 days",
    "devices without an owner",
    "find devices belonging to Ahmad",
]


def print_help():
    print("\nWhat I can answer:")
    for n, t in TOOLS.items():
        print(f"  - {n}: {t['desc']}")
    print("\nExample questions:")
    for e in EXAMPLES:
        print(f"  * {e}")
    print("\nCommands: /summary (executive summary), /help, /exit")


def handle_question(df: pd.DataFrame, question: str):
    try:
        choice = route(question)
    except requests.RequestException as e:
        print(f"\n[Ollama error: {e}]")
        return
    name = choice.get("tool")
    if name not in TOOLS:
        print("\nI'm not sure that question can be answered from this data. Type /help to see what I can do.")
        return
    try:
        res = run_tool(df, name, choice.get("args", {}))
    except Exception as e:  # noqa: BLE001 - show the error without crashing the chatbot
        print(f"\n[Error while running '{name}': {e}]")
        return

    data_text = result_to_text(res)
    if SHOW_DEBUG:
        print(f"\n[tool: {name} | args: {choice.get('args', {})}]")
        print("-" * 60)
        print(data_text)
        print("-" * 60)
    try:
        print("\nAI >", explain(question, data_text))
    except requests.RequestException as e:
        print(f"\n[Ollama error: {e}]")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    check_ollama()

    print("Loading dataset...")
    try:
        df = load_data(FILE_PATH)
        dup = df[
            df["operatingSystem"] == "Windows"
        ].copy()

        dup["staffIDDevice"] = (
            dup["staffID"]
            .str.contains(r"\d", regex=True, na=False)
            .map({True: "Staff ID", False: "Non Staff"})
        )

        dup = dup[
            dup["staffIDDevice"] == "Staff ID"
        ]

        dup["Device Count"] = (
            dup.groupby("staffID")["staffID"]
            .transform("count")
        )

        print(
            "Duplicate Count Test:",
            len(
                dup[
                    dup["Device Count"] > 1
                ]
            )
        )
    except (FileNotFoundError, ValueError) as e:
        sys.exit(f"Failed to load data: {e}")
    CTX["reference_date"] = reference_date_from_filename(FILE_PATH)

    print(f"Loaded {len(df):,} devices | model: {MODEL} | export date: {CTX['reference_date']:%Y-%m-%d}")
    bad_dates = int(df["registrationDateTime"].isna().sum())
    if bad_dates:
        print(f"Note: {bad_dates:,} rows have a blank or unparseable registrationDateTime.")

    print("\n" + "=" * 60)
    print("TM DEVICE AI ASSISTANT  (type /help or /exit)")
    print("=" * 60)

    while True:
        try:
            q = input("\nYou > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break
        if not q:
            continue
        low = q.lower()
        if low in ("/exit", "exit", "quit"):
            print("Goodbye.")
            break
        if low in ("/help", "help"):
            print_help()
            continue
        if low == "/summary":
            q = "Give an executive summary of this device dataset in 4-5 sentences."
            res = overview(df)
            data_text = result_to_text(res)
            if SHOW_DEBUG:
                print("-" * 60)
                print(data_text)
                print("-" * 60)
            try:
                print("\nAI >", explain(q, data_text))
            except requests.RequestException as e:
                print(f"\n[Ollama error: {e}]")
            continue
        handle_question(df, q)


if __name__ == "__main__":
    main()
