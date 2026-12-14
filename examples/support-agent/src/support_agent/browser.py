"""The one thing about a browser this example needs: what it loads by itself."""

from html.parser import HTMLParser


def urls_loaded_without_a_click(html: str) -> list[str]:
    finder = _SourceFinder()
    finder.feed(html)
    finder.close()
    return finder.urls


class _SourceFinder(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.urls.extend(value for name, value in attrs if name == "src" and value)
