import os
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib import error as url_error
from urllib import request as url_request

from .base import http_get_json, now_str, percent_from_values, safe_float


GITHUB_DEVICE_CLIENT_ID = "Iv1.b507a08c87ecfe98"
GITHUB_DEVICE_SCOPE = "read:user"
COPILOT_TOKEN_FILE = Path.home() / ".quota_viewer" / "copilot_token.json"


def _first_present(data, keys):
    for key in keys:
        if key in data:
            return data[key]
    return None


def load_saved_copilot_token():
    if not COPILOT_TOKEN_FILE.exists():
        return ""
    try:
        data = json.loads(COPILOT_TOKEN_FILE.read_text(encoding="utf-8"))
        token = str(data.get("access_token", "")).strip()
        return token
    except Exception:
        return ""


def save_copilot_token(token):
    cleaned = (token or "").strip()
    if not cleaned:
        return
    COPILOT_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "access_token": cleaned,
        "saved_at": now_str(),
        "source": "github_device_flow",
    }
    COPILOT_TOKEN_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def clear_saved_copilot_token():
    try:
        if COPILOT_TOKEN_FILE.exists():
            COPILOT_TOKEN_FILE.unlink()
    except Exception:
        pass


def start_copilot_device_flow():
    """Demarre le device flow GitHub et retourne le code utilisateur."""
    body = urlencode(
        {
            "client_id": GITHUB_DEVICE_CLIENT_ID,
            "scope": GITHUB_DEVICE_SCOPE,
        }
    ).encode("utf-8")

    request = url_request.Request(
        url="https://github.com/login/device/code",
        data=body,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )

    with url_request.urlopen(request, timeout=15) as response:
        status = response.getcode()
        payload = json.loads(response.read().decode("utf-8", errors="replace"))

    if status != 200:
        raise RuntimeError(f"Device flow init HTTP {status}")

    return {
        "device_code": payload.get("device_code", ""),
        "user_code": payload.get("user_code", ""),
        "verification_uri": payload.get("verification_uri", "https://github.com/login/device"),
        "expires_in": int(payload.get("expires_in", 900)),
        "interval": int(payload.get("interval", 5)),
    }


def poll_copilot_device_flow_once(device_code):
    """Interroge une fois GitHub pour convertir device_code en access token."""
    body = urlencode(
        {
            "client_id": GITHUB_DEVICE_CLIENT_ID,
            "device_code": device_code,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        }
    ).encode("utf-8")

    request = url_request.Request(
        url="https://github.com/login/oauth/access_token",
        data=body,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )

    with url_request.urlopen(request, timeout=15) as response:
        payload = json.loads(response.read().decode("utf-8", errors="replace"))

    if payload.get("access_token"):
        return {
            "status": "success",
            "access_token": payload.get("access_token"),
        }

    error = payload.get("error", "unknown_error")
    if error == "authorization_pending":
        return {"status": "pending", "retry_after": 5}
    if error == "slow_down":
        return {"status": "slow_down", "retry_after": 10}
    if error == "expired_token":
        return {"status": "expired", "error": "Code expire"}

    description = payload.get("error_description") or error
    return {"status": "error", "error": description}


def fetch_copilot_quota(token):
    fetched_at = now_str()
    gh_token = (
        (token or "").strip()
        or os.getenv("GITHUB_TOKEN", "").strip()
        or load_saved_copilot_token()
    )

    if not gh_token:
        return {
            "provider": "GitHub Copilot",
            "source": "api",
            "status": "Configuration requise",
            "plan": "-",
            "used": None,
            "limit": None,
            "remaining": None,
            "used_percent": None,
            "reset_at": None,
            "fetched_at": fetched_at,
            "error": "Token requis. Utiliser le login OAuth Copilot, GITHUB_TOKEN, ou le champ UI.",
        }

    headers = {
        "Authorization": f"token {gh_token}",
        "Accept": "application/json",
        "Editor-Version": "vscode/1.96.2",
        "Editor-Plugin-Version": "copilot-chat/0.26.7",
        "User-Agent": "GitHubCopilotChat/0.26.7",
        "X-Github-Api-Version": "2025-04-01",
    }

    try:
        status_code, data = http_get_json(
            "https://api.github.com/copilot_internal/user",
            headers=headers,
        )
        if status_code != 200:
            return {
                "provider": "GitHub Copilot",
                "source": "api",
                "status": "Erreur",
                "plan": "-",
                "used": None,
                "limit": None,
                "remaining": None,
                "used_percent": None,
                "reset_at": None,
                "fetched_at": fetched_at,
                "error": f"HTTP {status_code}",
            }

        quota_snapshots = _first_present(data, ["quotaSnapshots", "quota_snapshots", "quotas"]) or {}
        premium = _first_present(
            quota_snapshots,
            ["premiumInteractions", "premium_interactions", "completions"],
        ) or {}
        remaining = safe_float(_first_present(premium, ["remaining", "left"]))
        entitlement = safe_float(_first_present(premium, ["entitlement", "limit", "total"]))
        percent_remaining = safe_float(_first_present(premium, ["percentRemaining", "percent_remaining"]))

        used = None
        if entitlement is not None and remaining is not None:
            used = max(0.0, entitlement - remaining)

        used_percent = None
        if percent_remaining is not None:
            used_percent = max(0.0, min(100.0, 100.0 - percent_remaining))
        elif used is not None and entitlement is not None:
            used_percent = percent_from_values(used, entitlement)

        plan = _first_present(data, ["copilotPlan", "copilot_plan"]) or "Copilot"

        return {
            "provider": "GitHub Copilot",
            "source": "api",
            "status": "OK",
            "plan": str(plan),
            "used": used,
            "limit": entitlement,
            "remaining": remaining,
            "used_percent": used_percent,
            "reset_at": _first_present(data, ["quotaResetDate", "quota_reset_date"]),
            "fetched_at": fetched_at,
            "error": None,
        }

    except url_error.HTTPError as exc:
        return {
            "provider": "GitHub Copilot",
            "source": "api",
            "status": "Erreur",
            "plan": "-",
            "used": None,
            "limit": None,
            "remaining": None,
            "used_percent": None,
            "reset_at": None,
            "fetched_at": fetched_at,
            "error": f"HTTP {exc.code}: {exc.reason}",
        }
    except url_error.URLError as exc:
        return {
            "provider": "GitHub Copilot",
            "source": "api",
            "status": "Erreur reseau",
            "plan": "-",
            "used": None,
            "limit": None,
            "remaining": None,
            "used_percent": None,
            "reset_at": None,
            "fetched_at": fetched_at,
            "error": f"Reseau: {exc.reason}",
        }
    except Exception as exc:
        return {
            "provider": "GitHub Copilot",
            "source": "api",
            "status": "Erreur",
            "plan": "-",
            "used": None,
            "limit": None,
            "remaining": None,
            "used_percent": None,
            "reset_at": None,
            "fetched_at": fetched_at,
            "error": f"Erreur inattendue: {exc}",
        }
