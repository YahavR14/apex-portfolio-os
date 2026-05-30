import yfinance as yf


def get_live_price(ticker: str) -> float:

    try:
        stock = yf.Ticker(ticker)

        hist = stock.history(period="1d")

        if hist.empty:
            return 0.0

        return float(hist["Close"].iloc[-1])

    except Exception:
        return 0.0


def get_watchlist_market_data(ticker: str) -> dict:

    try:
        stock = yf.Ticker(ticker)

        hist = stock.history(period="5d")

        info = stock.fast_info

        if hist.empty:
            return {
                "Ticker": ticker,
                "Price": 0.0,
                "Daily Change %": 0.0,
                "Volume": 0,
                "Market Cap": 0,
                "52W High": 0.0,
                "52W Low": 0.0,
                "Status": "No Data",
            }

        latest = hist.iloc[-1]
        previous = hist.iloc[-2] if len(hist) > 1 else latest

        price = float(latest["Close"])
        prev_price = float(previous["Close"])

        daily_change = 0.0

        if prev_price > 0:
            daily_change = ((price / prev_price) - 1) * 100

        market_cap = 0

        try:
            market_cap = int(info.get("market_cap", 0) or 0)
        except Exception:
            market_cap = 0

        year_high = 0.0
        year_low = 0.0

        try:
            year_high = float(info.get("year_high", 0) or 0)
            year_low = float(info.get("year_low", 0) or 0)
        except Exception:
            pass

        return {
            "Ticker": ticker,
            "Price": price,
            "Daily Change %": daily_change,
            "Volume": int(latest["Volume"]),
            "Market Cap": market_cap,
            "52W High": year_high,
            "52W Low": year_low,
            "Status": "OK",
        }

    except Exception:
        return {
            "Ticker": ticker,
            "Price": 0.0,
            "Daily Change %": 0.0,
            "Volume": 0,
            "Market Cap": 0,
            "52W High": 0.0,
            "52W Low": 0.0,
            "Status": "Error",
        }