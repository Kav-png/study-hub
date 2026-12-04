"""Zero-dependency Google Sign-In (OAuth 2.0 / OIDC) single-owner gate for Cloud Run & online hosting.

Disabled automatically on localhost unless GOOGLE_CLIENT_ID and ALLOWED_EMAILS are configured.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html as html_lib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.cookies import SimpleCookie
from typing import Any

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

SESSION_COOKIE = "studyhub_session"
STATE_COOKIE = "studyhub_oauth_state"
SESSION_TTL_SEC = 30 * 24 * 3600  # 30 days
STATE_TTL_SEC = 600  # 10 minutes

_EPHEMERAL_SECRET = secrets.token_hex(32)


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def allowed_emails() -> set[str]:
    raw = _env("ALLOWED_EMAILS") or _env("ALLOWED_EMAIL")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def is_auth_enabled() -> bool:
    return bool(_env("GOOGLE_CLIENT_ID") and _env("GOOGLE_CLIENT_SECRET") and allowed_emails())


def _signing_key() -> bytes:
    secret = _env("SESSION_SECRET") or _EPHEMERAL_SECRET
    return secret.encode("utf-8")


def _b64u_enc(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64u_dec(token: str) -> bytes:
    pad = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode(token + pad)


def sign_payload(payload: dict[str, Any]) -> str:
    body = _b64u_enc(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64u_enc(hmac.new(_signing_key(), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_payload(token: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    body, sig = token.rsplit(".", 1)
    expected = _b64u_enc(hmac.new(_signing_key(), body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(_b64u_dec(body).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    if int(data.get("exp") or 0) < int(time.time()):
        return None
    return data


def _read_cookie(headers: Any, name: str) -> str:
    raw = headers.get("Cookie") if headers else ""
    if not raw:
        return ""
    jar = SimpleCookie()
    try:
        jar.load(raw)
    except Exception:
        return ""
    morsel = jar.get(name)
    return morsel.value if morsel else ""


def _is_https(headers: Any) -> bool:
    proto = (headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() if headers else ""
    if proto == "https":
        return True
    base = _env("PUBLIC_BASE_URL").lower()
    return base.startswith("https://")


def _base_url(headers: Any) -> str:
    if explicit := _env("PUBLIC_BASE_URL").rstrip("/"):
        return explicit
    scheme = "https" if _is_https(headers) else "http"
    host = (headers.get("X-Forwarded-Host") or headers.get("Host") or "127.0.0.1:8750").split(",")[0].strip()
    return f"{scheme}://{host}"


def _safe_next_path(raw: str) -> str:
    p = (raw or "/").strip()
    if not p.startswith("/") or p.startswith("//") or p.startswith("/auth/"):
        return "/"
    return p


def _format_cookie(name: str, value: str, *, max_age: int, secure: bool) -> str:
    parts = [f"{name}={value}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={max_age}"]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def get_authenticated_user(headers: Any) -> dict[str, Any] | None:
    """Return {email, name, picture} if the request carries a valid allowlisted session cookie."""
    if not is_auth_enabled():
        return None
    tok = _read_cookie(headers, SESSION_COOKIE)
    data = verify_payload(tok)
    if not data:
        return None
    email = str(data.get("email") or "").strip().lower()
    if not email or email not in allowed_emails():
        return None
    return {
        "email": email,
        "name": str(data.get("name") or email),
        "picture": str(data.get("picture") or ""),
    }


def _exchange_code_for_userinfo(code: str, redirect_uri: str) -> dict[str, Any]:
    form = urllib.parse.urlencode({
        "code": code,
        "client_id": _env("GOOGLE_CLIENT_ID"),
        "client_secret": _env("GOOGLE_CLIENT_SECRET"),
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).encode("utf-8")
    req = urllib.request.Request(
        GOOGLE_TOKEN_URL,
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        tok_data = json.loads(resp.read().decode("utf-8"))
    access_token = str(tok_data.get("access_token") or "")
    if not access_token:
        raise RuntimeError("Google token exchange returned no access_token")

    u_req = urllib.request.Request(
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        method="GET",
    )
    with urllib.request.urlopen(u_req, timeout=15) as u_resp:
        return json.loads(u_resp.read().decode("utf-8"))


def render_auth_page(*, title: str, message: str, cta_href: str, cta_label: str) -> bytes:
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html_lib.escape(title)} — study hub</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px;
      background: #141416; color: #f5f5f7;
      font: 14px/1.55 -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", system-ui, sans-serif;
    }}
    .card {{
      width: 100%; max-width: 400px; padding: 28px 26px; border-radius: 16px;
      background: #1c1c1e; border: 1px solid rgba(255,255,255,0.09);
      box-shadow: 0 24px 64px rgba(0,0,0,0.55); text-align: center;
    }}
    .badge {{
      display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px;
      background: rgba(10,132,255,0.14); color: #64b5ff; font-size: 11.5px; font-weight: 500;
      margin-bottom: 14px; text-transform: lowercase;
    }}
    h1 {{ margin: 0 0 8px; font-size: 20px; font-weight: 600; text-transform: lowercase; }}
    p {{ margin: 0 0 22px; color: #a1a1a6; font-size: 13.5px; }}
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 9px;
      width: 100%; padding: 11px 16px; border-radius: 10px; text-decoration: none;
      background: #ffffff; color: #141416; font-weight: 600; font-size: 13.5px;
      transition: transform 120ms ease, opacity 120ms ease; text-transform: lowercase;
    }}
    .btn:hover {{ opacity: 0.92; transform: translateY(-1px); }}
  </style>
</head>
<body>
  <main class="card">
    <div class="badge">private study hub</div>
    <h1>{html_lib.escape(title)}</h1>
    <p>{html_lib.escape(message)}</p>
    <a class="btn" href="{html_lib.escape(cta_href)}">
      <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
        <path fill="#4285F4" d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.51h6.47a5.54 5.54 0 0 1-2.4 3.63v3h3.88c2.27-2.09 3.54-5.17 3.54-8.87z"/>
        <path fill="#34A853" d="M12 24c3.24 0 5.96-1.07 7.95-2.91l-3.88-3c-1.08.72-2.45 1.15-4.07 1.15-3.13 0-5.78-2.11-6.73-4.96H1.26v3.1A12 12 0 0 0 12 24z"/>
        <path fill="#FBBC05" d="M5.27 14.28A7.2 7.2 0 0 1 4.9 12c0-.79.14-1.56.37-2.28v-3.1H1.26A12 12 0 0 0 0 12c0 1.94.46 3.77 1.26 5.38l4.01-3.1z"/>
        <path fill="#EA4335" d="M12 4.75c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.23 0 12 0A12 12 0 0 0 1.26 6.62l4.01 3.1C6.22 6.86 8.87 4.75 12 4.75z"/>
      </svg>
      <span>{html_lib.escape(cta_label)}</span>
    </a>
  </main>
</body>
</html>"""
    return html.encode("utf-8")


def handle_auth_get(handler: Any, path: str, qs: dict[str, list[str]]) -> bool:
    """Handle /auth/login, /auth/callback, /auth/logout. Returns True if handled."""
    if path not in ("/auth/login", "/auth/callback", "/auth/logout"):
        return False

    secure = _is_https(handler.headers)
    if not is_auth_enabled():
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Location", "/")
        handler.end_headers()
        return True

    if path == "/auth/logout":
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Set-Cookie", _format_cookie(SESSION_COOKIE, "", max_age=0, secure=secure))
        handler.send_header("Location", "/auth/login")
        handler.end_headers()
        return True

    base = _base_url(handler.headers)
    redirect_uri = f"{base}/auth/callback"

    if path == "/auth/login":
        next_path = _safe_next_path((qs.get("next") or ["/"])[0])
        nonce = secrets.token_urlsafe(24)
        state_tok = sign_payload({"nonce": nonce, "next": next_path, "exp": int(time.time()) + STATE_TTL_SEC})
        params = urllib.parse.urlencode({
            "client_id": _env("GOOGLE_CLIENT_ID"),
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": nonce,
            "prompt": "select_account",
        })
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Set-Cookie", _format_cookie(STATE_COOKIE, state_tok, max_age=STATE_TTL_SEC, secure=secure))
        handler.send_header("Location", f"{GOOGLE_AUTH_URL}?{params}")
        handler.end_headers()
        return True

    # /auth/callback
    if err := (qs.get("error") or [""])[0]:
        body = render_auth_page(
            title="sign-in cancelled",
            message=f"google returned: {err}",
            cta_href="/auth/login",
            cta_label="try signing in again",
        )
        handler.send_response(HTTPStatus.UNAUTHORIZED)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
        return True

    code = (qs.get("code") or [""])[0]
    got_state = (qs.get("state") or [""])[0]
    state_data = verify_payload(_read_cookie(handler.headers, STATE_COOKIE))
    if not code or not state_data or not hmac.compare_digest(got_state, str(state_data.get("nonce") or "")):
        body = render_auth_page(
            title="session expired",
            message="your sign-in request expired or had an invalid state token.",
            cta_href="/auth/login",
            cta_label="sign in with google",
        )
        handler.send_response(HTTPStatus.BAD_REQUEST)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
        return True

    try:
        info = _exchange_code_for_userinfo(code, redirect_uri)
    except Exception as exc:
        body = render_auth_page(
            title="authentication error",
            message=f"could not verify google account: {exc}",
            cta_href="/auth/login",
            cta_label="retry sign-in",
        )
        handler.send_response(HTTPStatus.BAD_GATEWAY)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
        return True

    email = str(info.get("email") or "").strip().lower()
    verified = bool(info.get("email_verified"))
    if not verified or email not in allowed_emails():
        body = render_auth_page(
            title="access denied",
            message=f"signed in as {email or 'unknown'}, which is not authorized for this private workspace.",
            cta_href="/auth/login",
            cta_label="switch google account",
        )
        handler.send_response(HTTPStatus.FORBIDDEN)
        handler.send_header("Set-Cookie", _format_cookie(STATE_COOKIE, "", max_age=0, secure=secure))
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
        return True

    sess_tok = sign_payload({
        "email": email,
        "name": str(info.get("name") or email),
        "picture": str(info.get("picture") or ""),
        "exp": int(time.time()) + SESSION_TTL_SEC,
    })
    next_path = _safe_next_path(str(state_data.get("next") or "/"))
    handler.send_response(HTTPStatus.FOUND)
    handler.send_header("Set-Cookie", _format_cookie(STATE_COOKIE, "", max_age=0, secure=secure))
    handler.send_header("Set-Cookie", _format_cookie(SESSION_COOKIE, sess_tok, max_age=SESSION_TTL_SEC, secure=secure))
    handler.send_header("Location", next_path)
    handler.end_headers()
    return True
