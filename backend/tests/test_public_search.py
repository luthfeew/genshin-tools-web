from __future__ import annotations

import uuid

import genshin
from genshin import errors as gerrors

from app.services import public_search as ps


ADMIN_EMAIL = "admin@example.com"


async def _login_or_register_admin(client) -> dict:
    login = await client.post(
        "/api/auth/login", json={"email": ADMIN_EMAIL, "password": "password123"}
    )
    if login.status_code == 200:
        return login.json()
    return await _register(client, ADMIN_EMAIL)


async def _register(client, email: str | None = None) -> dict:
    email = email or f"search-{uuid.uuid4().hex[:10]}@example.com"
    response = await client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "display_name": "Searcher"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_public_search_flow(client, monkeypatch) -> None:
    status = await client.get("/api/public/search/status")
    assert status.status_code == 200
    assert status.json()["enabled"] is False
    assert {g["key"] for g in status.json()["games"]} == {"genshin", "hsr", "hi3", "zzz"}

    disabled = await client.get("/api/public/uid/genshin/800000001/summary")
    assert disabled.status_code == 503
    assert disabled.json()["detail"]["code"] == "search_disabled"

    # Regular users cannot manage the site-wide cookie.
    regular = await _register(client)
    assert regular["is_admin"] is False
    forbidden = await client.get("/api/admin/public-search")
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"]["code"] == "admin_only"
    assert (await client.put("/api/admin/public-search", json={"cookie": "x"})).status_code == 403
    await client.post("/api/auth/logout")

    admin = await _login_or_register_admin(client)
    assert admin["is_admin"] is True
    assert (await client.get("/api/auth/me")).json()["is_admin"] is True

    async def fake_get_game_accounts(self, *, lang=None):
        return []

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)

    saved = await client.put(
        "/api/admin/public-search",
        json={"cookie": "ltuid=123456; ltoken=secret-token", "enabled": True},
    )
    assert saved.status_code == 200, saved.text
    saved_data = saved.json()
    assert saved_data["configured"] is True
    assert saved_data["available"] is True
    assert saved_data["enabled"] is True
    assert saved_data["hoyolab_uid"] == "123456"
    assert "secret-token" not in saved.text

    status = await client.get("/api/public/search/status")
    assert status.json()["enabled"] is True

    calls = {"n": 0}

    async def fake_fetch_section(client, spec, section, *, uid, lang, previous=False, month=None):
        calls["n"] += 1
        return {"game": spec.key, "uid": uid, "section": section, "echo": "ok"}

    monkeypatch.setattr(ps, "fetch_section", fake_fetch_section)

    # Public lookup must work without logging in.
    client.cookies.clear()
    result = await client.get("/api/public/uid/genshin/800000001/summary")
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["section"] == "summary"
    assert body["game"] == "genshin"
    assert body["uid"] == "800000001"
    assert body["data"]["echo"] == "ok"

    cached = await client.get("/api/public/uid/genshin/800000001/summary")
    assert cached.status_code == 200
    assert calls["n"] == 1  # second call served from cache

    # Private sections are never reachable through the shared cookie.
    for private_section in ("notes", "diary"):
        private = await client.get(f"/api/public/uid/genshin/800000001/{private_section}")
        assert private.status_code == 404

    zzz_endgame = await client.get("/api/public/uid/zzz/1300000001/endgame")
    assert zzz_endgame.status_code == 400
    assert zzz_endgame.json()["detail"]["code"] == "unsupported"

    bad_uid = await client.get("/api/public/uid/genshin/abc/summary")
    assert bad_uid.status_code == 400

    # Non-public accounts are mapped and negative-cached.
    async def fake_not_public(client, spec, section, *, uid, lang, previous=False, month=None):
        calls["n"] += 1
        raise gerrors.DataNotPublic()

    monkeypatch.setattr(ps, "fetch_section", fake_not_public)
    before = calls["n"]
    not_public = await client.get("/api/public/uid/genshin/800000002/characters")
    assert not_public.status_code == 403
    assert not_public.json()["detail"]["code"] == "data_not_public"
    not_public_cached = await client.get("/api/public/uid/genshin/800000002/characters")
    assert not_public_cached.status_code == 403
    assert calls["n"] == before + 1

    # Invalid cookie (both the lookup and the health check reject it) disables the
    # public search until the admin fixes it.
    async def fake_invalid_accounts(self, *, lang=None):
        raise gerrors.InvalidCookies()

    async def fake_invalid(client, spec, section, *, uid, lang, previous=False, month=None):
        raise gerrors.InvalidCookies()

    monkeypatch.setattr(ps, "fetch_section", fake_invalid)
    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_invalid_accounts)
    invalid = await client.get("/api/public/uid/genshin/800000003/summary")
    assert invalid.status_code == 503
    assert invalid.json()["detail"]["code"] == "search_unavailable"
    invalid_again = await client.get("/api/public/uid/genshin/800000004/summary")
    assert invalid_again.status_code == 503

    login = await client.post(
        "/api/auth/login", json={"email": "admin@example.com", "password": "password123"}
    )
    assert login.status_code == 200
    admin_status = (await client.get("/api/admin/public-search")).json()
    assert admin_status["status"] == "invalid"
    assert admin_status["available"] is False

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)
    recovered = await client.put(
        "/api/admin/public-search", json={"cookie": "ltuid=123456; ltoken=secret-token"}
    )
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["available"] is True

    toggled = await client.patch("/api/admin/public-search", json={"enabled": False})
    assert toggled.status_code == 200
    assert toggled.json()["available"] is False
    client.cookies.clear()
    blocked = await client.get("/api/public/uid/genshin/800000005/summary")
    assert blocked.status_code == 503
    assert blocked.json()["detail"]["code"] == "search_disabled"

    await client.post(
        "/api/auth/login", json={"email": "admin@example.com", "password": "password123"}
    )
    deleted = await client.delete("/api/admin/public-search")
    assert deleted.status_code == 204
    final = (await client.get("/api/admin/public-search")).json()
    assert final["configured"] is False
    assert final["available"] is False


async def test_service_cookie_rejects_empty_and_invalid(client, monkeypatch) -> None:
    admin = await _login_or_register_admin(client)
    assert admin["is_admin"] is True

    empty = await client.put("/api/admin/public-search", json={"cookie": "   "})
    assert empty.status_code == 400
    assert empty.json()["detail"]["code"] == "cookie_required"

    async def fake_invalid(self, *, lang=None):
        raise gerrors.InvalidCookies()

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_invalid)
    bad = await client.put("/api/admin/public-search", json={"cookie": "ltuid=1; ltoken=bad"})
    assert bad.status_code == 401
    assert bad.json()["detail"]["code"] == "invalid_cookies"
    await client.post("/api/auth/logout")


async def test_promote_admin_connection_cookie(client, monkeypatch) -> None:
    admin = await _login_or_register_admin(client)
    assert admin["is_admin"] is True

    async def fake_get_game_accounts(self, *, lang=None):
        from genshin.models import GenshinAccount

        return [
            GenshinAccount(
                game_biz="hk4e_global",
                game_uid=800000001,
                level=60,
                nickname="Traveler",
                region="os_asia",
                region_name="Asia",
            )
        ]

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)

    created = await client.post(
        "/api/connections",
        json={"cookie": "ltuid=777777; ltoken=conn-secret", "storage_mode": "session"},
    )
    assert created.status_code == 201, created.text
    conn_id = created.json()["id"]

    promoted = await client.post(f"/api/admin/public-search/from-connection/{conn_id}")
    assert promoted.status_code == 200, promoted.text
    data = promoted.json()
    assert data["configured"] is True
    assert data["available"] is True
    assert data["hoyolab_uid"] == "777777"
    assert "conn-secret" not in promoted.text

    seen: dict[str, str] = {}

    async def fake_fetch_section(client, spec, section, *, uid, lang, previous=False, month=None):
        seen.update(client.cookie_manager.cookies)
        return {"ok": True}

    monkeypatch.setattr(ps, "fetch_section", fake_fetch_section)
    client.cookies.clear()
    lookup = await client.get("/api/public/uid/hsr/100000001/summary")
    assert lookup.status_code == 200, lookup.text
    assert seen.get("ltuid") == "777777"
    assert seen.get("ltoken") == "conn-secret"

    # A non-admin cannot promote their own connection.
    other = await client.post(
        "/api/auth/register",
        json={"email": f"promote-{uuid.uuid4().hex[:8]}@example.com", "password": "password123"},
    )
    assert other.status_code == 201
    other_conn = await client.post("/api/connections", json={"cookie": "ltuid=1; ltoken=x"})
    assert other_conn.status_code == 201
    forbidden = await client.post(
        f"/api/admin/public-search/from-connection/{other_conn.json()['id']}"
    )
    assert forbidden.status_code == 403
    await client.post("/api/auth/logout")

    # Even the admin cannot promote a connection owned by another user.
    await client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "password123"})
    not_owner = await client.post(
        f"/api/admin/public-search/from-connection/{other_conn.json()['id']}"
    )
    assert not_owner.status_code == 403
    assert not_owner.json()["detail"]["code"] == "not_owner"
    await client.post("/api/auth/logout")


async def test_promote_requires_active_connection_cookie(client, monkeypatch) -> None:
    await _login_or_register_admin(client)

    async def fake_get_game_accounts(self, *, lang=None):
        from genshin.models import GenshinAccount

        return [
            GenshinAccount(
                game_biz="hk4e_global",
                game_uid=800000002,
                level=60,
                nickname="Traveler",
                region="os_asia",
                region_name="Asia",
            )
        ]

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)
    created = await client.post(
        "/api/connections", json={"cookie": "ltuid=2; ltoken=session-only", "storage_mode": "session"}
    )
    assert created.status_code == 201
    conn_id = created.json()["id"]

    from app.cache import CacheClient

    await CacheClient().delete_prefix("vault:")
    missing = await client.post(f"/api/admin/public-search/from-connection/{conn_id}")
    assert missing.status_code == 400
    assert missing.json()["detail"]["code"] == "cookies_required"
    await client.post("/api/auth/logout")

async def test_unknown_uid_does_not_disable_service_cookie(client, monkeypatch) -> None:
    await _login_or_register_admin(client)

    async def fake_get_game_accounts(self, *, lang=None):
        return []

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)
    saved = await client.put(
        "/api/admin/public-search", json={"cookie": "ltuid=888; ltoken=service-secret"}
    )
    assert saved.status_code == 200, saved.text

    async def fake_missing(client, spec, section, *, uid, lang, previous=False, month=None):
        # HoYoLAB retcode 1005: UID has never enabled Battle Chronicle.
        raise gerrors.GenshinException({"retcode": 1005, "message": "missing info"})

    monkeypatch.setattr(ps, "fetch_section", fake_missing)
    client.cookies.clear()
    missing = await client.get("/api/public/uid/genshin/999999999/summary")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "account_not_found"

    # The credential must remain healthy; a real UID still works afterwards.
    async def fake_ok(client, spec, section, *, uid, lang, previous=False, month=None):
        return {"nickname": "Public"}

    monkeypatch.setattr(ps, "fetch_section", fake_ok)
    ok = await client.get("/api/public/uid/genshin/809407269/summary")
    assert ok.status_code == 200, ok.text

    await client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "password123"})
    status = (await client.get("/api/admin/public-search")).json()
    assert status["status"] == "ok"
    assert status["available"] is True
    await client.delete("/api/admin/public-search")
    await client.post("/api/auth/logout")

async def test_uid_specific_login_error_is_not_treated_as_invalid_cookie(client, monkeypatch) -> None:
    await _login_or_register_admin(client)

    async def fake_get_game_accounts(self, *, lang=None):
        return []

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)
    saved = await client.put(
        "/api/admin/public-search", json={"cookie": "ltuid=999; ltoken=healthy-secret"}
    )
    assert saved.status_code == 200, saved.text

    async def fake_uid_10001(client, spec, section, *, uid, lang, previous=False, month=None):
        # HoYoLAB retcode 10001 ("Please login") for certain unknown UIDs, while
        # the cookie itself is still valid.
        raise gerrors.InvalidCookies({"retcode": 10001, "message": "Please login"})

    monkeypatch.setattr(ps, "fetch_section", fake_uid_10001)
    client.cookies.clear()
    missing = await client.get("/api/public/uid/genshin/123456789/summary")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "account_not_found"

    async def fake_ok(client, spec, section, *, uid, lang, previous=False, month=None):
        return {"nickname": "Public"}

    monkeypatch.setattr(ps, "fetch_section", fake_ok)
    ok = await client.get("/api/public/uid/genshin/809407269/summary")
    assert ok.status_code == 200, ok.text

    await client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "password123"})
    status = (await client.get("/api/admin/public-search")).json()
    assert status["status"] == "ok"
    assert status["available"] is True
    await client.delete("/api/admin/public-search")
    await client.post("/api/auth/logout")