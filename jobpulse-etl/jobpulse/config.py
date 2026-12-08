"""Central configuration. Everything can be overridden with environment variables."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

RAW_PATH = Path(os.getenv("JOBPULSE_RAW_PATH", DATA_DIR / "raw" / "job_postings_raw.csv"))
REJECTED_PATH = Path(
    os.getenv("JOBPULSE_REJECTED_PATH", DATA_DIR / "rejected" / "latest_rejected.csv")
)

# SQLite by default (zero setup). For MySQL use e.g.
#   mysql+pymysql://jobpulse:jobpulse@localhost:3306/jobpulse
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'jobpulse.db'}")

# The pipeline aborts (and loads nothing) if more than this share of rows fail validation.
MAX_REJECT_RATIO = float(os.getenv("JOBPULSE_MAX_REJECT_RATIO", "0.25"))

# Monthly salaries outside this range (ZAR) are treated as data errors and nulled out.
SALARY_MIN_PLAUSIBLE = 2_000
SALARY_MAX_PLAUSIBLE = 400_000

REQUIRED_COLUMNS = [
    "source",
    "title",
    "company",
    "location",
    "salary",
    "posted_date",
    "job_type",
    "skills",
    "url",
]
