from __future__ import annotations

import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.infrai_mail import InfraiMailClient
from src.tenant_mail_service import MxInput, TenantMailService, TenantOnboardingRequest


def main() -> None:
    api_key = os.environ.get("INFRAI_API_KEY")
    if not api_key:
        raise SystemExit("Set INFRAI_API_KEY before running this script")
    client = InfraiMailClient(api_key)
    try:
        result = TenantMailService(client).onboard(
            TenantOnboardingRequest(
                tenant_id="acme",
                domain="mail.example.com",
                exchanges=[
                    MxInput(host="mx1.provider.example", priority=10),
                    MxInput(host="mx2.provider.example", priority=20),
                ],
            )
        )
        print(json.dumps(result.model_dump(mode="json"), indent=2))
    finally:
        client.close()


if __name__ == "__main__":
    main()
