# Desarrollo local

El proyecto usa Python 3.14 y `uv` para resolver y fijar dependencias.

```bash
uv sync
docker compose -p voiceshop-control-plane up -d control-plane-db
uv run alembic upgrade head
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run uvicorn voiceshop_control_plane.main:app --reload
```

La aceptación operativa completa, incluido el procedimiento de backup y
restore, está en [`docs/acceptance-runbook.md`](acceptance-runbook.md).

La API expone health, lifecycle de tenants y auditoría. La autenticación
inicial de plataforma usa `X-Platform-Actor-ID` y
`X-Platform-Permissions`; se reemplazará por el adaptador de identidad formal
en una fase posterior.

El bootstrap manual de runtimes usa `POST /v1/tenants/{tenant_id}/activation-key`,
`POST /v1/tenant-installations/register` y
`GET /v1/tenants/{tenant_id}/installation`. La clave se almacena únicamente
como hash y se puede redimir una sola vez.
