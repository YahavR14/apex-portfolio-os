\# ROADMAP.md — Apex Portfolio OS



\## Current Product Stage



Apex Portfolio OS is currently in the MVP refinement stage.



The core product already works:

\- portfolio tracking

\- transaction ledger

\- dashboard

\- portfolio terminal

\- analytics

\- watchlist

\- export

\- broker import preview



The current focus is no longer basic feature creation.



The current focus is:

\- reliability

\- data quality

\- broker reconciliation

\- UX consistency

\- product readiness



\---



\# Completed Phases



\## Phase 1 — Core Portfolio Engine



Status: Completed



Includes:

\- BUY / SELL / DEPOSIT transactions

\- cash balance

\- holdings calculation

\- average cost

\- realized / unrealized P\&L

\- fees

\- strategy support

\- asset class support



\---



\## Phase 2 — Dashboard V2



Status: Completed



Purpose:

Provide an executive summary of the portfolio.



Includes:

\- KPI strip

\- portfolio insights

\- strategy allocation

\- asset class allocation

\- compact holdings preview



\---



\## Phase 3 — Portfolio V2



Status: Completed



Purpose:

Create a professional holdings terminal.



Includes:

\- Overview tab

\- Allocation tab

\- Positions tab

\- filters

\- allocation charts

\- holdings table

\- concentration visibility



\---



\## Phase 4 — Analytics V2



Status: Completed



Purpose:

Provide portfolio intelligence and risk diagnostics.



Includes:

\- Overview tab

\- Risk tab

\- Benchmark tab

\- Strategy tab

\- drawdown

\- volatility

\- Sharpe / Sortino

\- benchmark comparison



\---



\## Phase 5 — Watchlist Scanner



Status: Completed / In progress depending on latest implementation



Purpose:

Create a market scanner experience.



Includes:

\- live prices

\- daily change

\- volume

\- market cap

\- 52-week high / low

\- signal tags

\- sorting



\---



\## Phase 6 — Transactions Ledger



Status: Completed / In progress depending on latest implementation



Purpose:

Create a clean financial ledger.



Includes:

\- transaction filters

\- clean table columns

\- BUY / SELL / DEPOSIT scanning

\- date sorting



\---



\## Phase 7 — Export Center



Status: Completed



Purpose:

Allow users to download portfolio data.



Includes:

\- transactions export

\- holdings export

\- strategy breakdown export

\- snapshots export

\- watchlist export



\---



\# Current Phase



\## Phase 8 — Broker Import Preview



Status: Active



Purpose:

Allow users to upload broker statements and preview parsed transactions before importing anything.



Initial broker:

\- Excellence / Xnes



Current behavior:

\- PDF upload

\- transaction preview

\- classification

\- reconciliation summary

\- no database writes



Important rule:

Broker import must always be safe, transparent, and preview-first.



No broker statement should be inserted into the database without user review and confirmation.



\---



\# Phase 8.1 — Excellence Parser Hardening



Priority: High



Goal:

Improve parsing accuracy for real Excellence / Xnes monthly PDF statements.



Required:

\- multi-file upload

\- source\_file column

\- robust Hebrew section detection

\- date-first row detection

\- better classification

\- fewer UNKNOWN rows

\- debug tools

\- no database writes



Done when:

\- January and February 2024 statements can be uploaded together

\- real transaction rows are detected

\- BUY / SELL / DEPOSIT / TAX / FEE / INTEREST / FX rows are classified

\- UNKNOWN rows are visible

\- no rows are silently discarded



\---



\# Phase 8.2 — Import Review Layer



Priority: High



Goal:

Let the user review and edit parsed rows before import.



Required:

\- editable preview table

\- user can change normalized type

\- user can fix quantity / price / amount

\- user can mark rows as ignored

\- user can approve rows individually

\- no database writes yet unless explicitly approved



\---



\# Phase 8.3 — Database Import Confirmation



Priority: High



Goal:

Allow confirmed broker rows to be inserted into the internal transaction ledger.



Required:

\- explicit confirmation button

\- duplicate detection

\- row fingerprinting

\- import history

\- rollback safety

\- clear success / failure report



Important:

This phase may require database schema changes.

Do not implement without explicit approval.



\---



\# Phase 9 — Israeli Market Support



Priority: High



Goal:

Support Israeli securities and funds properly.



Required:

\- Israeli security numbers

\- TASE assets

\- ILS-native pricing

\- Israeli ETF / mutual fund mapping

\- support for securities like 1159250

\- avoid assuming Yahoo Finance compatibility



Future:

\- Israeli market data provider

\- local fund metadata

\- Hebrew asset names



\---



\# Phase 10 — Hebrew UI



Priority: Medium / High



Goal:

Support Hebrew interface and Israeli users.



Required:

\- translation layer

\- English / Hebrew toggle

\- RTL layout support

\- Hebrew labels

\- Hebrew financial terminology



Important:

Do not hardcode translations directly into views.

Use a centralized translation system.



\---



\# Phase 11 — Visual Identity Redesign



Priority: Medium



Goal:

Move from dark institutional dashboard to a more alive, futuristic, premium product identity.



Direction:

\- more vibrant

\- more futuristic

\- more refined

\- still professional

\- not childish

\- not overly colorful



Important:

Only do this after the MVP is stable.



\---



\# Phase 12 — Public MVP Readiness



Priority: High



Goal:

Prepare the project for GitHub and public testing.



Required:

\- clean README

\- screenshots

\- requirements.txt cleanup

\- .gitignore cleanup

\- sample data strategy

\- privacy warning

\- financial disclaimer

\- installation instructions



\---



\# Phase 13 — Deployment



Priority: Medium



Goal:

Deploy the app for external testing.



Options:

\- Streamlit Community Cloud

\- Render

\- Railway



Required before deployment:

\- remove sensitive files

\- ensure no broker PDFs are committed

\- provide sample demo data

\- avoid exposing private database data



\---



\# Phase 14 — Future SaaS Layer



Priority: Future



Potential features:

\- user accounts

\- cloud sync

\- paid plans

\- broker integrations

\- alerts

\- AI insights

\- portfolio health reports

\- scheduled email reports



Do not implement yet.



\---



\# Product Priorities



Current priority order:



1\. Broker Import Preview accuracy

2\. Import review / edit layer

3\. Safe database import

4\. Israeli market support

5\. Public MVP readiness

6\. Hebrew UI

7\. Visual identity redesign

8\. Deployment

9\. SaaS features



\---



\# Features Not To Build Yet



Do not build yet:

\- broker API integrations

\- authentication

\- payments

\- AI assistant

\- live websocket streaming

\- options analytics

\- tax optimization

\- automatic trading

\- mobile app

\- cloud database



These may become relevant later, but they are not MVP priorities.



\---



\# Guiding Principle



Apex Portfolio OS should first become a reliable, trusted, broker-aware portfolio system.



Only after the data layer is trustworthy should the product move toward SaaS, AI, or advanced automation.

