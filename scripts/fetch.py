"""Pull every series in config.py, either live from the ONS API or from
an ONS release file in data/.
"""

import re
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
import requests
import xlrd

from scripts.config import CPI_SERIES, GDP_SERIES

ONS_API_BASE = "https://api.ons.gov.uk"
REPO_ROOT = Path(__file__).resolve().parents[1]

_MONTH_RE = re.compile(r"^(\d{4})\s+([A-Z]{3})$")
_QUARTER_RE = re.compile(r"^(\d{4})\s*Q([1-4])$")
_YEAR_RE = re.compile(r"^\d{4}$")
_MONTH_NAME_RE = re.compile(r"^([A-Za-z]{3})\s+(\d{4})$")

_FREQ_PATTERNS = {"M": _MONTH_RE, "Q": _QUARTER_RE, "A": _YEAR_RE}


def _parse_period(date_str):
    """Turn an ONS-style date label into a pandas Timestamp."""
    date_str = str(date_str).strip()

    m = _MONTH_RE.match(date_str)
    if m:
        year, mon = m.groups()
        return pd.Timestamp(datetime.strptime(f"{year} {mon}", "%Y %b"))

    m = _QUARTER_RE.match(date_str)
    if m:
        year, q = m.groups()
        return pd.Timestamp(year=int(year), month=(int(q) - 1) * 3 + 1, day=1)

    m = _MONTH_NAME_RE.match(date_str)
    if m:
        mon, year = m.groups()
        return pd.Timestamp(datetime.strptime(f"{year} {mon}", "%Y %b"))

    if re.match(r"^\d{4}$", date_str):
        return pd.Timestamp(year=int(date_str), month=1, day=1)

    raise ValueError(f"Unrecognised ONS date label: {date_str!r}")


def fetch_series(cdid, dataset):
    """Live pull of a single ONS timeseries.

    GET /timeseries/{cdid}/dataset/{dataset}/data
    """
    if not cdid:
        raise ValueError(
            f"No CDID set for dataset {dataset!r}. This is a whole-dataset "
            f"entry -- pick the specific series you want from it and add "
            f"its CDID to config.py."
        )
    if not dataset:
        raise ValueError(
            f"No dataset id set for CDID {cdid!r}. Look it up at "
            f"https://www.ons.gov.uk/timeseries/{cdid.lower()} and add it "
            f"to config.py."
        )

    url = f"{ONS_API_BASE}/timeseries/{cdid}/dataset/{dataset}/data"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    payload = resp.json()

    for key in ("months", "quarters", "years"):
        points = payload.get(key)
        if points:
            break
    else:
        raise ValueError(f"No data points returned for {cdid}/{dataset}")

    dates = [_parse_period(p["date"]) for p in points]
    values = pd.to_numeric([p["value"] for p in points], errors="coerce")
    return pd.Series(values, index=pd.DatetimeIndex(dates), name=cdid).sort_index()


def _find_header_row(rows, label_col_candidates=("Date", "Month", "Quarter")):
    for i, row in enumerate(rows):
        if row and row[0] in label_col_candidates:
            return i
    raise ValueError("Could not find a header row (Date/Month/Quarter)")


def load_xlsx_series(file, sheet, value_col):
    """Read one column of a downloaded ONS release workbook into a Series."""
    path = REPO_ROOT / file
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = list(wb[sheet].iter_rows(values_only=True))

    header_i = _find_header_row(rows)
    header = rows[header_i]
    value_i = header.index(value_col)

    dates, values = [], []
    for row in rows[header_i + 1:]:
        label = row[0]
        if label is None:
            continue
        if isinstance(label, datetime):
            period = pd.Timestamp(label)
        else:
            try:
                period = _parse_period(label)
            except ValueError:
                continue  # metadata row (e.g. "SIC 2007 section")
        value = row[value_i]
        if value is None:
            continue
        dates.append(period)
        values.append(value)

    return pd.Series(values, index=pd.DatetimeIndex(dates), name=value_col).sort_index()


def load_ons_bulk_csv_series(file, cdid):
    """Read one CDID column out of a bulk ONS bulletin export (e.g. mgdp.csv,
    mm23.csv) -- the "Title" column holds period labels, row 0 holds CDIDs.
    """
    path = REPO_ROOT / file
    header = pd.read_csv(path, nrows=0).columns.tolist()
    cdid_row = pd.read_csv(path, nrows=1).iloc[0].tolist()
    col = header[cdid_row.index(cdid)]

    # engine="python": the C parser errors on this file's column count (4000+
    # in mm23.csv) when combined with usecols -- a pandas parser bug, not a
    # data problem. Slower, but these bulk files are only read occasionally.
    df = pd.read_csv(path, usecols=["Title", col], engine="python")
    df = df[df["Title"].str.match(_MONTH_RE, na=False)]
    dates = df["Title"].map(_parse_period)
    values = pd.to_numeric(df[col], errors="coerce")
    return pd.Series(values.values, index=pd.DatetimeIndex(dates), name=cdid).sort_index()


def load_ons_single_series_csv(file, freq="M"):
    """Read a single-series ONS export (e.g. auss.csv, thap.csv, mgrz.csv,
    lzvd.csv): Title/CDID/Source dataset ID/.../Important notes header rows,
    then one (period label, value) row per line, with annual, quarterly and
    monthly blocks all mixed together (a series only has the blocks that
    match its native frequency -- LZVD, for example, has no monthly block).
    `freq` picks which block to keep: "M", "Q" or "A".
    """
    path = REPO_ROOT / file
    df = pd.read_csv(path, header=None, names=["Title", "Value"])
    pattern = _FREQ_PATTERNS[freq]
    rows = df[df["Title"].astype(str).str.match(pattern, na=False)]
    dates = rows["Title"].map(_parse_period)
    values = pd.to_numeric(rows["Value"], errors="coerce")
    return pd.Series(values.values, index=pd.DatetimeIndex(dates)).sort_index()


def load_xls_series(file, sheet, cdid):
    """Read one CDID column out of a legacy .xls ONS release workbook (e.g.
    earn01.xls) -- a "CDID" header row gives the column, dates are Excel
    serial numbers.
    """
    path = REPO_ROOT / file
    wb = xlrd.open_workbook(path)
    ws = wb.sheet_by_name(sheet)

    header_i = next(
        r for r in range(ws.nrows) if cdid in ws.row_values(r)
    )
    value_i = ws.row_values(header_i).index(cdid)

    dates, values = [], []
    for r in range(header_i + 1, ws.nrows):
        row = ws.row_values(r)
        serial = row[0]
        value = row[value_i]
        if not isinstance(serial, (int, float)) or value == "":
            continue
        dates.append(pd.Timestamp(xlrd.xldate.xldate_as_datetime(serial, wb.datemode)))
        values.append(value)

    return pd.Series(values, index=pd.DatetimeIndex(dates), name=cdid).sort_index()


def load_series(name, spec):
    if spec["source"] == "api":
        series = fetch_series(spec["cdid"], spec["dataset"])
    elif spec.get("format") == "single_csv":
        series = load_ons_single_series_csv(spec["file"], spec.get("freq", "M"))
    elif spec.get("file", "").endswith(".xls"):
        series = load_xls_series(spec["file"], spec["sheet"], spec["cdid"])
    elif spec.get("file", "").endswith(".csv"):
        series = load_ons_bulk_csv_series(spec["file"], spec["cdid"])
    else:
        series = load_xlsx_series(spec["file"], spec["sheet"], spec["value_col"])

    if spec.get("transform") == "pct_change":
        series = series.pct_change(1) * 100
    return series


def fetch_all(series_dict):
    """Fetch/load every series in a config dict, skipping any that error
    out (e.g. missing dataset id or missing CDID), and report failures.
    """
    data, errors = {}, {}
    for name, spec in series_dict.items():
        try:
            data[name] = load_series(name, spec)
        except Exception as exc:  # noqa: BLE001 - surface every failure, don't stop the run
            errors[name] = str(exc)
    return data, errors


def fetch_cpi_inputs():
    return fetch_all(CPI_SERIES)


def fetch_gdp_inputs():
    return fetch_all(GDP_SERIES)


if __name__ == "__main__":
    for label, series_dict in (("CPI", CPI_SERIES), ("GDP", GDP_SERIES)):
        data, errors = fetch_all(series_dict)
        print(f"\n=== {label} ===")
        for name, s in data.items():
            print(f"{name}: {len(s)} obs, {s.index.min().date()} to {s.index.max().date()}")
        for name, err in errors.items():
            print(f"{name}: FAILED - {err}")
