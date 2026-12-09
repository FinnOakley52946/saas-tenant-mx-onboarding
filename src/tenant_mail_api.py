from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from .infrai_mail import InfraiError, InfraiMailClient
from .tenant_mail_service import (
    AdminStateRequest,
    TenantMailService,
    TenantMailStatus,
    TenantOnboardingRequest,
)


def create_app() -> FastAPI:
    api_key = os.environ.get("INFRAI_API_KEY")
    if not api_key:
        raise RuntimeError("Set INFRAI_API_KEY before starting the service")
    client = InfraiMailClient(api_key)
    service = TenantMailService(client)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        client.close()

    app = FastAPI(title="Tenant mail control", lifespan=lifespan)

    @app.exception_handler(InfraiError)
    async def infrai_error_handler(_, exc: InfraiError) -> JSONResponse:
        status = exc.status_code if 400 <= exc.status_code < 500 else 502
        return JSONResponse(
            status_code=status,
            content={"error": {"code": exc.code, "message": str(exc)}},
        )

    @app.post("/tenants/mail/onboard", response_model=TenantMailStatus)
    def onboard(request: TenantOnboardingRequest) -> TenantMailStatus:
        return service.onboard(request)

    @app.patch("/admin/tenants/{tenant_id}/state", response_model=TenantMailStatus)
    def change_state(tenant_id: str, request: AdminStateRequest) -> TenantMailStatus:
        try:
            return service.set_state(tenant_id, request.state)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="tenant not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return app


app = create_app()
