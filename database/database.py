import sqlite3
from pathlib import Path

DB_PATH = Path("data/portfolio.db")


def get_connection():
    DB_PATH.parent.mkdir(exist_ok=True)
    return sqlite3.connect(DB_PATH)


def init_database():
    con = get_connection()

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT,
            ticker TEXT,
            shares REAL,
            price REAL,
            currency TEXT,
            fx_rate REAL,
            original_amount REAL,
            converted_amount_usd REAL,
            fee_amount REAL,
            fee_currency TEXT,
            fee_converted_usd REAL,
            total_cost_basis REAL,
            date TEXT,
            strategy TEXT,
            asset_class TEXT
        )
        """
    )

    try:
        con.execute("ALTER TABLE transactions ADD COLUMN strategy TEXT")
    except sqlite3.OperationalError:
        pass

    try:
        con.execute("ALTER TABLE transactions ADD COLUMN asset_class TEXT")
    except sqlite3.OperationalError:
        pass

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS portfolio_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_date TEXT UNIQUE,
            portfolio_value REAL,
            cash REAL,
            total_profit REAL
        )
        """
    )

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS fx_rates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT UNIQUE,
            usd_ils_rate REAL,
            source TEXT
        )
        """
    )

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS watchlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT UNIQUE
        )
        """
    )

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            setting_key TEXT UNIQUE,
            setting_value TEXT
        )
        """
    )

    con.commit()
    con.close()


def insert_transaction(
    transaction_type,
    ticker,
    shares,
    price,
    currency,
    original_amount,
    fee_amount,
    fee_currency,
    date,
    strategy,
    asset_class,
):
    from services.fx_service import FXService

    date_str = str(date)

    if currency == "USD":
        fx_rate = 1.0
        converted_amount_usd = original_amount
    else:
        fx_rate = FXService.get_historical_usdils(date_str)

        if fx_rate is None:
            raise ValueError(
                "Could not fetch historical USD/ILS rate for this date."
            )

        converted_amount_usd = original_amount / fx_rate

    if fee_currency == "USD":
        fee_converted_usd = fee_amount
    else:
        if currency == "ILS":
            fee_fx_rate = fx_rate
        else:
            fee_fx_rate = FXService.get_historical_usdils(date_str)

        if fee_fx_rate is None:
            raise ValueError(
                "Could not fetch historical USD/ILS rate for fee conversion."
            )

        fee_converted_usd = fee_amount / fee_fx_rate

    if transaction_type == "BUY":
        total_cost_basis = converted_amount_usd + fee_converted_usd
    elif transaction_type == "SELL":
        total_cost_basis = converted_amount_usd - fee_converted_usd
    else:
        total_cost_basis = converted_amount_usd - fee_converted_usd

    con = get_connection()

    con.execute(
        """
        INSERT INTO transactions (
            type,
            ticker,
            shares,
            price,
            currency,
            fx_rate,
            original_amount,
            converted_amount_usd,
            fee_amount,
            fee_currency,
            fee_converted_usd,
            total_cost_basis,
            date,
            strategy,
            asset_class
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            transaction_type,
            ticker,
            shares,
            price,
            currency,
            fx_rate,
            original_amount,
            converted_amount_usd,
            fee_amount,
            fee_currency,
            fee_converted_usd,
            total_cost_basis,
            date_str,
            strategy,
            asset_class,
        ),
    )

    con.commit()
    con.close()


def fetch_transactions():
    con = get_connection()

    rows = con.execute(
        """
        SELECT *
        FROM transactions
        ORDER BY date ASC, id ASC
        """
    ).fetchall()

    con.close()
    return rows


def delete_transaction(transaction_id):
    con = get_connection()

    con.execute(
        """
        DELETE FROM transactions
        WHERE id = ?
        """,
        (transaction_id,),
    )

    con.commit()
    con.close()


def insert_snapshot(snapshot_date, portfolio_value, cash, total_profit):
    con = get_connection()

    con.execute(
        """
        INSERT OR REPLACE INTO portfolio_snapshots (
            snapshot_date,
            portfolio_value,
            cash,
            total_profit
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            snapshot_date,
            portfolio_value,
            cash,
            total_profit,
        ),
    )

    con.commit()
    con.close()


def fetch_snapshots():
    con = get_connection()

    rows = con.execute(
        """
        SELECT *
        FROM portfolio_snapshots
        ORDER BY snapshot_date ASC
        """
    ).fetchall()

    con.close()
    return rows


def add_watchlist_ticker(ticker):
    con = get_connection()

    con.execute(
        """
        INSERT OR IGNORE INTO watchlist (ticker)
        VALUES (?)
        """,
        (ticker.upper(),),
    )

    con.commit()
    con.close()


def fetch_watchlist():
    con = get_connection()

    rows = con.execute(
        """
        SELECT *
        FROM watchlist
        ORDER BY ticker ASC
        """
    ).fetchall()

    con.close()
    return rows


def delete_watchlist_ticker(ticker):
    con = get_connection()

    con.execute(
        """
        DELETE FROM watchlist
        WHERE ticker = ?
        """,
        (ticker.upper(),),
    )

    con.commit()
    con.close()


def set_setting(key, value):
    con = get_connection()

    con.execute(
        """
        INSERT OR REPLACE INTO settings (
            setting_key,
            setting_value
        )
        VALUES (?, ?)
        """,
        (key, value),
    )

    con.commit()
    con.close()


def get_setting(key, default=None):
    con = get_connection()

    row = con.execute(
        """
        SELECT setting_value
        FROM settings
        WHERE setting_key = ?
        """,
        (key,),
    ).fetchone()

    con.close()

    if row:
        return row[0]

    return default