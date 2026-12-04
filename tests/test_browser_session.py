import asyncio
from types import SimpleNamespace

from src.huawei_health_mcp.auth.browser_session import (
    TRAINING_CAMP_URL,
    capture_from_context,
    extract_auth_headers,
    has_required_header_names,
    is_target_request,
    recovery_url,
    restore_browser_cookies,
    safe_page_url,
)

_ACTIVITY_URL = "https://hihealthbase-drcn.things.dbankcloud.cn/healthrunninggroup/v1/activityRecord:query"
_CAMP_PAGE = TRAINING_CAMP_URL.split("#", 1)[0]


def _cookie(name, *, domain="health.cloud.huawei.com", expires=-1, value="synthetic"):
    return {
        "name": name, "value": value, "domain": domain, "path": "/",
        "expires": expires, "httpOnly": True, "secure": True, "sameSite": "Lax",
    }


class FakeContext:
    def __init__(self, stored_cookies):
        self.pages = [self]
        self.first = self
        self.stored_cookies = stored_cookies
        self.added = []
        self.listener = None

    def on(self, event, listener):
        assert event == "response"
        self.listener = listener

    def remove_listener(self, event, listener):
        assert event == "response" and listener == self.listener
        self.listener = None

    async def goto(self, url, *, wait_until, timeout):
        assert url == TRAINING_CAMP_URL and wait_until == "domcontentloaded"
        self.url = url

    def get_by_text(self, text, *, exact):
        assert text == "运动记录" and exact
        return self

    async def click(self, *, timeout):
        async def all_headers():
            return {"Authorization": "Bearer synthetic", "x-client-id": "test", "Cookie": "api=sample"}

        request = SimpleNamespace(all_headers=all_headers, frame=SimpleNamespace(url=self.url))
        self.listener(SimpleNamespace(status=200, url=_ACTIVITY_URL, request=request))

    async def cookies(self, urls):
        assert urls == [_CAMP_PAGE, _ACTIVITY_URL]
        return self.stored_cookies

    async def add_cookies(self, cookies):
        self.added.extend(cookies)


def test_accepts_only_exact_https_activity_endpoint():
    assert is_target_request(
        "https://hihealthbase-drcn.things.dbankcloud.cn/healthrunninggroup/v1/activityRecord:query"
    )
    assert not is_target_request(
        "http://hihealthbase-drcn.things.dbankcloud.cn/healthrunninggroup/v1/activityRecord:query"
    )
    assert not is_target_request(
        "https://example.test/healthrunninggroup/v1/activityRecord:query"
    )
    assert not is_target_request(
        "https://hihealthbase-drcn.things.dbankcloud.cn/healthrunninggroup/v1/healthRecords"
    )
    assert not is_target_request(_ACTIVITY_URL.replace(".cn/", ".cn:8443/"))


def test_checks_header_names_without_needing_values():
    assert has_required_header_names(["Authorization", "x-client-id"])
    assert not has_required_header_names(["Authorization"])
    assert not has_required_header_names(None)


def test_extracts_only_supported_auth_headers():
    headers = extract_auth_headers({
        "Authorization": "Bearer synthetic",
        "X-Client-Id": "synthetic-client",
        "x-version": "synthetic-version",
        "Cookie": "synthetic-cookie",
        "x-unrelated-secret": "must-not-be-copied",
    })
    assert headers == {
        "Authorization": "Bearer synthetic",
        "x-client-id": "synthetic-client",
        "x-version": "synthetic-version",
        "Cookie": "synthetic-cookie",
    }


def test_page_url_discards_query_and_fragment():
    assert safe_page_url("https://camp.example/path?ticket=private#section") == (
        "https://camp.example/path"
    )
    assert safe_page_url("http://camp.example/path") is None
    assert safe_page_url("https://user:pass@camp.example/path") is None


def test_capture_includes_only_huawei_cookies_and_keeps_the_api_cookie_header():
    website = _cookie("session", domain=".huawei.com")
    api = _cookie("api", domain="hihealthbase-drcn.things.dbankcloud.cn")
    context = FakeContext([website, api, _cookie("other", domain="example.test")])

    captured = asyncio.run(capture_from_context(context, timeout_seconds=1, start_url=TRAINING_CAMP_URL))

    assert captured.headers["Cookie"] == "api=sample"
    assert captured.page_url == _CAMP_PAGE
    assert captured.browser_cookies == (website, api)
    assert context.listener is None


def test_restore_preserves_fresh_profile_cookies_and_skips_expired_or_unrelated_cookies():
    current = _cookie("session", value="fresh")
    context = FakeContext([current])
    missing = _cookie("secondary", domain=".huawei.com")
    saved = (_cookie("session"), missing, _cookie("expired", expires=1),
             _cookie("other", domain="example.test"))

    restored = asyncio.run(restore_browser_cookies(context, saved))

    assert restored == 1
    assert context.added == [missing]


def test_recovery_falls_back_to_public_dashboard_for_unknown_routes():
    assert recovery_url(None) == TRAINING_CAMP_URL
    assert recovery_url(_CAMP_PAGE) == TRAINING_CAMP_URL
    assert recovery_url(f"{_CAMP_PAGE}/detail?ticket=private") == f"{_CAMP_PAGE}/detail"
    assert recovery_url(f"{_CAMP_PAGE}Other") == TRAINING_CAMP_URL
    assert recovery_url("https://example.test/TrainingCamp") == TRAINING_CAMP_URL
