"""HTTP client for india.gov.in contact-directory GraphQL API."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

API_URL = "https://www.india.gov.in/directory/contact-directory/api"
ROBOTS_CRAWL_DELAY_SECONDS = 10.0  # https://www.india.gov.in/robots.txt
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

ORG_TYPES = {
    "E002": "ministry",
    "E003": "department",
    "E053": "independent_department",
}


class IndiaGovtAPIError(RuntimeError):
    pass


class IndiaGovtAPI:
    def __init__(
        self,
        *,
        delay_seconds: float = ROBOTS_CRAWL_DELAY_SECONDS,
        max_retries: int = 3,
    ) -> None:
        self.delay_seconds = max(0.0, delay_seconds)
        self.max_retries = max(1, max_retries)
        self._last_request_at = 0.0

    def _throttle(self) -> None:
        if self.delay_seconds <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

    def post(self, dataval: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps({"dataval": dataval}).encode("utf-8")
        headers = {
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            req = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=90) as resp:
                    self._last_request_at = time.monotonic()
                    payload = json.loads(resp.read().decode("utf-8"))
                if "resultdata" not in payload:
                    raise IndiaGovtAPIError(f"Unexpected response keys: {list(payload.keys())}")
                errors = payload["resultdata"].get("errors")
                if errors:
                    raise IndiaGovtAPIError(str(errors[0].get("message", errors)))
                return payload
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(min(2.0 * attempt, 8.0))
                    continue
                raise IndiaGovtAPIError(str(exc)) from exc
        raise IndiaGovtAPIError(str(last_error or "request failed"))

    def fetch_organizations(self, category: str = "ug") -> list[dict[str, Any]]:
        orgs: list[dict[str, Any]] = []
        # For state category, only E003 is valid
        org_types = ["E003"] if category == "sg" else list(ORG_TYPES.keys())
        for org_type in org_types:
            page = 1
            page_size = 200
            while True:
                payload = self.post(
                    {
                        "clientvalue": "client1",
                        "mustvalue": [
                            {"fieldName": "category", "fieldValue": category},
                            {"fieldName": "organization_type", "fieldValue": org_type},
                        ],
                        "shouldvalue": [],
                        "from": "A",
                        "to": "Z",
                        "pageno": page,
                        "pageSize": page_size,
                        "querytype": "GetMinstriesAndDepartment",
                    }
                )
                data = payload["resultdata"]["data"]["getCentralMinAndDept"]
                results = data.get("results") or []
                for item in results:
                    orgs.append(
                        {
                            "title": item.get("title") or "",
                            "organization_type": item.get("organization_type") or org_type,
                            "npi_sanitized_id": item.get("npi_sanitized_id") or "",
                            "npi_alias": item.get("npiAlias") or "",
                        }
                    )
                total = int(data.get("total") or 0)
                if not results or len(orgs) >= total or len(results) < page_size:
                    break
                page += 1
        return [o for o in orgs if o["npi_sanitized_id"] and o["npi_alias"]]

    def fetch_central_organizations(self) -> list[dict[str, Any]]:
        """Deprecated: use fetch_organizations('ug') instead."""
        return self.fetch_organizations("ug")

    def fetch_organization_detail(self, npi_alias: str, category: str = "ug") -> dict[str, Any] | None:
        payload = self.post(
            {
                "clientvalue": "client2",
                "mustvalue": npi_alias,
                "shouldvalue": category,
                "querytype": "Central_Contact_Directory_Filter_ById",
            }
        )
        data = payload["resultdata"]["data"]
        if not data:
            return None
        results = data["getIgodWebDirectoryByFilters"]["results"]
        return results[0] if results else None
