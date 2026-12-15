"""Builds the GitHub Pages site: the app's Help and About pages in every UI language.

The site is a copy of the two pages, with no text of its own: the markup is `#help-page` and
`#about-page` of `web/index.html`, filled with the strings of `web/i18n` and the pictures of
`web/help`, under the app's stylesheets, fonts and logo. `site/` has only what the app does not:
the page around them, the language picker and the root, which opens the browser's language.
Every address is relative, so the site works under any base path. The result is not committed;
`.github/workflows/pages.yml` builds and publishes it.

    uv run python scripts/build_site.py                        # into build/site
    python3 -m http.server 8080 -d build/site -b 127.0.0.1     # http://127.0.0.1:8080
"""

import shutil
import sys
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.locales import load_locales  # noqa: E402  (after the path to the repository)
from scripts.help_docs import (  # noqa: E402
    FIX_URL,
    LOCALES,
    SITE_URL,
    WEB,
    help_picture,
    link_target,
    ui_strings,
)

SOURCE = ROOT / "site"
OUTPUT = ROOT / "build" / "site"
# Each page: its section in index.html, its file in a language's folder, its menu entry, its title
# and its description, as i18n keys.
PAGES = (
    ("help-page", "index.html", "menu.help", "help.title", "help.intro"),
    ("about-page", "about.html", "menu.about", "about.title", "about.project.text"),
)
VOID = {"img", "br", "hr", "input"}


class _Article(HTMLParser):
    """Copies the article of one page of index.html, in one language, as the app draws it.

    It does in the file what `i18n.js` and `pages.js` do in the browser: fills `data-i18n`,
    points the pictures and the Wikipedia links at the language, and prefills the Translation
    fix form.
    """

    def __init__(self, section: str, locale: str) -> None:
        """Starts outside the page.

        Args:
            section (str): The page's id in index.html.
            locale (str): The language.
        """
        super().__init__()
        self.section = section
        self.locale = locale
        self.strings = ui_strings(locale)
        self.in_section = False
        self.in_article = False
        self.skip_text = False
        self.out: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Copies an element without its `data-` attributes, with its text in the language.

        Args:
            tag (str): The element's tag.
            attrs (list[tuple[str, str | None]]): Its attributes.
        """
        values = {name: value or "" for name, value in attrs}
        if tag == "section":
            self.in_section = values.get("id") == self.section
        if self.in_section and tag == "article":
            self.in_article = True
        if not self.in_article:
            return
        text = self.strings[values["data-i18n"]] if "data-i18n" in values else ""
        if "data-fix-link" in values:
            values["href"] = f"{FIX_URL}&language={self.locale}"
        if "data-wiki-en" in values:
            text, values["href"] = link_target(values, self.locale)
            self.skip_text = True
        if name := values.get("data-help-img"):
            picture = help_picture(self.locale, name).relative_to(WEB).as_posix()
            values = {"src": f"../{picture}", **values, "alt": self.strings[f"help.fig.{name}"]}
        kept = "".join(
            f' {name}="{escape(value)}"' if value or name == "alt" else f" {name}"
            for name, value in values.items()
            if not name.startswith("data-")
        )
        self.out.append(f"<{tag}{kept}{' /' if tag in VOID else ''}>{escape(text, quote=False)}")

    def handle_data(self, data: str) -> None:
        """Copies the text that is the same in every language.

        Args:
            data (str): The text.
        """
        if self.in_article and not self.skip_text:
            self.out.append(escape(data, quote=False))

    def handle_endtag(self, tag: str) -> None:
        """Closes an element, and the page at the end of its article.

        Args:
            tag (str): The element's tag.
        """
        if not self.in_article or tag in VOID:
            return
        self.skip_text = False
        self.out.append(f"</{tag}>")
        if tag == "article":
            self.in_article = False


def article(section: str, locale: str) -> str:
    """One page's content in one language.

    Args:
        section (str): The page's id in index.html.
        locale (str): The language.

    Returns:
        str: Its `<article>`, as HTML.
    """
    parser = _Article(section, locale)
    parser.feed((WEB / "index.html").read_text(encoding="utf-8"))
    return "".join(parser.out)


def _href(file: str) -> str:
    """How a page is linked: the index by its folder.

    Args:
        file (str): The page's file.

    Returns:
        str: The end of its address.
    """
    return "" if file == "index.html" else file


def _alternates(file: str) -> str:
    """The `hreflang` links that tell search engines, and the root, the page's languages.

    Args:
        file (str): The page's file.

    Returns:
        str: One `<link>` per language, and the root for any other.
    """
    links = [(code, f"{SITE_URL}{code}/{_href(file)}") for code in LOCALES]
    links.append(("x-default", SITE_URL))
    return "\n    ".join(
        f'<link rel="alternate" hreflang="{code}" href="{href}" />' for code, href in links
    )


def render(page: tuple[str, str, str, str, str], locale: str) -> str:
    """One page of the site in one language.

    Args:
        page (tuple[str, str, str, str, str]): The page, from `PAGES`.
        locale (str): The language.

    Returns:
        str: The HTML document.
    """
    section, file, _, title, description = page
    strings = ui_strings(locale)
    entry = load_locales()[locale]
    nav = "\n        ".join(
        f'<a href="{_href(other) or "./"}"{" aria-current='page'" if other == file else ""}>'
        f"{escape(strings[menu])}</a>"
        for _, other, menu, _, _ in PAGES
    )
    options = "\n        ".join(
        f'<option value="{code}" lang="{code}"'
        f"{' selected' if code == locale else ''}>"
        f"{escape(ui_strings(code)['locale.name'])}</option>"
        for code in LOCALES
    )
    return Template((SOURCE / "page.html").read_text(encoding="utf-8")).substitute(
        locale=locale,
        dir=entry.direction,
        unreviewed="" if entry.reviewed else " data-unreviewed",
        title=escape(strings[title]),
        description=escape(strings[description]),
        alternates=_alternates(file),
        nav=nav,
        picker=escape(strings["locale.label"]),
        file=_href(file),
        options=options,
        article=article(section, locale),
    )


def render_root() -> str:
    """The root, which opens the browser's language, or lists them all without JavaScript.

    Returns:
        str: The HTML document.
    """
    languages = "\n      ".join(
        f'<li><a href="{code}/" lang="{code}">{escape(ui_strings(code)["locale.name"])}</a></li>'
        for code in LOCALES
    )
    return Template((SOURCE / "root.html").read_text(encoding="utf-8")).substitute(
        alternates=_alternates("index.html"), languages=languages
    )


def build(output: Path = OUTPUT) -> None:
    """Writes the whole site, replacing what was there.

    Args:
        output (Path): The folder to write.
    """
    shutil.rmtree(output, ignore_errors=True)
    for folder in ("css", "js"):
        (output / folder).mkdir(parents=True)
    for folder in ("fonts", "help"):
        shutil.copytree(WEB / folder, output / folder)
    for file in ("logo.svg", "logo.png", "css/tokens.css", "css/base.css", "css/pages.css"):
        shutil.copy(WEB / file, output / file)
    shutil.copy(SOURCE / "site.css", output / "css")
    for script in ("page.js", "root.js"):
        shutil.copy(SOURCE / script, output / "js")
    (output / "index.html").write_text(render_root(), encoding="utf-8")
    for locale in LOCALES:
        (output / locale).mkdir()
        for page in PAGES:
            (output / locale / page[1]).write_text(render(page, locale), encoding="utf-8")


if __name__ == "__main__":
    build()
    print(OUTPUT.relative_to(ROOT))
