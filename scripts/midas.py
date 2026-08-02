"""Restricted MIDAS regression: a low-frequency target explained by one or
more high-frequency regressors, each via its own exponential-Almon lag
polynomial, plus an optional AR(1) term on the target's own lagged value
-- the same architecture midas_pro's `ylag` and MIDAS_Nowcaster's AR
comparison use. Fit jointly by nonlinear least squares. The 2-parameter
Almon weight function means adding a regressor costs 3 free parameters
(beta, theta1, theta2) no matter how many lags it's given; the AR(1) term
costs one more (phi).
"""

import numpy as np
import pandas as pd
from scipy.optimize import least_squares


def almon_weights(theta, nlags):
    """Exponential Almon weights over `nlags` lags, normalised to sum to 1.
    theta = (theta1, theta2). theta1==theta2==0 gives equal weights.
    """
    theta1, theta2 = theta
    k = np.arange(nlags)
    w = np.exp(theta1 * k + theta2 * k**2)
    return w / w.sum()


def build_lag_matrix(high_freq, low_freq_index, nlags):
    """For each date in low_freq_index, take the `nlags` most recent
    high_freq observations strictly before that date (lag 0 = most recent).
    Rows with fewer than `nlags` available observations are dropped (no
    padding/imputation -- MIDAS needs a full, real lag window).
    """
    high_freq = high_freq.sort_index()
    rows, kept_dates = [], []
    for date in low_freq_index:
        window = high_freq.loc[:date]
        window = window[window.index < date]
        if len(window) < nlags:
            continue
        rows.append(window.iloc[-nlags:].to_numpy()[::-1])
        kept_dates.append(date)
    if not rows:
        return pd.DataFrame(index=pd.DatetimeIndex([]))
    return pd.DataFrame(rows, index=pd.DatetimeIndex(kept_dates))


def _unpack(params, names, ar):
    """params = [alpha, (phi if ar), beta_1, th1_1, th2_1, beta_2, ...]"""
    alpha = params[0]
    offset = 1
    phi = None
    if ar:
        phi = params[1]
        offset = 2
    per_regressor = {}
    for i, name in enumerate(names):
        beta, th1, th2 = params[offset + 3 * i: offset + 3 * i + 3]
        per_regressor[name] = (beta, (th1, th2))
    return alpha, phi, per_regressor


def _predict(params, names, x_lags, ar_lag):
    alpha, phi, per_regressor = _unpack(params, names, ar_lag is not None)
    total = np.full(len(next(iter(x_lags.values()))), alpha)
    if ar_lag is not None:
        total = total + phi * ar_lag.to_numpy()
    for name in names:
        beta, theta = per_regressor[name]
        w = almon_weights(theta, x_lags[name].shape[1])
        total = total + beta * (x_lags[name].to_numpy() @ w)
    return total


def _residuals(params, names, y, x_lags, ridge, ar_lag):
    resid = y.to_numpy() - _predict(params, names, x_lags, ar_lag)
    if ridge:
        # alpha and phi (the AR(1) coefficient) are left unpenalised --
        # both are single, directly interpretable "overall level" terms,
        # not shape parameters prone to degenerate curves. Only beta/theta
        # (params after alpha/phi) are shrunk toward 0.
        skip = 2 if ar_lag is not None else 1
        resid = np.concatenate([resid, np.sqrt(ridge) * params[skip:]])
    return resid


def fit(y, regressors, nlags, ridge=0.0, ar=False, max_nfev=None):
    """Fit y_t = alpha + [phi * y_{t-1}] + sum_j beta_j * sum_k w(theta_j; k) * x_{j,t-k} + e_t.

    regressors: {name: high_freq_series}
    nlags: {name: int} or a single int applied to every regressor
    ridge: L2 penalty strength on beta/theta (0 = ordinary NLS, no
        regularisation).
    ar: include an AR(1) term (the target's own value one period back).

    Only dates where *every* regressor (and, if ar=True, y itself one
    period back) has a full lag window are used -- joining on the
    tightest-starting series.
    """
    if isinstance(nlags, int):
        nlags = {name: nlags for name in regressors}
    names = list(regressors)

    x_lags = {name: build_lag_matrix(regressors[name], y.index, nlags[name]) for name in names}
    common = y.index
    for name in names:
        common = common.intersection(x_lags[name].index)

    y_lag1 = y.shift(1) if ar else None
    if ar:
        common = common.intersection(y_lag1.dropna().index)

    n_params = 1 + (1 if ar else 0) + 3 * len(names)
    if len(common) < 5 + n_params:
        raise ValueError(
            f"Only {len(common)} usable observations after lag-aligning "
            f"target, {len(names)} regressor(s){' and AR(1)' if ar else ''} "
            f"-- check date overlap and nlags."
        )

    y_aligned = y.loc[common]
    x_aligned = {name: x_lags[name].loc[common] for name in names}
    ar_aligned = y_lag1.loc[common] if ar else None

    x0 = np.array([y_aligned.mean()] + ([0.0] if ar else []) + [0.0, 0.0, 0.0] * len(names))
    result = least_squares(
        _residuals, x0, args=(names, y_aligned, x_aligned, ridge, ar_aligned), max_nfev=max_nfev
    )
    alpha, phi, per_regressor = _unpack(result.x, names, ar)

    weights = {name: almon_weights(theta, nlags[name]) for name, (_, theta) in per_regressor.items()}
    fitted = pd.Series(_predict(result.x, names, x_aligned, ar_aligned), index=common)

    return {
        "names": names,
        "alpha": alpha,
        "ar": ar,
        "phi": phi,
        "beta": {name: beta for name, (beta, _) in per_regressor.items()},
        "theta": {name: theta for name, (_, theta) in per_regressor.items()},
        "weights": weights,
        "nlags": nlags,
        "ridge": ridge,
        "y": y_aligned,
        "fitted": fitted,
        "residuals": y_aligned - fitted,
        "converged": result.success,
    }


def nowcast(model, regressors, as_of, y=None):
    """Predict the target for the period ending at `as_of`, using each
    regressor's most recent lag window strictly before `as_of`. If the
    model has an AR(1) term, `y` (the target series) must be passed so
    its most recent actual value before `as_of` can be used.
    """
    total = model["alpha"]

    if model.get("ar"):
        if y is None:
            raise ValueError("model was fit with ar=True; nowcast() needs y for the AR(1) term")
        y_hist = y.sort_index()
        y_hist = y_hist[y_hist.index < as_of]
        if len(y_hist) < 1:
            raise ValueError(f"No y observation before {as_of} for the AR(1) term")
        total = total + model["phi"] * y_hist.iloc[-1]

    for name in model["names"]:
        nlags = model["nlags"][name]
        window = regressors[name].sort_index()
        window = window[window.index < as_of]
        if len(window) < nlags:
            raise ValueError(
                f"{name}: need {nlags} observations before {as_of}, "
                f"only have {len(window)}"
            )
        x = window.iloc[-nlags:].to_numpy()[::-1]
        total = total + model["beta"][name] * (x @ model["weights"][name])
    return total
