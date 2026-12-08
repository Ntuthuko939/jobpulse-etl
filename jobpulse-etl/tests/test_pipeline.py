from datetime import date

import pandas as pd
import pytest
from sqlalchemy import text

from jobpulse.load import get_engine
from jobpulse.pipeline import run
from jobpulse.quality import QualityGateError
from jobpulse.sample_data import generate, write_sample

AS_OF = date(2026, 12, 7)


@pytest.fixture()
def env(tmp_path):
    raw = write_sample(tmp_path / "raw.csv", rows=200, seed=7)
    return {
        "raw_path": raw,
        "database_url": f"sqlite:///{tmp_path / 'test.db'}",
        "rejected_path": tmp_path / "rejected.csv",
        "as_of": AS_OF,
    }


def _count(url, table):
    engine = get_engine(url)
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()


def test_end_to_end_loads_star_schema(env):
    summary = run(**env)

    assert summary["extracted"] > 200  # includes injected duplicates
    assert summary["loaded"] == _count(env["database_url"], "fact_job_posting")
    assert summary["loaded"] > 0
    assert summary["rejected"] > 0
    assert env["rejected_path"].exists()

    # Star schema is populated and referentially sound.
    url = env["database_url"]
    assert _count(url, "dim_company") > 0
    assert _count(url, "dim_skill") > 0
    assert _count(url, "bridge_job_skill") > 0
    engine = get_engine(url)
    with engine.connect() as conn:
        orphans = conn.execute(
            text(
                "SELECT COUNT(*) FROM fact_job_posting f "
                "LEFT JOIN dim_company c ON c.company_id = f.company_id WHERE c.company_id IS NULL"
            )
        ).scalar_one()
    assert orphans == 0


def test_rerun_is_idempotent(env):
    first = run(**env)
    second = run(**env)

    assert second["loaded"] == 0
    assert second["already_present"] == first["loaded"]
    assert _count(env["database_url"], "fact_job_posting") == first["loaded"]


def test_new_rows_are_appended_without_touching_old_ones(env, tmp_path):
    first = run(**env)

    # A second file: one brand-new posting plus one that already exists.
    existing = pd.read_csv(env["raw_path"], dtype=str, keep_default_na=False)
    fresh = existing.iloc[[0]].copy()
    fresh["title"] = "Brand New Platform Engineer"
    fresh["posted_date"] = "2026-12-05"
    fresh["company"] = "Brand New Co"
    second_file = tmp_path / "second.csv"
    pd.concat([existing.iloc[[1]], fresh]).to_csv(second_file, index=False)

    second = run(**{**env, "raw_path": second_file})
    assert second["loaded"] >= 1
    assert _count(env["database_url"], "fact_job_posting") == first["loaded"] + second["loaded"]


def test_bad_batch_loads_nothing_and_is_logged(tmp_path):
    raw = generate(rows=50, seed=1)
    raw["posted_date"] = "garbage"  # every row invalid
    path = tmp_path / "bad.csv"
    raw.to_csv(path, index=False)
    url = f"sqlite:///{tmp_path / 'bad.db'}"

    with pytest.raises(QualityGateError):
        run(raw_path=path, database_url=url, rejected_path=tmp_path / "r.csv", as_of=AS_OF)

    assert _count(url, "fact_job_posting") == 0
    engine = get_engine(url)
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM etl_run_log")).scalar_one()
    assert status == "rejected_batch"


def test_missing_columns_fail_fast(tmp_path):
    path = tmp_path / "wrong.csv"
    pd.DataFrame({"title": ["x"]}).to_csv(path, index=False)
    with pytest.raises(ValueError, match="missing required columns"):
        run(raw_path=path, database_url=f"sqlite:///{tmp_path / 'w.db'}", as_of=AS_OF)
