"""Clean every fetched series and unify them into one tidy DataFrame.

Raw series out of fetch.py carry inconsistent names (CDIDs, raw column
headers, or nothing), possibly-duplicated dates, and mixed dtypes. This
normalises all of that and stacks everything -- CPI and GDP inputs alike,
each still at its own native frequency -- into a single long-format table:
one row per (model, series, date).
"""

import pandas as pd

from scripts.config import CPI_SERIES, GDP_SERIES
from scripts.fetch import fetch_all


def clean_series(series):
    """Numeric dtype, sorted, deduplicated, midnight-normalised dates,
    real gaps (NaN) dropped rather than carried through as fake zeros.
    """
    s = pd.to_numeric(series, errors="coerce")
    s.index = pd.DatetimeIndex(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")]
    return s.sort_index().dropna()


def build_dataset():
    """Fetch + clean every series in CPI_SERIES and GDP_SERIES, returning
    (tidy_df, errors) where tidy_df has columns:
    model, series, date, value, freq, role, description
    """
    rows, errors = [], {}
    for model, series_dict in (("cpi", CPI_SERIES), ("gdp", GDP_SERIES)):
        data, model_errors = fetch_all(series_dict)
        errors.update({f"{model}.{name}": err for name, err in model_errors.items()})

        for name, raw in data.items():
            spec = series_dict[name]
            cleaned = clean_series(raw)
            cleaned.index.name = "date"
            df = cleaned.rename("value").reset_index()
            df.insert(0, "series", name)
            df.insert(0, "model", model)
            df["freq"] = spec["freq"]
            df["role"] = spec["role"]
            df["description"] = spec["description"]
            rows.append(df)

    tidy = pd.concat(rows, ignore_index=True)
    return tidy, errors


if __name__ == "__main__":
    tidy, errors = build_dataset()

    print(f"Unified dataset: {len(tidy)} rows, {tidy['series'].nunique()} series\n")
    summary = tidy.groupby(["model", "series", "freq", "role"]).agg(
        n_obs=("value", "size"),
        start=("date", "min"),
        end=("date", "max"),
    )
    print(summary.to_string())

    if errors:
        print("\nSkipped (fetch failed):")
        for key, err in errors.items():
            print(f"  {key}: {err}")
