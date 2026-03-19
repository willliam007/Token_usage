import os
from urllib import error as url_error

from .base import http_get_json, now_str, percent_from_values, safe_float


def fetch_openrouter_quota(api_key):
    fetched_at = now_str()
    token = (api_key or "").strip() or os.getenv("OPENROUTER_API_KEY", "").strip()

    if not token:
        return {
            "provider": "OpenRouter",
            "source": "api",
            "status": "Configuration requise",
            "plan": "-",
            "used": None,
            "limit": None,
            "remaining": None,
            "used_percent": None,
            "reset_at": None,
            "fetched_at": fetched_at,
            "error": "Aucune cle API. Renseigner OPENROUTER_API_KEY ou le champ UI.",
        }

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "X-Title": "QuotaViewer",
    }

    try:
        credits_status, credits_data = http_get_json(
            "https://openrouter.ai/api/v1/credits",
            headers=headers,
        )
        if credits_status != 200:
            return {
                "provider": "OpenRouter",
                "source": "api",
                "status": "Erreur",
                "plan": "-",
                "used": None,
                "limit": None,
                "remaining": None,
                "used_percent": None,
                "reset_at": None,
                "fetched_at": fetched_at,
                "error": f"HTTP {credits_status} sur /credits",
            }

        payload = credits_data.get("data", {})
        total_credits = safe_float(payload.get("total_credits"))
        total_usage = safe_float(payload.get("total_usage"))
        balance = max(0.0, total_credits - total_usage) if total_credits is not None and total_usage is not None else None

        key_limit = None
        key_usage = None
        try:
            key_status, key_data = http_get_json(
                "https://openrouter.ai/api/v1/key",
                headers=headers,
                timeout=5,
            )
            if key_status == 200:
                key_payload = key_data.get("data", {})
                key_limit = safe_float(key_payload.get("limit"))
                key_usage = safe_float(key_payload.get("usage"))
        except Exception:
            pass

        percent = percent_from_values(total_usage, total_credits)
        plan = "OpenRouter Credits"
        if key_limit is not None:
            plan = "OpenRouter Credits + Key quota"

        result = {
            "provider": "OpenRouter",
            "source": "api",
            "status": "OK",
            "plan": plan,
            "used": total_usage,
            "limit": total_credits,
            "remaining": balance,
            "used_percent": percent,
            "reset_at": None,
            "fetched_at": fetched_at,
            "error": None,
        }

        if key_limit is not None:
            result["key_limit"] = key_limit
            result["key_usage"] = key_usage
            result["key_used_percent"] = percent_from_values(key_usage, key_limit)

        return result

    except url_error.HTTPError as exc:
        return {
            "provider": "OpenRouter",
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
            "provider": "OpenRouter",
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
            "provider": "OpenRouter",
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
