"""URL helpers: normalise for dedupe, domain for display, temporary source ids."""

import hashlib
import re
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


_ARXIV_ID = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?")
_TITLE_PREFIX = re.compile(r"^\s*\[\d{4}\.\d{4,5}(?:v\d+)?\]\s*")
_NOT_WORD = re.compile(r"[^a-z0-9]+")
# titles shorter than this ("Home", "Report") are too generic to merge sources on
MIN_TITLE_KEY = 24


def source_key(url: str) -> str:
    """Dedupe key for a URL. One arXiv paper reached through abs, pdf, export or the ar5iv
    mirror is one source: "arxiv:2509.25293"."""
    parts = urlsplit(url)
    host = parts.netloc.lower()
    arxiv = host == "arxiv.org" or host.endswith(".arxiv.org")
    if arxiv and (m := _ARXIV_ID.search(parts.path)):
        return f"arxiv:{m.group(1)}"
    return normalize_url(url)


def title_key(title: str) -> str | None:
    """Dedupe key for a title, or None when it is too short to trust."""
    key = _NOT_WORD.sub(" ", _TITLE_PREFIX.sub("", title).lower()).strip()
    return key if len(key) >= MIN_TITLE_KEY else None


def domain(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


def temp_source_id(url: str) -> str:
    return "tmp-" + hashlib.sha1(normalize_url(url).encode("utf-8")).hexdigest()[:8]
