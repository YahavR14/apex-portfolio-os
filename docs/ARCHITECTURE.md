\# ARCHITECTURE.md



\## Overview



Apex Portfolio OS follows a layered architecture.



```

UI (Views)

&#x20;       ↓

Reusable Components

&#x20;       ↓

Services (Business Logic)

&#x20;       ↓

Database Layer

&#x20;       ↓

SQLite

```



This separation ensures that business logic, UI, and persistence remain independent.



\---



\# Project Structure



```

portfolio\_app/



├── app.py

├── CLAUDE.md

├── docs/

│

├── views/

│   ├── dashboard.py

│   ├── portfolio.py

│   ├── analytics.py

│   ├── watchlist.py

│   ├── transactions.py

│   ├── imports.py

│   └── export.py

│

├── services/

│   ├── portfolio\_service.py

│   ├── analytics\_service.py

│   ├── benchmark\_service.py

│   ├── market\_data\_service.py

│   ├── fx\_service.py

│   ├── insights\_service.py

│   ├── import\_service.py

│   └── broker\_imports/

│

├── database/

│

├── components/

│

├── styles/

│

└── data/

```



\---



\# Layer Responsibilities



\## Views



Responsible only for:



\- Rendering UI

\- User interaction

\- Layout

\- Calling services



Views should never contain business logic.



\---



\## Components



Reusable UI components.



Examples:



\- Sidebar

\- Hero Cards

\- Insight Cards



\---



\## Services



Responsible for:



\- Portfolio calculations

\- Analytics

\- Market data

\- Import parsing

\- Benchmark comparison

\- FX

\- Insights



All business logic belongs here.



\---



\## Database



Responsible only for:



\- SQLite schema

\- CRUD operations

\- Queries

\- Persistence



No business logic should exist here.



\---



\## Styles



All styling should remain centralized.



Avoid inline CSS whenever possible.



\---



\# Portfolio Data Flow



```

Transactions

&#x20;     ↓

Portfolio Service

&#x20;     ↓

Current Holdings

&#x20;     ↓

Dashboard

Portfolio

Analytics

```



\---



\# Import Data Flow



```

Broker PDF

&#x20;     ↓

Broker Parser

&#x20;     ↓

Normalized Transactions

&#x20;     ↓

Preview

&#x20;     ↓

User Review

&#x20;     ↓

Confirmation

&#x20;     ↓

Database

&#x20;     ↓

Portfolio Engine

&#x20;     ↓

Analytics

```



Database insertion must NEVER happen automatically.



\---



\# Future Broker Architecture



```

broker\_imports/



├── excellence\_parser.py

├── mitav\_parser.py

├── ibkr\_parser.py

├── bank\_parser.py

```



Each parser must return the same normalized transaction model.



The Portfolio Engine must never know which broker generated the data.



\---



\# Market Data



Current provider:



\- Yahoo Finance



Future providers:



\- Polygon.io

\- Twelve Data

\- Israeli market provider



The Portfolio Engine must remain independent from the market data provider.



\---



\# Internationalization



Future language support must use a centralized translation layer.



Views should never hardcode translated strings.



\---



\# Architecture Rules



Always:



\- Keep business logic inside services.

\- Keep views focused on rendering.

\- Reuse existing components.

\- Preserve separation of concerns.

\- Keep calculations deterministic.



Never:



\- Duplicate business logic.

\- Place calculations inside views.

\- Bypass services.

\- Modify database schema without explicit approval.

