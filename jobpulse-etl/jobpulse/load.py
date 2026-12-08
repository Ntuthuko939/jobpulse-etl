"""Load: write a star schema to SQLite or MySQL. Safe to re-run (idempotent)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Engine,
    ForeignKey,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    UniqueConstraint,
    create_engine,
    insert,
    select,
)

log = logging.getLogger(__name__)

metadata = MetaData()

dim_company = Table(
    "dim_company",
    metadata,
    Column("company_id", Integer, primary_key=True, autoincrement=True),
    Column("company_key", String(255), nullable=False, unique=True),
    Column("company_name", String(255), nullable=False),
)

dim_location = Table(
    "dim_location",
    metadata,
    Column("location_id", Integer, primary_key=True, autoincrement=True),
    Column("city", String(100), nullable=False),
    Column("province", String(100), nullable=False),
    UniqueConstraint("city", "province", name="uq_location"),
)

dim_skill = Table(
    "dim_skill",
    metadata,
    Column("skill_id", Integer, primary_key=True, autoincrement=True),
    Column("skill_name", String(100), nullable=False, unique=True),
)

fact_job_posting = Table(
    "fact_job_posting",
    metadata,
    Column("posting_id", Integer, primary_key=True, autoincrement=True),
    Column("posting_key", String(40), nullable=False, unique=True),
    Column("company_id", Integer, ForeignKey("dim_company.company_id"), nullable=False),
    Column("location_id", Integer, ForeignKey("dim_location.location_id"), nullable=False),
    Column("title", String(255), nullable=False),
    Column("role_family", String(50), nullable=False),
    Column("seniority", String(20), nullable=False),
    Column("job_type", String(20), nullable=False),
    Column("salary_min_zar", Integer),
    Column("salary_max_zar", Integer),
    Column("posted_date", Date, nullable=False),
    Column("source", String(50), nullable=False),
    Column("url", String(500)),
    Column("loaded_at", DateTime, nullable=False),
)

bridge_job_skill = Table(
    "bridge_job_skill",
    metadata,
    Column("posting_id", Integer, ForeignKey("fact_job_posting.posting_id"), nullable=False),
    Column("skill_id", Integer, ForeignKey("dim_skill.skill_id"), nullable=False),
    PrimaryKeyConstraint("posting_id", "skill_id"),
)

etl_run_log = Table(
    "etl_run_log",
    metadata,
    Column("run_id", Integer, primary_key=True, autoincrement=True),
    Column("started_at", DateTime, nullable=False),
    Column("finished_at", DateTime),
    Column("status", String(20), nullable=False),
    Column("rows_extracted", Integer),
    Column("rows_after_dedupe", Integer),
    Column("rows_rejected", Integer),
    Column("rows_loaded", Integer),
    Column("rows_already_present", Integer),
    Column("message", String(500)),
)

_CHUNK = 500


def get_engine(database_url: str) -> Engine:
    return create_engine(database_url, future=True)


def init_schema(engine: Engine) -> None:
    metadata.create_all(engine)


def _chunks(items: list, size: int = _CHUNK):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _insert_missing_companies(conn, df: pd.DataFrame) -> dict[str, int]:
    existing = {key for (key,) in conn.execute(select(dim_company.c.company_key))}
    new = df.loc[~df["company_key"].isin(existing), ["company_key", "company_name"]].drop_duplicates("company_key")
    if len(new):
        conn.execute(insert(dim_company), new.to_dict("records"))
    return {key: cid for cid, key in conn.execute(select(dim_company.c.company_id, dim_company.c.company_key))}


def _insert_missing_locations(conn, df: pd.DataFrame) -> dict[tuple[str, str], int]:
    existing = {(c, p) for c, p in conn.execute(select(dim_location.c.city, dim_location.c.province))}
    pairs = df[["city", "province"]].drop_duplicates()
    new = [r for r in pairs.to_dict("records") if (r["city"], r["province"]) not in existing]
    if new:
        conn.execute(insert(dim_location), new)
    return {
        (city, prov): lid
        for lid, city, prov in conn.execute(
            select(dim_location.c.location_id, dim_location.c.city, dim_location.c.province)
        )
    }


def _insert_missing_skills(conn, df: pd.DataFrame) -> dict[str, int]:
    wanted = {s for skills in df["skills"] for s in skills}
    existing = {name for (name,) in conn.execute(select(dim_skill.c.skill_name))}
    new = sorted(wanted - existing)
    if new:
        conn.execute(insert(dim_skill), [{"skill_name": s} for s in new])
    return {name: sid for sid, name in conn.execute(select(dim_skill.c.skill_id, dim_skill.c.skill_name))}


def load(engine: Engine, df: pd.DataFrame) -> dict[str, int]:
    """Load clean postings. Postings already in the warehouse (same posting_key) are skipped.

    Everything runs in a single transaction: either the whole batch lands or nothing does.
    """
    if df.empty:
        return {"loaded": 0, "already_present": 0}

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    with engine.begin() as conn:
        existing_keys = {k for (k,) in conn.execute(select(fact_job_posting.c.posting_key))}
        new_df = df[~df["posting_key"].isin(existing_keys)]
        already = len(df) - len(new_df)

        if new_df.empty:
            return {"loaded": 0, "already_present": already}

        company_ids = _insert_missing_companies(conn, new_df)
        location_ids = _insert_missing_locations(conn, new_df)
        skill_ids = _insert_missing_skills(conn, new_df)

        fact_rows = [
            {
                "posting_key": r.posting_key,
                "company_id": company_ids[r.company_key],
                "location_id": location_ids[(r.city, r.province)],
                "title": r.title,
                "role_family": r.role_family,
                "seniority": r.seniority,
                "job_type": r.job_type,
                "salary_min_zar": None if pd.isna(r.salary_min_zar) else int(r.salary_min_zar),
                "salary_max_zar": None if pd.isna(r.salary_max_zar) else int(r.salary_max_zar),
                "posted_date": r.posted_date,
                "source": r.source,
                "url": r.url,
                "loaded_at": now,
            }
            for r in new_df.itertuples(index=False)
        ]
        for chunk in _chunks(fact_rows):
            conn.execute(insert(fact_job_posting), chunk)

        new_keys = list(new_df["posting_key"])
        key_to_id: dict[str, int] = {}
        for chunk in _chunks(new_keys):
            rows = conn.execute(
                select(fact_job_posting.c.posting_key, fact_job_posting.c.posting_id).where(
                    fact_job_posting.c.posting_key.in_(chunk)
                )
            )
            key_to_id.update({k: pid for k, pid in rows})

        bridge_rows = [
            {"posting_id": key_to_id[r.posting_key], "skill_id": skill_ids[skill]}
            for r in new_df.itertuples(index=False)
            for skill in r.skills
        ]
        for chunk in _chunks(bridge_rows):
            conn.execute(insert(bridge_job_skill), chunk)

    log.info("Loaded %d new postings (%d already present)", len(new_df), already)
    return {"loaded": len(new_df), "already_present": already}


def write_run_log(engine: Engine, **fields) -> None:
    with engine.begin() as conn:
        conn.execute(insert(etl_run_log), fields)
