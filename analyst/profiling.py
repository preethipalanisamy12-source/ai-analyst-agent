"""Data health check: size, duplicates, missing values, obvious problems."""
import pandas as pd


def profile(df, std=None):
    n = len(df)
    dup = int(df.duplicated().sum())
    miss = (df.isna().mean() * 100).round(1)
    missing_table = pd.DataFrame({"Column": miss.index, "Missing %": miss.values,
                                  "Type": [str(t) for t in df.dtypes]})
    issues = []
    if dup:
        issues.append(f"{dup:,} exact duplicate rows ({dup / n:.1%}). Duplicated rows inflate revenue and counts.")
    for c, p in miss.items():
        if p >= 20:
            issues.append(f"Column '{c}' is {p:.0f}% empty.")
        elif p >= 1:
            issues.append(f"Column '{c}' has {p:.1f}% missing values.")
    if std is not None:
        if "revenue" in std and (std["revenue"] < 0).sum():
            issues.append(f"{int((std['revenue'] < 0).sum()):,} rows have negative revenue (returns or errors).")
        if "date" in std:
            bad = int(std["date"].isna().sum())
            if bad:
                issues.append(f"{bad:,} rows have a date that could not be read.")
    score = max(0, 100 - min(40, dup / max(n, 1) * 400) - min(40, float(miss.mean()) * 2) - 5 * len(issues))
    span = None
    if std is not None and "date" in std and std["date"].notna().any():
        span = (std["date"].min(), std["date"].max())
    return {"rows": n, "cols": df.shape[1], "duplicates": dup, "missing_table": missing_table,
            "issues": issues, "score": round(score), "span": span}
