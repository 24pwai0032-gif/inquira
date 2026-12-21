"""9. Citation Agent.

Code first: parse every [S#] marker and check the id exists in ranked_sources. Phase 2 adds
uncited-sentence detection, the LLM fixes and APA/IEEE references.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

AGENT = "citation"
MARKER = re.compile(r"\[(S\d+(?:\s*,\s*S\d+)*)\]")


def marker_ids(text: str) -> list[str]:
    """Every source id cited in text, in order, with repeats."""
    return [part.strip() for m in MARKER.finditer(text) for part in m.group(1).split(",")]


@dataclass
class MarkerCheck:
    total: int = 0
    unknown: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.unknown


def check_markers(texts: Iterable[str], known_ids: set[str]) -> MarkerCheck:
    check = MarkerCheck()
    for text in texts:
        for sid in marker_ids(text):
            check.total += 1
            if sid not in known_ids:
                check.unknown.append(sid)
    return check
