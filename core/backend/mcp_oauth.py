"""Zero-dependency OAuth 2.1 + PKCE + Dynamic Client Registration (DCR) for Study Hub MCP.

Provides RFC 9728 Protected Resource Metadata, RFC 8414 Authorization Server Metadata,
RFC 7591 Dynamic Client Registration (stateless HMAC-signed client IDs), optional static
pre-registered client credentials, owner consent UI, and stateless Bearer token issuance.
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
import urllib.parse
from http import HTTPStatus
from typing import Any

from core.backend import auth

SUPPORTED_SCOPES = ("mcp:read", "mcp:gcal")
DEFAULT_SCOPE = "mcp:read mcp:gcal"
CODE_TTL_SEC = 120
CONSENT_TTL_SEC = 600
ACCESS_TTL_SEC = 3600
REFRESH_TTL_SEC = 30 * 24 * 3600
DCR_CLIENT_TTL_SEC = 365 * 24 * 3600
MAX_OAUTH_BODY_BYTES = 16384

_USED_CODES_LOCK = threading.Lock()
_USED_CODES: dict[str, float] = {}


def cors_headers() -> list[tuple[str, str]]:
    return [
        ("Access-Control-Allow-Origin", "*"),
        ("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS"),
        (
            "Access-Control-Allow-Headers",
            "Authorization, Content-Type, Accept, MCP-Protocol-Version, Mcp-Session-Id",
        ),
        ("Access-Control-Expose-Headers", "Mcp-Session-Id, WWW-Authenticate"),
        ("Access-Control-Max-Age", "86400"),
    ]


def send_cors_preflight(handler: Any) -> None:
    handler.send_response(HTTPStatus.NO_CONTENT)
    for k, v in cors_headers():
        handler.send_header(k, v)
    handler.send_header("Content-Length", "0")
    handler.end_headers()


def _send_json(
    handler: Any,
    payload: Any,
    status: int = HTTPStatus.OK,
    *,
    extra_headers: list[tuple[str, str]] | None = None,
) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    for k, v in cors_headers():
        handler.send_header(k, v)
    for k, v in (extra_headers or []):
        handler.send_header(k, v)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Pragma", "no-cache")
    handler.end_headers()
    handler.wfile.write(raw)


def _send_html(handler: Any, status: int, body: bytes) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def _send_redirect(handler: Any, location: str) -> None:
    handler.send_response(HTTPStatus.FOUND)
    handler.send_header("Location", location)
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()


def www_authenticate_header(headers: Any) -> str:
    base = auth._base_url(headers)
    return (
        f'Bearer realm="study-hub", '
        f'resource_metadata="{base}/.well-known/oauth-protected-resource", '
        f'scope="{DEFAULT_SCOPE}"'
    )


def _normalize_resource(url: str) -> str:
    return (url or "").strip().rstrip("/")


def _is_allowed_resource(headers: Any, resource: str) -> bool:
    if not resource:
        return True
    norm = _normalize_resource(resource)
    base = _normalize_resource(auth._base_url(headers))
    return norm in (base, f"{base}/mcp")


def _is_valid_redirect_uri(uri: str) -> bool:
    if not isinstance(uri, str):
        return False
    clean = uri.strip()
    if not clean or clean != uri or len(clean) > 512 or any(ch.isspace() for ch in clean):
        return False
    try:
        parsed = urllib.parse.urlparse(clean)
    except ValueError:
        return False
    if parsed.fragment:
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    if parsed.scheme == "https":
        return True
    if parsed.scheme == "http" and host in ("localhost", "127.0.0.1", "::1"):
        return True
    return False


def _derive_client_secret(client_id: str) -> str:
    digest = hmac.new(auth._signing_key(), f"mcp-secret:{client_id}".encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _is_default_static_redirect(uri: str) -> bool:
    if not _is_valid_redirect_uri(uri):
        return False
    parsed = urllib.parse.urlparse(uri)
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and host in ("localhost", "127.0.0.1", "::1"):
        return True
    if uri == "https://vertexaisearch.cloud.google.com/oauth-redirect":
        return True
    if parsed.scheme == "https" and (
        host == "oauth-redirect.googleusercontent.com"
        or host.endswith(".googleusercontent.com")
        or host == "gemini.google.com"
    ):
        return True
    return False


def _resolve_client(client_id: str) -> dict[str, Any] | None:
    cid = (client_id or "").strip()
    if not cid:
        return None
    if cid.startswith("dcr."):
        data = auth.verify_payload(cid[4:])
        if not data or data.get("t") != "c":
            return None
        redirects = data.get("r")
        if not isinstance(redirects, list) or not redirects or not all(_is_valid_redirect_uri(r) for r in redirects):
            return None
        method = str(data.get("m") or "none")
        if method not in ("none", "client_secret_post", "client_secret_basic"):
            return None
        secret = _derive_client_secret(cid) if method != "none" else ""
        return {
            "client_id": cid,
            "name": str(data.get("n") or "mcp client"),
            "redirect_uris": list(redirects),
            "auth_method": method,
            "client_secret": secret,
            "static": False,
        }

    static_id = os.environ.get("MCP_OAUTH_CLIENT_ID", "").strip()
    if static_id and hmac.compare_digest(cid, static_id):
        static_secret = os.environ.get("MCP_OAUTH_CLIENT_SECRET", "").strip()
        raw_redirects = os.environ.get("MCP_OAUTH_REDIRECT_URIS", "").strip()
        explicit_redirects = [u.strip() for u in raw_redirects.split(",") if u.strip()] if raw_redirects else []
        return {
            "client_id": static_id,
            "name": "configured mcp client",
            "redirect_uris": explicit_redirects,
            "auth_method": "client_secret_post" if static_secret else "none",
            "client_secret": static_secret,
            "static": True,
        }
    return None


def _redirect_allowed_for_client(client: dict[str, Any], redirect_uri: str) -> bool:
    if not _is_valid_redirect_uri(redirect_uri):
        return False
    if client.get("redirect_uris"):
        return redirect_uri in client["redirect_uris"]
    if client.get("static"):
        return _is_default_static_redirect(redirect_uri)
    return False


def _filter_scope(raw_scope: str) -> str:
    requested = [s for s in (raw_scope or "").split() if s]
    if not requested:
        return DEFAULT_SCOPE
    kept = [s for s in SUPPORTED_SCOPES if s in requested]
    return " ".join(kept) if kept else "mcp:read"


def _current_owner(headers: Any) -> dict[str, Any] | None:
    if not auth.is_auth_enabled():
        return {"email": "owner@local", "name": "owner", "auth_method": "local"}
    return auth.get_authenticated_user(headers)


def _is_owner_claim_valid(payload: dict[str, Any]) -> bool:
    if not auth.is_auth_enabled():
        return True
    am = str(payload.get("am") or payload.get("auth_method") or "")
    if am == "access_code":
        if not auth.access_code_enabled():
            return False
        expected_fp = auth._access_code_fingerprint()
        return bool(expected_fp) and hmac.compare_digest(str(payload.get("fp") or ""), expected_fp)
    if am == "google":
        if not auth.google_oauth_enabled():
            return False
        email = str(payload.get("email") or "").strip().lower()
        return bool(email) and email in auth.allowed_emails()
    return False


def _record_used_code(jti: str, exp: int) -> bool:
    """Return True if jti was unused and is now marked used; False on replay."""
    now = time.time()
    with _USED_CODES_LOCK:
        stale = [k for k, v in _USED_CODES.items() if v <= now]
        for k in stale:
            _USED_CODES.pop(k, None)
        if jti in _USED_CODES:
            return False
        _USED_CODES[jti] = float(exp)
        return True


def _redirect_with_params(redirect_uri: str, params: dict[str, str]) -> str:
    parsed = urllib.parse.urlparse(redirect_uri)
    existing = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    merged = existing + [(k, v) for k, v in params.items() if v is not None and v != ""]
    new_query = urllib.parse.urlencode(merged)
    return urllib.parse.urlunparse(parsed._replace(query=new_query))


def _render_oauth_error_page(title: str, message: str) -> bytes:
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
      width: 100%; max-width: 420px; padding: 28px 26px; border-radius: 16px;
      background: #1c1c1e; border: 1px solid rgba(255,255,255,0.09);
      box-shadow: 0 24px 64px rgba(0,0,0,0.55); text-align: center;
    }}
    h1 {{ margin: 0 0 8px; font-size: 19px; font-weight: 600; text-transform: lowercase; }}
    p {{ margin: 0; color: #a1a1a6; font-size: 13.5px; text-transform: lowercase; }}
  </style>
</head>
<body>
  <main class="card">
    <h1>{html_lib.escape(title)}</h1>
    <p>{html_lib.escape(message)}</p>
  </main>
</body>
</html>"""
    return html.encode("utf-8")


def _render_consent_page(
    *,
    client_name: str,
    redirect_host: str,
    owner_email: str,
    scope_str: str,
    consent_token: str,
) -> bytes:
    scope_items = []
    for sc in scope_str.split():
        if sc == "mcp:read":
            desc = "read study hub schedules, deadlines, notes, progress, and google calendar/tasks"
        elif sc == "mcp:gcal":
            desc = "sync study plans and deadlines to google calendar and manage google tasks"
        else:
            desc = sc
        scope_items.append(
            f'<li><code>{html_lib.escape(sc)}</code><span>{html_lib.escape(desc)}</span></li>'
        )
    scopes_html = "".join(scope_items)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>authorize mcp access — study hub</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px;
      background: #141416; color: #f5f5f7;
      font: 14px/1.55 -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", system-ui, sans-serif;
    }}
    .card {{
      width: 100%; max-width: 440px; padding: 28px 26px; border-radius: 16px;
      background: #1c1c1e; border: 1px solid rgba(255,255,255,0.09);
      box-shadow: 0 24px 64px rgba(0,0,0,0.55);
    }}
    .badge {{
      display: inline-flex; align-items: center; padding: 4px 10px; border-radius: 999px;
      background: rgba(10,132,255,0.14); color: #64b5ff; font-size: 11.5px; font-weight: 500;
      margin-bottom: 12px; text-transform: lowercase;
    }}
    h1 {{ margin: 0 0 8px; font-size: 20px; font-weight: 600; text-transform: lowercase; }}
    p {{ margin: 0 0 16px; color: #a1a1a6; font-size: 13.5px; text-transform: lowercase; }}
    .meta {{
      margin-bottom: 16px; padding: 10px 12px; border-radius: 10px;
      background: #141416; border: 1px solid rgba(255,255,255,0.08);
      font-size: 12.5px; color: #d1d1d6;
    }}
    .meta div + div {{ margin-top: 4px; }}
    .scopes {{
      list-style: none; padding: 0; margin: 0 0 20px; display: flex; flex-direction: column; gap: 8px;
    }}
    .scopes li {{
      display: flex; flex-direction: column; gap: 3px; padding: 10px 12px; border-radius: 10px;
      background: #141416; border: 1px solid rgba(255,255,255,0.08);
    }}
    .scopes code {{ color: #64b5ff; font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 12px; }}
    .scopes span {{ color: #a1a1a6; font-size: 12.5px; text-transform: lowercase; }}
    .actions {{ display: flex; gap: 10px; }}
    .btn {{
      flex: 1; padding: 11px 16px; border-radius: 10px; border: 0; cursor: pointer;
      font-weight: 600; font-size: 13.5px; text-transform: lowercase;
    }}
    .btn-primary {{ background: #0a84ff; color: #ffffff; }}
    .btn-secondary {{ background: rgba(255,255,255,0.08); color: #f5f5f7; }}
  </style>
</head>
<body>
  <main class="card">
    <div class="badge">study hub mcp</div>
    <h1>authorize mcp access</h1>
    <p><strong>{html_lib.escape(client_name)}</strong> is requesting permission to connect to your study hub workspace.</p>
    <div class="meta">
      <div>signed in as: <code>{html_lib.escape(owner_email)}</code></div>
      <div>redirect target: <code>{html_lib.escape(redirect_host)}</code></div>
    </div>
    <ul class="scopes">{scopes_html}</ul>
    <form method="POST" action="/oauth/authorize" class="actions">
      <input type="hidden" name="consent_token" value="{html_lib.escape(consent_token)}" />
      <button class="btn btn-secondary" type="submit" name="decision" value="deny">deny</button>
      <button class="btn btn-primary" type="submit" name="decision" value="approve">allow access</button>
    </form>
  </main>
</body>
</html>"""
    return html.encode("utf-8")


def _read_raw_body(handler: Any, max_bytes: int = MAX_OAUTH_BODY_BYTES) -> bytes:
    length = max(0, int(handler.headers.get("Content-Length") or 0))
    if length > max_bytes:
        raise ValueError("request body too large")
    return handler.rfile.read(length) if length else b""


def _handle_register(handler: Any) -> None:
    try:
        raw = _read_raw_body(handler)
        body = json.loads(raw.decode("utf-8") or "{}")
    except ValueError:
        _send_json(handler, {"error": "invalid_client_metadata", "error_description": "invalid request body"}, status=HTTPStatus.BAD_REQUEST)
        return
    if not isinstance(body, dict):
        _send_json(handler, {"error": "invalid_client_metadata", "error_description": "expected json object"}, status=HTTPStatus.BAD_REQUEST)
        return

    redirect_uris = body.get("redirect_uris")
    if (
        not isinstance(redirect_uris, list)
        or not redirect_uris
        or len(redirect_uris) > 10
        or not all(isinstance(u, str) and _is_valid_redirect_uri(u) for u in redirect_uris)
    ):
        _send_json(
            handler,
            {"error": "invalid_redirect_uri", "error_description": "redirect_uris must be 1..10 valid https or localhost http URIs"},
            status=HTTPStatus.BAD_REQUEST,
        )
        return

    auth_method = str(body.get("token_endpoint_auth_method") or "none").strip()
    if auth_method not in ("none", "client_secret_post", "client_secret_basic"):
        _send_json(
            handler,
            {"error": "invalid_client_metadata", "error_description": "unsupported token_endpoint_auth_method"},
            status=HTTPStatus.BAD_REQUEST,
        )
        return

    client_name = (str(body.get("client_name") or "mcp client").strip()[:120]) or "mcp client"
    now = int(time.time())
    client_id = "dcr." + auth.sign_payload({
        "t": "c",
        "n": client_name,
        "r": redirect_uris,
        "m": auth_method,
        "exp": now + DCR_CLIENT_TTL_SEC,
    })
    resp: dict[str, Any] = {
        "client_id": client_id,
        "client_id_issued_at": now,
        "client_name": client_name,
        "redirect_uris": redirect_uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": auth_method,
        "scope": DEFAULT_SCOPE,
    }
    if auth_method != "none":
        resp["client_secret"] = _derive_client_secret(client_id)
        resp["client_secret_expires_at"] = 0
    _send_json(handler, resp, status=HTTPStatus.CREATED)


def _handle_authorize_get(handler: Any, qs: dict[str, list[str]]) -> None:
    response_type = (qs.get("response_type") or [""])[0].strip()
    client_id = (qs.get("client_id") or [""])[0].strip()
    redirect_uri = (qs.get("redirect_uri") or [""])[0].strip()
    state = (qs.get("state") or [""])[0]
    code_challenge = (qs.get("code_challenge") or [""])[0].strip()
    code_challenge_method = (qs.get("code_challenge_method") or [""])[0].strip()
    raw_scope = (qs.get("scope") or [""])[0].strip()
    raw_resource = (qs.get("resource") or [""])[0].strip()

    client = _resolve_client(client_id)
    if not client or not _redirect_allowed_for_client(client, redirect_uri):
        _send_html(
            handler,
            HTTPStatus.BAD_REQUEST,
            _render_oauth_error_page("invalid oauth client", "unknown client_id or unauthorized redirect_uri."),
        )
        return

    if response_type != "code":
        _send_redirect(handler, _redirect_with_params(redirect_uri, {"error": "unsupported_response_type", "state": state}))
        return

    if code_challenge:
        if code_challenge_method != "S256" or len(code_challenge) < 32 or len(code_challenge) > 128:
            _send_redirect(handler, _redirect_with_params(redirect_uri, {"error": "invalid_request", "error_description": "invalid S256 code_challenge", "state": state}))
            return
    elif client["auth_method"] == "none":
        _send_redirect(handler, _redirect_with_params(redirect_uri, {"error": "invalid_request", "error_description": "PKCE S256 code_challenge required", "state": state}))
        return

    if not _is_allowed_resource(handler.headers, raw_resource):
        _send_redirect(handler, _redirect_with_params(redirect_uri, {"error": "invalid_target", "error_description": "resource mismatch", "state": state}))
        return

    owner = _current_owner(handler.headers)
    if owner is None:
        next_url = handler.path if (handler.path.startswith("/") and "\r" not in handler.path and "\n" not in handler.path) else "/"
        body = auth.render_auth_page(
            title="authorize mcp access",
            message=f"sign in to approve mcp access for {client['name']}.",
            cta_href=f"/auth/login?next={urllib.parse.quote(next_url, safe='')}",
            next_path=next_url,
        )
        _send_html(handler, HTTPStatus.OK, body)
        return

    granted_scope = _filter_scope(raw_scope)
    norm_res = _normalize_resource(raw_resource)
    consent_token = auth.sign_payload({
        "t": "consent",
        "cid": client["client_id"],
        "r": redirect_uri,
        "st": state,
        "cc": code_challenge,
        "sc": granted_scope,
        "res": norm_res,
        "sub": owner["email"],
        "exp": int(time.time()) + CONSENT_TTL_SEC,
    })
    redirect_host = urllib.parse.urlparse(redirect_uri).netloc or redirect_uri
    page = _render_consent_page(
        client_name=client["name"],
        redirect_host=redirect_host,
        owner_email=owner["email"],
        scope_str=granted_scope,
        consent_token=consent_token,
    )
    _send_html(handler, HTTPStatus.OK, page)


def _handle_authorize_post(handler: Any) -> None:
    try:
        raw = _read_raw_body(handler).decode("utf-8", errors="replace")
    except ValueError:
        _send_html(handler, HTTPStatus.BAD_REQUEST, _render_oauth_error_page("invalid request", "request body too large."))
        return
    form = urllib.parse.parse_qs(raw, keep_blank_values=True)
    consent_token = (form.get("consent_token") or [""])[0].strip()
    decision = (form.get("decision") or [""])[0].strip().lower()

    owner = _current_owner(handler.headers)
    if owner is None:
        _send_html(handler, HTTPStatus.UNAUTHORIZED, _render_oauth_error_page("session expired", "sign in again to authorize mcp access."))
        return

    consent = auth.verify_payload(consent_token)
    if not consent or consent.get("t") != "consent" or consent.get("sub") != owner["email"]:
        _send_html(handler, HTTPStatus.BAD_REQUEST, _render_oauth_error_page("authorization expired", "please restart the mcp connection from your client."))
        return

    redirect_uri = str(consent.get("r") or "")
    client = _resolve_client(str(consent.get("cid") or ""))
    if not client or not _redirect_allowed_for_client(client, redirect_uri):
        _send_html(handler, HTTPStatus.BAD_REQUEST, _render_oauth_error_page("invalid oauth client", "redirect target is no longer valid."))
        return

    state = str(consent.get("st") or "")
    if decision != "approve":
        _send_redirect(handler, _redirect_with_params(redirect_uri, {"error": "access_denied", "state": state}))
        return

    code_payload: dict[str, Any] = {
        "t": "code",
        "jti": secrets.token_urlsafe(12),
        "cid": client["client_id"],
        "r": redirect_uri,
        "cc": str(consent.get("cc") or ""),
        "sc": str(consent.get("sc") or DEFAULT_SCOPE),
        "res": str(consent.get("res") or ""),
        "email": owner["email"],
        "name": owner["name"],
        "am": owner.get("auth_method") or "local",
        "exp": int(time.time()) + CODE_TTL_SEC,
    }
    if code_payload["am"] == "access_code":
        code_payload["fp"] = auth._access_code_fingerprint()

    code = "mcpc." + auth.sign_payload(code_payload)
    _send_redirect(handler, _redirect_with_params(redirect_uri, {"code": code, "state": state}))


def _extract_client_credentials(handler: Any, params: dict[str, str]) -> tuple[str, str, bool]:
    """Return (client_id, client_secret, had_basic_error)."""
    body_cid = (params.get("client_id") or "").strip()
    body_secret = params.get("client_secret") or ""
    auth_hdr = str(handler.headers.get("Authorization") or "").strip()
    if auth_hdr.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(auth_hdr[6:].strip(), validate=True).decode("utf-8")
            if ":" not in decoded:
                return "", "", True
            raw_cid, raw_secret = decoded.split(":", 1)
            basic_cid = urllib.parse.unquote_plus(raw_cid)
            basic_secret = urllib.parse.unquote_plus(raw_secret)
        except Exception:
            return "", "", True
        if body_cid and body_cid != basic_cid:
            return "", "", True
        return basic_cid, basic_secret, False
    return body_cid, body_secret, False


def _issue_token_pair(
    *,
    client_id: str,
    scope: str,
    resource: str,
    email: str,
    name: str,
    am: str,
    fp: str = "",
) -> dict[str, Any]:
    now = int(time.time())
    base_claims: dict[str, Any] = {
        "cid": client_id,
        "sc": scope,
        "res": resource,
        "email": email,
        "name": name,
        "am": am,
    }
    if fp:
        base_claims["fp"] = fp
    access_token = "mcpa." + auth.sign_payload({**base_claims, "t": "access", "exp": now + ACCESS_TTL_SEC})
    refresh_token = "mcpr." + auth.sign_payload({**base_claims, "t": "refresh", "exp": now + REFRESH_TTL_SEC})
    return {
        "access_token": access_token,
        "token_type": "Bearer",
        "expires_in": ACCESS_TTL_SEC,
        "refresh_token": refresh_token,
        "scope": scope,
    }


def _verify_pkce_s256(verifier: str, challenge: str) -> bool:
    if not verifier or not challenge or len(verifier) < 43 or len(verifier) > 128:
        return False
    digest = hashlib.sha256(verifier.encode("ascii", errors="strict")).digest()
    computed = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return hmac.compare_digest(computed, challenge)


def _handle_token_post(handler: Any) -> None:
    try:
        raw = _read_raw_body(handler).decode("utf-8", errors="replace")
    except ValueError:
        _send_json(handler, {"error": "invalid_request", "error_description": "request body too large"}, status=HTTPStatus.BAD_REQUEST)
        return

    ctype = (handler.headers.get("Content-Type") or "").lower()
    params: dict[str, str] = {}
    if "application/json" in ctype:
        try:
            obj = json.loads(raw or "{}")
        except json.JSONDecodeError:
            _send_json(handler, {"error": "invalid_request", "error_description": "invalid json body"}, status=HTTPStatus.BAD_REQUEST)
            return
        if isinstance(obj, dict):
            params = {str(k): str(v) for k, v in obj.items() if v is not None}
    else:
        parsed = urllib.parse.parse_qs(raw, keep_blank_values=True)
        params = {k: (v[0] if v else "") for k, v in parsed.items()}

    req_cid, req_secret, basic_err = _extract_client_credentials(handler, params)
    if basic_err:
        _send_json(handler, {"error": "invalid_client", "error_description": "malformed client credentials"}, status=HTTPStatus.UNAUTHORIZED)
        return

    grant_type = (params.get("grant_type") or "").strip()
    if grant_type == "authorization_code":
        raw_code = (params.get("code") or "").strip()
        if not raw_code.startswith("mcpc."):
            _send_json(handler, {"error": "invalid_grant", "error_description": "invalid authorization code"}, status=HTTPStatus.BAD_REQUEST)
            return
        code_data = auth.verify_payload(raw_code[5:])
        if not code_data or code_data.get("t") != "code":
            _send_json(handler, {"error": "invalid_grant", "error_description": "expired or invalid authorization code"}, status=HTTPStatus.BAD_REQUEST)
            return

        cid = str(code_data.get("cid") or "")
        client = _resolve_client(cid)
        if not client or (req_cid and req_cid != cid):
            _send_json(handler, {"error": "invalid_client", "error_description": "client mismatch"}, status=HTTPStatus.UNAUTHORIZED)
            return
        if client["auth_method"] != "none":
            if not req_secret or not hmac.compare_digest(req_secret, client["client_secret"]):
                _send_json(handler, {"error": "invalid_client", "error_description": "invalid client_secret"}, status=HTTPStatus.UNAUTHORIZED)
                return

        redirect_uri = (params.get("redirect_uri") or "").strip()
        if redirect_uri and redirect_uri != str(code_data.get("r") or ""):
            _send_json(handler, {"error": "invalid_grant", "error_description": "redirect_uri mismatch"}, status=HTTPStatus.BAD_REQUEST)
            return

        req_res = _normalize_resource(params.get("resource") or "")
        code_res = str(code_data.get("res") or "")
        if req_res and not _is_allowed_resource(handler.headers, req_res):
            _send_json(handler, {"error": "invalid_target", "error_description": "invalid resource"}, status=HTTPStatus.BAD_REQUEST)
            return
        if req_res and code_res and req_res != code_res:
            _send_json(handler, {"error": "invalid_grant", "error_description": "resource mismatch"}, status=HTTPStatus.BAD_REQUEST)
            return

        challenge = str(code_data.get("cc") or "")
        if challenge:
            verifier = (params.get("code_verifier") or "").strip()
            try:
                ok_pkce = _verify_pkce_s256(verifier, challenge)
            except UnicodeEncodeError:
                ok_pkce = False
            if not ok_pkce:
                _send_json(handler, {"error": "invalid_grant", "error_description": "PKCE code_verifier mismatch"}, status=HTTPStatus.BAD_REQUEST)
                return

        if not _is_owner_claim_valid(code_data):
            _send_json(handler, {"error": "invalid_grant", "error_description": "owner authorization revoked"}, status=HTTPStatus.BAD_REQUEST)
            return

        jti = str(code_data.get("jti") or "")
        if not jti or not _record_used_code(jti, int(code_data.get("exp") or 0)):
            _send_json(handler, {"error": "invalid_grant", "error_description": "authorization code already used"}, status=HTTPStatus.BAD_REQUEST)
            return

        tokens = _issue_token_pair(
            client_id=cid,
            scope=str(code_data.get("sc") or DEFAULT_SCOPE),
            resource=code_res or req_res,
            email=str(code_data.get("email") or ""),
            name=str(code_data.get("name") or ""),
            am=str(code_data.get("am") or "local"),
            fp=str(code_data.get("fp") or ""),
        )
        _send_json(handler, tokens, status=HTTPStatus.OK)
        return

    if grant_type == "refresh_token":
        raw_rt = (params.get("refresh_token") or "").strip()
        if not raw_rt.startswith("mcpr."):
            _send_json(handler, {"error": "invalid_grant", "error_description": "invalid refresh_token"}, status=HTTPStatus.BAD_REQUEST)
            return
        rt_data = auth.verify_payload(raw_rt[5:])
        if not rt_data or rt_data.get("t") != "refresh":
            _send_json(handler, {"error": "invalid_grant", "error_description": "expired or invalid refresh_token"}, status=HTTPStatus.BAD_REQUEST)
            return
        cid = str(rt_data.get("cid") or "")
        client = _resolve_client(cid)
        if not client or (req_cid and req_cid != cid):
            _send_json(handler, {"error": "invalid_client", "error_description": "client mismatch"}, status=HTTPStatus.UNAUTHORIZED)
            return
        if client["auth_method"] != "none":
            if not req_secret or not hmac.compare_digest(req_secret, client["client_secret"]):
                _send_json(handler, {"error": "invalid_client", "error_description": "invalid client_secret"}, status=HTTPStatus.UNAUTHORIZED)
                return
        if not _is_owner_claim_valid(rt_data):
            _send_json(handler, {"error": "invalid_grant", "error_description": "owner authorization revoked"}, status=HTTPStatus.BAD_REQUEST)
            return

        granted = str(rt_data.get("sc") or DEFAULT_SCOPE)
        req_scope = (params.get("scope") or "").strip()
        if req_scope:
            granted_set = set(granted.split())
            narrowed = [s for s in req_scope.split() if s in granted_set]
            if not narrowed:
                _send_json(handler, {"error": "invalid_scope", "error_description": "requested scope exceeds grant"}, status=HTTPStatus.BAD_REQUEST)
                return
            granted = " ".join(narrowed)

        tokens = _issue_token_pair(
            client_id=cid,
            scope=granted,
            resource=str(rt_data.get("res") or ""),
            email=str(rt_data.get("email") or ""),
            name=str(rt_data.get("name") or ""),
            am=str(rt_data.get("am") or "local"),
            fp=str(rt_data.get("fp") or ""),
        )
        _send_json(handler, tokens, status=HTTPStatus.OK)
        return

    _send_json(
        handler,
        {"error": "unsupported_grant_type", "error_description": "supported grants: authorization_code, refresh_token"},
        status=HTTPStatus.BAD_REQUEST,
    )


def handle_oauth_get(handler: Any, path: str, qs: dict[str, list[str]]) -> bool:
    """Handle OAuth 2.1 discovery and /oauth/authorize GET routes."""
    base = auth._base_url(handler.headers)
    if path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"):
        _send_json(handler, {
            "resource": f"{base}/mcp",
            "authorization_servers": [base],
            "scopes_supported": list(SUPPORTED_SCOPES),
            "bearer_methods_supported": ["header"],
            "resource_name": "Study Hub MCP",
        })
        return True

    if path in ("/.well-known/oauth-authorization-server", "/.well-known/openid-configuration"):
        _send_json(handler, {
            "issuer": base,
            "authorization_endpoint": f"{base}/oauth/authorize",
            "token_endpoint": f"{base}/oauth/token",
            "registration_endpoint": f"{base}/oauth/register",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "token_endpoint_auth_methods_supported": ["none", "client_secret_post", "client_secret_basic"],
            "code_challenge_methods_supported": ["S256"],
            "scopes_supported": list(SUPPORTED_SCOPES),
        })
        return True

    if path == "/oauth/authorize":
        _handle_authorize_get(handler, qs)
        return True

    return False


def handle_oauth_post(handler: Any, path: str) -> bool:
    """Handle /oauth/{register,authorize,token} POST routes."""
    if path == "/oauth/register":
        _handle_register(handler)
        return True
    if path == "/oauth/authorize":
        _handle_authorize_post(handler)
        return True
    if path == "/oauth/token":
        _handle_token_post(handler)
        return True
    return False


def authenticate_mcp_request(headers: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Authenticate an /mcp request using Bearer tokens only (never cookies)."""
    if not auth.is_auth_enabled():
        return {
            "email": "owner@local",
            "name": "owner",
            "scopes": set(SUPPORTED_SCOPES),
            "local": True,
        }, None

    auth_hdr = str(headers.get("Authorization") or "").strip() if headers else ""
    if not auth_hdr.lower().startswith("bearer "):
        return None, "missing_token"
    token = auth_hdr[7:].strip()
    if not token:
        return None, "missing_token"

    if token.startswith("mcpa."):
        data = auth.verify_payload(token[5:])
        if not data or data.get("t") != "access":
            return None, "invalid_token"
        if not _is_owner_claim_valid(data):
            return None, "invalid_token"
        res = str(data.get("res") or "")
        if res and not _is_allowed_resource(headers, res):
            return None, "invalid_token"
        scopes = {s for s in str(data.get("sc") or "").split() if s in SUPPORTED_SCOPES}
        return {
            "email": str(data.get("email") or ""),
            "name": str(data.get("name") or ""),
            "scopes": scopes or {"mcp:read"},
            "client_id": str(data.get("cid") or ""),
        }, None

    # Allow Study Hub signed Bearer tokens (e.g. from /auth/sync-link), rejecting MCP internal tokens
    if token.startswith(("mcpc.", "mcpr.")):
        return None, "invalid_token"
    data = auth.verify_payload(token)
    if not data or "t" in data:
        return None, "invalid_token"
    if not _is_owner_claim_valid(data) and data.get("scope") != "sync":
        return None, "invalid_token"
    if data.get("scope") == "sync" and auth.google_oauth_enabled():
        email = str(data.get("email") or "").strip().lower()
        if not email or email not in auth.allowed_emails():
            return None, "invalid_token"
    return {
        "email": str(data.get("email") or ""),
        "name": str(data.get("name") or ""),
        "scopes": set(SUPPORTED_SCOPES),
        "client_id": "studyhub-bearer",
    }, None
