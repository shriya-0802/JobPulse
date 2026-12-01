from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = Path(os.getenv("JOBPULSE_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = DATA_DIR / "jobpulse.db"
SCREENSHOTS_DIR = DATA_DIR / "screenshots"
RESUMES_DIR = DATA_DIR / "resumes"
DEFAULT_RESUME_PDF_PATH = RESUMES_DIR / "Shriya_Mohanty_Resume.pdf"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"

DEFAULT_GOOGLE_SHEET_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "182mCYN2zibLJToZ3fDRYc-Ki0dFesZ0jD0EBHlsFzpk/htmlview#gid=0"
)

CURRENCY_TO_INR: dict[str, float] = {
    "INR": 1.0,
    "USD": 84.5,
    "EUR": 90.0,
    "GBP": 106.0,
    "SGD": 63.0,
    "CAD": 60.5,
    "AUD": 55.0,
}

DEFAULT_POLL_INTERVAL_SECONDS = 900
HTTP_TIMEOUT_SECONDS = 25.0
USER_AGENT = "JobPulseAutomation/1.0 (+https://localhost)"

for _dir in (DATA_DIR, SCREENSHOTS_DIR, RESUMES_DIR):
    _dir.mkdir(parents=True, exist_ok=True)
