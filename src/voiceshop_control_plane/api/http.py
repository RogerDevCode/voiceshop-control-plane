"""HTTP API for the VoiceShop control plane."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from voiceshop_control_plane.api.dependencies import (
    get_installation_service,
    get_platform_actor,
    get_service,
)
from voiceshop_control_plane.application.authorization import PlatformActor
from voiceshop_control_plane.application.errors import ApplicationError
from voiceshop_control_plane.application.installations.services import (
    ActivationKeyResult,
    InstallationApplicationService,
)
from voiceshop_control_plane.application.results import TenantCommandResult
from voiceshop_control_plane.application.tenants.commands import (
    CommandMetadata,
    CreateTenantCommand,
    TenantTransitionCommand,
)
from voiceshop_control_plane.application.tenants.services import TenantApplicationService
from voiceshop_control_plane.config import Settings
from voiceshop_control_plane.contracts.http import (
    ActivationKeyResponse,
    AuditRecordResponse,
    CommandResultResponse,
    CreateTenantRequest,
    HealthResponse,
    InstallationResponse,
    IssueActivationKeyRequest,
    RegisterInstallationRequest,
    TenantTransitionRequest,
)
from voiceshop_control_plane.contracts.tenants import ErrorDetail, ErrorResponse, TenantResponse
from voiceshop_control_plane.domain.installations.entity import TenantInstallation
from voiceshop_control_plane.domain.ports.audit import AuditRecord
from voiceshop_control_plane.domain.shared.ids import IdempotencyKey, TenantId, TenantSlug
from voiceshop_control_plane.domain.tenants.entity import Tenant
from voiceshop_control_plane.domain.tenants.states import TenantState
from voiceshop_control_plane.infrastructure.database.session import (
    create_engine,
    create_session_factory,
)
from voiceshop_control_plane.infrastructure.database.uow import SqlAlchemyUnitOfWork

HEALTH_STATUS = "ok"
router = APIRouter()


def _request_id(value: UUID | None) -> UUID:
    return value or uuid4()


def _tenant_response(tenant: Tenant) -> TenantResponse:
    return TenantResponse(
        tenant_id=tenant.tenant_id.value,
        name=tenant.name,
        slug=tenant.slug.value,
        state=tenant.state,
        version=tenant.version,
        created_at=tenant.created_at,
        updated_at=tenant.updated_at,
    )


def _command_response(result: TenantCommandResult) -> CommandResultResponse:
    error = None
    if result.error is not None:
        error = {
            "code": result.error.code,
            "message": result.error.message,
            "retryable": result.error.retryable,
        }
    return CommandResultResponse(
        command_id=result.command_id,
        status=result.status.value,
        aggregate_id=result.aggregate_id,
        aggregate_version=result.aggregate_version,
        event_ids=result.event_ids,
        error=error,
    )


def _audit_response(record: AuditRecord) -> AuditRecordResponse:
    return AuditRecordResponse(
        event_id=record.event_id,
        tenant_id=record.tenant_id,
        action=record.action,
        actor_id=record.actor_id,
        request_id=record.request_id,
        correlation_id=record.correlation_id,
        payload_hash=record.payload_hash,
        occurred_at=record.occurred_at,
    )


def _activation_key_response(result: ActivationKeyResult) -> ActivationKeyResponse:
    return ActivationKeyResponse(
        key_id=result.key_id,
        tenant_id=result.tenant_id,
        expires_at=result.expires_at,
        activation_key=result.key,
    )


def _installation_response(installation: TenantInstallation) -> InstallationResponse:
    typed = installation
    return InstallationResponse(
        installation_id=typed.installation_id,
        tenant_id=typed.tenant_id,
        compose_project=typed.compose_project,
        api_base_url=typed.api_base_url,
        webhook_base_url=typed.webhook_base_url,
        runtime_version=typed.runtime_version,
        status=typed.status.value,
        registered_at=typed.registered_at,
        last_health_at=typed.last_health_at,
        created_at=typed.created_at,
        updated_at=typed.updated_at,
    )


def _status_for_result(result: TenantCommandResult) -> int:
    if result.error is None:
        return 200
    if result.error.code == "AUTHORIZATION_DENIED":
        return 403
    if result.error.code == "TENANT_NOT_FOUND":
        return 404
    if result.error.code in {
        "TENANT_ALREADY_EXISTS",
        "TENANT_IDEMPOTENCY_CONFLICT",
        "TENANT_VERSION_CONFLICT",
    }:
        return 409
    return 422


def _metadata(
    actor: PlatformActor,
    idempotency_key: str,
    request_id: UUID | None,
    expected_version: int | None = None,
) -> CommandMetadata:
    return CommandMetadata.create(
        actor_id=actor.actor_id,
        idempotency_key=IdempotencyKey(idempotency_key),
        request_id=_request_id(request_id),
        occurred_at=datetime.now(UTC),
        expected_version=expected_version,
    )


async def live_health() -> HealthResponse:
    """Report that the process is alive."""

    return HealthResponse(status=HEALTH_STATUS)


async def ready_health(request: Request) -> HealthResponse:
    """Report process and database readiness."""

    engine = cast(AsyncEngine | None, request.app.state.database_engine)
    if engine is None:
        return HealthResponse(status=HEALTH_STATUS, database="injected")
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Database is not ready") from error
    return HealthResponse(status=HEALTH_STATUS, database="ok")


async def create_tenant(
    payload: CreateTenantRequest,
    actor: PlatformActor = Depends(get_platform_actor),
    service: TenantApplicationService = Depends(get_service),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    request_id: UUID | None = Header(default=None, alias="X-Request-ID"),
) -> JSONResponse:
    """Register a tenant and return its command result."""

    command = CreateTenantCommand(
        metadata=_metadata(actor, idempotency_key, request_id),
        name=payload.name,
        slug=TenantSlug(payload.slug),
    )
    result = await service.create_tenant(actor, command)
    return JSONResponse(
        status_code=_status_for_result(result),
        content=_command_response(result).model_dump(mode="json"),
    )


async def get_tenant(
    tenant_id: UUID,
    actor: PlatformActor = Depends(get_platform_actor),
    service: TenantApplicationService = Depends(get_service),
) -> TenantResponse:
    """Return one tenant profile."""

    tenant = await service.get_tenant(actor, TenantId(tenant_id))
    return _tenant_response(tenant)


async def transition_tenant(
    tenant_id: UUID,
    target_state: TenantState,
    payload: TenantTransitionRequest,
    actor: PlatformActor,
    service: TenantApplicationService,
    idempotency_key: str,
    request_id: UUID | None,
) -> JSONResponse:
    """Execute one lifecycle transition selected by the route."""

    command = TenantTransitionCommand(
        metadata=_metadata(actor, idempotency_key, request_id, payload.expected_version),
        tenant_id=TenantId(tenant_id),
        target_state=target_state,
        reason=payload.reason,
    )
    result = await service.transition_tenant(actor, command)
    return JSONResponse(
        status_code=_status_for_result(result),
        content=_command_response(result).model_dump(mode="json"),
    )


async def activate_tenant(
    tenant_id: UUID,
    payload: TenantTransitionRequest,
    actor: PlatformActor = Depends(get_platform_actor),
    service: TenantApplicationService = Depends(get_service),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    request_id: UUID | None = Header(default=None, alias="X-Request-ID"),
) -> JSONResponse:
    """Start the activation state machine at VALIDATING."""

    return await transition_tenant(
        tenant_id,
        TenantState.VALIDATING,
        payload,
        actor,
        service,
        idempotency_key,
        request_id,
    )


async def suspend_tenant(
    tenant_id: UUID,
    payload: TenantTransitionRequest,
    actor: PlatformActor = Depends(get_platform_actor),
    service: TenantApplicationService = Depends(get_service),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    request_id: UUID | None = Header(default=None, alias="X-Request-ID"),
) -> JSONResponse:
    """Start tenant suspension at SUSPENDING."""

    return await transition_tenant(
        tenant_id,
        TenantState.SUSPENDING,
        payload,
        actor,
        service,
        idempotency_key,
        request_id,
    )


async def reactivate_tenant(
    tenant_id: UUID,
    payload: TenantTransitionRequest,
    actor: PlatformActor = Depends(get_platform_actor),
    service: TenantApplicationService = Depends(get_service),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    request_id: UUID | None = Header(default=None, alias="X-Request-ID"),
) -> JSONResponse:
    """Start tenant reactivation at REACTIVATING."""

    return await transition_tenant(
        tenant_id,
        TenantState.REACTIVATING,
        payload,
        actor,
        service,
        idempotency_key,
        request_id,
    )


async def decommission_tenant(
    tenant_id: UUID,
    payload: TenantTransitionRequest,
    actor: PlatformActor = Depends(get_platform_actor),
    service: TenantApplicationService = Depends(get_service),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    request_id: UUID | None = Header(default=None, alias="X-Request-ID"),
) -> JSONResponse:
    """Start logical tenant retirement at TERMINATING."""

    return await transition_tenant(
        tenant_id,
        TenantState.TERMINATING,
        payload,
        actor,
        service,
        idempotency_key,
        request_id,
    )


async def list_tenant_audit(
    tenant_id: UUID,
    actor: PlatformActor = Depends(get_platform_actor),
    service: TenantApplicationService = Depends(get_service),
) -> list[AuditRecordResponse]:
    """Return audit evidence for one tenant."""

    records = await service.list_audit(actor, TenantId(tenant_id))
    return [_audit_response(record) for record in records]


async def issue_activation_key(
    tenant_id: UUID,
    payload: IssueActivationKeyRequest,
    actor: PlatformActor = Depends(get_platform_actor),
    service: InstallationApplicationService = Depends(get_installation_service),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    request_id: UUID | None = Header(default=None, alias="X-Request-ID"),
) -> ActivationKeyResponse:
    """Issue a one-time activation key without persisting plaintext."""

    result = await service.issue_key(
        actor,
        tenant_id,
        _metadata(actor, idempotency_key, request_id),
        payload.expires_at,
    )
    return _activation_key_response(result)


async def register_installation(
    payload: RegisterInstallationRequest,
    service: InstallationApplicationService = Depends(get_installation_service),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    request_id: UUID | None = Header(default=None, alias="X-Request-ID"),
) -> InstallationResponse:
    """Redeem a bootstrap key and register non-secret runtime metadata."""

    metadata = CommandMetadata.create(
        actor_id=UUID(int=0),
        idempotency_key=IdempotencyKey(idempotency_key),
        request_id=_request_id(request_id),
        occurred_at=datetime.now(UTC),
    )
    installation = await service.register(
        payload.activation_key.get_secret_value(),
        metadata,
        payload.compose_project,
        str(payload.api_base_url) if payload.api_base_url is not None else None,
        str(payload.webhook_base_url) if payload.webhook_base_url is not None else None,
        payload.runtime_version,
    )
    return _installation_response(installation)


async def get_tenant_installation(
    tenant_id: UUID,
    actor: PlatformActor = Depends(get_platform_actor),
    service: InstallationApplicationService = Depends(get_installation_service),
) -> InstallationResponse:
    """Return non-secret installation metadata to platform administrators."""

    installation = await service.get_installation(actor, tenant_id)
    return _installation_response(installation)


router.add_api_route("/health/live", live_health, methods=["GET"], response_model=HealthResponse)
router.add_api_route("/health/ready", ready_health, methods=["GET"], response_model=HealthResponse)
router.add_api_route("/v1/tenants", create_tenant, methods=["POST"])
router.add_api_route("/v1/tenants/{tenant_id}", get_tenant, methods=["GET"])
router.add_api_route("/v1/tenants/{tenant_id}/activate", activate_tenant, methods=["POST"])
router.add_api_route("/v1/tenants/{tenant_id}/suspend", suspend_tenant, methods=["POST"])
router.add_api_route("/v1/tenants/{tenant_id}/reactivate", reactivate_tenant, methods=["POST"])
router.add_api_route(
    "/v1/tenants/{tenant_id}/decommission",
    decommission_tenant,
    methods=["POST"],
)
router.add_api_route(
    "/v1/tenants/{tenant_id}/audit",
    list_tenant_audit,
    methods=["GET"],
)
router.add_api_route(
    "/v1/tenants/{tenant_id}/activation-key",
    issue_activation_key,
    methods=["POST"],
)
router.add_api_route(
    "/v1/tenant-installations/register",
    register_installation,
    methods=["POST"],
)
router.add_api_route(
    "/v1/tenants/{tenant_id}/installation",
    get_tenant_installation,
    methods=["GET"],
)


async def application_error_handler(request: Request, error: Exception) -> JSONResponse:
    """Render application failures using the public error contract."""

    application_error = cast(ApplicationError, error)
    response = ErrorResponse(
        request_id=_request_id(_request_id_from_header(request)),
        error=ErrorDetail(
            code=application_error.code,
            message=application_error.message,
            retryable=application_error.retryable,
        ),
    )
    return JSONResponse(
        status_code=_status_for_error(application_error),
        content=response.model_dump(mode="json"),
    )


def _request_id_from_header(request: Request) -> UUID | None:
    raw_request_id = request.headers.get("X-Request-ID")
    if raw_request_id is None:
        return None
    try:
        return UUID(raw_request_id)
    except ValueError:
        return None


def _status_for_error(error: ApplicationError) -> int:
    if error.code == "AUTHORIZATION_DENIED":
        return 403
    if error.code == "TENANT_NOT_FOUND":
        return 404
    if error.code in {
        "TENANT_ALREADY_EXISTS",
        "TENANT_IDEMPOTENCY_CONFLICT",
        "INSTALLATION_ALREADY_REGISTERED",
    }:
        return 409
    if error.code == "INSTALLATION_NOT_FOUND":
        return 404
    if error.code == "ACTIVATION_KEY_INVALID":
        return 401
    return 422


async def validation_error_handler(request: Request, error: Exception) -> JSONResponse:
    """Render request validation failures without exposing internals."""

    cast(RequestValidationError, error)
    response = ErrorResponse(
        request_id=_request_id(_request_id_from_header(request)),
        error=ErrorDetail(
            code="REQUEST_VALIDATION_FAILED",
            message="Request validation failed.",
            retryable=False,
        ),
    )
    return JSONResponse(status_code=422, content=response.model_dump(mode="json"))


async def http_error_handler(request: Request, error: Exception) -> JSONResponse:
    """Render authentication and infrastructure HTTP failures uniformly."""

    http_error = cast(HTTPException, error)
    response = ErrorResponse(
        request_id=_request_id(_request_id_from_header(request)),
        error=ErrorDetail(
            code="HTTP_ERROR",
            message=str(http_error.detail),
            retryable=False,
        ),
    )
    return JSONResponse(
        status_code=http_error.status_code,
        content=response.model_dump(mode="json"),
    )


def create_app(
    settings: Settings | None = None,
    service: TenantApplicationService | None = None,
    installation_service: InstallationApplicationService | None = None,
) -> FastAPI:
    """Create the HTTP application and its infrastructure lifecycle."""

    resolved_settings = settings or Settings()
    engine: AsyncEngine | None = None
    resolved_service = service
    resolved_installation_service = installation_service
    if resolved_service is None:
        engine = create_engine(resolved_settings.database_url)
        session_factory = create_session_factory(engine)
        resolved_service = TenantApplicationService(lambda: SqlAlchemyUnitOfWork(session_factory))
        resolved_installation_service = InstallationApplicationService(
            lambda: SqlAlchemyUnitOfWork(session_factory)
        )
    if resolved_installation_service is None:
        raise RuntimeError("Installation service must be provided with an injected tenant service")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        yield
        if engine is not None:
            await engine.dispose()

    application = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.tenant_service = resolved_service
    application.state.installation_service = resolved_installation_service
    application.state.database_engine = engine
    application.include_router(router)
    application.add_exception_handler(ApplicationError, application_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.add_exception_handler(HTTPException, http_error_handler)
    return application
