"""Pipeline orchestration and command-line entry point.

    python -m jobpulse.pipeline --generate-sample
    python -m jobpulse.pipeline --input path/to/postings.csv
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import config
from .extract import extract
from .load import get_engine, init_schema, load, write_run_log
from .quality import QualityGateError, validate
from .sample_data import write_sample
from .transform import transform

log = logging.getLogger("jobpulse")


def run(
    raw_path: Path | None = None,
    database_url: str | None = None,
    rejected_path: Path | None = None,
    as_of: date | None = None,
    max_reject_ratio: float | None = None,
) -> dict:
    """Run extract -> transform -> validate -> load and return a summary of row counts."""
    raw_path = Path(raw_path or config.RAW_PATH)
    rejected_path = Path(rejected_path or config.REJECTED_PATH)
    as_of = as_of or date.today()
    max_reject_ratio = config.MAX_REJECT_RATIO if max_reject_ratio is None else max_reject_ratio

    engine = get_engine(database_url or config.DATABASE_URL)
    init_schema(engine)

    started = datetime.now(timezone.utc).replace(tzinfo=None)
    summary = {"extracted": 0, "after_dedupe": 0, "rejected": 0, "loaded": 0, "already_present": 0}

    try:
        raw = extract(raw_path)
        summary["extracted"] = len(raw)

        clean = transform(raw)
        summary["after_dedupe"] = len(clean)

        valid, rejected = validate(clean, as_of=as_of, max_reject_ratio=max_reject_ratio)
        summary["rejected"] = len(rejected)

        if len(rejected):
            rejected_path.parent.mkdir(parents=True, exist_ok=True)
            out = rejected.copy()
            out["skills"] = out["skills"].map(", ".join)
            out.to_csv(rejected_path, index=False)

        result = load(engine, valid)
        summary.update(loaded=result["loaded"], already_present=result["already_present"])
        status, message = "success", None
    except QualityGateError as exc:
        status, message = "rejected_batch", str(exc)
        write_run_log(
            engine,
            started_at=started,
            finished_at=datetime.now(timezone.utc).replace(tzinfo=None),
            status=status,
            rows_extracted=summary["extracted"],
            rows_after_dedupe=summary["after_dedupe"],
            rows_rejected=summary["rejected"],
            rows_loaded=0,
            rows_already_present=0,
            message=message[:500],
        )
        raise
    except Exception as exc:
        write_run_log(
            engine,
            started_at=started,
            finished_at=datetime.now(timezone.utc).replace(tzinfo=None),
            status="failed",
            rows_extracted=summary["extracted"],
            message=f"{type(exc).__name__}: {exc}"[:500],
        )
        raise

    write_run_log(
        engine,
        started_at=started,
        finished_at=datetime.now(timezone.utc).replace(tzinfo=None),
        status=status,
        rows_extracted=summary["extracted"],
        rows_after_dedupe=summary["after_dedupe"],
        rows_rejected=summary["rejected"],
        rows_loaded=summary["loaded"],
        rows_already_present=summary["already_present"],
        message=message,
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JobPulse ETL pipeline")
    parser.add_argument("--input", type=Path, help="Raw postings CSV (default: data/raw/job_postings_raw.csv)")
    parser.add_argument("--database-url", help="SQLAlchemy URL (default: local SQLite file)")
    parser.add_argument("--generate-sample", action="store_true", help="Create a messy sample CSV first")
    parser.add_argument("--rows", type=int, default=400, help="Sample size when generating")
    parser.add_argument("--seed", type=int, default=42, help="Random seed when generating")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )

    raw_path = args.input or config.RAW_PATH
    if args.generate_sample:
        write_sample(raw_path, rows=args.rows, seed=args.seed)
        log.info("Wrote sample data to %s", raw_path)

    try:
        summary = run(raw_path=raw_path, database_url=args.database_url)
    except QualityGateError as exc:
        log.error("%s", exc)
        return 2
    except FileNotFoundError as exc:
        log.error("%s (use --generate-sample to create demo data)", exc)
        return 1

    log.info("Done: %s", summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
