"""Configuration helpers for the Zoom assistant."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional


class ConfigError(RuntimeError):
    """Raised when required configuration is missing."""


def _get_env(name: str, required: bool = True, default: Optional[str] = None) -> Optional[str]:
    value = os.environ.get(name, default)
    if required and not value:
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


@dataclass(frozen=True)
class ZoomConfig:
    account_id: str
    client_id: str
    client_secret: str
    user_id: str
    base_url: str = "https://api.zoom.us/v2"
    oauth_url: str = "https://zoom.us/oauth/token"


@dataclass(frozen=True)
class EmailConfig:
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    from_address: str
    use_tls: bool = True


@dataclass(frozen=True)
class WebAuthConfig:
    username: str
    password: str
    tenant_slug: str = "default"


def load_zoom_config() -> ZoomConfig:
    """Load the Zoom configuration settings from environment variables."""
    return ZoomConfig(
        account_id=_get_env("ZOOM_ACCOUNT_ID"),
        client_id=_get_env("ZOOM_CLIENT_ID"),
        client_secret=_get_env("ZOOM_CLIENT_SECRET"),
        user_id=_get_env("ZOOM_USER_ID"),
        base_url=os.environ.get("ZOOM_BASE_URL", "https://api.zoom.us/v2"),
        oauth_url=os.environ.get("ZOOM_OAUTH_URL", "https://zoom.us/oauth/token"),
    )


def load_email_config(required: bool = False) -> Optional[EmailConfig]:
    """Load the email configuration if available, otherwise return None."""
    try:
        host = _get_env("SMTP_HOST", required=required)
        port = int(os.environ.get("SMTP_PORT", "587"))
        username = _get_env("SMTP_USERNAME", required=required)
        password = _get_env("SMTP_PASSWORD", required=required)
        from_address = _get_env("SMTP_FROM", required=required)
    except ConfigError:
        if required:
            raise
        return None

    if not host or not username or not password or not from_address:
        if required:
            raise ConfigError("Incomplete SMTP configuration.")
        return None

    return EmailConfig(
        smtp_host=host,
        smtp_port=port,
        smtp_username=username,
        smtp_password=password,
        from_address=from_address,
        use_tls=os.environ.get("SMTP_USE_TLS", "true").lower() not in {"0", "false", "no"},
    )


def load_web_auth_config(required: bool = True) -> Optional[WebAuthConfig]:
    """Load username/password used for protecting the web dashboard."""
    username = os.environ.get("WEB_USERNAME")
    password = os.environ.get("WEB_PASSWORD")
    if not username or not password:
        if required:
            raise ConfigError("WEB_USERNAME and WEB_PASSWORD must be set to run the web dashboard.")
        return None
    tenant_slug = os.environ.get("WEB_TENANT_SLUG", "default")
    return WebAuthConfig(username=username, password=password, tenant_slug=tenant_slug)
