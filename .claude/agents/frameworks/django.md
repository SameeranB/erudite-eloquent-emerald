# Django layer hints

Django projects organise code around apps with views, models, URLs, and serializers. The architecture typically maps to a layered pattern where views and URLs form the interface layer, models form the domain layer, and migrations and signals form the infrastructure and application layers respectively.

When you see these directory names, prefer these canonical layers:
- `views/` → interface
- `urls/` → interface
- `serializers/` → interface
- `templatetags/` → interface
- `models/` → domain
- `admin/` → interface
- `migrations/` → infrastructure
- `signals/` → application
- `forms/` → interface

Notes:
- `admin/` is interface even though Django docs call it back-office; it exposes HTTP endpoints for management.
- `migrations/` is infrastructure — these are database schema evolution scripts, not business logic.
- `management/commands/` are CLI entry points; treat as outliers or interface depending on project size.
