# JobPulse ETL

A small but production-minded data-engineering pipeline that turns messy job-posting exports into a clean,
queryable **star-schema warehouse** and answers questions like *"which skills do South African data-engineering
roles ask for?"* and *"how much of the market is entry-level?"*

Built with **Python, pandas, SQLAlchemy and SQL** (SQLite by default, MySQL optional), with tests and CI.

> The included sample data is **synthetic**. It is generated to be deliberately messy, so the cleaning logic has
> real work to do. Any numbers in the reports reflect that generated data, not the real job market.

## What it does

```
 raw CSV ──► extract ──► transform ──► quality gate ──► load ──► SQL analytics
 (messy)     schema      clean, parse,  reject bad rows   idempotent   report.py
             check       dedupe         (with reasons)    star schema
                                              │
                                              └──► data/rejected/latest_rejected.csv
```

| Stage | Module | Responsibility |
|---|---|---|
| Extract | `jobpulse/extract.py` | Read everything as strings, fail fast if required columns are missing |
| Transform | `jobpulse/transform.py` | Normalise titles, companies, locations, job types; parse salaries and dates in many formats; map skill aliases (`py` → `Python`); classify seniority and role family; de-duplicate on a stable natural key |
| Quality gate | `jobpulse/quality.py` | Reject rows with missing title or company, unparseable or future dates, inverted salary ranges. Writes rejects with a reason. Aborts the whole batch if too many rows fail |
| Load | `jobpulse/load.py` | Star schema, single transaction, **idempotent** re-runs, run history in `etl_run_log` |
| Report | `jobpulse/report.py` + `sql/analytics.sql` | Runs the analytics queries |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m jobpulse.pipeline --generate-sample       # create demo data and run the pipeline
python -m jobpulse.report                           # print the analytics
python -m pytest                                    # run the tests
```

Run it on your own data with `python -m jobpulse.pipeline --input my_postings.csv`. The CSV needs these columns:
`source, title, company, location, salary, posted_date, job_type, skills, url`.

Example output:

```
Extracted 432 rows from job_postings_raw.csv
Transformed 432 rows; removed 29 duplicates
Quality gate: 366 valid, 37 rejected (9.2%)
Reject reasons: {'invalid_date': 12, 'missing_title': 12, 'future_date': 7, 'missing_company': 6}
Loaded 366 new postings (0 already present)

# second run: nothing is duplicated
Done: {'extracted': 432, 'after_dedupe': 403, 'rejected': 37, 'loaded': 0, 'already_present': 366}
```

## Warehouse schema

```
dim_company ──┐
dim_location ─┼──► fact_job_posting ◄── bridge_job_skill ──► dim_skill
              │      (one row per posting, unique posting_key)
etl_run_log     (one row per pipeline run: counts, status, message)
```

- `posting_key` is a SHA-1 of *title + company + city + posted date*. It is what makes re-runs safe.
- Salaries are normalised to **monthly ZAR**; annual and hourly figures are converted, and implausible values are nulled.
- `bridge_job_skill` models the many-to-many relationship between postings and skills.

## Design decisions

- **Idempotent loads.** Re-running on the same file adds nothing. Overlapping files only add new postings.
- **All-or-nothing batches.** The load runs in one transaction, and the quality gate stops a batch where more than
  25% of rows are bad (configurable with `JOBPULSE_MAX_REJECT_RATIO`), so one broken export can't pollute the warehouse.
- **Rejects are kept, not dropped.** Bad rows go to `data/rejected/latest_rejected.csv` with a `reject_reason`.
- **Small pure functions.** Each cleaning rule (`parse_salary`, `parse_date`, `normalise_location`, ...) is a
  standalone function with its own parametrised tests.
- **Portable SQL.** The schema and analytics queries avoid dialect-specific features so they run on SQLite and MySQL.

## Using MySQL

```bash
docker compose up -d
pip install -r requirements-mysql.txt
export DATABASE_URL="mysql+pymysql://jobpulse:jobpulse@127.0.0.1:3306/jobpulse"
python -m jobpulse.pipeline --generate-sample
python -m jobpulse.report
```

The test suite and CI run against SQLite. The MySQL path uses the same SQLAlchemy code, but it is not part of CI.

## Project layout

```
jobpulse/        pipeline code (extract, transform, quality, load, pipeline, report, sample_data, config)
sql/             analytics queries
tests/           pytest suite (unit tests per cleaning rule + end-to-end pipeline tests)
.github/         CI workflow (tests on Python 3.11 to 3.13, then a smoke run of the pipeline)
docker-compose.yml   optional MySQL
```

## Ideas for extending it

- Replace the synthetic generator with a real extractor (job-board API or an exported CSV)
- Schedule it with cron or Airflow and add incremental loads by date
- Add a dashboard (Power BI, Metabase or Streamlit) on top of the warehouse
- Add data-quality metrics over time using `etl_run_log`
