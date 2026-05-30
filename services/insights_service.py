def generate_portfolio_insights(portfolio):

    insights = []

    portfolio_value = portfolio["portfolio_value"]
    cash = portfolio["cash"]
    holdings = portfolio["holdings"]
    total_profit = portfolio["total_profit"]
    total_fees = portfolio["total_fees"]

    if portfolio_value <= 0:
        return [{
            "title": "No Portfolio Value Yet",
            "message": "Add a deposit or position to start generating insights.",
            "severity": "info",
        }]

    open_positions = [
        (ticker, data)
        for ticker, data in holdings.items()
        if data["shares"] > 0
    ]

    cash_ratio = (cash / portfolio_value) * 100

    if cash_ratio > 40:
        insights.append({
            "title": "High Cash Allocation",
            "message": f"Cash represents {cash_ratio:.1f}% of your portfolio. This may reduce long-term market exposure.",
            "severity": "warning",
        })

    elif cash_ratio < 5:
        insights.append({
            "title": "Low Cash Buffer",
            "message": f"Cash is only {cash_ratio:.1f}% of your portfolio. Liquidity is limited.",
            "severity": "info",
        })

    if len(open_positions) == 1:
        insights.append({
            "title": "Low Diversification",
            "message": "Your portfolio currently has only one open position. This creates concentration risk.",
            "severity": "warning",
        })

    elif len(open_positions) >= 5:
        insights.append({
            "title": "Healthy Diversification",
            "message": f"You currently hold {len(open_positions)} open positions.",
            "severity": "success",
        })

    if open_positions:

        largest_position = max(
            open_positions,
            key=lambda item: item[1]["market_value"],
        )

        largest_ticker = largest_position[0]
        largest_weight = largest_position[1]["allocation"]

        if largest_weight > 50:
            insights.append({
                "title": "Concentration Risk",
                "message": f"{largest_ticker} represents {largest_weight:.1f}% of your portfolio exposure.",
                "severity": "warning",
            })

        best_position = max(
            open_positions,
            key=lambda item: item[1]["unrealized_pnl"],
        )

        worst_position = min(
            open_positions,
            key=lambda item: item[1]["unrealized_pnl"],
        )

        if best_position[1]["unrealized_pnl"] > 0:
            insights.append({
                "title": "Biggest Winner",
                "message": f"{best_position[0]} is your strongest position with ${best_position[1]['unrealized_pnl']:,.2f} unrealized profit.",
                "severity": "success",
            })

        if worst_position[1]["unrealized_pnl"] < 0:
            insights.append({
                "title": "Biggest Loser",
                "message": f"{worst_position[0]} is currently down ${abs(worst_position[1]['unrealized_pnl']):,.2f}.",
                "severity": "danger",
            })

    if total_profit > 0:
        insights.append({
            "title": "Positive Portfolio Performance",
            "message": f"Your portfolio is currently up ${total_profit:,.2f}.",
            "severity": "success",
        })

    elif total_profit < 0:
        insights.append({
            "title": "Negative Portfolio Performance",
            "message": f"Your portfolio is currently down ${abs(total_profit):,.2f}.",
            "severity": "danger",
        })

    if total_fees > 0:
        fee_ratio = (total_fees / portfolio_value) * 100

        if fee_ratio > 1:
            insights.append({
                "title": "High Fee Drag",
                "message": f"Fees equal {fee_ratio:.2f}% of portfolio value. This may reduce long-term returns.",
                "severity": "warning",
            })

    asset_exposure = {}

    for _, data in open_positions:

        asset_class = data.get("asset_class", "Unassigned")

        if asset_class not in asset_exposure:
            asset_exposure[asset_class] = 0

        asset_exposure[asset_class] += data["market_value"]

    if cash > 0:
        asset_exposure["Cash"] = asset_exposure.get("Cash", 0) + cash

    for asset_class, value in asset_exposure.items():

        weight = (value / portfolio_value) * 100

        if weight > 70 and asset_class != "Cash":
            insights.append({
                "title": "Asset Class Concentration",
                "message": f"{asset_class} represents {weight:.1f}% of your portfolio.",
                "severity": "warning",
            })

    if not insights:
        insights.append({
            "title": "Portfolio Looks Balanced",
            "message": "No major risk signals detected based on current rules.",
            "severity": "success",
        })

    return insights