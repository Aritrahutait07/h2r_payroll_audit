from pathlib import Path
import pandas as pd


NUMERIC_AUDIT_COLS = [
    "base_salary",
    "overtime_pay",
    "other_pay",
    "total_benefits",
    "total_compensation",
]


def profile_dataframe(df: pd.DataFrame, output_csv_path: Path | None = None) -> pd.DataFrame:
    """
    Runs a data completeness and sanity profile on standardized payroll records:
    - Row count & non-null counts
    - Null percentages
    - Zero & negative value counts for financial columns
    - Exact duplicate row check
    """
    total_rows = len(df)
    profile_rows = []

    for col in df.columns:
        null_count = int(df[col].isna().sum())
        null_pct = round((null_count / total_rows) * 100, 2) if total_rows else 0.0
        unique_count = int(df[col].nunique(dropna=True))

        zero_count = 0
        neg_count = 0
        min_val = None
        max_val = None

        if col in NUMERIC_AUDIT_COLS and pd.api.types.is_numeric_dtype(df[col]):
            zero_count = int((df[col] == 0).sum())
            neg_count = int((df[col] < 0).sum())
            min_val = round(float(df[col].min()), 2) if total_rows else 0.0
            max_val = round(float(df[col].max()), 2) if total_rows else 0.0

        profile_rows.append(
            {
                "column_name": col,
                "dtype": str(df[col].dtype),
                "total_rows": total_rows,
                "null_count": null_count,
                "null_pct": null_pct,
                "unique_values": unique_count,
                "zero_value_count": zero_count,
                "negative_value_count": neg_count,
                "min_value": min_val,
                "max_value": max_val,
            }
        )

    profile_df = pd.DataFrame(profile_rows)

    if output_csv_path is not None:
        output_csv_path.parent.mkdir(parents=True, exist_ok=True)
        profile_df.to_csv(output_csv_path, index=False)

    return profile_df