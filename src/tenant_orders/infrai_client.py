from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx


@dataclass(slots=True)
class InfraiError(Exception):
    code: str
    detail: dict[str, Any]
    status_code: int

    def __str__(self) -> str:
        return f"{self.code} (HTTP {self.status_code})"


class InfraiClient:
    """Small REST client shared by DNS and storage operations."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.infrai.cc/v1",
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=15.0,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        for attempt in range(4):
            response = self._client.request(method=method, url=path, json=json, params=params)
            try:
                envelope = response.json()
            except ValueError:
                response.raise_for_status()
                raise RuntimeError("Infrai returned a non-JSON response")

            if response.status_code == 429 and attempt < 3:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 0.25 * (2**attempt)
                time.sleep(delay)
                continue

            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(
                    code=str(error["code"]),
                    detail=error,
                    status_code=response.status_code,
                )
            if response.status_code >= 500:
                response.raise_for_status()
            return envelope.get("data") or {}

        raise RuntimeError("Infrai rate-limit retry budget exhausted")

    def add_domain(self, domain: str, request_id: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/dns/domain/add",
            json={"domain": domain, "metadata": {"request_id": request_id}},
        )

    def upsert_cname(
        self, zone_id: str, name: str, content: str, request_id: str
    ) -> dict[str, Any]:
        return self._request(
            "PUT",
            "/dns/record/upsert",
            json={
                "zone_id": zone_id,
                "record_type": "CNAME",
                "name": name,
                "content": content,
                "ttl": 300,
                "metadata": {"request_id": request_id},
            },
        )

    def create_bucket(self, name: str) -> dict[str, Any]:
        return self._request("POST", "/storage/bucket/create", json={"name": name})

    def presign_receipt_upload(
        self, bucket: str, key: str, request_id: str
    ) -> dict[str, Any]:
        safe_bucket = quote(bucket, safe="")
        safe_key = quote(key, safe="")
        return self._request(
            "POST",
            f"/storage/object/presign/{safe_bucket}/{safe_key}",
            json={
                "op": "put",
                "expires_seconds": 900,
                "content_type": "application/pdf",
                "max_bytes": 2_000_000,
                "idempotency_key": request_id,
            },
        )
