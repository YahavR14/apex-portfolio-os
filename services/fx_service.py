from __future__ import annotations

import pandas as pd
import yfinance as yf

from database.database import get_connection


USDILS_TICKER = "ILS=X"


class FXService:
    """
    Handles historical USD/ILS FX retrieval and caching.
    USD/ILS means: how many ILS equal 1 USD.
    """

    @staticmethod
    def get_historical_usdils(date_str: str) -> float | None:
        """
        Return USD/ILS rate for the transaction date.

        If the market was closed on that date, use the closest
        previous available trading day.
        """

        cached = FXService._get_cached_rate(date_str)

        if cached is not None:
            return cached

        target_date = pd.Timestamp(date_str).normalize()

        start_date = (target_date - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        end_date = (target_date + pd.Timedelta(days=1)).strftime("%Y-%m-%d")

        try:
            data = yf.download(
                USDILS_TICKER,
                start=start_date,
                end=end_date,
                progress=False,
                auto_adjust=False,
            )

            if data.empty:
                return None

            close_col = data["Close"]

            if isinstance(close_col, pd.DataFrame):
                close_col = close_col.iloc[:, 0]

            close_col = close_col.dropna()

            if close_col.empty:
                return None

            rate = float(close_col.iloc[-1])

            FXService._cache_rate(date_str, rate)

            return rate

        except Exception:
            return None

    @staticmethod
    def _get_cached_rate(date_str: str) -> float | None:
        con = get_connection()

        row = con.execute(
            """
            SELECT usd_ils_rate
            FROM fx_rates
            WHERE date = ?
            """,
            (date_str,),
        ).fetchone()

        con.close()

        return float(row[0]) if row else None

    @staticmethod
    def _cache_rate(date_str: str, rate: float) -> None:
        con = get_connection()

        con.execute(
            """
            INSERT OR REPLACE INTO fx_rates (
                date,
                usd_ils_rate,
                source
            )
            VALUES (?, ?, ?)
            """,
            (
                date_str,
                rate,
                "yfinance",
            ),
        )

        con.commit()
        con.close()