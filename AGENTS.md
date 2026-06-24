\# AGENTS.md — Apex Capital / Portfolio OS



\## Project Overview



This is a premium portfolio tracking and portfolio intelligence application built with:



\* Python

\* Streamlit

\* SQLite

\* Plotly

\* yfinance

\* pandas



Project name:



Apex Capital / Portfolio OS



Main goal:



Build an institutional-grade portfolio operating system for serious retail investors.



The product should feel closer to:



\* Bloomberg Terminal

\* Koyfin

\* IBKR

\* TradingView Desktop

\* Portfolio intelligence software



And NOT like:



\* a basic Python dashboard

\* a beginner Streamlit project

\* a consumer fintech landing page



\---



\# Current Features



The system already supports:



\## Portfolio Management



\* BUY / SELL / DEPOSIT transactions

\* Holdings tracking

\* Realized and unrealized P\&L

\* Cash balance

\* Portfolio allocation

\* Strategy separation

\* Asset class separation

\* Multi-currency support

\* Fees



\## Strategies



\* Long-Term

\* Swing Trade

\* Cash



\## Asset Classes



\* Stock

\* ETF

\* Crypto ETF

\* Bond

\* Commodity

\* Cash



\## Analytics



\* Daily snapshots

\* Historical performance

\* Drawdown

\* Volatility

\* Sharpe Ratio

\* Benchmark comparison

\* Rolling returns

\* Strategy analytics



\## Watchlist



\* Live market data

\* Daily performance

\* Volume

\* Market cap

\* 52-week range



\## Export



\* CSV exports



\## UI



\* Premium dark design system

\* Sidebar navigation

\* KPI cards

\* Insight cards

\* Plotly charts



\---



\# Architecture



\## Entry Point



app.py



\---



\## Main Directories



\### views/



Contains all Streamlit pages.



\### services/



Contains business logic and calculations.



\### database/



Contains SQLite logic.



\### components/



Reusable UI components.



\### styles/



Global CSS system.



\---



\# Extremely Important Engineering Rules



\## DO NOT rewrite business logic unless absolutely necessary.



\## DO NOT rewrite database logic unless absolutely necessary.



\## DO NOT rewrite analytics calculations unless absolutely necessary.



\## DO NOT rewrite portfolio calculations unless absolutely necessary.



\## Preserve architecture.



\## Preserve imports whenever possible.



\## Preserve existing functionality.



\## Do not remove features.



\## Prefer UI/UX refactors over backend rewrites.



\---



\# UX Philosophy



The product should feel:



\* dense

\* premium

\* fast

\* institutional

\* data-rich

\* terminal-like



NOT:



\* oversized

\* empty

\* overly spaced

\* landing-page style



\---



\# Core UX Goals



\## Minimize scrolling



Users should understand the portfolio quickly.



\## Improve scanability



Use:



\* tabs

\* compact layouts

\* grouped information

\* dense cards

\* side-by-side panels



\## Improve actionability



The app should surface:



\* concentration risk

\* cash allocation

\* performance diagnostics

\* benchmark comparison

\* biggest winners/losers

\* portfolio health indicators



WITHOUT giving financial advice.



\---



\# Current Design Direction



Already implemented:



\* dark theme

\* sidebar navigation

\* premium cards

\* panel system

\* KPI strip

\* institutional styling



Need improvement:



\* information density

\* vertical spacing

\* terminal feel

\* page segmentation

\* compact layouts

\* scanner feel

\* professional financial UI polish



\---



\# Portfolio Page Vision



The Portfolio page is the heart of the product.



It should feel like:

a professional holdings terminal.



Preferred structure:



\* Overview tab

\* Allocation tab

\* Positions tab



Goals:



\* reduce scrolling

\* improve clarity

\* improve exposure visibility

\* improve holdings readability



\---



\# Analytics Page Vision



Should feel like:

portfolio intelligence software.



Focus:



\* risk

\* return

\* benchmark

\* drawdown

\* volatility

\* diagnostics



Should prioritize:



\* scanability

\* interpretation

\* compact charts

\* segmented sections



\---



\# Watchlist Vision



Should feel like:

a market scanner.



NOT a dataframe dump.



Focus:



\* gainers

\* losers

\* relative movement

\* quick scanning

\* signals

\* compact layout



\---



\# Transactions Vision



Should feel like:

a professional financial ledger.



Focus:



\* readability

\* filtering

\* sorting

\* transaction clarity

\* compactness



\---



\# Technical Constraints



The app must continue running with:



streamlit run app.py



Do not introduce:



\* authentication

\* payments

\* cloud infrastructure

\* websocket streaming

\* broker APIs

\* user accounts

\* AI assistants

\* unnecessary dependencies



This project is currently an MVP polish phase.



\---



\# Preferred Workflow



When making changes:



1\. First inspect the current architecture.

2\. Minimize changes.

3\. Keep code modular.

4\. Modify only necessary files.

5\. Explain modified files.

6\. Avoid touching services/database unless required.

7\. Prefer replacing UI structures rather than calculations.



\---



\# Coding Style



Prefer:



\* readable code

\* modular functions

\* compact components

\* clean naming

\* production-quality formatting



Avoid:



\* giant monolithic functions

\* duplicated UI code

\* inline chaos

\* unnecessary abstractions



\---



\# Current Priority Roadmap



\## Phase 1 — UX Restructure



\* Portfolio V2

\* Analytics V2

\* Watchlist V2

\* Transactions V2



\## Phase 2 — Intelligence Layer



\* diagnostics

\* insights

\* exposure warnings

\* portfolio health



\## Phase 3 — Terminal Feel



\* compact layouts

\* heatmaps

\* sparkline charts

\* denser data presentation



\## Phase 4 — Deployment



\* GitHub

\* Streamlit Cloud

\* branding

\* landing page

\* AI promo video



\---



\# Final Product Goal



Apex Capital should feel like:



"A professional-grade portfolio operating system for serious investors."



Not:



"A nice Streamlit project."



