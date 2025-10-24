"""Abstractions around Zoom REST API for meeting orchestration."""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests

from .config import ZoomConfig


class ZoomAPIError(RuntimeError):
    """Raised when the Zoom API responds with an error."""


@dataclass
class OAuthToken:
    access_token: str
    expires_at: float

    @property
    def is_expired(self) -> bool:
        return time.time() >= self.expires_at - 30  # Refresh slightly early.


class ZoomClient:
    """A thin client for interacting with the Zoom REST API."""

    def __init__(self, config: ZoomConfig) -> None:
        self._config = config
        self._token: Optional[OAuthToken] = None

    def _encode_credentials(self) -> str:
        credentials = f"{self._config.client_id}:{self._config.client_secret}"
        return base64.b64encode(credentials.encode("utf-8")).decode("utf-8")

    def _ensure_token(self) -> str:
        if self._token and not self._token.is_expired:
            return self._token.access_token
        token = self._request_token()
        self._token = token
        return token.access_token

    def _request_token(self) -> OAuthToken:
        headers = {
            "Authorization": f"Basic {self._encode_credentials()}",
        }
        params = {
            "grant_type": "account_credentials",
            "account_id": self._config.account_id,
        }
        response = requests.post(self._config.oauth_url, headers=headers, params=params, timeout=30)
        if response.status_code != 200:
            raise ZoomAPIError(f"Failed to obtain OAuth token: {response.status_code} {response.text}")
        payload = response.json()
        return OAuthToken(
            access_token=payload["access_token"],
            expires_at=time.time() + payload.get("expires_in", 3600),
        )

    def _request(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        token = self._ensure_token()
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {token}"
        headers["Content-Type"] = "application/json"
        response = requests.request(
            method=method,
            url=f"{self._config.base_url}{path}",
            headers=headers,
            timeout=30,
            **kwargs,
        )
        if response.status_code >= 400:
            raise ZoomAPIError(
                f"{method} {path} failed: {response.status_code} {response.text}",
            )
        if response.content:
            return response.json()
        return {}

    def create_meeting(
        self,
        topic: str,
        start_time: str,
        duration_minutes: int,
        agenda: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a Zoom meeting for the configured user."""
        payload: Dict[str, Any] = {
            "topic": topic,
            "type": 2,  # Scheduled meeting
            "start_time": start_time,
            "duration": duration_minutes,
            "agenda": agenda or "",
            "settings": settings
            or {
                "join_before_host": False,
                "waiting_room": True,
                "audio": "voip",
                "auto_recording": "cloud",
            },
        }
        return self._request("POST", f"/users/{self._config.user_id}/meetings", json=payload)

    def get_meeting(self, meeting_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/meetings/{meeting_id}")

    def list_meetings(self, page_size: int = 10) -> Dict[str, Any]:
        return self._request("GET", f"/users/{self._config.user_id}/meetings", params={"page_size": page_size})
