import httpx

from src.huawei_health_mcp.auth.auth_manager import AuthManager, AuthStatus
from src.huawei_health_mcp.auth.credential_store import StoredCredentials
from src.huawei_health_mcp.client import ACTIVITY_RECORD_QUERY_URL, HEALTH_RECORDS_URL, HTCClient


class MemoryStore:
    def __init__(self, stored=None):
        self.stored = stored

    def load(self):
        return self.stored

    def save(self, credentials):
        self.stored = credentials


class FakeEnvironment:
    def __init__(self, headers=None):
        self.headers = headers or {}

    def get_headers(self):
        return dict(self.headers)


class FakeBrowser:
    def __init__(self, refreshed):
        self.refreshed = refreshed
        self.seen_start_url = None

    def refresh(self, start_url):
        self.seen_start_url = start_url
        return self.refreshed


def test_stored_credentials_precede_environment_fallback():
    store = MemoryStore(StoredCredentials(
        {"Authorization": "Bearer stored", "x-client-id": "stored-client"},
        "https://camp.example/training",
    ))
    manager = AuthManager(
        store,
        browser_provider=FakeBrowser(None),
        environment_provider=FakeEnvironment({
            "Authorization": "Bearer env", "x-client-id": "env-client"
        }),
    )
    assert manager.get_headers()["Authorization"] == "Bearer stored"
    assert manager.status == AuthStatus.VALID


def test_recovery_saves_refreshed_credentials_and_updates_status():
    store = MemoryStore(StoredCredentials(
        {"Authorization": "Bearer old", "x-client-id": "old-client"},
        "https://camp.example/training",
    ))
    new = StoredCredentials(
        {"Authorization": "Bearer new", "x-client-id": "new-client"},
        "https://camp.example/training",
    )
    browser = FakeBrowser(new)
    manager = AuthManager(store, browser_provider=browser, environment_provider=FakeEnvironment())
    manager.mark_expired()
    assert manager.status == AuthStatus.EXPIRED
    assert manager.recover() is True
    assert browser.seen_start_url == "https://camp.example/training"
    assert store.stored == new
    assert manager.get_headers()["Authorization"] == "Bearer new"
    assert manager.status == AuthStatus.VALID


def test_no_credentials_requires_manual_authentication():
    manager = AuthManager(MemoryStore(), environment_provider=FakeEnvironment())
    try:
        manager.get_headers()
    except Exception as exc:
        assert "scripts/auth_login.py" in str(exc)
    else:
        raise AssertionError("Expected missing-credentials error")
    assert manager.status == AuthStatus.REAUTH_REQUIRED


def test_client_replays_captured_cookie_on_activity_endpoint_and_scopes_retry():
    old = StoredCredentials({"Authorization": "Bearer old", "x-client-id": "id", "Cookie": "old=1"})
    fresh = StoredCredentials({"Authorization": "Bearer new", "x-client-id": "id", "Cookie": "fresh=1"})
    store = MemoryStore(old)
    manager = AuthManager(store, browser_provider=FakeBrowser(fresh), environment_provider=FakeEnvironment())
    sent = []

    def handler(request):
        sent.append((str(request.url).split("?", 1)[0], request.headers.get("cookie")))
        if request.headers["authorization"] == "Bearer old":
            return httpx.Response(401)
        return httpx.Response(200, json={})

    with HTCClient(auth_manager=manager, client=httpx.Client(transport=httpx.MockTransport(handler))) as client:
        client.query_activity_records("1", "2")
        client.query_sleep_records(1, 2, "test", "test")

    assert sent == [(ACTIVITY_RECORD_QUERY_URL, "old=1"), (ACTIVITY_RECORD_QUERY_URL, "fresh=1"),
                    (HEALTH_RECORDS_URL, None)]
    assert "Cookie" not in manager.get_headers(url="https://example.test/healthrunninggroup/v1/activityRecord:query")
    assert store.load().headers["Cookie"] == "fresh=1"
