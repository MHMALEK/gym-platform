"""Sanitising for coach-authored rich text that clients render as HTML."""

import re
from typing import Annotated

import nh3
from pydantic import AfterValidator

_QUILL_CLASSES = {
    *(f"ql-align-{a}" for a in ("center", "right", "justify")),
    *(f"ql-indent-{i}" for i in range(1, 9)),
    "ql-direction-rtl",
    "ql-video",
}
_TAGS = (nh3.ALLOWED_TAGS | {"iframe", "s", "u"}) - {"img"}


def sanitize_html(value: str | None) -> str | None:
    """Keep formatting, links and YouTube/Vimeo embeds; drop scripts, handlers and unsafe URLs."""
    if value is None:
        return None
    cleaned = nh3.clean(
        value,
        tags=_TAGS,
        attributes={"a": {"href", "target"}, "iframe": {"src", "allowfullscreen", "frameborder"}},
        allowed_classes={tag: _QUILL_CLASSES for tag in ("p", "li", "h1", "h2", "h3", "ol", "ul", "iframe", "blockquote")},
        url_schemes={"http", "https", "mailto"},
        attribute_filter=_filter_attribute,
    )
    # An embed whose source was rejected keeps an empty frame; drop it.
    cleaned = _EMPTY_IFRAME.sub("", cleaned).strip()
    return cleaned or None


_EMPTY_IFRAME = re.compile(r"<iframe(?![^>]*\ssrc=)[^>]*>\s*</iframe>")


_EMBED_PREFIXES = (
    "https://www.youtube.com/embed/",
    "https://www.youtube-nocookie.com/embed/",
    "https://player.vimeo.com/video/",
)


def _filter_attribute(tag: str, attr: str, value: str) -> str | None:
    if tag == "iframe" and attr == "src":
        return value if value.startswith(_EMBED_PREFIXES) else None
    if tag == "a" and attr == "target":
        return "_blank" if value == "_blank" else None
    return value


SafeHtml = Annotated[str | None, AfterValidator(sanitize_html)]
