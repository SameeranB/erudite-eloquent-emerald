# FastAPI layer hints

FastAPI projects typically follow a Hexagonal layout with HTTP routers as the interface layer, Pydantic schemas as DTOs, and async services as the application layer. The domain layer holds ORM models and business logic, while dependencies handle injection providers.

When you see these directory names, prefer these canonical layers:
- `routers/` → interface
- `schemas/` → interface (DTOs)
- `models/` → domain (ORM entities)
- `crud/` → application
- `services/` → application
- `dependencies/` → application

Notes:
- `main.py` is an entry point — outlier, not a layer member.
- `dependencies/` carries dependency-injection providers; treat as application, not infrastructure.
- `tests/` is always an outlier.
