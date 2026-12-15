"""The GitHub Pages site: Help and About in every language, with nothing broken or missing."""

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from app.locales import load_locales
from scripts import build_site
from scripts.help_docs import LOCALES, SITE_URL, outline, ui_strings

PAGES = [(locale, page[1]) for locale in LOCALES for page in build_site.PAGES]


class _Page(HTMLParser):
    """Reads what the tests check: the elements, the text, and whether every tag closes."""

    def __init__(self, text: str) -> None:
        """Reads a page.

        Args:
            text (str): The HTML document.
        """
        super().__init__()
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.open: list[str] = []
        self.texts: list[str] = []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Records an element.

        Args:
            tag (str): Its tag.
            attrs (list[tuple[str, str | None]]): Its attributes.
        """
        self.tags.append((tag, {name: value or "" for name, value in attrs}))
        if tag not in build_site.VOID | {"meta", "link"}:
            self.open.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Records an element that closes itself.

        Args:
            tag (str): Its tag.
            attrs (list[tuple[str, str | None]]): Its attributes.
        """
        self.tags.append((tag, {name: value or "" for name, value in attrs}))

    def handle_endtag(self, tag: str) -> None:
        """Checks that an element closes in order.

        Args:
            tag (str): Its tag.
        """
        assert self.open.pop() == tag

    def handle_data(self, data: str) -> None:
        """Records text.

        Args:
            data (str): The text.
        """
        self.texts.append(data)

    def all(self, tag: str) -> list[dict[str, str]]:
        """The attributes of every element with a tag.

        Args:
            tag (str): The tag.

        Returns:
            list[dict[str, str]]: One dict per element, in order.
        """
        return [attrs for name, attrs in self.tags if name == tag]


@pytest.fixture(scope="module")
def site(tmp_path_factory) -> Path:
    """The site, built once.

    Args:
        tmp_path_factory (pytest.TempPathFactory): Where to build it.

    Returns:
        Path: Its folder.
    """
    output = tmp_path_factory.mktemp("pages") / "site"
    build_site.build(output)
    return output


def _read(path: Path) -> _Page:
    """Reads one built page.

    Args:
        path (Path): Its file.

    Returns:
        _Page: The page.
    """
    return _Page(path.read_text(encoding="utf-8"))


def _target(site: Path, page: Path, link: str) -> Path:
    """The file a link of the site opens.

    Args:
        site (Path): The site's folder.
        page (Path): The page that has the link.
        link (str): A relative address, or an absolute one of the site.

    Returns:
        Path: The file, with a folder's `index.html`.
    """
    if link.startswith(SITE_URL):
        path = site / link.removeprefix(SITE_URL)
    else:
        assert not link.startswith("/"), f"{link} ignores the /chess-trainer/ base path"
        path = page.parent / link
    return path / "index.html" if path.is_dir() else path


@pytest.mark.parametrize(("locale", "file"), PAGES)
def test_each_page_is_whole_and_in_its_language(site: Path, locale: str, file: str):
    """A page has its language, direction and review notice, closes its tags and has its title.

    Args:
        site (Path): The built site.
        locale (str): The language.
        file (str): The page's file.
    """
    page = _read(site / locale / file)
    entry = load_locales()[locale]
    html = page.all("html")[0]
    assert (html["lang"], html["dir"]) == (locale, entry.direction)
    assert ("data-unreviewed" in html) is not entry.reviewed
    assert page.open == []
    strings = ui_strings(locale)
    title = next(row[3] for row in build_site.PAGES if row[1] == file)
    for key in (title, "notice.unreviewed", "notice.corrections", "notice.bug.link"):
        assert strings[key] in page.texts, key
    fix = [a["href"] for a in page.all("a") if "template=translation-fix.yml" in a["href"]]
    assert len(fix) == 1
    assert fix[0].endswith(f"&language={locale}")


@pytest.mark.parametrize("locale", LOCALES)
def test_help_has_every_text_and_picture_of_the_app(site: Path, locale: str):
    """Help has each block of the app's page, with the language's own pictures.

    Args:
        site (Path): The built site.
        locale (str): The language.
    """
    page = _read(site / locale / "index.html")
    strings = ui_strings(locale)
    pictures = {image["src"]: image["alt"] for image in page.all("img")}
    for kind, key in outline():
        if kind == "figure":
            assert pictures[f"../help/{locale}/{key}.webp"] == strings[f"help.fig.{key}"]
        else:
            assert strings[key] in page.texts, key


@pytest.mark.parametrize("locale", LOCALES)
def test_about_has_every_text_and_link_of_the_app(site: Path, locale: str):
    """About has each string of the app's page, and a text and an address for each link.

    Args:
        site (Path): The built site.
        locale (str): The language.
    """
    source = (build_site.WEB / "index.html").read_text(encoding="utf-8")
    section = re.search(r'<section id="about-page".*?</section>', source, re.S)
    assert section
    page = _read(site / locale / "about.html")
    strings = ui_strings(locale)
    for key in re.findall(r'data-i18n="([^"]+)"', section.group()):
        assert strings[key] in page.texts, key
    html = (site / locale / "about.html").read_text(encoding="utf-8")
    content = html[html.index("<article") : html.index("</article>")]
    links = re.findall(r'<a href="(https://[^"]+)"[^>]*>([^<]+)</a>', content)
    assert len(links) == section.group().count("<a ")


def test_no_broken_links_or_missing_files(site: Path):
    """Every link, picture, script, stylesheet and font of the site is a file of the site.

    Args:
        site (Path): The built site.
    """
    for path in sorted(site.rglob("*.html")):
        page = _read(path)
        links = [attrs["href"] for tag in ("a", "link") for attrs in page.all(tag)]
        links += [attrs["src"] for tag in ("img", "script") for attrs in page.all(tag)]
        for link in links:
            if link.startswith("https://") and not link.startswith(SITE_URL):
                continue
            assert _target(site, path, link).is_file(), f"{path.relative_to(site)}: {link}"
    for path in (site / "css").glob("*.css"):
        for font in re.findall(r'url\("([^"]+)"\)', path.read_text(encoding="utf-8")):
            assert (path.parent / font).is_file(), f"{path.name}: {font}"


def test_nothing_loads_from_another_site(site: Path):
    """Pictures, scripts, stylesheets and icons come from the site: no CDN.

    Args:
        site (Path): The built site.
    """
    for path in site.rglob("*.html"):
        page = _read(path)
        loaded = [attrs["src"] for tag in ("img", "script") for attrs in page.all(tag)]
        loaded += [link["href"] for link in page.all("link") if link["rel"] != "alternate"]
        assert not [link for link in loaded if "//" in link], path


@pytest.mark.parametrize(("locale", "file"), PAGES)
def test_the_picker_and_the_menu_reach_every_page(site: Path, locale: str, file: str):
    """The picker has the same page in each language, this one chosen; the menu has both pages.

    Args:
        site (Path): The built site.
        locale (str): The language.
        file (str): The page's file.
    """
    path = site / locale / file
    page = _read(path)
    options = page.all("option")
    assert [option["lang"] for option in options] == LOCALES
    assert [o["lang"] for o in options if "selected" in o] == [locale]
    chosen = page.all("select")[0]["data-file"]  # page.js opens ../<value>/<data-file>
    for option in options:
        opened = _target(site, path, f"../{option['value']}/{chosen}")
        assert opened.resolve() == site / option["lang"] / file
        assert opened.is_file()
    menu = [a for a in page.all("a") if not a["href"].startswith("https://")]
    reached = [_target(site, path, a["href"]).resolve() for a in menu]
    assert reached == [site / locale / page[1] for page in build_site.PAGES]
    assert [reached[n] for n, a in enumerate(menu) if a.get("aria-current")] == [path]


def test_the_root_lists_every_language(site: Path):
    """The root knows every language, for the browser's one and for no JavaScript.

    Args:
        site (Path): The built site.
    """
    page = _read(site / "index.html")
    assert [a["lang"] for a in page.all("a")] == LOCALES
    codes = [link["hreflang"] for link in page.all("link") if link["rel"] == "alternate"]
    assert codes == [*LOCALES, "x-default"]
