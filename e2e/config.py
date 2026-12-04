"""Where the servers under test live (override with env vars)."""
import os

UI = os.environ.get("E2E_UI_URL", "http://localhost:5173").rstrip("/")
API = os.environ.get("E2E_API_URL", "http://localhost:8000").rstrip("/")
