"""URL helpers: normalise for dedupe, domain for display, temporary source ids."""

import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "ref", "ref_src")


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith(_TRACKING_PREFIXES)]
    )
    path = parts.path.rstrip("/") or ""
    scheme = "https" if parts.scheme in ("http", "https") else parts.scheme
    return urlunsplit((scheme, host, path, query, ""))


def domain(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


def temp_source_id(url: str) -> str:
    return "tmp-" + hashlib.sha1(normalize_url(url).encode("utf-8")).hexdigest()[:8]
