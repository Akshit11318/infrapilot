"""Transparent Portainer auto-authentication.

On startup InfraPilot self-bootstraps against the packaged Portainer instance: wait until
it's up, create the admin on first run, log in, mint a long-lived API key (cached on a
volume and reused), and return a ready :class:`PortainerClient`. No manual auth step.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx

from ..backends.base import EnvUnavailable
from ..backends.portainer_client import PortainerClient
from ..config import Settings, get_settings
from ..logging_conf import get_logger

log = get_logger("infrapilot.portainer.session")


def _key_file(settings: Settings) -> Path:
    return Path(settings.state_dir) / "portainer_api_key"


def _read_cached(path: Path) -> str | None:
    try:
        key = path.read_text().strip()
        return key or None
    except OSError:
        return None


def _write_cached(path: Path, key: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(key)
    except OSError as exc:  # caching is best-effort
        log.warning("could not cache portainer api key", error=str(exc))


async def _wait_until_up(http: httpx.AsyncClient, *, retries: int, delay: float) -> None:
    for _ in range(retries):
        try:
            resp = await http.get("/api/system/status")
            if resp.status_code < 500:
                return
        except httpx.HTTPError:
            pass
        await asyncio.sleep(delay)
    raise EnvUnavailable(f"Portainer did not become ready after {retries} attempts")


async def _key_works(http: httpx.AsyncClient, key: str) -> bool:
    try:
        resp = await http.get("/api/endpoints", headers={"X-API-Key": key})
        return resp.status_code == 200
    except httpx.HTTPError:
        return False


async def _init_admin(http: httpx.AsyncClient, settings: Settings) -> None:
    resp = await http.post(
        "/api/users/admin/init",
        json={
            "Username": settings.portainer_admin_user,
            "Password": settings.portainer_admin_password,
        },
    )
    if resp.status_code in (200, 201):
        log.info("initialized portainer admin user")
    elif resp.status_code in (400, 409):
        log.info("portainer admin already initialized")
    else:
        log.warning("unexpected admin/init response", status=resp.status_code, body=resp.text[:200])


async def _auth(http: httpx.AsyncClient, settings: Settings) -> str:
    resp = await http.post(
        "/api/auth",
        json={
            "Username": settings.portainer_admin_user,
            "Password": settings.portainer_admin_password,
        },
    )
    if resp.status_code != 200:
        raise EnvUnavailable(f"portainer auth failed ({resp.status_code}): {resp.text[:200]}")
    jwt = resp.json().get("jwt")
    if not jwt:
        raise EnvUnavailable("portainer auth returned no jwt")
    return str(jwt)


async def _mint_api_key(http: httpx.AsyncClient, settings: Settings, jwt: str) -> str:
    auth = {"Authorization": f"Bearer {jwt}"}
    # This authenticated GET both tells us our user id AND returns the CSRF token (and sets
    # the _gorilla_csrf cookie). Portainer requires that token on the token-mint POST.
    me = await http.get("/api/users/me", headers=auth)
    user_id = me.json().get("Id", 1) if me.status_code == 200 else 1
    csrf = me.headers.get("X-Csrf-Token") or me.headers.get("x-csrf-token") or ""
    headers = {**auth}
    if csrf:
        headers["X-CSRF-Token"] = csrf
    resp = await http.post(
        f"/api/users/{user_id}/tokens",
        headers=headers,
        json={"description": "infrapilot", "password": settings.portainer_admin_password},
    )
    if resp.status_code not in (200, 201):
        raise EnvUnavailable(
            f"could not mint portainer api key ({resp.status_code}): {resp.text[:200]}"
        )
    data = resp.json()
    key = data.get("rawAPIKey")
    if not key and isinstance(data.get("apiKey"), str):
        key = data["apiKey"]
    if not key:
        raise EnvUnavailable("portainer token response missing api key")
    return str(key)


async def ensure_session(
    settings: Settings | None = None, *, retries: int = 30, delay: float = 2.0
) -> PortainerClient:
    """Return a ready PortainerClient, bootstrapping auth as needed."""
    settings = settings or get_settings()
    base = settings.portainer_url.rstrip("/")
    verify = settings.portainer_verify_tls

    if settings.portainer_api_key:
        log.info("using configured portainer api key")
        return PortainerClient(base, settings.portainer_api_key, verify=verify)

    key_path = _key_file(settings)
    cached = _read_cached(key_path)

    # Portainer's CSRF protection rejects state-changing POSTs (e.g. minting an API token)
    # without a same-origin Referer header, so set one on the bootstrap client.
    headers = {"Referer": f"{base}/"}
    async with httpx.AsyncClient(
        base_url=base, verify=verify, timeout=20.0, headers=headers
    ) as http:
        await _wait_until_up(http, retries=retries, delay=delay)
        if cached and await _key_works(http, cached):
            log.info("reusing cached portainer api key")
            return PortainerClient(base, cached, verify=verify)
        await _init_admin(http, settings)
        jwt = await _auth(http, settings)
        api_key = await _mint_api_key(http, settings, jwt)
        _write_cached(key_path, api_key)
        log.info("minted new portainer api key")
        return PortainerClient(base, api_key, verify=verify)
