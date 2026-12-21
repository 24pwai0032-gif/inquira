"""House style for text the models write: no em dashes, plain hyphens and spaces.

gpt-oss writes em dashes, non-breaking hyphens (U+2011) and narrow spaces (U+202F); the last two
can also be missing from PDF fonts. The LLM service cleans every structured output with
clean_model(), so no agent can forget it. Text quoted from web pages (titles) is left as is.
"""

import re
from typing import Any

from pydantic import BaseModel

_DASH = "\u2014\u2015"
# "gains, especially at first, fade" reads better than a comma splice, so a pair of dashes
# around a short aside becomes parentheses. The aside may not cross a sentence end.
_DASH_PAIR = re.compile(rf"[ \t]*[{_DASH}][ \t]*([^{_DASH}\n.!?]{{1,120}}?)[ \t]*[{_DASH}][ \t]*")
_DASH_ONE = re.compile(rf"[ \t]*[{_DASH}][ \t]*")
_SPACE_BEFORE_STOP = re.compile(r"\) ([.,;:!?])")


def plural(n: int, word: str, many: str | None = None) -> str:
    """ "1 sentence", "2 sentences", "3 batches" (pass many for irregular words)."""
    if n == 1:
        return f"1 {word}"
    return f"{n} {many or (word + 'es' if word.endswith(('ch', 'sh', 'x', 's')) else word + 's')}"


def clean_text(text: str) -> str:
    text = text.replace("\u2011", "-").replace("\u2010", "-")
    text = text.replace("\u202f%", "%").replace("\u202f", " ").replace("\u00a0", " ")
    text = _DASH_PAIR.sub(r" (\1) ", text)
    text = _SPACE_BEFORE_STOP.sub(r")\1", text)
    return _DASH_ONE.sub(", ", text).replace(", \n", ",\n")


def clean_model[M: BaseModel](model: M) -> M:
    """clean_text() on every string inside a model."""

    def walk(value: Any) -> Any:
        if isinstance(value, str):
            return clean_text(value)
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        return value

    return type(model).model_validate(walk(model.model_dump()))
