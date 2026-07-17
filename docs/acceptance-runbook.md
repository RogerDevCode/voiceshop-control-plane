# Runbook de aceptación operativa

Este runbook verifica el vertical slice del control plane con PostgreSQL 18
Alpine. Las pruebas de integración usan la misma base que la API, pero generan
slugs y claves idempotentes únicos para que puedan repetirse sin limpiar datos.

## Verificación automatizada

Desde la raíz del repositorio:

```bash
uv sync --locked
docker compose -p voiceshop-control-plane up -d control-plane-db
export VSHOP_DATABASE_URL='postgresql+asyncpg://voiceshop:voiceshop@localhost:55432/voiceshop_control_plane'
export VSHOP_TEST_DATABASE_URL="$VSHOP_DATABASE_URL"
uv run alembic upgrade head
uv run alembic check
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
uv run alembic upgrade head
```

El resultado esperado es: migración aplicada, segunda migración sin cambios,
Ruff sin errores, Pyright con cero errores y todas las pruebas exitosas.

## Aceptación manual de API

1. Crear un tenant con `POST /v1/tenants` y una clave `Idempotency-Key` única.
2. Repetir exactamente la petición: debe devolver el mismo `command_id`,
   `aggregate_id`, versión y eventos.
3. Reutilizar la misma clave cambiando el slug: debe devolver
   `TENANT_IDEMPOTENCY_CONFLICT` sin crear otro tenant.
4. Avanzar el tenant por `VALIDATING`, `PROVISIONING`,
   `PENDING_CONFIGURATION` y `ACTIVE`, respetando `expected_version`.
5. Repetir una transición con una versión obsoleta: debe rechazarse sin
   cambiar el tenant.
6. Consultar `/audit`: deben existir acciones para cada comando, incluidas las
   operaciones rechazadas.

## Registro manual de instalación

1. El administrador emite una clave con
   `POST /v1/tenants/{tenant_id}/activation-key`.
2. El valor de `activation_key` se entrega una sola vez al runtime aislado.
3. El runtime llama a `POST /v1/tenant-installations/register` con su proyecto
   Compose y URLs no sensibles.
4. El administrador verifica el resultado con
   `GET /v1/tenants/{tenant_id}/installation`.
5. Reutilizar la clave con una nueva operación debe fallar y no crear otra
   instalación.

El control plane no ejecuta Docker ni recibe secretos del runtime en este
flujo.

## Backup y restore de prueba

El procedimiento usa una base temporal para no alterar la base de desarrollo:

```bash
export BACKUP_FILE=/tmp/voiceshop-control-plane.dump
docker compose -p voiceshop-control-plane exec -T control-plane-db \
  pg_dump -U voiceshop -d voiceshop_control_plane -Fc > "$BACKUP_FILE"

docker compose -p voiceshop-control-plane exec -T control-plane-db \
  createdb -U voiceshop voiceshop_control_plane_restore_test
docker compose -p voiceshop-control-plane exec -T control-plane-db \
  pg_restore -U voiceshop -d voiceshop_control_plane_restore_test \
  --exit-on-error < "$BACKUP_FILE"
docker compose -p voiceshop-control-plane exec -T control-plane-db \
  psql -U voiceshop -d voiceshop_control_plane_restore_test \
  -c 'SELECT count(*) FROM tenants;'
docker compose -p voiceshop-control-plane exec -T control-plane-db \
  dropdb -U voiceshop voiceshop_control_plane_restore_test
rm -f "$BACKUP_FILE"
```

La restauración es aceptada si `pg_restore` termina sin error y el conteo de
`tenants` puede consultarse en la base restaurada.

## Detención y limpieza local

```bash
docker compose -p voiceshop-control-plane down
```

No ejecutar `down -v` salvo que se quiera eliminar deliberadamente el volumen
local de PostgreSQL.
