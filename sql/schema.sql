PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS payroll_records;
DROP TABLE IF EXISTS employees;
DROP TABLE IF EXISTS departments;

-- 1. Normalized Departments Dimension
CREATE TABLE departments (
    department_id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_code TEXT,
    department_name TEXT NOT NULL UNIQUE,
    organization_group TEXT
);

-- 2. Normalized Employees Dimension
CREATE TABLE employees (
    employee_id TEXT PRIMARY KEY,
    employee_name TEXT,
    latest_job_title TEXT,
    union_name TEXT
);

-- 3. Normalized Payroll Fact Table
-- Uses surrogate record_id so duplicate postings in raw extracts are preserved for Rule 5 detection
CREATE TABLE payroll_records (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id TEXT NOT NULL,
    department_id INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    job_title TEXT NOT NULL,
    base_salary REAL NOT NULL DEFAULT 0.0,
    overtime_pay REAL NOT NULL DEFAULT 0.0,
    other_pay REAL NOT NULL DEFAULT 0.0,
    total_benefits REAL NOT NULL DEFAULT 0.0,
    total_compensation REAL NOT NULL DEFAULT 0.0,
    FOREIGN KEY (employee_id) REFERENCES employees(employee_id),
    FOREIGN KEY (department_id) REFERENCES departments(department_id)
);

-- Performance Indexes for Window Functions, Joins, and Fiscal Year Filters
CREATE INDEX idx_payroll_emp_year ON payroll_records(employee_id, fiscal_year);
CREATE INDEX idx_payroll_dept_year ON payroll_records(department_id, fiscal_year);
CREATE INDEX idx_payroll_year ON payroll_records(fiscal_year);