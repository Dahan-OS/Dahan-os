"""Token helpers.

Meta:   short-lived user token (Graph API Explorer) -> long-lived user token -> Page tokens
        (Page tokens minted from a long-lived user token don't expire).
Google: installed-app OAuth with a loopback redirect (run on your own computer once) ->
        refresh token; adapters then mint short-lived access tokens on demand.

Secrets go to .secrets.env (chmod 600, gitignored), loaded automatically by the CLI.
"""
from __future__ import annotations

import http.server
import os
import secrets
import stat
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path

import httpx

from .social.meta import graph

SECRETS_FILE = Path(".secrets.env")
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_SCOPES = {
    "youtube": "https://www.googleapis.com/auth/youtube.upload",
    "youtube-read": "https://www.googleapis.com/auth/youtube.readonly",
    "gbp": "https://www.googleapis.com/auth/business.manage",
    "gmail": "https://www.googleapis.com/auth/gmail.compose",
}


class AuthError(RuntimeError):
    pass


def _check(r: httpx.Response) -> dict:
    if r.status_code >= 400:
        raise AuthError(f"{r.request.method} {r.request.url.copy_with(query=None)} -> {r.status_code}: {r.text[:300]}")
    return r.json()


# ---------- secrets file ----------

def load_secrets(path: Path = SECRETS_FILE) -> None:
    """Put KEY=value lines into os.environ (existing env wins)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))


def save_secrets(values: dict[str, str], path: Path = SECRETS_FILE) -> None:
    existing: dict[str, str] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()
    existing.update(values)
    # create/replace with 0600 from the first byte (no world-readable window)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w") as f:
        f.write("".join(f"{k}={v}\n" for k, v in sorted(existing.items())))
    os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
    os.replace(tmp, path)


# ---------- Meta ----------

def meta_long_lived(client: httpx.Client, app_id: str, app_secret: str, short_token: str) -> str:
    b = _check(client.get(f"{graph()}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": app_id,
        "client_secret": app_secret, "fb_exchange_token": short_token}))
    return b["access_token"]


def meta_pages(client: httpx.Client, user_token: str) -> list[dict]:
    """Every Page the user manages, with its Page token and linked IG business account."""
    out, url = [], f"{graph()}/me/accounts"
    params = {"fields": "id,name,access_token,instagram_business_account{id,username}",
              "access_token": user_token, "limit": "100"}
    while url:
        b = _check(client.get(url, params=params))
        for p in b.get("data", []):
            ig = p.get("instagram_business_account") or {}
            out.append({"id": p["id"], "name": p["name"], "token": p["access_token"],
                        "ig_id": ig.get("id"), "ig_username": ig.get("username")})
        url, params = b.get("paging", {}).get("next"), None
    return out


def meta_debug(client: httpx.Client, token: str, app_id: str, app_secret: str) -> dict:
    b = _check(client.get(f"{graph()}/debug_token", params={
        "input_token": token, "access_token": f"{app_id}|{app_secret}"}))
    d = b["data"]
    return {"valid": d.get("is_valid"), "type": d.get("type"), "app": d.get("application"),
            "expires": "never" if not d.get("expires_at") else time.strftime(
                "%Y-%m-%d %H:%M UTC", time.gmtime(d["expires_at"])),
            "scopes": d.get("scopes", [])}


def slug(name: str) -> str:
    s = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")
    while "__" in s:
        s = s.replace("__", "_")
    return s


def accounts_snippet(pages: list[dict]) -> tuple[str, dict[str, str]]:
    """TOML for accounts.toml plus the secrets to store."""
    toml, secrets_out = [], {}
    for p in pages:
        key = slug(p["name"])
        env = f"META_TOKEN_{key.upper()}"
        secrets_out[env] = p["token"]
        toml += [f"[{key}_fb]", 'platform = "facebook"', f'page_id = "{p["id"]}"', f'token_env = "{env}"', ""]
        if p["ig_id"]:
            toml += [f"[{key}_ig]  # @{p['ig_username']}", 'platform = "instagram"',
                     f'ig_user_id = "{p["ig_id"]}"', f'username = "{p["ig_username"]}"',
                     f'token_env = "{env}"', ""]
    return "\n".join(toml), secrets_out


# ---------- Google ----------

def google_refresh(client: httpx.Client, client_id: str, client_secret: str, refresh_token: str) -> tuple[str, float]:
    b = _check(client.post(GOOGLE_TOKEN_URL, data={
        "grant_type": "refresh_token", "client_id": client_id,
        "client_secret": client_secret, "refresh_token": refresh_token}))
    return b["access_token"], time.time() + int(b.get("expires_in", 3600)) - 60


def google_login(client: httpx.Client, client_id: str, client_secret: str,
                 scopes: list[str], port: int = 8765, open_browser: bool = True) -> str:
    """Loopback OAuth for a Desktop-type client. Returns a refresh token."""
    redirect = f"http://127.0.0.1:{port}/"
    state = secrets.token_urlsafe(16)
    url = GOOGLE_AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
        "scope": " ".join(scopes), "access_type": "offline", "prompt": "consent", "state": state})
    got: dict = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            got.update(q)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Signed in. You can close this tab.")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    t = threading.Thread(target=srv.handle_request, daemon=True)
    t.start()
    print(f"Open this link to sign in:\n{url}\n")
    if open_browser:
        webbrowser.open(url)
    t.join(timeout=300)
    srv.server_close()
    if got.get("state") != state or "code" not in got:
        raise AuthError(f"sign-in did not complete: {got.get('error', 'no code received')}")
    b = _check(client.post(GOOGLE_TOKEN_URL, data={
        "grant_type": "authorization_code", "code": got["code"], "client_id": client_id,
        "client_secret": client_secret, "redirect_uri": redirect}))
    if "refresh_token" not in b:
        raise AuthError("Google returned no refresh token; remove the app's access at myaccount.google.com/permissions and retry")
    return b["refresh_token"]
