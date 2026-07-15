import json
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path("data/portfolio.db")


def get_connection():
    DB_PATH.parent.mkdir(exist_ok=True)
    return sqlite3.connect(DB_PATH)


def _add_column_if_missing(con, table_name, column_name, column_definition):
    try:
        con.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}")
    except sqlite3.OperationalError:
        pass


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

    _add_column_if_missing(con, "transactions", "strategy", "TEXT")
    _add_column_if_missing(con, "transactions", "asset_class", "TEXT")
    _add_column_if_missing(con, "transactions", "import_batch_id", "INTEGER")
    _add_column_if_missing(con, "transactions", "import_row_id", "INTEGER")
    _add_column_if_missing(con, "transactions", "broker", "TEXT")
    _add_column_if_missing(con, "transactions", "broker_fingerprint", "TEXT")

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS import_batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            broker TEXT,
            broker_account TEXT,
            created_at TEXT,
            status TEXT,
            source_files TEXT,
            row_count INTEGER,
            imported_count INTEGER,
            duplicate_count INTEGER,
            manual_review_count INTEGER,
            confidence_score REAL,
            notes TEXT
        )
        """
    )

    con.execute(
        """
        CREATE TABLE IF NOT EXISTS import_rows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id INTEGER,
            fingerprint TEXT,
            source_file TEXT,
            source_row INTEGER,
            raw_payload TEXT,
            normalized_type TEXT,
            duplicate_status TEXT,
            review_status TEXT,
            transaction_id INTEGER,
            created_at TEXT,
            FOREIGN KEY(batch_id) REFERENCES import_batches(id),
            FOREIGN KEY(transaction_id) REFERENCES transactions(id)
        )
        """
    )

    con.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_import_rows_fingerprint
        ON import_rows (fingerprint)
        """
    )

    con.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_transactions_broker_fingerprint
        ON transactions (broker_fingerprint)
        """
    )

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


def _json_text(value):
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def create_import_batch(
    broker,
    broker_account=None,
    status="preview",
    source_files=None,
    row_count=0,
    imported_count=0,
    duplicate_count=0,
    manual_review_count=0,
    confidence_score=None,
    notes="",
):
    con = get_connection()
    created_at = datetime.utcnow().isoformat(timespec="seconds")

    cur = con.execute(
        """
        INSERT INTO import_batches (
            broker,
            broker_account,
            created_at,
            status,
            source_files,
            row_count,
            imported_count,
            duplicate_count,
            manual_review_count,
            confidence_score,
            notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            broker,
            broker_account,
            created_at,
            status,
            _json_text(source_files or []),
            row_count,
            imported_count,
            duplicate_count,
            manual_review_count,
            confidence_score,
            notes,
        ),
    )

    batch_id = cur.lastrowid
    con.commit()
    con.close()
    return batch_id


def insert_import_row(
    batch_id,
    fingerprint,
    source_file,
    source_row,
    raw_payload,
    normalized_type,
    duplicate_status,
    review_status="pending",
    transaction_id=None,
):
    con = get_connection()
    created_at = datetime.utcnow().isoformat(timespec="seconds")

    cur = con.execute(
        """
        INSERT INTO import_rows (
            batch_id,
            fingerprint,
            source_file,
            source_row,
            raw_payload,
            normalized_type,
            duplicate_status,
            review_status,
            transaction_id,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            batch_id,
            fingerprint,
            source_file,
            source_row,
            _json_text(raw_payload),
            normalized_type,
            duplicate_status,
            review_status,
            transaction_id,
            created_at,
        ),
    )

    row_id = cur.lastrowid
    con.commit()
    con.close()
    return row_id


def fetch_import_batches():
    con = get_connection()

    rows = con.execute(
        """
        SELECT
            id,
            broker,
            broker_account,
            created_at,
            status,
            source_files,
            row_count,
            imported_count,
            duplicate_count,
            manual_review_count,
            confidence_score,
            notes
        FROM import_batches
        ORDER BY created_at DESC, id DESC
        """
    ).fetchall()

    con.close()
    return rows


def fetch_import_rows(batch_id):
    con = get_connection()

    rows = con.execute(
        """
        SELECT
            id,
            batch_id,
            fingerprint,
            source_file,
            source_row,
            raw_payload,
            normalized_type,
            duplicate_status,
            review_status,
            transaction_id,
            created_at
        FROM import_rows
        WHERE batch_id = ?
        ORDER BY source_file ASC, source_row ASC, id ASC
        """,
        (batch_id,),
    ).fetchall()

    con.close()
    return rows


def fingerprint_exists(fingerprint):
    if not fingerprint:
        return False

    con = get_connection()

    row = con.execute(
        """
        SELECT 1
        FROM import_rows
        WHERE fingerprint = ?
        LIMIT 1
        """,
        (fingerprint,),
    ).fetchone()

    if row is None:
        row = con.execute(
            """
            SELECT 1
            FROM transactions
            WHERE broker_fingerprint = ?
            LIMIT 1
            """,
            (fingerprint,),
        ).fetchone()

    con.close()
    return row is not None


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
