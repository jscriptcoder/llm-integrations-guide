"""Turn a model's Markdown reply into HTML that is safe to put on a page.

Displaying a reply is an action too: the browser fetches every image at once, so
an image URL is a way to send data out that nobody has to click.
"""

from collections.abc import Iterable, Iterator
from urllib.parse import urlsplit

from markdown_it import MarkdownIt
from markdown_it.token import Token

IMAGE_HOSTS = frozenset({"cdn.acme.example"})


def to_html(reply: str) -> str:
    markdown = MarkdownIt("commonmark", {"html": False})
    tokens = markdown.parse(reply)
    for token in tokens:
        if token.children is not None:
            token.children = list(_safe(token.children))
    return markdown.renderer.render(tokens, markdown.options, {})


def _safe(tokens: Iterable[Token]) -> Iterator[Token]:
    destination: str | None = None  # links can't be nested, so one is enough
    for token in tokens:
        if token.type == "image" and not _is_our_image(str(token.attrs["src"])):
            yield _text("[image blocked]")
        elif token.type == "link_open":
            destination = _link_destination(str(token.attrs["href"]))
            if destination is not None:
                token.attrSet("rel", "noopener noreferrer nofollow")
                yield token
        elif token.type == "link_close":
            if destination is not None:
                yield token
                yield _text(f" ({destination})")
        else:
            yield token


def _is_our_image(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    # Compare the whole authority, so a port or "user@" part can't disguise another host.
    return parts.scheme == "https" and parts.netloc in IMAGE_HOSTS


def _link_destination(url: str) -> str | None:
    """What to show next to a link, or None if it should not be clickable."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme == "mailto":
        return parts.path
    return parts.hostname if parts.scheme in {"http", "https"} else None


def _text(content: str) -> Token:
    return Token("text", "", 0, content=content)
