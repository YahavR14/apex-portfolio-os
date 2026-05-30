from collections import defaultdict

from database.database import fetch_transactions
from services.market_data_service import get_live_price


def get_portfolio_data(strategy_filter="All"):

    transactions = fetch_transactions()

    cash = 0.0

    holdings = defaultdict(
        lambda: {
            "shares": 0.0,
            "avg_cost": 0.0,
            "market_price": 0.0,
            "market_value": 0.0,
            "unrealized_pnl": 0.0,
            "realized_pnl": 0.0,
            "allocation": 0.0,
            "asset_class": "Unassigned",
        }
    )

    total_fees = 0.0

    for tx in transactions:

        transaction_type = tx[1]
        ticker = tx[2]
        shares = tx[3] or 0.0
        converted_amount = tx[8] or 0.0
        fee_converted_usd = tx[11] or 0.0

        strategy = (
            tx[14]
            if len(tx) > 14 and tx[14]
            else "Unassigned"
        )

        asset_class = (
            tx[15]
            if len(tx) > 15 and tx[15]
            else "Unassigned"
        )

        if strategy_filter != "All" and strategy != strategy_filter:
            continue

        total_fees += fee_converted_usd

        if transaction_type == "DEPOSIT":

            cash += converted_amount - fee_converted_usd

        elif transaction_type == "BUY":

            total_cost = converted_amount + fee_converted_usd

            cash -= total_cost

            current_shares = holdings[ticker]["shares"]
            current_avg = holdings[ticker]["avg_cost"]

            new_total_shares = current_shares + shares

            if new_total_shares > 0:
                new_avg = (
                    (current_shares * current_avg)
                    + total_cost
                ) / new_total_shares
            else:
                new_avg = 0.0

            holdings[ticker]["shares"] = new_total_shares
            holdings[ticker]["avg_cost"] = new_avg
            holdings[ticker]["asset_class"] = asset_class

        elif transaction_type == "SELL":

            proceeds = converted_amount - fee_converted_usd

            cash += proceeds

            avg_cost = holdings[ticker]["avg_cost"]

            realized = proceeds - (avg_cost * shares)

            holdings[ticker]["realized_pnl"] += realized
            holdings[ticker]["shares"] -= shares
            holdings[ticker]["asset_class"] = asset_class

    total_holdings_value = 0.0

    for ticker, data in holdings.items():

        if data["shares"] <= 0:
            continue

        live_price = get_live_price(ticker)

        if live_price is None or live_price == 0:
            live_price = data["avg_cost"]

        market_value = live_price * data["shares"]

        unrealized = market_value - (
            data["avg_cost"] * data["shares"]
        )

        data["market_price"] = live_price
        data["market_value"] = market_value
        data["unrealized_pnl"] = unrealized

        total_holdings_value += market_value

    portfolio_value = cash + total_holdings_value

    for ticker, data in holdings.items():

        if portfolio_value > 0:
            data["allocation"] = (
                data["market_value"] / portfolio_value
            ) * 100

    total_unrealized = sum(
        h["unrealized_pnl"]
        for h in holdings.values()
    )

    total_realized = sum(
        h["realized_pnl"]
        for h in holdings.values()
    )

    total_profit = total_realized + total_unrealized

    return {
        "portfolio_value": portfolio_value,
        "cash": cash,
        "holdings_value": total_holdings_value,
        "total_profit": total_profit,
        "realized_profit": total_realized,
        "unrealized_profit": total_unrealized,
        "total_fees": total_fees,
        "holdings": holdings,
    }