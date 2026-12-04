"""Capture and restore credentials in the dedicated Training Camp Edge profile."""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from .credential_store import StoredCredentials

if TYPE_CHECKING:
    from playwright.async_api import BrowserContext, Cookie, Page

_CAMP_HOST = "health.cloud.huawei.com"
_CAMP_PAGE = f"https://{_CAMP_HOST}/TrainingCamp"
TRAINING_CAMP_URL = f"{_CAMP_PAGE}#/dashboard"
_TARGET_HOST = "hihealthbase-drcn.things.dbankcloud.cn"
_TARGET_PATH = "/healthrunninggroup/v1/activityRecord:query"
_COOKIE_URLS = [_CAMP_PAGE, f"https://{_TARGET_HOST}{_TARGET_PATH}"]
_REQUIRED_HEADERS = {"authorization", "x-client-id"}
_CAPTURED_HEADERS = _REQUIRED_HEADERS | {"cookie", "x-version"}


def is_target_request(url: str) -> bool:
    """Return whether a URL is the exact known training activity endpoint."""
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname == _TARGET_HOST
            and parsed.port in (None, 443)
            and parsed.username is None
            and parsed.password is None
            and parsed.path == _TARGET_PATH
        )
    except (TypeError, ValueError):
        return False


def has_required_header_names(header_names: object) -> bool:
    """Check header names only; callers must never log header values."""
    try:
        names = {str(name).lower() for name in header_names}  # type: ignore[union-attr]
    except TypeError:
        return False
    return _REQUIRED_HEADERS <= names


def extract_auth_headers(headers: dict[str, str]) -> dict[str, str] | None:
    """Copy only connector-supported authentication headers from a request."""
    normalized = {str(key).lower(): str(value) for key, value in headers.items()}
    if not _REQUIRED_HEADERS <= normalized.keys():
        return None
    if not normalized.get("authorization") or not normalized.get("x-client-id"):
        return None
    mapping = {"authorization": "Authorization", "x-client-id": "x-client-id",
               "x-version": "x-version", "cookie": "Cookie"}
    return {mapping[name]: normalized[name] for name in _CAPTURED_HEADERS if normalized.get(name)}


def safe_page_url(url: str) -> str | None:
    """Keep only an HTTPS page origin/path; discard query and fragment data."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return None
        host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
        port = f":{parsed.port}" if parsed.port else ""
        return f"https://{host}{port}{parsed.path or '/'}"
    except (TypeError, ValueError):
        return None


def profile_path() -> Path:
    """Return the dedicated, user-local Edge profile directory."""
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise RuntimeError("LOCALAPPDATA is unavailable; browser recovery is Windows-only.")
    return Path(base) / "HuaweiTrainingCampMCP" / "browser-profile"


def recovery_url(page_url: str | None) -> str:
    if page_url:
        safe_url = safe_page_url(page_url)
        if safe_url and safe_url.startswith(f"{_CAMP_PAGE}/"):
            return safe_url
    return TRAINING_CAMP_URL


def _cookie_key(cookie: Cookie) -> tuple[str, str, str, str | None]:
    return cookie["name"], cookie["domain"], cookie["path"], cookie.get("partitionKey")


def _in_scope(cookie: Cookie) -> bool:
    domain = cookie["domain"]
    return any(
        host == domain or (domain.startswith(".") and host.endswith(domain))
        for host in (_CAMP_HOST, _TARGET_HOST)
    )


async def restore_browser_cookies(context: BrowserContext, cookies: tuple[Cookie, ...]) -> int:
    """Restore missing cookies and prefer the current Edge profile on a conflict."""
    if not cookies:
        return 0
    existing = {_cookie_key(cookie) for cookie in await context.cookies(_COOKIE_URLS)}
    now = time.time()
    missing = [
        cookie for cookie in cookies
        if _in_scope(cookie)
        and (cookie["expires"] == -1 or cookie["expires"] > now)
        and _cookie_key(cookie) not in existing
    ]
    if missing:
        await context.add_cookies(missing)
    return len(missing)


async def _open_activity_records(page: Page, start_url: str, result: asyncio.Future) -> None:
    from playwright.async_api import Error as PlaywrightError

    try:
        await page.goto(start_url, wait_until="domcontentloaded", timeout=20_000)
        # If Huawei is showing a verification page, leave it to the user.
        base = safe_page_url(page.url)
        if not result.done() and base and (base == _CAMP_PAGE or base.startswith(f"{_CAMP_PAGE}/")):
            await page.get_by_text("运动记录", exact=True).first.click(timeout=8_000)
    except PlaywrightError:
        # The response listener stays active while the user navigates manually.
        pass


async def capture_from_context(
    context: BrowserContext, *, timeout_seconds: float, start_url: str | None = None
) -> StoredCredentials:
    """Collect a successful activity request and cookies scoped to its Huawei services."""
    page = context.pages[0] if context.pages else await context.new_page()
    loop = asyncio.get_running_loop()
    result = loop.create_future()
    pending: set[asyncio.Task] = set()

    async def inspect_response(response) -> None:
        if result.done() or response.status != 200 or not is_target_request(response.url):
            return
        try:
            request = response.request
            headers = await request.all_headers()
            auth_headers = extract_auth_headers(headers)
            if auth_headers and not result.done():
                try:
                    page_url = safe_page_url(request.frame.url)
                except Exception:
                    page_url = None
                result.set_result((auth_headers, page_url))
        except Exception:
            return

    def on_response(response) -> None:
        if result.done():
            return
        task = asyncio.create_task(inspect_response(response))
        pending.add(task)
        task.add_done_callback(pending.discard)

    context.on("response", on_response)
    navigation = asyncio.create_task(_open_activity_records(page, start_url, result)) if start_url else None
    try:
        headers, page_url = await asyncio.wait_for(result, timeout=timeout_seconds)
        cookies = tuple(cookie for cookie in await context.cookies(_COOKIE_URLS) if _in_scope(cookie))
        return StoredCredentials(headers=headers, page_url=page_url, browser_cookies=cookies)
    finally:
        context.remove_listener("response", on_response)
        if navigation:
            navigation.cancel()
            await asyncio.gather(navigation, return_exceptions=True)
        if pending:
            await asyncio.gather(*tuple(pending), return_exceptions=True)
