"""Extract: read raw postings from CSV with strict schema checks."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from .config import REQUIRED_COLUMNS

log = logging.getLogger(__name__)


def extract(path: Path) -> pd.DataFrame:
    """Read the raw CSV as strings (no type guessing) and verify required columns exist."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Raw data file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False)

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Raw file is missing required columns: {missing}")

    df = df[REQUIRED_COLUMNS].copy()
    df["source_file"] = path.name
    log.info("Extracted %d rows from %s", len(df), path.name)
    return df
