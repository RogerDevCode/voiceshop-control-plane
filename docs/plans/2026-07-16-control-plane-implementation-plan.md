# Plan de implementación: VoiceShop Control Plane

Fecha: 2026-07-16  
Diseño de referencia: `docs/superpowers/specs/2026-07-16-voiceshop-control-plane-design.md`

## Objetivo

Implementar el primer vertical slice del control plane central multi-tenant:
registro, activación, suspensión, reactivación, retiro lógico, auditoría,
idempotencia y control de concurrencia.

Cada runtime de tenant seguirá siendo single-tenant, multiusuario y utilizará
su propio PostgreSQL `18-alpine`. Telegram, RAG, voz, pagos, frontend de
tenant, provisioning automático y acceso al socket Docker quedan fuera de
este plan.

## Reglas de ejecución

- Python 3.14.
- Tipado estricto sin `Any` explícito ni implícito evitable.
- Contratos externos con Pydantic v2.
- Dominio independiente de FastAPI, Pydantic, SQLAlchemy y PostgreSQL.
- PostgreSQL es la fuente oficial de estado.
- Toda escritura requiere idempotencia y auditoría.
- Toda transición de estado debe ser validada por el dominio.
- No se modifica SkillOS.
- No se incorporan dependencias sin actualizar `pyproject.toml` y `uv.lock`.

## Fase 0 — Fundación reproducible

Estado: completada.

### Tareas

1. Crear `pyproject.toml` con Python `>=3.14,<3.15`.
2. Configurar `uv` y generar `uv.lock`.
3. Crear `.python-version` con `3.14`.
4. Crear el paquete bajo `src/voiceshop_control_plane/`.
5. Configurar Ruff para lint y formato.
6. Configurar Pyright en modo `strict`.
7. Configurar pytest, pytest-asyncio y HTTPX.
8. Añadir `.gitignore`, `.env.example` y configuración tipada.
9. Añadir una aplicación mínima con endpoint de salud.
10. Documentar comandos de desarrollo y verificación.

### Dependencias de producción

- FastAPI.
- Uvicorn.
- Pydantic y pydantic-settings.
- SQLAlchemy 2.x.
- asyncpg.
- Alembic.

Las versiones se resolverán a la última versión estable compatible y se
fijarán en `uv.lock`.

### Criterios de aceptación

- `uv sync --locked` funciona en Python 3.14.
- `ruff check .` no reporta errores.
- `ruff format --check .` no reporta cambios.
- `pyright` termina sin errores.
- `pytest` ejecuta al menos la prueba del health endpoint.

## Fase 1 — Dominio y contratos

Estado: completada.

### Tareas

1. Crear value objects tipados para `TenantId`, `TenantSlug`, `RequestId` y
   `IdempotencyKey`.
2. Crear enums de estados, tipos de actor y razones de suspensión.
3. Implementar la entidad/agregado `Tenant`.
4. Implementar la tabla de transiciones válidas en el dominio.
5. Implementar comandos de creación, activación, suspensión, reactivación y
   retiro lógico.
6. Implementar eventos de dominio para cada mutación exitosa.
7. Implementar errores de dominio estables y serializables.
8. Implementar contratos Pydantic de entrada, salida, envelope y errores.
9. Añadir validación estricta con `extra="forbid"`.
10. Verificar que el dominio no importe infraestructura ni framework web.

### Criterios de aceptación

- Cada transición inválida se rechaza sin cambiar el estado.
- Cada transición válida aumenta la versión del tenant.
- No existen estados fuera del catálogo aprobado.
- Los contratos rechazan campos desconocidos y tipos incorrectos.
- No existen usos de `Any` en el código de dominio ni contratos.
- Cada comando declara actor, tenant, request, idempotencia y versión esperada.

## Fase 2 — Persistencia y consistencia

Estado: completada.

### Tareas

1. Configurar engine y sesiones asíncronas de SQLAlchemy.
2. Crear modelos ORM tipados con `Mapped`.
3. Crear migración inicial de `tenants`.
4. Crear migración de `tenant_state_transitions`.
5. Crear migración de `idempotency_records`.
6. Crear migración de `audit_events`.
7. Crear migración de `outbox_events`.
8. Implementar puertos de repositorio y unidad de trabajo.
9. Implementar repositorio PostgreSQL de tenants.
10. Implementar persistencia atómica de transición, auditoría y outbox.
11. Implementar idempotencia por clave, scope y payload hash.
12. Implementar control de concurrencia optimista mediante `version`.

### Criterios de aceptación

- Una base PostgreSQL vacía puede migrarse desde cero.
- Una transición confirmada persiste tenant, evento, auditoría y outbox en una
  sola transacción.
- Una transacción fallida no deja mutaciones parciales.
- Repetir el mismo comando devuelve el mismo resultado.
- Reutilizar una clave con payload diferente genera conflicto.
- Una versión esperada obsoleta genera conflicto de concurrencia.

## Fase 3 — Aplicación y autorización

Estado: completada.

### Tareas

1. Implementar handlers de comandos de tenant.
2. Implementar autorización inicial para actores de plataforma.
3. Separar autorización, validación, ejecución y persistencia.
4. Implementar resultados estándar de comando.
5. Implementar mapeo de errores de dominio a errores de aplicación.
6. Implementar request ID, correlation ID y causation ID.
7. Implementar logging estructurado sin secretos.
8. Implementar casos de uso de consulta de tenant y auditoría.

### Criterios de aceptación

- Un actor no autorizado no puede mutar tenants.
- Un actor autorizado solo puede ejecutar comandos permitidos.
- Los handlers no contienen SQL ni reglas duplicadas.
- Todo comando exitoso devuelve aggregate ID, versión y eventos.
- Todo rechazo devuelve código estable, mensaje seguro y `retryable`.

## Fase 4 — API HTTP

Estado: completada.

### Tareas

1. Implementar `GET /health/live`.
2. Implementar `GET /health/ready` con comprobación de PostgreSQL.
3. Implementar `POST /v1/tenants`.
4. Implementar `GET /v1/tenants/{tenant_id}`.
5. Implementar endpoints de activate, suspend, reactivate y decommission.
6. Implementar consulta de auditoría.
7. Exigir `Idempotency-Key` en operaciones de escritura.
8. Exigir o generar `X-Request-ID` según el contrato definido.
9. Mapear errores a respuestas HTTP uniformes.
10. Validar y revisar el OpenAPI generado.

### Criterios de aceptación

- Todos los endpoints documentan request, response y errores.
- Los códigos HTTP son consistentes y verificables.
- Las respuestas nunca exponen secretos ni detalles internos.
- La repetición de una petición idempotente no duplica eventos.
- Swagger/OpenAPI refleja los contratos Pydantic reales.

## Fase 5 — Pruebas y verificación operativa

Estado: completada.

### Tareas

1. Crear pruebas unitarias de value objects y FSM.
2. Crear pruebas de contratos Pydantic.
3. Crear pruebas de handlers y autorización.
4. Crear pruebas de integración con PostgreSQL real.
5. Crear pruebas de migración limpia y migración repetida.
6. Crear pruebas HTTP con HTTPX.
7. Crear pruebas negativas de aislamiento entre tenants.
8. Crear pruebas de idempotencia y concurrencia.
9. Crear pruebas de auditoría y outbox.
10. Documentar procedimiento manual de aceptación.
11. Añadir CI para lint, tipos, pruebas y migraciones.

### Criterios de aceptación finales

- Un tenant puede recorrer el ciclo `REQUESTED` a `ACTIVE`.
- Un tenant activo puede suspenderse y reactivarse.
- Un tenant terminado conserva su registro y auditoría.
- Las transiciones inválidas no cambian datos.
- Las operaciones repetidas son idempotentes.
- Los conflictos de concurrencia son detectables.
- Las pruebas cross-tenant negativas pasan.
- La base se restaura desde un respaldo de prueba.
- Ruff, Pyright y pytest pasan en CI.
- Existe documentación reproducible para levantar, migrar, probar y detener
  el control plane.

Verificación realizada:

- 23 pruebas pasan con PostgreSQL 18 real.
- `alembic upgrade head` es repetible y `alembic check` no detecta diferencias.
- El workflow `.github/workflows/ci.yml` ejecuta instalación bloqueada,
  migraciones, lint, formato, tipado estricto y pruebas.
- El runbook documenta aceptación HTTP y backup/restore.
- Un backup restaurado en una base temporal permitió consultar los datos y la
  base temporal fue eliminada al finalizar.

## Orden de implementación

```text
Fase 0 → Fase 1 → Fase 2 → Fase 3 → Fase 4 → Fase 5
```

No se debe implementar API antes de cerrar los contratos de dominio. No se
debe implementar provisioning Docker, Telegram o frontend de tenant antes de
aprobar los criterios finales de esta primera entrega.
