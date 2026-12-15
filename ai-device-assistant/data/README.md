# AI Device Assistant

A local device-inventory analytics chatbot built with Python, Pandas, Streamlit and Ollama.

## Demo dataset

This repository uses a **synthetic** device inventory CSV for demonstration. It does not contain real Microsoft Entra or company device records.

## Features

- Device inventory overview
- Registration and operating-system breakdowns
- Managed vs. unmanaged device analysis
- Missing owner / UPN checks
- Stale device checks
- Non-compliance checks
- Duplicate Windows device analysis by staff ID
- Natural-language question routing and explanations using a local Ollama model

## Requirements

- Python 3.10 or newer
- Ollama installed and running
- The Ollama model `qwen2.5:7b`

## Setup (Windows)

1. Open a terminal in this folder.
2. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install Python dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

4. Pull the Ollama model:

   ```powershell
   ollama pull qwen2.5:7b
   ```

5. Start Ollama, then launch the app:

   ```powershell
   python -m streamlit run app.py
   ```

The app reads the included CSV from `data/` by default. You can change the CSV path in the sidebar's **Data source** section.

## Privacy note

The included CSV is synthetic sample data created for portfolio demonstration only. Do not upload real client, employee, or production device exports to a public repository.
