# Hire-to-Retire (H2R) Payroll & Overtime Audit System

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![SQLite](https://img.shields.io/badge/Database-SQLite%203NF-003B57)
![pandas](https://img.shields.io/badge/ETL-pandas-150458)
![openpyxl](https://img.shields.io/badge/Reporting-openpyxl-217346)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B)

An end-to-end **Hire-to-Retire (H2R) payroll compliance, relational normalization, and anomaly detection pipeline** built on the **San Francisco Employee Compensation Dataset** (200,000+ real municipal payroll records).

The system ingests flat payroll CSV extracts, runs automated data completeness profiling, normalizes records into a 3NF SQLite relational database, executes **5 SQL internal-control audit rules**, and exports a formatted multi-sheet **Excel Audit Working Paper** alongside an interactive **Streamlit** audit dashboard.

---

## Key Capabilities

1. **Automated Data Completeness Profiling (`src/profiler.py`)**
   * Evaluates row counts, null percentages, distinct value cardinalities, zero-value frequencies, and negative compensation entries prior to database ingestion.
2. **3NF Relational Normalization (`sql/schema.sql`, `src/etl_normalize.py`)**
   * Harmonizes DataSF and Kaggle column schemas, standardizes text fields, and generates deterministic MD5 surrogate keys (`EMP-...`) when employee IDs are missing.
   * Splits flat extracts into three relational tables (`departments`, `employees`, `payroll_records`) with foreign-key enforcement and composite indexes on `(employee_id, fiscal_year)` and `(department_id, fiscal_year)`.
3. **SQL Audit Rules Engine (`sql/audit_queries.sql`, `src/audit_engine.py`)**
   * Executes 5 parameterized H2R control queries using Common Table Expressions (CTEs) and window functions (`LAG`, `DENSE_RANK`, `SUM() OVER`) to isolate exceptions and quantify dollar exposure at risk.
4. **Automated Excel Audit Working Paper (`src/report_generator.py`)**
   * Generates a 7-tab `openpyxl` workbook featuring an **Executive Summary** (audit KPIs, rule exposure matrix, and an embedded departmental overtime bar chart), 5 filterable exception sheets, and a data completeness sheet.
5. **Interactive Audit Dashboard (`app.py`)**
   * Provides a 1-page Streamlit web interface with department and fiscal-year filters, departmental overtime visualizations, and an interactive rule exception explorer.

---

## Repository Structure

```text
h2r_payroll_audit/
├── data/
│   └── .gitkeep                      # Place raw DataSF / Kaggle CSV here
├── output/
│   └── .gitkeep                      # Generated completeness profile & Excel working paper
├── sql/
│   ├── schema.sql                    # 3NF DDL (departments, employees, payroll_records)
│   └── audit_queries.sql             # 5 H2R SQL audit rules
├── src/
│   ├── __init__.py
│   ├── profiler.py                   # Pre-load data completeness & sanity checks
│   ├── etl_normalize.py              # Schema standardization & SQLite 3NF loader
│   ├── audit_engine.py               # SQL rule runner & financial exposure calculator
│   └── report_generator.py           # Formatted openpyxl Audit Working Paper builder
├── app.py                            # 1-page Streamlit interactive audit dashboard
├── main.py                           # CLI pipeline orchestrator (--demo and --csv modes)
├── requirements.txt                  # Python dependencies
├── .gitignore
└── README.md
```

---

## Relational Database Schema (3NF)

* **`departments`**: Dimension table storing unique `department_id` (PK), `department_code`, `department_name`, and `organization_group`.
* **`employees`**: Dimension table storing unique `employee_id` (PK), `employee_name`, `latest_job_title`, and `union_name`.
* **`payroll_records`**: Fact table storing surrogate `record_id` (PK), `employee_id` (FK), `department_id` (FK), `fiscal_year`, `job_title`, `base_salary`, `overtime_pay`, `other_pay`, `total_benefits`, and `total_compensation`. Using a surrogate `record_id` preserves duplicate source postings for Rule 5 detection.

---

## H2R SQL Audit Rules

| Rule ID | Rule Name | Detection Logic & SQL Techniques | H2R Control Objective |
| :--- | :--- | :--- | :--- |
| **H2R-01** | **Overtime Abuse** | Flags records where `overtime_pay > base_salary` within a single fiscal year and computes excess overtime dollars. | Identify unsustainable overtime allocation and potential timekeeping abuse. |
| **H2R-02** | **Unexplained Salary Spikes** | Uses `LAG()` partitioned by `employee_id` across consecutive years to detect `>40%` YoY total compensation jumps with no job title change. | Catch unauthorized off-cycle pay adjustments or compensation overrides. |
| **H2R-03** | **Ghost / Anomalous Payroll** | Flags records where `base_salary <= 0` while `overtime_pay > 0` or `total_benefits > 0`. | Detect inactive, terminated, or ghost employees still drawing benefits or overtime. |
| **H2R-04** | **Top Earners & Cost Concentration** | Uses `DENSE_RANK()` and `SUM() OVER ()` for the latest fiscal year to rank top 3 earners per department and compute department payroll share `%`. | Highlight executive compensation outliers and departmental budget concentration. |
| **H2R-05** | **Duplicate Payroll Postings** | Groups by `(fiscal_year, department_id, employee_id, job_title)` with `HAVING COUNT(*) > 1` to isolate multi-posted records. | Prevent double-disbursement errors and duplicate ledger uploads. |

---

## Quickstart

### 1. Clone & Install Dependencies

```bash
git clone [https://github.com/](https://github.com/)<your-username>/h2r_payroll_audit.git
cd h2r_payroll_audit
python -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Run in Demo Mode (Synthetic Data with Embedded Anomalies)

Test the full pipeline immediately without downloading external files:

```bash
python main.py --demo
```

### 3. Run on the Full San Francisco Employee Compensation Dataset

1. Download the **Employee Compensation** CSV from [DataSF](https://data.sfgov.org/) or [Kaggle](https://www.kaggle.com/).
2. Save it to `data/Employee_Compensation.csv`.
3. Execute the pipeline:

```bash
python main.py --csv data/Employee_Compensation.csv
```

### 4. Launch the Interactive Streamlit Dashboard

```bash
streamlit run app.py
```

---

## Generated Outputs

Running `main.py` produces three artifacts:

1. **`data/h2r_payroll_audit.db`**: Normalized SQLite database ready for ad-hoc SQL queries.
2. **`output/data_completeness_profile.csv`**: Column-level null percentages, zero counts, negative values, and min/max ranges.
3. **`output/H2R_Payroll_Audit_Working_Paper.xlsx`**: Formatted Excel audit workbook containing 7 tabs:
   * `Executive_Summary` — Audit scope KPIs, rule-by-rule exposure table, and top overtime departments chart
   * `1_Overtime_Abuse`
   * `2_YoY_Salary_Spikes`
   * `3_Ghost_Anomalies`
   * `4_Top_Earners_Dept_Share`
   * `5_Duplicate_Postings`
   * `6_Data_Completeness`
