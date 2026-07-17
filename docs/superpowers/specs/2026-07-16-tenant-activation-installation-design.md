# Diseño: claves de activación e instalación aislada por tenant

Estado: aprobado para implementación.
Fecha: 2026-07-16

## Objetivo

Completar el siguiente tramo del vertical slice del control plane: permitir
que el administrador emita una credencial de activación de un solo uso y que
una instalación de tenant, creada manualmente fuera del control plane, se
registre con metadatos operativos no sensibles.

El control plane no creará contenedores, no accederá al socket Docker y no
recibirá tokens de Telegram, contraseñas, claves de proveedores ni secretos de
la instalación.

## Flujo aprobado

1. Un actor de plataforma autorizado solicita una clave para un tenant.
2. El control plane genera una clave aleatoria, almacena únicamente su hash y
   devuelve el valor plano una sola vez en la respuesta.
3. El operador crea manualmente el Compose aislado del tenant y entrega la
   clave a su runtime por un canal seguro.
4. El runtime registra su instalación mediante la clave y metadatos públicos o
   internos no secretos.
5. La transacción bloquea la clave, comprueba expiración/revocación/uso y la
   redime de forma atómica junto con el registro de instalación.
6. El administrador puede consultar el estado y metadatos de la instalación,
   pero nunca recuperar la clave plana.

Una clave redimida no puede reutilizarse, ni siquiera para actualizar los
metadatos de la misma instalación. Las actualizaciones posteriores se harán
con una credencial del runtime en una etapa posterior.

## Persistencia

### `tenant_activation_keys`

- `key_id` UUID, clave primaria.
- `tenant_id` UUID, foreign key a `tenants`.
- `key_hash` SHA-256 hexadecimal, único.
- `issued_by` UUID del actor de plataforma.
- `issued_at`, `expires_at`, `redeemed_at`, `revoked_at` con timezone.
- `status`: `ISSUED`, `REDEEMED`, `REVOKED`, `EXPIRED`.

No se almacena la clave plana. La unicidad será por `key_hash`; la consulta de
redención usará bloqueo de fila para evitar dos registros concurrentes.

### `tenant_installations`

- `installation_id` UUID, clave primaria.
- `tenant_id` UUID, foreign key y único: un runtime inicial por tenant.
- `compose_project` nombre del proyecto Compose.
- `api_base_url` URL opcional validada.
- `webhook_base_url` URL opcional validada.
- `runtime_version` cadena opcional acotada.
- `registered_at`, `last_health_at`, `created_at`, `updated_at` con timezone.
- `status`: `REGISTERED`, `HEALTHY`, `UNHEALTHY`, `SUSPENDED`, `DECOMMISSIONED`.

Estos campos no contienen secretos ni rutas que permitan ejecutar Docker.

## Contratos y API

Se añadirán contratos Pydantic estrictos con `extra="forbid"`:

- emisión de clave: expiración opcional acotada;
- respuesta de emisión: identificador, tenant, expiración y clave plana de
  revelación única;
- registro de instalación: clave, proyecto Compose, URLs y versión;
- respuesta de instalación sin la clave;
- consulta administrativa de instalación.

Endpoints:

```text
POST /v1/tenants/{tenant_id}/activation-key
POST /v1/tenant-installations/register
GET  /v1/tenants/{tenant_id}/installation
```

La emisión exige permiso de plataforma y `Idempotency-Key`. El registro usa la
clave en el cuerpo protegido por TLS, no requiere actor de plataforma y no
devuelve información que permita enumerar tenants cuando la clave es inválida.
Todas las operaciones generan auditoría; la clave nunca aparece en logs,
auditoría ni respuestas de error.

## Límites de módulo

- `domain/installations`: estados, entidad y errores sin dependencias web ni
  SQLAlchemy.
- `application/installations`: emisión, redención y consultas; autorización
  solo para acciones de plataforma.
- `contracts`: validación de borde HTTP.
- `infrastructure/database`: modelos, migración, repositorios y bloqueo de
  fila para redención.
- `api`: transporte HTTP y mapeo uniforme de errores.

La entidad `Tenant` seguirá siendo la autoridad de su ciclo de vida. El estado
de instalación no sustituye ni duplica la FSM del tenant.

## Pruebas y criterios de aceptación

- La clave emitida se puede usar una vez y no se almacena en claro.
- Una clave expirada, revocada, redimida o inválida se rechaza sin crear
  instalación.
- Dos registros concurrentes con la misma clave producen como máximo una
  instalación.
- Un tenant no puede tener dos instalaciones registradas.
- La consulta administrativa nunca devuelve secretos.
- La emisión y redención son idempotentes en sus respectivos scopes.
- La migración limpia y repetida pasa con PostgreSQL 18.
- Ruff, Pyright estricto y pytest pasan.

## Fuera de alcance

Revocación administrativa, rotación de credenciales del runtime, health polling
automático, provisioning Docker, Telegram, frontend y sincronización de
secretos quedan para etapas posteriores.
