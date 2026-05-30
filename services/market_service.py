import yfinance as yf


def get_live_price(ticker: str):

    try:

        stock = yf.Ticker(ticker)

        history = stock.history(period="1d")

        if history.empty:
            return None

        return float(history["Close"].iloc[-1])

    except Exception:
        return None