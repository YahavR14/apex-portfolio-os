import numpy as np
import pandas as pd

from database.database import get_connection
from services.portfolio_service import get_portfolio_data


def save_snapshot() -> None:
    """
    Save one portfolio snapshot per calendar day.
    """

    portfolio = get_portfolio_data()

    con = get_connection()

    existing = con.execute(
        """
        SELECT id
        FROM portfolio_snapshots
        WHERE snapshot_date = DATE('now')
        """
    ).fetchone()

    if existing:
        con.close()
        return

    con.execute(
        """
        INSERT INTO portfolio_snapshots (
            snapshot_date,
            portfolio_value,
            cash,
            total_profit
        )
        VALUES (
            DATE('now'),
            ?,
            ?,
            ?
        )
        """,
        (
            portfolio["portfolio_value"],
            portfolio["cash"],
            portfolio["total_profit"],
        ),
    )

    con.commit()
    con.close()


def get_snapshots() -> pd.DataFrame:
    """
    Load portfolio snapshots from SQLite as a clean DataFrame.
    """

    con = get_connection()

    rows = con.execute(
        """
        SELECT
            id,
            snapshot_date,
            portfolio_value,
            cash,
            total_profit
        FROM portfolio_snapshots
        ORDER BY snapshot_date ASC
        """
    ).fetchall()

    con.close()

    if not rows:
        return pd.DataFrame(
            columns=[
                "id",
                "snapshot_date",
                "portfolio_value",
                "cash",
                "total_profit",
            ]
        )

    df = pd.DataFrame(
        rows,
        columns=[
            "id",
            "snapshot_date",
            "portfolio_value",
            "cash",
            "total_profit",
        ],
    )

    df["snapshot_date"] = pd.to_datetime(df["snapshot_date"])

    numeric_columns = [
        "portfolio_value",
        "cash",
        "total_profit",
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["portfolio_value"]).reset_index(drop=True)

    return df


def calculate_strategy_performance() -> pd.DataFrame:
    """
    Calculate current performance by strategy.
    """

    strategies = [
        "Long-Term",
        "Swing Trade",
        "Cash",
    ]

    rows = []

    total_portfolio = get_portfolio_data()
    total_value = total_portfolio["portfolio_value"]

    for strategy in strategies:
        portfolio = get_portfolio_data(strategy)

        allocation = 0.0

        if total_value > 0:
            allocation = (
                portfolio["portfolio_value"] / total_value
            ) * 100

        rows.append({
            "Strategy": strategy,
            "Portfolio Value": portfolio["portfolio_value"],
            "Cash": portfolio["cash"],
            "Holdings Value": portfolio["holdings_value"],
            "Total Profit": portfolio["total_profit"],
            "Fees": portfolio["total_fees"],
            "Allocation %": allocation,
        })

    return pd.DataFrame(rows)


def get_analytics() -> dict | None:
    """
    Compute historical portfolio analytics from daily snapshots.
    """

    df = get_snapshots()

    if len(df) < 2:
        return None

    df = df.copy()

    df["daily_return"] = (
        df["portfolio_value"].pct_change() * 100
    ).fillna(0)

    first_value = df["portfolio_value"].iloc[0]

    if first_value > 0:
        df["cumulative_return"] = (
            (df["portfolio_value"] / first_value) - 1
        ) * 100
    else:
        df["cumulative_return"] = 0.0

    df["rolling_max"] = df["portfolio_value"].cummax()

    df["drawdown"] = np.where(
        df["rolling_max"] > 0,
        (
            (df["portfolio_value"] - df["rolling_max"])
            / df["rolling_max"]
        ) * 100,
        0.0,
    )

    df["rolling_return_7d"] = (
        df["portfolio_value"].pct_change(periods=7) * 100
    ).fillna(0)

    df["rolling_volatility_7d"] = (
        df["daily_return"].rolling(window=7).std()
    ).fillna(0)

    df["rolling_volatility_30d"] = (
        df["daily_return"].rolling(window=30).std()
    ).fillna(0)

    daily_returns = df["daily_return"].dropna()

    volatility = float(daily_returns.std()) if len(daily_returns) > 1 else 0.0

    annualized_volatility = volatility * np.sqrt(252)

    sharpe_ratio = 0.0
    if volatility != 0:
        sharpe_ratio = float(
            daily_returns.mean() / volatility
        )

    annualized_sharpe = sharpe_ratio * np.sqrt(252)

    downside_returns = daily_returns[daily_returns < 0]
    downside_volatility = (
        float(downside_returns.std())
        if len(downside_returns) > 1
        else 0.0
    )

    sortino_ratio = 0.0
    if downside_volatility != 0:
        sortino_ratio = float(
            daily_returns.mean() / downside_volatility
        )

    max_drawdown = float(df["drawdown"].min())
    best_day = float(daily_returns.max())
    worst_day = float(daily_returns.min())
    average_daily_return = float(daily_returns.mean())
    cumulative_return = float(df["cumulative_return"].iloc[-1])

    positive_days = int((daily_returns > 0).sum())
    negative_days = int((daily_returns < 0).sum())

    win_rate = 0.0
    if len(daily_returns) > 0:
        win_rate = (
            positive_days / len(daily_returns)
        ) * 100

    strategy_performance = calculate_strategy_performance()

    return {
        "dataframe": df,
        "volatility": volatility,
        "annualized_volatility": annualized_volatility,
        "sharpe_ratio": sharpe_ratio,
        "annualized_sharpe": annualized_sharpe,
        "sortino_ratio": sortino_ratio,
        "max_drawdown": max_drawdown,
        "best_day": best_day,
        "worst_day": worst_day,
        "average_daily_return": average_daily_return,
        "cumulative_return": cumulative_return,
        "positive_days": positive_days,
        "negative_days": negative_days,
        "win_rate": win_rate,
        "strategy_performance": strategy_performance,
    }