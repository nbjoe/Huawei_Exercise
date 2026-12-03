import os

import pytest

from src.huawei_health_mcp.auth.credential_store import (
    CredentialStore,
    CredentialStoreError,
    StoredCredentials,
    _dpapi_protect,
)


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI only")
def test_dpapi_store_round_trip_and_ciphertext(tmp_path):
    store = CredentialStore(tmp_path / "creds.dpapi")
    credentials = StoredCredentials(
        headers={"Authorization": "Bearer synthetic-secret", "x-client-id": "synthetic-id"},
        page_url="https://camp.example/training",
        browser_cookies=({
            "name": "session", "value": "synthetic-cookie", "domain": "health.cloud.huawei.com",
            "path": "/", "expires": -1, "httpOnly": True, "secure": True, "sameSite": "Lax",
        },),
    )
    store.save(credentials)
    ciphertext = store.path.read_bytes()
    assert b"synthetic-secret" not in ciphertext
    assert b"synthetic-id" not in ciphertext
    assert b"synthetic-cookie" not in ciphertext
    assert "synthetic-cookie" not in repr(credentials)
    assert store.load() == credentials
    store.clear()
    assert store.load() is None


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI only")
def test_loads_v1_0_credentials_without_a_browser_cookie_field(tmp_path):
    store = CredentialStore(tmp_path / "creds.dpapi")
    store.path.write_bytes(_dpapi_protect(
        b'{"headers":{"Authorization":"Bearer synthetic","x-client-id":"old-client","Cookie":"old=api"},'
        b'"page_url":"https://health.cloud.huawei.com/TrainingCamp"}'
    ))

    credentials = store.load()

    assert credentials is not None
    assert credentials.headers["Cookie"] == "old=api"
    assert credentials.browser_cookies == ()


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI only")
def test_store_rejects_unrecognized_headers(tmp_path):
    store = CredentialStore(tmp_path / "creds.dpapi")
    with pytest.raises(CredentialStoreError):
        store.save(StoredCredentials({
            "Authorization": "Bearer synthetic",
            "x-client-id": "synthetic-id",
            "x-unrelated-secret": "do-not-save",
        }))
