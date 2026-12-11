# Trade system architecture

This is the architecture entry point for [issue #33](https://github.com/vitrixLab/trade/issues/33). The source baseline is [`main` at `dae07d3`](https://github.com/vitrixLab/trade/commit/dae07d3f2844b0b4db8aab67d23821a336d6420e). Trade supports market research, offline replay, and human review of transaction plans. A recorded approval does not place an order. The [operating protocol](docs/OPERATING_PROTOCOL.md) defines the human decision boundary.

- [Request routing, identity, and API inventory](docs/database/request-flows.md)
- [Data stores, tenant boundaries, migration, and evidence register](docs/database/data-architecture.md)
- [Proposed multi-tenant database design](docs/saas/multi-tenant-database.md), [readiness assessment](docs/database/multitenancy/database-readiness.md), and [integration and release gates](docs/database/multitenancy/integration-plan.md)
- [PythonAnywhere deployment](docs/pythonanywhere/deployment.md), [Vercel and optional VPS profile](docs/vercel/deployment-report.md), and [SQLite incident evidence](docs/google/GOOGLE_SIGN_IN_SQLITE_LOCK_DIAGNOSTIC_REPORT.md)

## System context

The solid paths below are implemented in the baseline. Dotted paths use optional task configuration. The diagram describes component relationships, with deployment evidence recorded in the data architecture.

```mermaid
flowchart LR
    User["Researcher or reviewer"] --> Trade["Trade web application"]
    User --> Google["Google Identity Services"]
    Google -->|"ID token callback"| Trade
    Client["Research API client"] -->|"Bearer credential"| Trade
    Trade -->|"Verification keys"| Google
    Trade -->|"Market requests"| Providers["Market-data providers"]
    Trade -.->|"Optional futures replay task"| Replay["C++ replay on research worker"]
```

## Containers and routing

```mermaid
flowchart LR
    Browser["Browser"]
    Client["Direct API client"]
    subgraph Web["Next.js · Vercel profile"]
        Pages["Pages and server rendering"]
        Proxy["Versioned API rewrites"]
        Prices["Market prices route handler"]
        Local["Local collection file handler"]
    end
    subgraph ApiHost["FastAPI · PythonAnywhere profile or optional VPS"]
        API["Account, workspace, research and market APIs"]
        DB["Application relational store"]
        Snapshot["Collector snapshot"]
        Collector["Manual collector or VPS collector service"]
        MarketDB["Collector SQLite store"]
        API --> DB
        API --> Snapshot
        Collector --> MarketDB
        Collector --> Snapshot
    end
    Providers["Market-data providers"]
    LocalFile["Local collector snapshot"]
    Browser -->|"Pages"| Pages
    Browser -->|"Same-origin versioned requests and configured collection rewrite"| Proxy
    Browser -->|"Prices"| Prices
    Browser -->|"Collection without configured rewrite"| Local
    Local --> LocalFile
    Pages -->|"Server session and review requests"| API
    Proxy --> API
    Client -->|"Separate API origin"| API
    Prices --> Providers
    Collector --> Providers
```

Next.js owns rendering, page-access decisions, proxy routing, and public market handlers. FastAPI owns sessions, workspace authorization, validation, and durable application writes. A separate backend-for-frontend (BFF) service is absent at this baseline. The current Next.js boundary supports these callers. Revisit that decision if a documented routing, orchestration, or trust requirement warrants a separate service. [Next.js configuration](frontend/next.config.js) · [FastAPI router](backend/app/api/v1/router.py)

The PythonAnywhere profile uses a SQLite initializer and manual collection. The VPS guide provides an optional PostgreSQL configuration and a collector service. Celery task definitions and Redis broker and result settings exist in source. The PythonAnywhere free profile excludes them. Deployment outside that profile and the effective application database of the live worker need separate verification. [Worker code](backend/app/worker.py) · [Profile details](docs/pythonanywhere/deployment.md)

## Earlier design material

The earlier architecture draft included TimescaleDB, Redis-backed web sessions, WebSocket streaming, Docker Compose, and an async backtest HTTP endpoint. These are absent from the inspected implementation and deployment profiles. Current sessions persist through SQLAlchemy. Replay is available through the [offline C++ guide](docs/futures-simulation.md) and an optional [Celery task](backend/app/tasks/ai_tasks.py). Directive 002 spot gold uses an [offline Python simulator](backend/app/gold_paper.py). Compare shipped FastAPI routes against its generated OpenAPI at `/api/v1/openapi.json`. The repository's [research contract](api/openapi.yaml) also describes broader interfaces and has a separate scope.
