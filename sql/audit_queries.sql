-- ============================================================================
-- RULE 1: OVERTIME ABUSE (Overtime Pay > Base Salary in a Single Fiscal Year)
-- ============================================================================
-- name: overtime_abuse
SELECT
    p.fiscal_year,
    d.department_name,
    p.employee_id,
    e.employee_name,
    p.job_title,
    ROUND(p.base_salary, 2) AS base_salary,
    ROUND(p.overtime_pay, 2) AS overtime_pay,
    ROUND(p.overtime_pay - p.base_salary, 2) AS excess_overtime_exposure,
    ROUND((p.overtime_pay * 100.0) / NULLIF(p.base_salary, 0), 2) AS overtime_to_base_pct,
    ROUND(p.total_compensation, 2) AS total_compensation
FROM payroll_records p
JOIN employees e ON p.employee_id = e.employee_id
JOIN departments d ON p.department_id = d.department_id
WHERE p.base_salary > 0
  AND p.overtime_pay > p.base_salary
ORDER BY excess_overtime_exposure DESC;

-- ============================================================================
-- RULE 2: UNEXPLAINED SALARY SPIKES (>40% YoY Comp Jump Without Title Change)
-- ============================================================================
-- name: unexplained_salary_spikes
WITH yearly_comp AS (
    SELECT
        p.employee_id,
        e.employee_name,
        d.department_name,
        p.fiscal_year,
        p.job_title,
        SUM(p.total_compensation) AS annual_comp
    FROM payroll_records p
    JOIN employees e ON p.employee_id = e.employee_id
    JOIN departments d ON p.department_id = d.department_id
    GROUP BY p.employee_id, e.employee_name, d.department_name, p.fiscal_year, p.job_title
),
lagged_comp AS (
    SELECT
        employee_id,
        employee_name,
        department_name,
        fiscal_year,
        job_title,
        annual_comp,
        LAG(fiscal_year) OVER (PARTITION BY employee_id ORDER BY fiscal_year) AS prev_year,
        LAG(job_title) OVER (PARTITION BY employee_id ORDER BY fiscal_year) AS prev_job_title,
        LAG(annual_comp) OVER (PARTITION BY employee_id ORDER BY fiscal_year) AS prev_annual_comp
    FROM yearly_comp
)
SELECT
    fiscal_year,
    prev_year,
    department_name,
    employee_id,
    employee_name,
    job_title,
    ROUND(prev_annual_comp, 2) AS prior_year_comp,
    ROUND(annual_comp, 2) AS current_year_comp,
    ROUND(annual_comp - prev_annual_comp, 2) AS yoy_dollar_increase,
    ROUND(((annual_comp - prev_annual_comp) * 100.0) / NULLIF(prev_annual_comp, 0), 2) AS yoy_pct_increase
FROM lagged_comp
WHERE prev_annual_comp > 10000
  AND (fiscal_year - prev_year) = 1
  AND LOWER(TRIM(job_title)) = LOWER(TRIM(prev_job_title))
  AND ((annual_comp - prev_annual_comp) / prev_annual_comp) > 0.40
ORDER BY yoy_dollar_increase DESC;

-- ============================================================================
-- RULE 3: GHOST / ANOMALOUS PAYROLL CHECK (Base <= 0 with Overtime or Benefits)
-- ============================================================================
-- name: ghost_anomalous_payroll
SELECT
    p.record_id,
    p.fiscal_year,
    d.department_name,
    p.employee_id,
    e.employee_name,
    p.job_title,
    ROUND(p.base_salary, 2) AS base_salary,
    ROUND(p.overtime_pay, 2) AS overtime_pay,
    ROUND(p.total_benefits, 2) AS total_benefits,
    ROUND(p.overtime_pay + p.total_benefits, 2) AS anomalous_payout_exposure,
    CASE
        WHEN p.overtime_pay > 0 AND p.total_benefits > 0 THEN 'Zero/Neg Base + OT & Benefits'
        WHEN p.overtime_pay > 0 THEN 'Zero/Neg Base + Overtime'
        ELSE 'Zero/Neg Base + Benefits Only'
    END AS anomaly_type
FROM payroll_records p
JOIN employees e ON p.employee_id = e.employee_id
JOIN departments d ON p.department_id = d.department_id
WHERE p.base_salary <= 0
  AND (p.overtime_pay > 0 OR p.total_benefits > 0)
ORDER BY anomalous_payout_exposure DESC;

-- ============================================================================
-- RULE 4: TOP EARNERS & DEPARTMENT COST CONCENTRATION
-- ============================================================================
-- name: top_earners_cost_concentration
WITH latest_yr AS (
    SELECT MAX(fiscal_year) AS max_year FROM payroll_records
),
dept_totals AS (
    SELECT
        p.department_id,
        d.department_name,
        SUM(p.total_compensation) AS dept_total_payroll,
        SUM(SUM(p.total_compensation)) OVER () AS citywide_total_payroll
    FROM payroll_records p
    JOIN departments d ON p.department_id = d.department_id
    JOIN latest_yr ly ON p.fiscal_year = ly.max_year
    GROUP BY p.department_id, d.department_name
),
ranked_roles AS (
    SELECT
        p.fiscal_year,
        dt.department_name,
        p.employee_id,
        e.employee_name,
        p.job_title,
        ROUND(p.base_salary, 2) AS base_salary,
        ROUND(p.overtime_pay, 2) AS overtime_pay,
        ROUND(p.total_compensation, 2) AS total_compensation,
        ROUND(dt.dept_total_payroll, 2) AS dept_total_payroll,
        ROUND((dt.dept_total_payroll * 100.0) / NULLIF(dt.citywide_total_payroll, 0), 2) AS dept_share_of_total_pct,
        DENSE_RANK() OVER (
            PARTITION BY p.department_id
            ORDER BY p.total_compensation DESC
        ) AS dept_earner_rank
    FROM payroll_records p
    JOIN employees e ON p.employee_id = e.employee_id
    JOIN dept_totals dt ON p.department_id = dt.department_id
    JOIN latest_yr ly ON p.fiscal_year = ly.max_year
)
SELECT
    fiscal_year,
    department_name,
    dept_earner_rank,
    employee_id,
    employee_name,
    job_title,
    base_salary,
    overtime_pay,
    total_compensation,
    dept_total_payroll,
    dept_share_of_total_pct
FROM ranked_roles
WHERE dept_earner_rank <= 3
ORDER BY dept_share_of_total_pct DESC, department_name ASC, dept_earner_rank ASC;

-- ============================================================================
-- RULE 5: DUPLICATE PAYROLL POSTINGS (Same Employee, Department, Job & Year)
-- ============================================================================
-- name: duplicate_payroll_postings
SELECT
    p.fiscal_year,
    d.department_name,
    p.employee_id,
    e.employee_name,
    p.job_title,
    COUNT(*) AS posting_count,
    ROUND(MIN(p.total_compensation), 2) AS min_posting_comp,
    ROUND(MAX(p.total_compensation), 2) AS max_posting_comp,
    ROUND(SUM(p.total_compensation), 2) AS combined_posted_comp,
    ROUND(SUM(p.total_compensation) - MAX(p.total_compensation), 2) AS potential_duplicate_exposure
FROM payroll_records p
JOIN employees e ON p.employee_id = e.employee_id
JOIN departments d ON p.department_id = d.department_id
GROUP BY p.fiscal_year, d.department_name, p.employee_id, e.employee_name, p.job_title
HAVING COUNT(*) > 1
ORDER BY potential_duplicate_exposure DESC, posting_count DESC;