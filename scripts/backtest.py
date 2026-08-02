"""Rolling-origin backtest: refit on an expanding window through history,
nowcast the next held-out period each time, and score the resulting
errors. This is what "does ridge=5 actually help" needs to mean -- a
single holdout point is not evidence either way.
"""

import numpy as np
import pandas as pd

from scripts.midas import build_lag_matrix, fit, nowcast


def _usable_window(y, regressors, nlags):
    """The target often has far more history than the regressors (e.g.
    cpi_annual_rate back to 1989 vs. gas_monthly from 2018) -- restrict to
    dates where every regressor could in principle have a full lag window,
    so the backtest loop doesn't waste a fit attempt on every infeasible
    date before the regressors' history even starts.
    """
    usable = y.index
    for name, series in regressors.items():
        x_lags = build_lag_matrix(series, y.index, nlags[name])
        usable = usable.intersection(x_lags.index)
    return y.loc[usable].sort_index()


def rolling_backtest(y, regressors, nlags, ridge, min_train, ar=False, max_nfev=200, exclude=None):
    """Expanding-window backtest: for each usable date from `min_train`
    onward, fit on everything strictly before it (within the usable
    window) and nowcast it. `max_nfev` bounds the NLS iteration budget --
    tuning doesn't need every fit polished to full precision, just in the
    right neighbourhood; the final production fit isn't run through this.

    `exclude`: optional (start, end) date tuple (inclusive) -- those rows
    are dropped from y entirely, not just skipped as scoring targets.
    Skipping them as scoring targets alone does very little: with a
    reasonable min_train, the first *scored* date is usually already past
    the excluded window, but the excluded rows still sit inside every
    later fit's training data and can still distort the fitted params.
    Dropping the rows outright keeps them out of training too. One
    side effect: for AR, y.shift(1) on the row-reduced series makes the
    first post-gap observation's "lag" the last pre-gap value, not a
    true adjacent-period lag -- a one-row approximation, not exact.
    """
    y_usable = _usable_window(y, regressors, nlags)
    if exclude:
        excl_start, excl_end = pd.Timestamp(exclude[0]), pd.Timestamp(exclude[1])
        y_usable = y_usable[(y_usable.index < excl_start) | (y_usable.index > excl_end)]

    records = []
    for i in range(min_train, len(y_usable)):
        as_of = y_usable.index[i]
        try:
            model = fit(y_usable.iloc[:i], regressors, nlags=nlags, ridge=ridge, ar=ar, max_nfev=max_nfev)
            nc = nowcast(model, regressors, as_of=as_of, y=y_usable.iloc[:i] if ar else None)
        except ValueError:
            continue
        records.append({"date": as_of, "actual": y_usable.iloc[i], "nowcast": nc})

    df = pd.DataFrame(records)
    df["error"] = df["nowcast"] - df["actual"]
    return df


def backtest_metrics(df):
    return {
        "n": len(df),
        "rmse": float(np.sqrt((df["error"] ** 2).mean())),
        "mae": float(df["error"].abs().mean()),
        "bias": float(df["error"].mean()),
    }


def tune_ridge(y, regressors, nlags, candidates, min_train, ar=False, exclude=None):
    """Backtest every candidate ridge strength, return (best, results)
    where results maps each candidate to its backtest DataFrame and
    metrics, and best is the candidate with lowest backtest RMSE.
    """
    results = {}
    for r in candidates:
        df = rolling_backtest(y, regressors, nlags, ridge=r, min_train=min_train, ar=ar, exclude=exclude)
        results[r] = {"backtest": df, "metrics": backtest_metrics(df)}
    best = min(results, key=lambda r: results[r]["metrics"]["rmse"])
    return best, results
