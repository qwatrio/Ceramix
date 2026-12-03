# Ceramix Desktop (PyQt6)

A small, beginner-friendly desktop demo for the Ceramix production-floor app. The interface is in Russian and uses the same production context and blue palette as the web app. It currently shows sample data locally; it does not yet connect to the FastAPI backend.

## Run

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r desktop_app/requirements.txt
python desktop_app/main.py
```

The window contains a shift overview, a searchable batch list, equipment readings, and a recent events journal. The batch search filters rows as you type.
