import pandas as pd
import streamlit as st

from database.database import fetch_transactions


def render_transactions():

    st.markdown("## 📜 Transactions")

    transactions = fetch_transactions()

    if not transactions:
        st.info("No transactions yet.")
        return

    rows = []

    for tx in transactions:
        rows.append({
            "ID": tx[0],
            "Type": tx[1],
            "Ticker": tx[2],
            "Shares": tx[3],
            "Price": tx[4],
            "Currency": tx[5],
            "FX Rate": tx[6],
            "Original Amount": tx[7],
            "USD Amount": tx[8],
            "Fee": tx[9],
            "Fee Currency": tx[10],
            "Fee USD": tx[11],
            "Cost Basis": tx[12],
            "Date": tx[13],
            "Strategy": tx[14] if len(tx) > 14 and tx[14] else "Unassigned",
            "Asset Class": tx[15] if len(tx) > 15 and tx[15] else "Unassigned",
        })

    df = pd.DataFrame(rows)

    type_filter = st.selectbox(
        "Filter by Type",
        ["All"] + sorted(df["Type"].dropna().unique().tolist()),
    )

    strategy_filter = st.selectbox(
        "Filter by Strategy",
        ["All"] + sorted(df["Strategy"].dropna().unique().tolist()),
    )

    asset_filter = st.selectbox(
        "Filter by Asset Class",
        ["All"] + sorted(df["Asset Class"].dropna().unique().tolist()),
    )

    filtered_df = df.copy()

    if type_filter != "All":
        filtered_df = filtered_df[filtered_df["Type"] == type_filter]

    if strategy_filter != "All":
        filtered_df = filtered_df[filtered_df["Strategy"] == strategy_filter]

    if asset_filter != "All":
        filtered_df = filtered_df[filtered_df["Asset Class"] == asset_filter]

    st.dataframe(
        filtered_df,
        use_container_width=True,
        hide_index=True,
        height=700,
    )