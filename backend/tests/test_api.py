from __future__ import annotations

import uuid

import genshin
import pytest
from genshin import errors as gerrors


def _email() -> str:
    return f"user-{uuid.uuid4().hex[:10]}@example.com"


def _account(game_biz: str, uid: int, level: int, nickname: str, server: str, server_name: str):
    return genshin.models.GenshinAccount(
        game_biz=game_biz,
        game_uid=uid,
        level=level,
        nickname=nickname,
        region=server,
        region_name=server_name,
    )


async def _register(client, password: str = "password123") -> dict:
    response = await client.post(
        "/api/auth/register",
        json={"email": _email(), "password": password, "display_name": "Tester"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_health(client) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_tools_games_lists_four_games(client) -> None:
    response = await client.get("/api/tools/games")
    assert response.status_code == 200
    keys = {g["key"] for g in response.json()}
    assert keys == {"genshin", "hsr", "hi3", "zzz"}


async def test_auth_flow(client) -> None:
    email = _email()
    register = await client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "display_name": "Alice"},
    )
    assert register.status_code == 201
    assert register.json()["email"] == email
    assert "gt_session" in client.cookies

    me = await client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["display_name"] == "Alice"

    # duplicate registration
    duplicate = await client.post(
        "/api/auth/register", json={"email": email, "password": "password123"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "email_taken"

    logout = await client.post("/api/auth/logout")
    assert logout.status_code == 204
    assert (await client.get("/api/auth/me")).status_code == 401

    wrong = await client.post("/api/auth/login", json={"email": email, "password": "wrong-pass"})
    assert wrong.status_code == 401
    assert wrong.json()["detail"]["code"] == "invalid_credentials"

    login = await client.post("/api/auth/login", json={"email": email, "password": "password123"})
    assert login.status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 200


async def test_register_validation(client) -> None:
    short = await client.post(
        "/api/auth/register", json={"email": _email(), "password": "123"}
    )
    assert short.status_code == 400
    assert short.json()["detail"]["code"] == "weak_password"

    bad_email = await client.post(
        "/api/auth/register", json={"email": "not-an-email", "password": "password123"}
    )
    assert bad_email.status_code == 422


async def test_protected_routes_require_login(client) -> None:
    assert (await client.get("/api/connections")).status_code == 401
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_connection_requires_credentials(client) -> None:
    await _register(client)
    response = await client.post("/api/connections", json={})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "cookie_or_authkey_required"

    bad_key = await client.post("/api/connections", json={"authkey": "not-base64!"})
    assert bad_key.status_code == 400
    assert bad_key.json()["detail"]["code"] == "invalid_authkey"


async def test_connection_cookie_flow_with_mocked_hoyolab(client, monkeypatch) -> None:
    await _register(client)

    fake_accounts = [
        _account("hk4e_global", 800000001, 60, "Traveler", "os_asia", "Asia"),
        _account("hkrpg_global", 100000001, 70, "Trailblazer", "prod_official_asia", "Asia"),
    ]

    async def fake_get_game_accounts(self, *, lang=None):
        return fake_accounts

    async def fake_claim(self, *, game=None, lang=None, reward=True, challenge=None):
        raise gerrors.AlreadyClaimed()

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)
    monkeypatch.setattr(genshin.Client, "claim_daily_reward", fake_claim)

    created = await client.post(
        "/api/connections",
        json={
            "cookie": "ltuid=123456; ltoken=abc; cookie_token_v2=def",
            "storage_mode": "session",
        },
    )
    assert created.status_code == 201, created.text
    conn = created.json()
    conn_id = conn["id"]
    assert conn["cookie_status"] == "ok"
    assert conn["has_cookies"] is True
    assert conn["storage_mode"] == "session"
    assert conn["hoyolab_uid"] == "123456"
    assert {(a["game"], a["uid"]) for a in conn["accounts"]} == {
        ("genshin", "800000001"),
        ("hsr", "100000001"),
    }
    assert all(a["selected"] for a in conn["accounts"])

    listed = await client.get("/api/connections")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert "cookies" not in listed.text.lower() or "ltoken" not in listed.text

    # Account selection switches within a game only.
    other = await client.post(
        "/api/connections",
        json={"cookie": "ltuid=1; ltoken=abc", "storage_mode": "persistent"},
    )
    assert other.status_code == 201
    other_conn = other.json()

    # Session -> persistent keeps credentials usable.
    patched = await client.patch(
        f"/api/connections/{conn_id}", json={"storage_mode": "persistent", "label": "Main"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["storage_mode"] == "persistent"
    assert patched.json()["label"] == "Main"
    assert patched.json()["has_cookies"] is True

    # Automation can now be enabled.
    enable = await client.put(
        f"/api/connections/{conn_id}/automation/genshin", json={"enabled": True}
    )
    assert enable.status_code == 200, enable.text
    assert enable.json()["enabled"] is True

    overview = await client.get(f"/api/connections/{conn_id}/automation")
    assert overview.status_code == 200
    assert {g["game"] for g in overview.json()["games"]} == {"genshin", "hsr", "hi3", "zzz"}
    assert overview.json()["can_automate"] is True

    claim = await client.post(f"/api/connections/{conn_id}/automation/genshin/run")
    assert claim.status_code == 200, claim.text
    assert claim.json()["status"] == "already_claimed"

    logs = await client.get(f"/api/connections/{conn_id}/automation/logs")
    assert logs.status_code == 200
    assert logs.json()[0]["status"] == "already_claimed"

    # Automation requires persistent mode.
    session_only = await client.patch(
        f"/api/connections/{other_conn['id']}", json={"storage_mode": "session"}
    )
    assert session_only.status_code == 200
    denied = await client.put(
        f"/api/connections/{other_conn['id']}/automation/genshin", json={"enabled": True}
    )
    assert denied.status_code == 400
    assert denied.json()["detail"]["code"] == "persistent_required"

    # Chronicle requires an account for the game and must map missing credentials.
    unsupported = await client.get(f"/api/connections/{conn_id}/chronicle/zzz/endgame")
    assert unsupported.status_code == 400
    assert unsupported.json()["detail"]["code"] == "unsupported"

    # Unknown section
    bad = await client.get(f"/api/connections/{conn_id}/chronicle/genshin/nope")
    assert bad.status_code == 404

    # Wish stats for a fresh account are empty (no HoYoLAB call involved).
    stats = await client.get(f"/api/connections/{conn_id}/wishes/stats", params={"game": "genshin"})
    assert stats.status_code == 200, stats.text
    assert stats.json()["total"] == 0
    wish_list = await client.get(f"/api/connections/{conn_id}/wishes", params={"game": "genshin"})
    assert wish_list.status_code == 200
    assert wish_list.json() == {"total": 0, "items": []}

    # Share links work without auth and hide the UID by default.
    share = await client.post(
        f"/api/connections/{conn_id}/wishes/shares", json={"game": "genshin"}
    )
    assert share.status_code == 201, share.text
    token = share.json()["token"]
    public = await client.get(f"/api/public/share/{token}")
    assert public.status_code == 200
    assert public.json()["stats"]["uid"] is None
    assert public.json()["owner_name"] == "Tester"
    assert (await client.get("/api/public/share/does-not-exist")).status_code == 404

    # Deleting the connection removes everything.
    deleted = await client.delete(f"/api/connections/{conn_id}")
    assert deleted.status_code == 204
    assert (await client.get(f"/api/connections/{conn_id}")).status_code == 404
    assert (await client.get(f"/api/public/share/{token}")).status_code == 404


async def test_connection_invalid_cookie_is_rejected(client, monkeypatch) -> None:
    await _register(client)

    async def fake_get_game_accounts(self, *, lang=None):
        raise gerrors.InvalidCookies()

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)
    response = await client.post(
        "/api/connections", json={"cookie": "ltuid=1; ltoken=expired"}
    )
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "invalid_cookies"


async def test_connection_rejects_cookie_without_supported_accounts(client, monkeypatch) -> None:
    await _register(client)

    async def fake_get_game_accounts(self, *, lang=None):
        return [_account("tot_global", 1, 1, "Tears", "os_usa", "USA")]

    monkeypatch.setattr(genshin.Client, "get_game_accounts", fake_get_game_accounts)
    response = await client.post("/api/connections", json={"cookie": "ltuid=1; ltoken=x"})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "no_game_accounts"
