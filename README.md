# Microsoft Entra Device Analytics & AI Device Assistant

An integrated device analytics project combining **Microsoft Power BI** and a locally running **AI-powered chatbot** to support device monitoring, data analysis, and faster information retrieval.

## Project Overview

This project consists of two main components:

- **Power BI Dashboard:** Provides a visual overview of Microsoft Entra device records, including registration trends, device ownership, management status, operating systems, and duplicate device analysis.
- **AI Device Assistant:** A locally hosted chatbot that allows users to ask questions about device inventory data and retrieve relevant insights through natural language.

## 1. Power BI Dashboard

The dashboard was developed using Microsoft Power BI to analyse device inventory data and highlight important device management insights.

**Key features:**
- Total and registered device monitoring.
- Pending registration analysis.
- Managed vs. unmanaged device comparison.
- Device distribution by operating system.
- Duplicate device identification by Staff ID.
- Detailed duplicate device records.
- Interactive filters for operating system, managed status, owner status, and registration date.

![Microsoft Entra Device Dashboard](power-bi-dashboard/screenshots/dashboard-overview.png)

## 2. AI Device Assistant

The AI Device Assistant was developed using Python and Streamlit, with Ollama providing local Large Language Model (LLM) inference.

**Key features:**
- Natural language queries about device inventory.
- Automated tool-based data retrieval.
- Device registration and management status queries.
- Operating system and ownership analysis.
- Exportable CSV results.
- Executive summary generation.

![AI Device Assistant](power-bi-dashboard/screenshots/chatbot-assistant.png)

### Technology Stack

| Technology | Purpose |
|---|---|
| Python | Application logic and data processing |
| Streamlit | Interactive chatbot interface |
| Ollama | Local LLM execution |
| Qwen 2.5 (7B) | Language model used by the chatbot |
| Pandas | Data processing and analysis |
| Power BI | Interactive data visualisation |
| Power Query | Data transformation |

### Local Execution

The chatbot runs locally on my laptop through Ollama using the Qwen 2.5 (7B) model. It does not rely on a cloud-based AI API for its language model inference.

This allows me to access device information and generate insights quickly during personal analysis, internship presentations, and discussions with my supervisor.

### Data Privacy & Demonstration

The chatbot demonstration uses a separate synthetic device inventory dataset containing 250 sample records.

The dataset has been created for demonstration and testing purposes. It is not actual Telekom Malaysia (TM) device inventory data and does not contain real employee or company device records.

This ensures that the chatbot can demonstrate its analytical capabilities without exposing confidential organisational information.

## Project Structure

```text
microsoft-entra-device-analytics/
│
├── ai-device-assistant/
│   ├── app.py
│   ├── tm_device_assistant.py
│   ├── requirements.txt
│   ├── run_app.bat
│   ├── README.md
│   └── data/
│       └── synthetic_device_inventory_2026-10-31.csv
│
├── power-bi-dashboard/
│   ├── README.md
│   └── screenshots/
│       ├── dashboard-overview.png
│       └── chatbot-assistant.png
│
└── README.md
```

## Disclaimer

This repository is a portfolio demonstration of device analytics and AI-assisted data retrieval. Screenshots and sample datasets are shared for demonstration purposes. No confidential company datasets or internal system credentials are included.
