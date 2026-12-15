"""
Device Assistant - web UI for tm_device_assistant.py

The UI adds no logic of its own: routing, calculations and prompts all come from
tm_device_assistant.py, so answers match the terminal version.

Run:
    python -m streamlit run app.py        (or double-click run_app.bat)

Requires tm_device_assistant.py in the same folder, Ollama running, and:
    pip install -U streamlit pandas requests
"""

import json
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

import tm_device_assistant as backend

ASSISTANT_ICON = ":material/smart_toy:"

# Same example questions as the terminal version.
STARTER_QUESTIONS = [q[0].upper() + q[1:] for q in backend.EXAMPLES]

# Same wording the terminal version uses for /summary.
SUMMARY_QUESTION = "Give an executive summary of this device dataset in 4-5 sentences."

st.set_page_config(
    page_title="Device Assistant",
    page_icon=":material/smart_toy:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# =====================================================================
# STYLE
# =====================================================================
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600&display=swap');

:root {
  --paper: #F5F6F8;
  --surface: #FFFFFF;
  --ink: #17202B;
  --muted: #657080;
  --rule: #E1E5EB;
  --signal: #D7152A;
  --grey: #B8C0CC;
}

html, body, .stApp, [data-testid="stMarkdownContainer"], .stChatInput textarea,
.stTextInput input, .stSelectbox, button, [data-testid="stExpander"] summary {
  font-family: "Instrument Sans", "Segoe UI", system-ui, -apple-system, sans-serif;
}
.stApp { background: var(--paper); color: var(--ink); font-variant-numeric: tabular-nums; }

/* Chrome */
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDeployButton"] { display: none; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 820px; padding-top: 2.2rem; padding-bottom: 7rem; }

/* Sidebar */
section[data-testid="stSidebar"] { background: var(--surface); border-right: 1px solid var(--rule); }
section[data-testid="stSidebar"] .block-container { padding-top: 1.6rem; }
.brand { font-size: 1.15rem; font-weight: 600; letter-spacing: -0.01em; margin: 0; }
.brand-sub { color: var(--muted); font-size: .85rem; margin: .1rem 0 .9rem; }
.status { font-size: .85rem; color: var(--muted); display: flex; align-items: center; gap: .45rem; margin-bottom: 1.2rem; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #2E9E6B; display: inline-block; }
.dot.off { background: var(--signal); }
.snap-title { font-size: .9rem; font-weight: 600; margin: 0 0 .4rem; }
.snap-row { display: flex; justify-content: space-between; font-size: .9rem; padding: .28rem 0;
            border-bottom: 1px solid var(--rule); }
.snap-row span:first-child { color: var(--muted); }
.snap-row span:last-child { font-weight: 500; }
.bar { height: 6px; border-radius: 3px; background: var(--grey); overflow: hidden; margin: .9rem 0 .35rem; }
.bar > span { display: block; height: 100%; background: var(--signal); }
.bar-legend { display: flex; justify-content: space-between; font-size: .8rem; color: var(--muted); }
.file-note { font-size: .8rem; color: var(--muted); margin-top: .8rem; word-break: break-all; }

/* Welcome */
.hero h1 { font-size: 2.1rem; font-weight: 600; letter-spacing: -0.025em; line-height: 1.15; margin: 1.5rem 0 .6rem; }
.hero p { color: var(--muted); font-size: 1.02rem; line-height: 1.55; max-width: 54ch; margin: 0 0 1.6rem; }

/* Buttons (starter questions and sidebar actions) */
.stButton > button {
  width: 100%; justify-content: flex-start; text-align: left;
  background: transparent; color: var(--ink);
  border: 0; border-bottom: 1px solid var(--rule); border-radius: 0;
  padding: .75rem .1rem; font-size: 1rem; font-weight: 400;
}
.stButton > button:hover { color: var(--signal); background: transparent; border-bottom-color: var(--signal); }
.stButton > button:focus-visible, .stChatInput textarea:focus-visible, summary:focus-visible {
  outline: 2px solid var(--signal); outline-offset: 2px;
}
section[data-testid="stSidebar"] .stButton > button {
  border: 1px solid var(--rule); border-radius: 8px; padding: .5rem .8rem; font-size: .9rem;
}

/* Chat */
div[data-testid="stChatMessage"] { background: transparent; padding: .5rem 0; gap: .8rem; }
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { flex-direction: row-reverse; }
[data-testid="stChatMessageAvatarUser"] { display: none; }
[data-testid="stChatMessageAvatarAssistant"] { background: var(--signal); color: #fff; border-radius: 8px; }
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stChatMessageContent"] {
  background: var(--ink); color: #fff; width: fit-content; max-width: 80%;
  padding: .65rem 1rem; border-radius: 16px 16px 4px 16px;
}
div[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stChatMessageContent"] p {
  color: #fff; margin: 0;
}
[data-testid="stChatMessageContent"] p, [data-testid="stChatMessageContent"] li { line-height: 1.65; max-width: 72ch; }

/* Calculated data block (same text the terminal prints) */
[data-testid="stCode"] { border: 1px solid var(--rule); border-radius: 10px; margin-bottom: .6rem; }
[data-testid="stCode"] pre, [data-testid="stCode"] code { font-size: .82rem; }

/* Expanders and status */
[data-testid="stExpander"], [data-testid="stStatus"] {
  background: var(--surface); border: 1px solid var(--rule); border-radius: 10px;
}

/* Input */
div[data-testid="stBottom"] > div { background: var(--paper); }
div[data-testid="stChatInput"] { border: 1px solid var(--rule); border-radius: 14px; background: var(--surface);
                                 box-shadow: 0 1px 2px rgba(23,32,43,.05); }
div[data-testid="stChatInput"]:focus-within { border-color: var(--signal); }

@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# =====================================================================
# STATE
# =====================================================================
ss = st.session_state
ss.setdefault("messages", [])
ss.setdefault("queued", None)
ss.setdefault("csv_path", backend.FILE_PATH)


def queue_question(question: str):
    ss.queued = question


def clear_chat():
    ss.messages = []


# =====================================================================
# DATA + OLLAMA HELPERS
# =====================================================================
@st.cache_data(show_spinner="Loading device data...")
def load_dataset(path: str, mtime: float) -> pd.DataFrame:
    return backend.load_data(path)


@st.cache_data(show_spinner=False)
def load_snapshot(path: str, mtime: float) -> dict:
    return backend.overview(load_dataset(path, mtime))["facts"]


def get_data(path: str):
    p = Path(path)
    if not p.exists():
        return None, f"File not found: {path}"
    try:
        return load_dataset(str(p), p.stat().st_mtime), None
    except Exception as e:  # noqa: BLE001 - show any load problem in the UI
        return None, str(e)


@st.cache_data(ttl=20, show_spinner=False)
def list_models():
    try:
        r = requests.get(f"{backend.OLLAMA_URL}/api/tags", timeout=3)
        r.raise_for_status()
        return sorted(m["name"] for m in r.json().get("models", [])), None
    except requests.RequestException as e:
        return [], str(e)


def ollama_error_text(e: Exception) -> str:
    detail = ""
    resp = getattr(e, "response", None)
    if resp is not None:
        try:
            detail = resp.json().get("error", "")
        except Exception:  # noqa: BLE001
            detail = resp.text[:300]
    text = f"Ollama returned an error: {detail or e}"
    if "memory" in detail.lower():
        text += "\n\nFree up RAM or pick a smaller model in the sidebar, then ask again."
    return text


def stream_ollama(prompt: str):
    """Same request as backend.ollama_generate, but streamed token by token."""
    payload = {
        "model": backend.MODEL,
        "prompt": prompt,
        "stream": True,
        "keep_alive": "30m",
        "options": {"temperature": 0},
    }
    with requests.post(f"{backend.OLLAMA_URL}/api/generate", json=payload, stream=True, timeout=300) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            if chunk.get("response"):
                yield chunk["response"]
            if chunk.get("done"):
                break


# =====================================================================
# RENDER HELPERS
# =====================================================================
def snapshot_html(facts: dict, file_name: str) -> str:
    total = facts.get("total_devices", 0)
    managed = facts.get("managed", 0)
    unmanaged = facts.get("unmanaged", 0)
    managed_pct = (managed / total * 100) if total else 0
    rows = [
        ("Devices", facts.get("total_devices")),
        ("Registered", facts.get("registered_devices")),
        ("Pending registration", facts.get("pending_registration")),
        ("Missing owner", facts.get("missing_owner")),
        ("Not compliant", facts.get("non_compliant")),
    ]
    row_html = "".join(
        f'<div class="snap-row"><span>{label}</span><span>{value:,}</span></div>'
        for label, value in rows if value is not None
    )
    safe_name = file_name.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (
        '<div class="snap-title">Fleet snapshot</div>'
        f"{row_html}"
        f'<div class="bar"><span style="width:{managed_pct:.1f}%"></span></div>'
        f'<div class="bar-legend"><span>Managed {managed:,}</span><span>Unmanaged {unmanaged:,}</span></div>'
        f'<div class="file-note">Data file: {safe_name}</div>'
    )


def data_block_text(meta: dict) -> str:
    """The same block the terminal prints before the AI answer."""
    line = "-" * 60
    return f"[tool: {meta['tool']} | args: {meta['args']}]\n{line}\n{meta['text']}\n{line}"


def render_data(meta: dict, key: str):
    st.code(data_block_text(meta), language=None)
    table = meta.get("table")
    if table is not None and not table.empty:
        st.download_button(
            "Download CSV",
            table.to_csv(index=False).encode("utf-8"),
            file_name=f"{meta['tool']}.csv",
            mime="text/csv",
            key=f"download_{key}",
        )


def render_message(message: dict, index: int):
    if message["role"] == "user":
        with st.chat_message("user"):
            st.markdown(message["content"])
        return
    with st.chat_message("assistant", avatar=ASSISTANT_ICON):
        meta = message.get("meta")
        if meta and ss.get("show_data", True):
            render_data(meta, f"history_{index}")
        st.markdown(message["content"])


def help_text() -> str:
    lines = ["**What I can answer**", ""]
    lines += [f"- `{name}`: {t['desc']}" for name, t in backend.TOOLS.items()]
    lines += ["", "**Example questions**", ""]
    lines += [f"- {q}" for q in backend.EXAMPLES]
    lines += ["", "Type `/summary` for an executive summary."]
    return "\n".join(lines)


def render_hero():
    st.markdown(
        '<div class="hero"><h1>Ask about your devices</h1>'
        "<p>Numbers are calculated from your export, then explained by a model running on this computer. "
        "Nothing leaves it.</p></div>",
        unsafe_allow_html=True,
    )
    for i, question in enumerate(STARTER_QUESTIONS):
        st.button(question, key=f"starter_{i}", on_click=queue_question, args=(question,))


# =====================================================================
# ANSWER FLOW (same steps as the terminal: route -> run tool -> explain)
# =====================================================================
def answer(question: str, df: pd.DataFrame, mode: str = "ask"):
    with st.chat_message("assistant", avatar=ASSISTANT_ICON):
        if mode == "help":
            text = help_text()
            st.markdown(text)
            ss.messages.append({"role": "assistant", "content": text})
            return

        models, err = list_models()
        if err or not models:
            text = "Ollama isn't reachable. Start the Ollama app, then ask again."
            st.markdown(text)
            ss.messages.append({"role": "assistant", "content": text})
            return

        try:
            with st.status("Choosing an analysis", expanded=False) as status:
                if mode == "summary":
                    name, args, model_question = "overview", {}, SUMMARY_QUESTION
                else:
                    choice = backend.route(question)
                    name, args, model_question = choice.get("tool"), choice.get("args", {}), question
                if name not in backend.TOOLS:
                    status.update(label="No matching analysis", state="error")
                    text = ("I'm not sure that question can be answered from this data. "
                            "Type /help to see what I can do.")
                    st.markdown(text)
                    ss.messages.append({"role": "assistant", "content": text})
                    return
                status.update(label="Calculating")
                res = backend.run_tool(df, name, args)
                status.update(label=f"Calculated with {name}", state="complete")
        except requests.RequestException as e:
            text = ollama_error_text(e)
            st.markdown(text)
            ss.messages.append({"role": "assistant", "content": text})
            return
        except Exception as e:  # noqa: BLE001 - keep the chat alive on tool errors
            text = f"Error while running the analysis: {e}"
            st.markdown(text)
            ss.messages.append({"role": "assistant", "content": text})
            return

        meta = {
            "tool": name,
            "args": args,
            "text": backend.result_to_text(res),
            "table": res.get("table"),
        }
        if ss.get("show_data", True):
            render_data(meta, f"live_{len(ss.messages)}")

        prompt = (backend.ANSWER_PROMPT
                  .replace("{QUESTION}", model_question)
                  .replace("{DATA}", meta["text"]))
        try:
            text = st.write_stream(stream_ollama(prompt))
        except requests.RequestException as e:
            text = ollama_error_text(e)
            st.markdown(text)

        ss.messages.append({"role": "assistant", "content": text, "meta": meta})


# =====================================================================
# PAGE
# =====================================================================
csv_path = ss.csv_path
df, load_error = get_data(csv_path)
models, ollama_error = list_models()

with st.sidebar:
    st.markdown('<p class="brand">Device Assistant</p><p class="brand-sub">Entra device export</p>',
                unsafe_allow_html=True)

    if ollama_error or not models:
        st.markdown('<div class="status"><span class="dot off"></span>Ollama is not running</div>',
                    unsafe_allow_html=True)
    else:
        st.markdown('<div class="status"><span class="dot"></span>Ollama is running</div>',
                    unsafe_allow_html=True)

    if df is not None:
        mtime = Path(csv_path).stat().st_mtime
        st.markdown(snapshot_html(load_snapshot(csv_path, mtime), Path(csv_path).name),
                    unsafe_allow_html=True)

    st.write("")
    if models:
        default = models.index(backend.MODEL) if backend.MODEL in models else 0
        backend.MODEL = st.selectbox("Model", models, index=default)
    st.toggle("Show calculated data", value=backend.SHOW_DEBUG, key="show_data")

    with st.expander("Data source"):
        st.text_input("CSV file path", key="csv_path")

    st.button("Executive summary", on_click=queue_question, args=("/summary",), key="summary_button")
    st.button("Clear conversation", on_click=clear_chat, key="clear_chat")

prompt = st.chat_input("Ask about your devices")
if not prompt and ss.queued:
    prompt = ss.queued
    ss.queued = None

if df is None:
    st.markdown('<div class="hero"><h1>Can\'t load the device data</h1></div>', unsafe_allow_html=True)
    st.error(f"{load_error}\n\nOpen the Data source section in the sidebar and enter the path to your CSV export.")
    st.stop()

backend.CTX["reference_date"] = backend.reference_date_from_filename(csv_path)

if not ss.messages and not prompt:
    render_hero()

for i, message in enumerate(ss.messages):
    render_message(message, i)

if prompt:
    command = prompt.strip().lower()
    if command == "/summary":
        mode, shown = "summary", "Executive summary"
    elif command in ("/help", "help"):
        mode, shown = "help", prompt
    else:
        mode, shown = "ask", prompt
    ss.messages.append({"role": "user", "content": shown})
    render_message(ss.messages[-1], len(ss.messages) - 1)
    answer(prompt, df, mode)