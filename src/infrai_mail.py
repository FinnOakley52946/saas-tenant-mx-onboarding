from __future__ import annotations

import json
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any, Callable
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, details: dict[str, Any], status_code: int) -> None:
        super().__init__(details.get("message", code))
        self.code = code
        self.details = details
        self.status_code = status_code


@dataclass(frozen=True)
class MailExchange:
    content: str
    priority: int


class InfraiMailClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.infrai.cc/v1",
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._base_url = base_url.rstrip("/") + "/"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._sleep = sleep

    def close(self) -> None:
        return None

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        url = self._base_url + path
        if params:
            url += "?" + urlencode(params)
        headers = dict(self._headers)
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")

        for attempt in range(4):
            request = Request(url, data=body, headers=headers, method=method)
            try:
                response = urlopen(request, timeout=20.0)
            except HTTPError as exc:
                response = exc
            status = response.status
            raw = response.read()
            try:
                envelope = json.loads(raw)
            except (ValueError, TypeError) as exc:
                raise RuntimeError(f"Infrai returned HTTP {status} without an envelope") from exc

            if status == 429 and attempt < 3:
                self._sleep(self._retry_delay(response, attempt))
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(
                    str(error.get("code", "INFRAI_REQUEST_REJECTED")),
                    error,
                    status,
                )
            if status >= 400:
                raise RuntimeError(f"Infrai returned HTTP {status}")
            return envelope.get("data")
        raise RuntimeError("Retry loop ended without a response")

    @staticmethod
    def _retry_delay(response: Any, attempt: int) -> float:
        value = response.headers.get("Retry-After")
        if value:
            try:
                return max(0.0, float(value))
            except ValueError:
                return max(0.0, (parsedate_to_datetime(value) - parsedate_to_datetime(response.headers["Date"])).total_seconds())
        return float(2**attempt)

    def find_or_add_zone(self, domain: str, account_id: str) -> str:
        try:
            data = self._request(
                "GET", "dns/domain/get", params={"domain": domain}
            )
        except InfraiError as exc:
            if exc.status_code != 404:
                raise
            data = self._request(
                "POST",
                "dns/domain/add",
                payload={"domain": domain, "account_id": account_id},
                idempotency_key=f"zone:{account_id}:{domain}",
            )
        return str(data["zone_id"])

    def upsert_mx(self, zone_id: str, domain: str, mx: MailExchange) -> None:
        body = {
            "zone_id": zone_id,
            "record_type": "MX",
            "name": domain,
            "content": mx.content,
            "priority": mx.priority,
            "ttl": 3600,
        }
        self._request(
            "PUT",
            "dns/record/upsert",
            payload=body,
            idempotency_key=f"mx:{zone_id}:{mx.priority}:{mx.content}",
        )

    def list_records(self, zone_id: str) -> list[dict[str, Any]]:
        data = self._request("GET", "dns/record/list", params={"zone_id": zone_id})
        return list(data.get("records", data) if isinstance(data, dict) else data)

    def list_sending_domains(self) -> list[dict[str, Any]]:
        data = self._request("GET", "email/domain/list")
        return list(data.get("domains", data) if isinstance(data, dict) else data)
