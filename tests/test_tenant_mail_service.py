from typing import Any

import pytest

from src.infrai_mail import MailExchange
from src.tenant_mail_service import (
    AccountState,
    MxInput,
    TenantMailService,
    TenantOnboardingRequest,
)


class FakeProvider:
    def __init__(self, sending_domains: list[dict[str, Any]]) -> None:
        self.sending_domains = sending_domains
        self.written: list[MailExchange] = []

    def find_or_add_zone(self, domain: str, account_id: str) -> str:
        return "zone_123"

    def upsert_mx(self, zone_id: str, domain: str, mx: MailExchange) -> None:
        self.written.append(mx)

    def list_records(self, zone_id: str) -> list[dict[str, Any]]:
        return [
            {"record_type": "MX", "priority": item.priority, "content": item.content}
            for item in self.written
        ]

    def list_sending_domains(self) -> list[dict[str, Any]]:
        return self.sending_domains


def request() -> TenantOnboardingRequest:
    return TenantOnboardingRequest(
        tenant_id="acme",
        domain="mail.acme.test",
        exchanges=[
            MxInput(host="mx-backup.test", priority=20),
            MxInput(host="mx-primary.test", priority=10),
        ],
    )


def test_ready_requires_mx_and_configured_sending_domain() -> None:
    provider = FakeProvider([{"domain": "mail.acme.test"}])
    service = TenantMailService(provider)

    status = service.onboard(request())

    assert status.state == AccountState.READY
    assert status.sending_domain_configured is True
    assert [item.priority for item in provider.written] == [10, 20]
    assert service.set_state("acme", AccountState.ACTIVE).state == AccountState.ACTIVE
    assert service.set_state("acme", AccountState.SUSPENDED).state == AccountState.SUSPENDED
    assert service.set_state("acme", AccountState.ACTIVE).state == AccountState.ACTIVE


def test_admin_cannot_activate_pending_mail() -> None:
    service = TenantMailService(FakeProvider([]))
    status = service.onboard(request())

    assert status.state == AccountState.PENDING
    with pytest.raises(ValueError, match="ready before activation"):
        service.set_state("acme", AccountState.ACTIVE)
