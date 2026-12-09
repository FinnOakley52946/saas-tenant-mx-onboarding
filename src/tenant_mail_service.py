from __future__ import annotations

from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field

from .infrai_mail import MailExchange


class AccountState(StrEnum):
    PENDING = "pending"
    READY = "ready"
    ACTIVE = "active"
    SUSPENDED = "suspended"


class MxInput(BaseModel):
    host: str = Field(min_length=1)
    priority: int = Field(ge=0, le=65535)


class TenantOnboardingRequest(BaseModel):
    tenant_id: str = Field(min_length=1)
    domain: str = Field(min_length=3)
    exchanges: list[MxInput] = Field(min_length=1)


class AdminStateRequest(BaseModel):
    state: AccountState


class TenantMailStatus(BaseModel):
    tenant_id: str
    domain: str
    zone_id: str
    mx_records: int
    sending_domain_configured: bool
    state: AccountState


class MailProvider(Protocol):
    def find_or_add_zone(self, domain: str, account_id: str) -> str:
        raise AssertionError

    def upsert_mx(self, zone_id: str, domain: str, mx: MailExchange) -> None:
        raise AssertionError

    def list_records(self, zone_id: str) -> list[dict[str, Any]]:
        raise AssertionError

    def list_sending_domains(self) -> list[dict[str, Any]]:
        raise AssertionError


class TenantMailService:
    def __init__(self, provider: MailProvider) -> None:
        self.provider = provider
        self._tenants: dict[str, TenantMailStatus] = {}

    def onboard(self, request: TenantOnboardingRequest) -> TenantMailStatus:
        zone_id = self.provider.find_or_add_zone(request.domain, request.tenant_id)
        for exchange in sorted(request.exchanges, key=lambda item: item.priority):
            self.provider.upsert_mx(
                zone_id,
                request.domain,
                MailExchange(content=exchange.host, priority=exchange.priority),
            )

        mx_records = [
            record
            for record in self.provider.list_records(zone_id)
            if record.get("record_type") == "MX"
        ]
        sending_domains = self.provider.list_sending_domains()
        configured = any(item.get("domain") == request.domain for item in sending_domains)
        state = AccountState.READY if mx_records and configured else AccountState.PENDING
        status = TenantMailStatus(
            tenant_id=request.tenant_id,
            domain=request.domain,
            zone_id=zone_id,
            mx_records=len(mx_records),
            sending_domain_configured=configured,
            state=state,
        )
        self._tenants[request.tenant_id] = status
        return status

    def set_state(self, tenant_id: str, requested: AccountState) -> TenantMailStatus:
        current = self._tenants[tenant_id]
        mail_is_ready = current.mx_records > 0 and current.sending_domain_configured
        if requested == AccountState.ACTIVE and not mail_is_ready:
            raise ValueError("tenant mail must be ready before activation")
        updated = current.model_copy(update={"state": requested})
        self._tenants[tenant_id] = updated
        return updated
