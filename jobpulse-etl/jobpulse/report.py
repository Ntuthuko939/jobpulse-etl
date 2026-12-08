"""Run every query in sql/analytics.sql and print the results.

    python -m jobpulse.report
"""

from __future__ import annotations

import re
import sys

import pandas as pd
from sqlalchemy import text

from . import config
from .load import get_engine

SQL_FILE = config.ROOT / "sql" / "analytics.sql"


def load_queries(path=SQL_FILE) -> dict[str, str]:
    """Split the SQL file on '-- name: <label>' markers."""
    content = path.read_text(encoding="utf-8")
    parts = re.split(r"^-- name:\s*(\w+)\s*$", content, flags=re.M)
    # parts = [preamble, name1, sql1, name2, sql2, ...]
    return {name: sql.strip().rstrip(";") for name, sql in zip(parts[1::2], parts[2::2])}


def main(database_url: str | None = None) -> int:
    engine = get_engine(database_url or config.DATABASE_URL)
    pd.set_option("display.width", 120)
    with engine.connect() as conn:
        for name, sql in load_queries().items():
            print(f"\n=== {name.replace('_', ' ')} ===")
            frame = pd.read_sql(text(sql), conn)
            print(frame.to_string(index=False) if len(frame) else "(no rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
