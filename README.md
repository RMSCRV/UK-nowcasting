# UK CPI & GDP Nowcasting

A Python-based inflation nowcasting project exploring whether publicly
available economic indicators can be used to estimate UK CPI inflation
before the official ONS release. The same approach is applied to a
second target, UK monthly GDP growth, using the same model architecture
and pipeline.

Both nowcasts are mixed-frequency (MIDAS) regressions, estimating the
current, not-yet-published reading of a target series from indicators
that are released more frequently or more promptly than the target
itself.

## Methodology

### Data

Two targets:

| Target | Series | Frequency |
|---|---|---|
| CPI inflation | `cpi_annual_rate` (ONS CDID `D7G7`, 12-month rate) | Monthly |
| GDP growth | `monthly_gdp_growth` (ONS CDID `ECYX`, monthly GDP period-on-period growth) | Monthly |

Each target is regressed on a set of indicators pulled from ONS releases
-- energy prices, sterling exchange rates, average weekly earnings,
employment and productivity measures, and (for GDP) manufacturing and
services output growth. The full list, with ONS CDIDs and dataset codes,
is in `scripts/config.py`; each notebook documents the specific
regressors it uses.

Series are sourced two ways:

- **Live**: pulled from the ONS API (`api.ons.gov.uk`) by CDID and
  dataset code.
- **Local**: read from an ONS release file in `data/`, for series not
  practically reachable as a single API call (bulk multi-series exports,
  or legacy `.xls` releases).

`scripts/clean.py` normalises every series -- consistent dtypes, sorted
and deduplicated dates, real gaps dropped rather than imputed -- and
stacks them into one tidy table, each series kept at its own native
frequency.

### Model: MIDAS regression

MIDAS (MIxed-DAta Sampling) regression estimates a lower-frequency target
directly from higher-frequency regressors, without first aggregating
everything down to a common frequency and losing whatever information
lives in the within-period pattern of the higher-frequency data.

Each regressor $x_j$ enters through an exponential-Almon lag polynomial:

$$y_t = \alpha + \phi\, y_{t-1} + \sum_j \beta_j \sum_{k=0}^{K_j-1} w(\theta_j; k)\, x_{j,t-k} + \varepsilon_t, \qquad w(\theta; k) = \frac{e^{\theta_1 k + \theta_2 k^2}}{\sum_k e^{\theta_1 k + \theta_2 k^2}}$$

- $w(\theta; k)$ is a 2-parameter curve describing how much weight lag
  $k$ of a regressor gets, normalised to sum to 1. This is what keeps the
  regression parsimonious: a regressor with 10 lags costs 3 parameters
  ($\beta_j$, $\theta_{j,1}$, $\theta_{j,2}$), not 10.
- $\phi\, y_{t-1}$ is an AR(1) term on the target's own previous value,
  capturing persistence directly.
- All parameters are fit jointly by nonlinear least squares.

**Ridge regularisation.** With a limited estimation sample, an
unconstrained fit can settle on degenerate $\theta$ values that describe
noise rather than a real lag-decay shape. An L2 penalty on $\beta$ and
$\theta$ ($\alpha$ and $\phi$ are left unpenalised) shrinks each
regressor toward a flat, uninformative weighting instead. The penalty
strength is chosen per target by backtest, not fixed in advance.

**Backtesting.** Ridge strength is selected by an expanding-window
backtest: refit on all history up to each point, nowcast the next
held-out month, repeat across the sample, and pick the ridge value with
the lowest backtest RMSE (`scripts/backtest.py`).

**COVID-19.** For GDP, training data (both backtest and final model)
excludes 2020 Q1-2021 Q2: a handful of months with swings an order of
magnitude larger than the rest of the sample would otherwise dominate
parameter estimation. The regressors' own history is untouched; only the
GDP observations for this window are dropped.

### Repository structure

```
data/         ONS release files -- raw inputs, not modified in place
scripts/      data pipeline and model code
  config.py     series list: CDIDs, dataset codes, source files
  fetch.py      pulls each series (ONS API or a file in data/)
  clean.py      normalises and combines every series into one table
  midas.py      the MIDAS + AR(1) + ridge regression itself
  backtest.py   expanding-window backtest and ridge tuning
notebooks/
  cpi_midas_nowcast.ipynb   CPI inflation nowcast
  gdp_midas_nowcast.ipynb   GDP growth nowcast
```

### How to run

```
pip install -r requirements.txt
jupyter notebook notebooks/cpi_midas_nowcast.ipynb
```

Each notebook is self-contained: it loads data, tunes ridge by backtest,
fits the final model, and produces a live nowcast for the next
unpublished reading. Series pulled live from the ONS API require network
access to `api.ons.gov.uk`.

---

Latest update: 02/08/2026
