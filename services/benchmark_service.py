import pandas as pd
import yfinance as yf


BENCHMARKS = {
    "S&P 500": "^GSPC",
    "Nasdaq 100": "^NDX",
    "Dow Jones": "^DJI",
    "Gold": "GLD",
    "Bitcoin": "BTC-USD",
}


def get_benchmark_comparison(
    portfolio_df: pd.DataFrame,
    benchmark_name: str,
):

    if portfolio_df is None or portfolio_df.empty:
        return None

    if benchmark_name not in BENCHMARKS:
        return None

    df = portfolio_df.copy()

    if len(df) < 2:
        return None

    df["snapshot_date"] = pd.to_datetime(df["snapshot_date"])

    start_date = df["snapshot_date"].min().strftime("%Y-%m-%d")
    end_date = (
        df["snapshot_date"].max() + pd.Timedelta(days=1)
    ).strftime("%Y-%m-%d")

    ticker = BENCHMARKS[benchmark_name]

    try:
        benchmark_data = yf.download(
            ticker,
            start=start_date,
            end=end_date,
            progress=False,
            auto_adjust=True,
        )

        if benchmark_data.empty:
            return None

        benchmark_data = benchmark_data.reset_index()

        benchmark_data["Date"] = pd.to_datetime(
            benchmark_data["Date"]
        ).dt.tz_localize(None)

        close_col = benchmark_data["Close"]

        if isinstance(close_col, pd.DataFrame):
            close_col = close_col.iloc[:, 0]

        benchmark_data["benchmark_close"] = close_col

        benchmark_data = benchmark_data[
            ["Date", "benchmark_close"]
        ].dropna()

        first_benchmark_price = benchmark_data[
            "benchmark_close"
        ].iloc[0]

        benchmark_data["benchmark_return"] = (
            (
                benchmark_data["benchmark_close"]
                / first_benchmark_price
            ) - 1
        ) * 100

        portfolio_start_value = df["portfolio_value"].iloc[0]

        df["portfolio_return"] = (
            (
                df["portfolio_value"]
                / portfolio_start_value
            ) - 1
        ) * 100

        merged = pd.merge_asof(
            df.sort_values("snapshot_date"),
            benchmark_data.sort_values("Date"),
            left_on="snapshot_date",
            right_on="Date",
            direction="backward",
        )

        merged["relative_performance"] = (
            merged["portfolio_return"]
            - merged["benchmark_return"]
        )

        return merged

    except Exception:
        return None