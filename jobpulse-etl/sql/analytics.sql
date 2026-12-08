-- Analytics queries over the JobPulse warehouse.
-- Written to run on both SQLite and MySQL. `python -m jobpulse.report` runs every block.

-- name: postings_by_province
SELECT l.province, COUNT(*) AS postings
FROM fact_job_posting f
JOIN dim_location l ON l.location_id = f.location_id
GROUP BY l.province
ORDER BY postings DESC;

-- name: top_skills
SELECT s.skill_name, COUNT(*) AS postings
FROM bridge_job_skill b
JOIN dim_skill s ON s.skill_id = b.skill_id
GROUP BY s.skill_name
ORDER BY postings DESC, s.skill_name
LIMIT 10;

-- name: top_skills_for_data_engineering
SELECT s.skill_name, COUNT(*) AS postings
FROM fact_job_posting f
JOIN bridge_job_skill b ON b.posting_id = f.posting_id
JOIN dim_skill s ON s.skill_id = b.skill_id
WHERE f.role_family = 'Data Engineering'
GROUP BY s.skill_name
ORDER BY postings DESC, s.skill_name
LIMIT 10;

-- name: average_monthly_salary_by_seniority
SELECT seniority,
       COUNT(*) AS postings_with_salary,
       ROUND(AVG((salary_min_zar + salary_max_zar) / 2.0), 0) AS avg_midpoint_zar
FROM fact_job_posting
WHERE salary_min_zar IS NOT NULL AND salary_max_zar IS NOT NULL
GROUP BY seniority
ORDER BY avg_midpoint_zar;

-- name: entry_level_share_by_role
SELECT role_family,
       COUNT(*) AS postings,
       SUM(CASE WHEN seniority IN ('Intern', 'Graduate', 'Junior') THEN 1 ELSE 0 END) AS entry_level,
       ROUND(100.0 * SUM(CASE WHEN seniority IN ('Intern', 'Graduate', 'Junior') THEN 1 ELSE 0 END) / COUNT(*), 1) AS entry_level_pct
FROM fact_job_posting
GROUP BY role_family
ORDER BY postings DESC;

-- name: top_hiring_companies
SELECT c.company_name, COUNT(*) AS postings
FROM fact_job_posting f
JOIN dim_company c ON c.company_id = f.company_id
GROUP BY c.company_name
ORDER BY postings DESC, c.company_name
LIMIT 10;

-- name: pipeline_run_history
SELECT run_id, status, rows_extracted, rows_after_dedupe, rows_rejected, rows_loaded, rows_already_present
FROM etl_run_log
ORDER BY run_id DESC
LIMIT 10;
