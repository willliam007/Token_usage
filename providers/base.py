from datetime import datetime
from urllib import request as url_request

DEFAULT_TIMEOUT_SECONDS = 15


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def safe_float(value):
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def percent_from_values(used, limit):
    if used is None or limit is None or limit <= 0:
        return None
    percent = (used / limit) * 100.0
    return max(0.0, min(100.0, percent))


def http_get_json(url, headers, timeout=DEFAULT_TIMEOUT_SECONDS):
    req = url_request.Request(url=url, headers=headers, method="GET")
    with url_request.urlopen(req, timeout=timeout) as response:
        status_code = response.getcode()
        body = response.read().decode("utf-8", errors="replace")
    return status_code, __import__("json").loads(body)
