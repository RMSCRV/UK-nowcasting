"""Series list for the CPI and GDP nowcasts.

Each entry is either:
  - source="api": pulled live from the ONS API (cdid + dataset required)
  - source="local": read from an ONS release file in data/
"""

CPI_SERIES = {
    "cpi_annual_rate": {
        "source": "local", "file": "data/mm23.csv", "cdid": "D7G7", "dataset": "mm23",
        "role": "target", "freq": "M",
        "description": "CPI annual rate: all items 2015=100",
    },
    "cpi_monthly_rate": {
        "source": "local", "file": "data/mm23.csv", "cdid": "D7OE", "dataset": "mm23",
        "role": "target_alt", "freq": "M",
        "description": "CPI monthly rate: all items 2015=100",
    },
    "gbp_usd": {
        "source": "local", "format": "single_csv", "file": "data/auss.csv",
        "cdid": "AUSS", "dataset": "MRET",  # confirmed via the file's own metadata
        "role": "regressor", "freq": "M",
        "description": "Average sterling exchange rate: US dollar",
    },
    "gbp_eur": {
        "source": "local", "format": "single_csv", "file": "data/thap.csv",
        "cdid": "THAP", "dataset": "MRET",  # confirmed via the file's own metadata
        "role": "regressor", "freq": "M",
        "description": "Average sterling exchange rate: euro",
    },
    "electricity_daily": {
        "source": "local", "role": "regressor", "freq": "D",
        "file": "data/electricitypricesdataset300726.xlsx",
        "sheet": "1.Daily SP Electricity",
        "value_col": "Daily average",
        "description": "System price of electricity, daily, GB",
    },
    "electricity_monthly": {
        "source": "local", "role": "regressor", "freq": "M",
        "file": "data/electricitypricesdataset300726.xlsx",
        "sheet": "2.Monthly SP Electricity",
        "value_col": "Monthly average",
        "description": "System price of electricity, monthly, GB",
    },
    "gas_daily": {
        "source": "local", "role": "regressor", "freq": "D",
        "file": "data/systemaveragepriceofgasdataset300726.xlsx",
        "sheet": "1.Daily SAP Gas",
        "value_col": "SAP actual day",
        "description": "System average price of gas, daily, GB",
    },
    "gas_monthly": {
        "source": "local", "role": "regressor", "freq": "M",
        "file": "data/systemaveragepriceofgasdataset300726.xlsx",
        "sheet": "2.Monthly SAP Gas",
        "value_col": "SAP monthly average",
        "description": "System average price of gas, monthly, GB",
    },
    "shipping_monthly": {
        "source": "local", "role": "regressor", "freq": "M",
        "file": "data/weeklyshippingindicatorsdataset300726.xlsx",
        "sheet": "7.Monthly All Visits SA",
        "value_col": "All ship visits (seasonally adjusted)",
        "description": "Monthly ship visits to major UK ports, SA",
    },
    "avg_weekly_earnings": {
        "source": "local", "file": "data/earn01.xls", "sheet": "1. AWE Total Pay",
        "cdid": "KAB9", "dataset": "EARN01",
        "transform": "pct_change",
        "role": "regressor", "freq": "M",
        "description": "Average weekly earnings, whole economy, total pay, "
                        "SA, % month-on-month change (derived from the "
                        "KAB9 £ level -- ONS doesn't publish this growth "
                        "rate directly, only YoY single-month/3m-average)",
    },
}

GDP_SERIES = {
    "monthly_gdp_growth": {
        "source": "local", "role": "target", "freq": "M",
        "file": "data/mgdp.csv", "cdid": "ECYX",
        "description": "Monthly GDP, GVA period-on-period growth, CVM SA",
    },
    "manufacturing_growth": {
        "source": "local", "format": "single_csv", "file": "data/l3bn.csv",
        "cdid": "L3BN", "dataset": "PN2",  # confirmed via the file's own metadata
        "role": "regressor", "freq": "Q",
        "description": "Manufacturing, period-on-period growth, CVM",
    },
    "services_growth": {
        "source": "local", "format": "single_csv", "file": "data/l44q.csv",
        "cdid": "L44Q", "dataset": "PN2",  # confirmed via the file's own metadata
        "role": "regressor", "freq": "Q",
        "description": "Total services, quarter-on-4-quarter growth, CVM",
    },
    "output_per_hour_annual_growth": {
        "source": "local", "format": "single_csv", "file": "data/lzvd.csv",
        "cdid": "LZVD", "dataset": "PRDY",  # confirmed via the file's own metadata
        "role": "regressor", "freq": "Q",
        "description": "Whole economy output per hour worked, %YoY, SA",
    },
    "unemployment_rate": {
        "source": "local", "format": "single_csv", "file": "data/mgsx.csv",
        "cdid": "MGSX", "dataset": "LMS",  # confirmed via the file's own metadata
        "role": "regressor", "freq": "M",
        "description": "Unemployment rate (16+, SA)",
    },
    "employment_level": {
        "source": "local", "format": "single_csv", "file": "data/mgrz.csv",
        "cdid": "MGRZ", "dataset": "LMS",
        "role": "regressor", "freq": "M",
        "description": "People in employment (16+, SA, 000s)",
    },
    "output_per_worker": {
        "source": "local", "role": "regressor", "freq": "Q",
        "file": "data/outputperworker.xlsx",
        "sheet": "Table_17",
        "value_col": "Whole economy",
        "description": "Output per worker, whole economy, CVM index",
    },
    "output_per_hour_worked": {
        "source": "local", "role": "regressor", "freq": "Q",
        "file": "data/outputperhourworked.xlsx",
        "sheet": "Table_18",
        "value_col": "Whole economy",
        "description": "Output per hour worked, whole economy, CVM index",
    },
    "shipping_monthly": {
        "source": "local", "role": "regressor", "freq": "M",
        "file": "data/weeklyshippingindicatorsdataset300726.xlsx",
        "sheet": "7.Monthly All Visits SA",
        "value_col": "All ship visits (seasonally adjusted)",
        "description": "Monthly ship visits to major UK ports, SA",
    },
}

# CDIDs whose dataset id isn't confirmed. fetch_series() raises a clear
# error for these rather than guess. Find the correct dataset id by
# looking up the series at https://www.ons.gov.uk/timeseries/{cdid} and
# reading the dataset code out of the page's canonical URL.
UNCONFIRMED_DATASETS = []
