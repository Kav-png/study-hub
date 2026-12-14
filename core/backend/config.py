"""Shared configuration, filesystem paths, atomic JSON I/O, and API error primitives."""

from __future__ import annotations

import json, os, re, shutil, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parent.parent.parent
CORE_DIR = REPO_DIR / "core"
WEB_DIR = CORE_DIR / "web"
LAUNCHER_DIR = REPO_DIR / "launcher"
SUBJECTS_DIR = REPO_DIR / "subjects"
BUNDLED_SHARED_DATA_DIR = CORE_DIR / "data"
EXTERNAL_DATA_ROOT = Path(os.environ["STUDY_HUB_DATA_DIR"]).expanduser() if os.environ.get("STUDY_HUB_DATA_DIR", "").strip() else None
SHARED_DATA_DIR = (EXTERNAL_DATA_ROOT / "core") if EXTERNAL_DATA_ROOT else BUNDLED_SHARED_DATA_DIR
CONFIG_PATH = SHARED_DATA_DIR / "config.json"
USAGE_PATH = SHARED_DATA_DIR / "usage.json"
CONVERSATIONS_PATH = SHARED_DATA_DIR / "conversations.json"
VERSION_PATH = REPO_DIR / "VERSION"
DEFAULT_CLOUD_URL = os.environ.get("STUDY_HUB_CLOUD_URL", "").strip().rstrip("/")
ASSETS_DIR = Path(os.environ["STUDY_HUB_ASSETS_DIR"]).expanduser() if os.environ.get("STUDY_HUB_ASSETS_DIR", "").strip() else None
ASSETS_BASE_URL = os.environ.get("STUDY_HUB_ASSETS_BASE_URL", "").strip().rstrip("/")
CLOUD_PLATFORM_ENV_VARS = (
    "K_SERVICE",
    "CLOUD_RUN_JOB",
    "CLOUD_RUN_EXECUTION",
    "FLY_APP_NAME",
    "RAILWAY_ENVIRONMENT",
    "RENDER",
    "VERCEL",
    "DYNO",
    "AWS_EXECUTION_ENV",
)
_ENV_ALIASES = {
    "local": "local",
    "dev": "local",
    "development": "local",
    "staging": "staging",
    "stage": "staging",
    "preview": "staging",
    "prod": "production",
    "production": "production",
    "cloud": "production",
}


def get_app_version() -> str:
    env_ver = os.environ.get("STUDY_HUB_VERSION", "").strip().lstrip("v")
    if env_ver:
        return env_ver
    try:
        v = VERSION_PATH.read_text(encoding="utf-8").strip().lstrip("v")
        return v or "1.0.0"
    except OSError:
        return "1.0.0"


def get_env_name() -> str:
    explicit = os.environ.get("STUDY_HUB_ENV", "").strip().lower()
    if explicit:
        return _ENV_ALIASES.get(explicit, explicit)
    if any(os.environ.get(var, "").strip() for var in CLOUD_PLATFORM_ENV_VARS):
        return "production"
    return "local"


def is_local_env() -> bool:
    return get_env_name() == "local"


def seed_file_if_missing(dest: Path, seed: Path) -> Path:
    """When using an external persistent volume (e.g. Cloud Run GCS mount), seed initial JSON once if absent."""
    if EXTERNAL_DATA_ROOT and not dest.exists() and seed.exists():
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(seed, dest)
        except OSError:
            pass
    return dest


def resolve_subject_progress_path(slug: str, bundled_progress_path: Path) -> Path:
    if not EXTERNAL_DATA_ROOT:
        return bundled_progress_path
    ext_path = EXTERNAL_DATA_ROOT / "subjects" / slug / "progress.json"
    return seed_file_if_missing(ext_path, bundled_progress_path)


if EXTERNAL_DATA_ROOT:
    seed_file_if_missing(USAGE_PATH, BUNDLED_SHARED_DATA_DIR / "usage.json")
    seed_file_if_missing(CONVERSATIONS_PATH, BUNDLED_SHARED_DATA_DIR / "conversations.json")

DEFAULT_MODEL = "gemini-3.8-flash"
FALLBACK_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.8-flash-lite",
    "gemini-3.8-pro",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.5-pro",
    "gemini-3.0-flash",
    "gemini-3.0-pro",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.0-flash-lite",
    "gemini-2.0-flash",
]
MODEL_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,64}$")
MODEL_VER_RE = re.compile(r"gemini-(?:omni-)?(\d+(?:\.\d+)?)", re.IGNORECASE)
PINNED_MODEL_RE = re.compile(r"(?:-\d{3}|-\d{2}-\d{2,4}|-\d{4,}|preview|exp|experimental|latest|customtools)", re.IGNORECASE)
EXCLUDED_MODEL_TOKENS = (
    "embedding", "imagen", "veo", "tts", "audio", "image", "banana",
    "transcribe", "robotics", "computer-use", "aqa", "bisheng",
)
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,48}$")

COST_TIERS: list[dict[str, Any]] = [
    {"cost_tier": "very low", "rank": 1, "examples": "*-flash-lite, *-8b", "input": 0.20, "output": 1.00, "cached": 0.020},
    {"cost_tier": "low", "rank": 2, "examples": "gemini-2.5-flash, gemini-4-hydrogen", "input": 0.30, "output": 2.50, "cached": 0.030},
    {"cost_tier": "medium", "rank": 3, "examples": "gemini-3.x-flash, gemini-4-neon", "input": 0.75, "output": 3.75, "cached": 0.075},
    {"cost_tier": "high", "rank": 4, "examples": "gemini-2.5/3.1-pro, gemini-4-argon", "input": 1.25, "output": 10.00, "cached": 0.125},
    {"cost_tier": "very high", "rank": 5, "examples": "gemini-3.8-pro, gemini-4-carbon", "input": 2.00, "output": 15.00, "cached": 0.200},
]
_COST_BY_TIER = {entry["cost_tier"]: entry for entry in COST_TIERS}
_LIVE_MODELS_CACHE: dict[str, tuple[float, list[str]]] = {}
_LIVE_MODELS_TTL_SEC = 600.0


def _extract_model_version(model: str) -> float:
    m = MODEL_VER_RE.search(model or "")
    if not m:
        return 0.0
    try:
        return float(m.group(1))
    except ValueError:
        return 0.0


def get_model_cost_info(model: str) -> dict[str, Any]:
    low = (model or "").strip().lower()
    ver = _extract_model_version(low)

    if any(tok in low for tok in ("flash-lite", "-lite", "8b", "nano")):
        tier = "very low"
    elif any(tok in low for tok in ("ultra", "deep-think", "4-carbon")):
        tier = "very high"
    elif "4-argon" in low:
        tier = "high"
    elif "4-neon" in low:
        tier = "medium"
    elif any(tok in low for tok in ("4-hydrogen", "4-helium")):
        tier = "low"
    elif "pro" in low:
        tier = "very high" if (ver >= 3.5 or "pro-latest" in low) else "high"
    elif "flash" in low:
        tier = "low" if (0.0 < ver < 3.0 and "omni" not in low and "thinking" not in low) else "medium"
    elif ver >= 4.0:
        tier = "high"
    else:
        tier = "medium"

    base = _COST_BY_TIER[tier]
    return {
        "model": model,
        "cost_tier": base["cost_tier"],
        "cost_rank": base["rank"],
        "input": base["input"],
        "output": base["output"],
        "cached": base["cached"],
        "recommended": model == DEFAULT_MODEL,
    }


class ApiError(Exception):
    def __init__(self, status: int, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status, self.message, self.extra = int(status), message, extra or {}

    def to_payload(self) -> dict[str, Any]:
        return {**self.extra, "error": self.message}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def atomic_write_json(path: Path, payload: Any, chmod_600: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    if chmod_600:
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
    os.replace(tmp, path)


def load_config() -> dict[str, Any]:
    env_cloud_url = os.environ.get("STUDY_HUB_CLOUD_URL", "").strip().rstrip("/")
    cfg = {
        "api_key": "",
        "model": DEFAULT_MODEL,
        "cloud_url": env_cloud_url or DEFAULT_CLOUD_URL,
        "cloud_token": "",
        "cloud_email": "",
    }
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            cfg["api_key"] = str(saved.get("api_key") or "").strip()
            if (m := str(saved.get("model") or "").strip()) and MODEL_NAME_RE.match(m):
                cfg["model"] = m
            if cu := str(saved.get("cloud_url") or "").strip().rstrip("/"):
                cfg["cloud_url"] = cu
            cfg["cloud_token"] = str(saved.get("cloud_token") or "").strip()
            cfg["cloud_email"] = str(saved.get("cloud_email") or "").strip()
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


def save_config(updates: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    if "api_key" in updates:
        cfg["api_key"] = str(updates["api_key"] or "").strip()
    if "model" in updates and (m := str(updates["model"] or "").strip()) and MODEL_NAME_RE.match(m):
        cfg["model"] = m
    if "cloud_url" in updates and (cu := str(updates["cloud_url"] or "").strip().rstrip("/")):
        cfg["cloud_url"] = cu
    if "cloud_token" in updates:
        cfg["cloud_token"] = str(updates["cloud_token"] or "").strip()
    if "cloud_email" in updates:
        cfg["cloud_email"] = str(updates["cloud_email"] or "").strip()
    atomic_write_json(CONFIG_PATH, cfg, chmod_600=True)
    return cfg


def resolve_api_key() -> tuple[str, str]:
    if env_key := os.environ.get("GEMINI_API_KEY", "").strip():
        return env_key, "env"
    if file_key := load_config()["api_key"]:
        return file_key, "file"
    return "", "none"


def require_api_key(
    message: str = "no gemini api key configured. open gemini api settings first.",
    extra: dict[str, Any] | None = None,
) -> tuple[str, str]:
    api_key, source = resolve_api_key()
    if not api_key:
        raise ApiError(HTTPStatus.BAD_REQUEST, message, extra)
    return api_key, source


def _sort_models(models: list[str], active_model: str = "") -> list[str]:
    unique = list(dict.fromkeys(m for m in models if m))

    def sort_key(name: str) -> tuple[int, int, float, int, str]:
        is_default = 0 if name == DEFAULT_MODEL else (1 if name == active_model else 2)
        is_pinned = 1 if PINNED_MODEL_RE.search(name) else 0
        ver = _extract_model_version(name)
        rank = int(get_model_cost_info(name)["cost_rank"])
        return (is_default, is_pinned, -ver, rank, name.lower())

    return sorted(unique, key=sort_key)


def list_live_gemini_models(api_key: str, *, force_refresh: bool = False) -> list[str]:
    if not api_key:
        return []
    cache_key = f"{api_key[:8]}:{len(api_key)}:{api_key[-4:]}"
    now = time.monotonic()
    cached = _LIVE_MODELS_CACHE.get(cache_key)
    if cached and not force_refresh and (now - cached[0]) < _LIVE_MODELS_TTL_SEC:
        return list(cached[1])

    models: list[str] = []
    page_token = ""
    for _ in range(3):
        qs = f"key={urllib.parse.quote(api_key)}&pageSize=100"
        if page_token:
            qs += f"&pageToken={urllib.parse.quote(page_token)}"
        url = f"https://generativelanguage.googleapis.com/v1beta/models?{qs}"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=12) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception:
            break
        for entry in payload.get("models") or []:
            if "generateContent" not in (entry.get("supportedGenerationMethods") or []):
                continue
            name = str(entry.get("name") or "").removeprefix("models/").strip()
            low = name.lower()
            if (
                name
                and low.startswith("gemini-")
                and MODEL_NAME_RE.match(name)
                and not any(tok in low for tok in EXCLUDED_MODEL_TOKENS)
            ):
                models.append(name)
        page_token = str(payload.get("nextPageToken") or "").strip()
        if not page_token:
            break

    deduped = _sort_models(models)
    if deduped:
        _LIVE_MODELS_CACHE[cache_key] = (now, deduped)
    return deduped


def resolve_cheapest_model(api_key: str) -> str:
    """Pick the best available 'very low' cost tier (*-flash-lite) Gemini model for lightweight tasks."""
    cfg_model = load_config()["model"]
    if get_model_cost_info(cfg_model)["cost_tier"] == "very low":
        return cfg_model
    live = list_live_gemini_models(api_key) if api_key else []
    pool = live if live else list(FALLBACK_MODELS)
    very_low = [m for m in pool if get_model_cost_info(m)["cost_tier"] == "very low"]
    if very_low:
        very_low.sort(key=lambda m: (1 if PINNED_MODEL_RE.search(m) else 0, -_extract_model_version(m), m.lower()))
        return very_low[0]
    return "gemini-2.5-flash-lite"


def public_config_info(fetch_models: bool = False, refresh_models: bool = False) -> dict[str, Any]:
    cfg = load_config()
    api_key, source = resolve_api_key()
    masked = f"{api_key[:6]}...{api_key[-4:]}" if len(api_key) > 10 else ("***" if api_key else "")
    cache_key = f"{api_key[:8]}:{len(api_key)}:{api_key[-4:]}" if api_key else ""
    cached_entry = _LIVE_MODELS_CACHE.get(cache_key) if cache_key else None

    if (fetch_models or refresh_models) and api_key:
        live_models = list_live_gemini_models(api_key, force_refresh=refresh_models)
    elif cached_entry and (time.monotonic() - cached_entry[0]) < _LIVE_MODELS_TTL_SEC:
        live_models = list(cached_entry[1])
    else:
        live_models = []

    pool = [cfg["model"], *live_models] if len(live_models) >= 3 else [cfg["model"], *live_models, *FALLBACK_MODELS]
    merged = _sort_models(pool, active_model=cfg["model"])
    details = [get_model_cost_info(m) for m in merged]
    return {
        "has_api_key": bool(api_key),
        "key_source": source,
        "masked_key": masked,
        "key_preview": masked,
        "model": cfg["model"],
        "available_models": merged,
        "allowed_models": merged,
        "model_details": details,
        "cost_tiers": COST_TIERS,
        "live_models_fetched": bool(live_models),
        "version": get_app_version(),
        "is_local": is_local_env(),
        "env": get_env_name(),
        "cloud_url": cfg.get("cloud_url") or os.environ.get("STUDY_HUB_CLOUD_URL", "").strip().rstrip("/") or DEFAULT_CLOUD_URL,
        "assets_base_url": ASSETS_BASE_URL,
        "cloud_connected": bool(cfg.get("cloud_token")),
        "cloud_email": cfg.get("cloud_email") or "",
    }
