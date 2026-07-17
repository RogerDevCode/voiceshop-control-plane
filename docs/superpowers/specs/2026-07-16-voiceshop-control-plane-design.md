# Diseño técnico: VoiceShop Control Plane

Estado: arquitectura confirmada; diseño técnico pendiente de revisión.
Fecha: 2026-07-16

## 1. Decisión arquitectónica

VoiceShop tendrá un control plane central multi-tenant que administra el ciclo
de vida y los metadatos de múltiples tenants. Cada tenant ejecutará un runtime
aislado, single-tenant y multiusuario.

El control plane no almacenará datos operativos del negocio del tenant. Cada
runtime de tenant tendrá su propia API, frontend administrativo, bot de
Telegram, Redis y PostgreSQL `18-alpine`.

```text
Control plane central
├── Tenant A: runtime aislado, multiusuario, PostgreSQL propio
├── Tenant B: runtime aislado, multiusuario, PostgreSQL propio
└── Tenant C: runtime aislado, multiusuario, PostgreSQL propio
```

La primera implantación del control plane no tendrá acceso directo al socket
Docker. El provisioning de los runtimes será manual y el control plane
registrará sus metadatos, estado, salud, dominios, Compose y respaldos.

## 2. Alcance inicial

El primer vertical slice cubre:

- registro de tenants;
- claves de activación de un solo uso;
- estados y transiciones del ciclo de vida;
- activación, suspensión, reactivación y retiro lógico;
- administradores de plataforma;
- metadatos de instalación;
- auditoría;
- idempotencia y concurrencia optimista;
- health y trazabilidad básica.

Quedan fuera de este slice Telegram, RAG, voz, pagos, provisioning automático,
Docker socket y los datos operativos internos del tenant.

## 3. Stack aprobado

- Python 3.14.
- `uv` para proyecto, entorno y `uv.lock`.
- FastAPI para HTTP.
- Pydantic v2 para contratos externos.
- SQLAlchemy 2.x con tipado `Mapped`.
- Alembic para migraciones.
- PostgreSQL 18; las instalaciones de tenant usarán `postgres:18-alpine`.
- Pyright en modo `strict`.
- Ruff para linting y formato.
- pytest, pytest-asyncio y HTTPX para pruebas.

Las dependencias se declararán con rangos compatibles y se fijarán en
`uv.lock`; no se editará el lockfile manualmente.

## 4. Estructura Python

```text
src/voiceshop_control_plane/
├── main.py
├── config.py
├── api/http/
├── contracts/
├── application/tenants/
├── domain/tenants/
├── domain/shared/
├── domain/ports/
└── infrastructure/database/
```

Dependencias permitidas:

```text
HTTP API → Application → Domain
                         ↑
                 Infrastructure adapters
```

El dominio no conocerá FastAPI, Pydantic, SQLAlchemy, PostgreSQL, Telegram ni
ningún proveedor externo.

## 5. Contratos

Los contratos de borde usarán Pydantic v2 con `extra="forbid"`, validación
estricta, enums explícitos, UUID, timestamps con timezone, `SecretStr` para
secretos y ninguna aparición de `Any`.

Contratos iniciales:

- `CommandEnvelope`;
- `CreateTenantRequest`;
- `ActivateTenantRequest`;
- `SuspendTenantRequest`;
- `ReactivateTenantRequest`;
- `DecommissionTenantRequest`;
- `TenantResponse`;
- `AuditEventResponse`;
- `ErrorResponse`.

## 6. Dominio y estados

La FSM canónica será la detallada en la especificación:

```text
REQUESTED → VALIDATING → PROVISIONING → PENDING_CONFIGURATION → ACTIVE
ACTIVE → SUSPENDING → SUSPENDED → REACTIVATING → ACTIVE
ACTIVE|SUSPENDED → TERMINATING → TERMINATED
```

`TERMINATED` será la representación técnica inicial de `decommissioned`.
`DELETION_PENDING` y `DELETED` se modelarán, pero no se ejecutarán en la
primera etapa.

Toda transición válida incrementará la versión del aggregate, emitirá evento,
creará auditoría y se ejecutará en una transacción.

## 7. Persistencia

El control plane usará PostgreSQL como fuente oficial. El esquema inicial
contendrá:

- `tenants`;
- `tenant_state_transitions`;
- `idempotency_records`;
- `audit_events`;
- `outbox_events`.

Se aplicarán UUID, restricciones únicas, versionado optimista, payload hash de
idempotencia y transacciones explícitas. Redis no será necesario para el primer
vertical slice.

## 8. API inicial

```text
GET  /health/live
GET  /health/ready
POST /v1/tenants
GET  /v1/tenants/{tenant_id}
POST /v1/tenants/{tenant_id}/activate
POST /v1/tenants/{tenant_id}/suspend
POST /v1/tenants/{tenant_id}/reactivate
POST /v1/tenants/{tenant_id}/decommission
GET  /v1/tenants/{tenant_id}/audit
```

Las escrituras exigirán `Idempotency-Key`, `X-Request-ID`, actor autorizado y
versión esperada cuando exista riesgo de concurrencia.

## 9. Pruebas y gates

Se implementarán pruebas unitarias de dominio, pruebas de contratos, pruebas
de aplicación, integración con PostgreSQL real, pruebas HTTP y pruebas
negativas de autorización. Los gates mínimos serán:

- migración limpia desde una base vacía;
- todas las transiciones inválidas rechazadas sin mutación;
- repetición idempotente con mismo resultado;
- conflicto de idempotencia detectado;
- versión concurrente protegida;
- auditoría generada para cada mutación;
- secretos ausentes de logs y respuestas;
- `ruff check`, `ruff format --check` y `pyright` strict sin errores;
- suite pytest completa.

## 10. Fases de implantación

### Fase 0 — Fundación

Crear configuración del proyecto, `pyproject.toml`, `uv.lock`, estructura
`src/`, herramientas de calidad, configuración y CI.

### Fase 1 — Dominio

Implementar Tenant, value objects, FSM, comandos, eventos, errores e
invariantes.

### Fase 2 — Persistencia

Implementar SQLAlchemy, Alembic, repositorios, unidad de trabajo,
idempotencia, auditoría y outbox.

### Fase 3 — API

Implementar FastAPI, endpoints del ciclo de vida, autorización inicial,
errores uniformes y OpenAPI.

### Fase 4 — Verificación

Completar pruebas, migraciones reproducibles, recuperación, documentación de
ejecución y criterios de aceptación del roadmap.

No se inicia Telegram, frontend de tenant ni provisioning automático hasta que
la Fase 4 esté aprobada.
