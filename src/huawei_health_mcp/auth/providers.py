"""Credential sources for Huawei Training Camp authentication."""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import replace
from typing import TYPE_CHECKING

from .browser_session import (
    capture_from_context,
    profile_path,
    recovery_url,
    restore_browser_cookies,
)
from .credential_store import CredentialStore, StoredCredentials

if TYPE_CHECKING:
    from playwright.async_api import Cookie

_LOGGER = logging.getLogger(__name__)

_ENV_TO_HEADER = {
    "HTC_AUTHORIZATION": "Authorization",
    "HTC_CLIENT_ID": "x-client-id",
    "HTC_VERSION": "x-version",
    "HTC_COOKIE": "Cookie",
}


class EnvironmentProvider:
    """Backward-compatible environment-variable credential source."""

    def get_headers(self) -> dict[str, str]:
        return {
            header: value
            for env_name, header in _ENV_TO_HEADER.items()
            if (value := os.environ.get(env_name))
        }


class BrowserSessionProvider:
    """Refresh credentials from a normal successful Training Camp browser call."""

    def __init__(self, store: CredentialStore, *, timeout_seconds: float = 120.0):
        self.store = store
        self.timeout_seconds = timeout_seconds

    def refresh(self, start_url: str | None) -> StoredCredentials | None:
        """Reopen the isolated Edge profile and recover missing Huawei cookies."""
        stored = self.store.load()
        cookies = stored.browser_cookies if stored else ()
        return asyncio.run(self._capture(recovery_url(start_url), cookies))

    async def _capture(self, start_url: str, cookies: tuple[Cookie, ...]) -> StoredCredentials | None:
        from playwright.async_api import async_playwright

        profile = profile_path()
        profile.mkdir(parents=True, exist_ok=True)
        async with async_playwright() as playwright:
            context = await playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile), headless=False, channel="msedge"
            )
            try:
                restored = await restore_browser_cookies(context, cookies)
                _LOGGER.info("Training Camp recovery checked %d saved cookies and restored %d", len(cookies), restored)
                captured = await capture_from_context(
                    context,
                    timeout_seconds=self.timeout_seconds,
                    start_url=start_url,
                )
                _LOGGER.info("Training Camp recovery captured a successful activity request")
                return replace(captured, page_url=captured.page_url or start_url)
            except asyncio.TimeoutError:
                _LOGGER.info("Training Camp recovery timed out waiting for a successful activity request")
                return None
            finally:
                await context.close()
