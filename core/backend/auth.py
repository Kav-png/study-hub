"""Zero-dependency owner gate (Google Sign-In OAuth 2.0 and/or secret ACCESS_CODE) for Cloud Run.

Disabled automatically on localhost unless Google OAuth env vars or ACCESS_CODE are configured.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html as html_lib
import json
import os
import secrets
import threading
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
CODE_MAX_ATTEMPTS = 8
CODE_WINDOW_SEC = 900  # 15 minutes

_EPHEMERAL_SECRET = secrets.token_hex(32)
_CODE_LOCK = threading.Lock()
_CODE_FAILS: dict[str, list[float]] = {}


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def allowed_emails() -> set[str]:
    raw = _env("ALLOWED_EMAILS") or _env("ALLOWED_EMAIL")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def google_oauth_enabled() -> bool:
    return bool(_env("GOOGLE_CLIENT_ID") and _env("GOOGLE_CLIENT_SECRET") and allowed_emails())


def access_code_enabled() -> bool:
    return bool(_env("ACCESS_CODE"))


def is_auth_enabled() -> bool:
    return google_oauth_enabled() or access_code_enabled()


def _access_code_fingerprint() -> str:
    code = _env("ACCESS_CODE")
    if not code:
        return ""
    return hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]


def _verify_access_code(submitted: str) -> bool:
    expected = _env("ACCESS_CODE")
    if not expected:
        return False
    sub_digest = hashlib.sha256(submitted.strip().encode("utf-8")).digest()
    exp_digest = hashlib.sha256(expected.encode("utf-8")).digest()
    return hmac.compare_digest(sub_digest, exp_digest)


def _owner_identity() -> tuple[str, str]:
    emails = sorted(allowed_emails())
    if emails:
        return emails[0], emails[0]
    return "owner@local", "owner"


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
    if "\r" in p or "\n" in p:
        return "/"
    if not p.startswith("/") or p.startswith("//") or p in ("/auth/login", "/auth/callback", "/auth/logout", "/auth/code"):
        return "/"
    return p


def _format_cookie(name: str, value: str, *, max_age: int, secure: bool) -> str:
    parts = [f"{name}={value}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={max_age}"]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def _client_ip(handler: Any) -> str:
    fwd = str(handler.headers.get("X-Forwarded-For") or "").split(",")[0].strip() if handler.headers else ""
    if fwd:
        return fwd
    addr = getattr(handler, "client_address", None)
    return str(addr[0]) if addr and len(addr) >= 1 else "unknown"


def _is_rate_limited(ip: str) -> bool:
    now = time.time()
    cutoff = now - CODE_WINDOW_SEC
    with _CODE_LOCK:
        recent = [t for t in _CODE_FAILS.get(ip, []) if t > cutoff]
        if recent:
            _CODE_FAILS[ip] = recent
        else:
            _CODE_FAILS.pop(ip, None)
        return len(recent) >= CODE_MAX_ATTEMPTS


def _record_code_failure(ip: str) -> None:
    now = time.time()
    cutoff = now - CODE_WINDOW_SEC
    with _CODE_LOCK:
        recent = [t for t in _CODE_FAILS.get(ip, []) if t > cutoff]
        recent.append(now)
        _CODE_FAILS[ip] = recent


def _clear_code_failures(ip: str) -> None:
    with _CODE_LOCK:
        _CODE_FAILS.pop(ip, None)


def get_authenticated_user(headers: Any) -> dict[str, Any] | None:
    """Return {email, name, picture, auth_method} if request carries a valid session cookie or Bearer token."""
    if not is_auth_enabled():
        return None
    tok = _read_cookie(headers, SESSION_COOKIE)
    if not tok and headers:
        auth_hdr = str(headers.get("Authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer "):
            tok = auth_hdr[7:].strip()
    data = verify_payload(tok)
    if not data:
        return None
    if data.get("auth_method") == "access_code":
        if not access_code_enabled():
            return None
        expected_fp = _access_code_fingerprint()
        if not expected_fp or not hmac.compare_digest(str(data.get("code_fp") or ""), expected_fp):
            return None
        owner_email, owner_name = _owner_identity()
        return {
            "email": str(data.get("email") or owner_email),
            "name": str(data.get("name") or owner_name),
            "picture": "",
            "auth_method": "access_code",
        }
    if not google_oauth_enabled():
        return None
    email = str(data.get("email") or "").strip().lower()
    if not email or email not in allowed_emails():
        return None
    return {
        "email": email,
        "name": str(data.get("name") or email),
        "picture": str(data.get("picture") or ""),
        "auth_method": "google",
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


def render_auth_page(
    *,
    title: str,
    message: str,
    cta_href: str = "/auth/login",
    cta_label: str = "sign in with google",
    next_path: str = "/",
    error_message: str = "",
    show_code_form: bool = True,
) -> bytes:
    safe_next = _safe_next_path(next_path)
    show_google = google_oauth_enabled()
    show_code = access_code_enabled() and show_code_form

    google_btn_html = ""
    if show_google:
        google_btn_html = f"""
    <a class="btn" href="{html_lib.escape(cta_href)}">
      <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
        <path fill="#4285F4" d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.51h6.47a5.54 5.54 0 0 1-2.4 3.63v3h3.88c2.27-2.09 3.54-5.17 3.54-8.87z"/>
        <path fill="#34A853" d="M12 24c3.24 0 5.96-1.07 7.95-2.91l-3.88-3c-1.08.72-2.45 1.15-4.07 1.15-3.13 0-5.78-2.11-6.73-4.96H1.26v3.1A12 12 0 0 0 12 24z"/>
        <path fill="#FBBC05" d="M5.27 14.28A7.2 7.2 0 0 1 4.9 12c0-.79.14-1.56.37-2.28v-3.1H1.26A12 12 0 0 0 0 12c0 1.94.46 3.77 1.26 5.38l4.01-3.1z"/>
        <path fill="#EA4335" d="M12 4.75c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.23 0 12 0A12 12 0 0 0 1.26 6.62l4.01 3.1C6.22 6.86 8.87 4.75 12 4.75z"/>
      </svg>
      <span>{html_lib.escape(cta_label)}</span>
    </a>"""

    divider_html = '<div class="divider"><span>or unlock with access code</span></div>' if (show_google and show_code) else ""
    err_html = f'<div class="err">{html_lib.escape(error_message)}</div>' if error_message else ""
    code_form_html = ""
    if show_code:
        code_form_html = f"""
    {divider_html}
    {err_html}
    <form class="code-form" method="POST" action="/auth/code">
      <input type="hidden" name="next" value="{html_lib.escape(safe_next)}" />
      <input class="code-input" type="password" name="code" placeholder="enter secret access code" autocomplete="current-password" required autofocus />
      <button class="btn btn-accent" type="submit">unlock workspace</button>
    </form>"""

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
    p {{ margin: 0 0 20px; color: #a1a1a6; font-size: 13.5px; text-transform: lowercase; }}
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 9px;
      width: 100%; padding: 11px 16px; border-radius: 10px; border: 0; cursor: pointer;
      text-decoration: none; background: #ffffff; color: #141416; font-weight: 600; font-size: 13.5px;
      transition: transform 120ms ease, opacity 120ms ease; text-transform: lowercase;
    }}
    .btn:hover {{ opacity: 0.92; transform: translateY(-1px); }}
    .btn-accent {{ background: #0a84ff; color: #ffffff; }}
    .divider {{
      display: flex; align-items: center; gap: 10px; margin: 16px 0 14px;
      color: #6e6e73; font-size: 11.5px; text-transform: lowercase;
    }}
    .divider::before, .divider::after {{ content: ""; flex: 1; height: 1px; background: rgba(255,255,255,0.09); }}
    .code-form {{ display: flex; flex-direction: column; gap: 10px; }}
    .code-input {{
      width: 100%; padding: 11px 13px; border-radius: 10px;
      border: 1px solid rgba(255,255,255,0.12); background: #141416; color: #f5f5f7;
      font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 13.5px; outline: none;
    }}
    .code-input:focus {{ border-color: #0a84ff; }}
    .err {{
      margin-bottom: 10px; padding: 8px 11px; border-radius: 8px;
      background: rgba(255,69,58,0.14); border: 1px solid rgba(255,69,58,0.35);
      color: #ff6961; font-size: 12.5px; text-transform: lowercase;
    }}
  </style>
</head>
<body>
  <main class="card">
    <div class="badge">private study hub</div>
    <h1>{html_lib.escape(title)}</h1>
    <p>{html_lib.escape(message)}</p>
    {google_btn_html}
    {code_form_html}
  </main>
</body>
</html>"""
    return html.encode("utf-8")


def _send_html(handler: Any, status: int, body: bytes, *, extra_headers: list[tuple[str, str]] | None = None) -> None:
    handler.send_response(status)
    for k, v in (extra_headers or []):
        handler.send_header(k, v)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def handle_auth_post(handler: Any, path: str) -> bool:
    """Handle POST /auth/code. Returns True if handled."""
    if path != "/auth/code":
        return False
    if not access_code_enabled():
        handler.send_response(HTTPStatus.NOT_FOUND)
        handler.end_headers()
        return True

    ip = _client_ip(handler)
    wants_json = "application/json" in (handler.headers.get("Accept") or "").lower()

    if _is_rate_limited(ip):
        if wants_json:
            raw = json.dumps({"error": "too many invalid attempts — wait 15 minutes."}).encode("utf-8")
            handler.send_response(HTTPStatus.TOO_MANY_REQUESTS)
            handler.send_header("Content-Type", "application/json; charset=utf-8")
            handler.send_header("Content-Length", str(len(raw)))
            handler.end_headers()
            handler.wfile.write(raw)
        else:
            body = render_auth_page(
                title="too many attempts",
                message="access code entry is temporarily locked for 15 minutes.",
                show_code_form=False,
            )
            _send_html(handler, HTTPStatus.TOO_MANY_REQUESTS, body)
        return True

    length = min(4096, max(0, int(handler.headers.get("Content-Length") or 0)))
    raw_body = handler.rfile.read(length).decode("utf-8", errors="replace") if length else ""
    ctype = (handler.headers.get("Content-Type") or "").lower()
    submitted = ""
    next_raw = "/"
    if "application/json" in ctype:
        try:
            obj = json.loads(raw_body or "{}")
        except json.JSONDecodeError:
            obj = {}
        if isinstance(obj, dict):
            submitted = str(obj.get("code") or "")
            next_raw = str(obj.get("next") or "/")
    else:
        form = urllib.parse.parse_qs(raw_body, keep_blank_values=True)
        submitted = (form.get("code") or [""])[0]
        next_raw = (form.get("next") or ["/"])[0]

    next_path = _safe_next_path(next_raw)
    if not _verify_access_code(submitted):
        _record_code_failure(ip)
        if wants_json:
            raw = json.dumps({"error": "invalid access code"}).encode("utf-8")
            handler.send_response(HTTPStatus.UNAUTHORIZED)
            handler.send_header("Content-Type", "application/json; charset=utf-8")
            handler.send_header("Content-Length", str(len(raw)))
            handler.end_headers()
            handler.wfile.write(raw)
        else:
            body = render_auth_page(
                title="sign in to study hub",
                message="enter your secret access code or sign in with your owner google account.",
                cta_href=f"/auth/login?next={urllib.parse.quote(next_path, safe='')}",
                next_path=next_path,
                error_message="invalid access code — try again.",
            )
            _send_html(handler, HTTPStatus.UNAUTHORIZED, body)
        return True

    _clear_code_failures(ip)
    secure = _is_https(handler.headers)
    owner_email, owner_name = _owner_identity()
    sess_tok = sign_payload({
        "email": owner_email,
        "name": owner_name,
        "picture": "",
        "auth_method": "access_code",
        "code_fp": _access_code_fingerprint(),
        "exp": int(time.time()) + SESSION_TTL_SEC,
    })
    cookie_hdr = _format_cookie(SESSION_COOKIE, sess_tok, max_age=SESSION_TTL_SEC, secure=secure)
    if wants_json:
        raw = json.dumps({"ok": True, "next": next_path}).encode("utf-8")
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Set-Cookie", cookie_hdr)
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)
    else:
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Set-Cookie", cookie_hdr)
        handler.send_header("Location", next_path)
        handler.end_headers()
    return True


def handle_auth_get(handler: Any, path: str, qs: dict[str, list[str]]) -> bool:
    """Handle /auth/login, /auth/callback, /auth/logout, /auth/sync-link. Returns True if handled."""
    if path not in ("/auth/login", "/auth/callback", "/auth/logout", "/auth/sync-link"):
        return False

    secure = _is_https(handler.headers)
    if not is_auth_enabled():
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Location", "/")
        handler.end_headers()
        return True

    if path == "/auth/sync-link":
        redirect_target = (qs.get("redirect") or [""])[0].strip()
        if not (redirect_target.startswith("http://127.0.0.1:") or redirect_target.startswith("http://localhost:")):
            handler.send_response(HTTPStatus.BAD_REQUEST)
            handler.end_headers()
            return True
        user = get_authenticated_user(handler.headers)
        if not user:
            next_url = f"/auth/sync-link?redirect={urllib.parse.quote(redirect_target, safe='')}"
            if access_code_enabled():
                body = render_auth_page(
                    title="unlock cloud sync",
                    message="enter your secret access code or sign in with google to link local sync.",
                    cta_href=f"/auth/login?next={urllib.parse.quote(next_url, safe='')}",
                    next_path=next_url,
                )
                _send_html(handler, HTTPStatus.OK, body)
                return True
            handler.send_response(HTTPStatus.FOUND)
            handler.send_header("Location", f"/auth/login?next={urllib.parse.quote(next_url, safe='')}")
            handler.end_headers()
            return True
        sync_tok = sign_payload({
            "email": user["email"],
            "name": user["name"],
            "scope": "sync",
            "exp": int(time.time()) + SESSION_TTL_SEC,
        })
        sep = "&" if "?" in redirect_target else "?"
        dest = f"{redirect_target}{sep}token={urllib.parse.quote(sync_tok, safe='')}&email={urllib.parse.quote(user['email'], safe='')}"
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Location", dest)
        handler.end_headers()
        return True

    if path == "/auth/logout":
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Set-Cookie", _format_cookie(SESSION_COOKIE, "", max_age=0, secure=secure))
        handler.send_header("Location", "/")
        handler.end_headers()
        return True

    if not google_oauth_enabled():
        handler.send_response(HTTPStatus.FOUND)
        handler.send_header("Location", "/")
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
        _send_html(handler, HTTPStatus.UNAUTHORIZED, body)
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
        _send_html(handler, HTTPStatus.BAD_REQUEST, body)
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
        _send_html(handler, HTTPStatus.BAD_GATEWAY, body)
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
        _send_html(
            handler,
            HTTPStatus.FORBIDDEN,
            body,
            extra_headers=[("Set-Cookie", _format_cookie(STATE_COOKIE, "", max_age=0, secure=secure))],
        )
        return True

    sess_tok = sign_payload({
        "email": email,
        "name": str(info.get("name") or email),
        "picture": str(info.get("picture") or ""),
        "auth_method": "google",
        "exp": int(time.time()) + SESSION_TTL_SEC,
    })
    next_path = _safe_next_path(str(state_data.get("next") or "/"))
    handler.send_response(HTTPStatus.FOUND)
    handler.send_header("Set-Cookie", _format_cookie(STATE_COOKIE, "", max_age=0, secure=secure))
    handler.send_header("Set-Cookie", _format_cookie(SESSION_COOKIE, sess_tok, max_age=SESSION_TTL_SEC, secure=secure))
    handler.send_header("Location", next_path)
    handler.end_headers()
    return True
