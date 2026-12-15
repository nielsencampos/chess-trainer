"""The GitHub Pages site in a browser, under its /chess-trainer/ path. It does not use the app."""

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.sync_api import Browser, expect

from scripts import build_site
from tests.e2e.conftest import VIEWPORT


@pytest.fixture(scope="module")
def site_url(tmp_path_factory) -> str:
    """The built site, served at /chess-trainer/ as on GitHub Pages.

    Args:
        tmp_path_factory (pytest.TempPathFactory): Where to build it.

    Yields:
        str: Its address.
    """
    root = tmp_path_factory.mktemp("pages")
    build_site.build(root / "chess-trainer")
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/chess-trainer/"
        server.shutdown()


@pytest.mark.e2e
@pytest.mark.parametrize(
    ("browser_language", "expected"),
    [
        ("pt-BR", "pt-BR"),
        ("pt", "pt-BR"),
        ("pt-PT", "pt-PT"),
        ("es-MX", "es-419"),
        ("es-ES", "es-ES"),
        ("en-GB", "en-GB"),
        ("no", "nb"),
        ("zh-TW", "zh-CN"),
        ("he", "he"),
        ("el", "en-US"),
    ],
)
def test_the_root_opens_the_browsers_language(
    browser: Browser, site_url: str, browser_language: str, expected: str
):
    """The root goes to Help in the browser's language, or the nearest one, or English.

    Args:
        browser (Browser): Playwright's browser.
        site_url (str): The site's address.
        browser_language (str): The browser's language.
        expected (str): The site's language it opens.
    """
    context = browser.new_context(locale=browser_language, viewport=VIEWPORT)
    page = context.new_page()
    page.goto(site_url)
    page.wait_for_url(f"{site_url}{expected}/")
    expect(page.locator("html")).to_have_attribute("lang", expected)
    context.close()


@pytest.mark.e2e
def test_the_picker_keeps_the_page_and_back_restores_it(browser: Browser, site_url: str):
    """Choosing a language opens the same page in it; going back shows the first one chosen.

    Args:
        browser (Browser): Playwright's browser.
        site_url (str): The site's address.
    """
    context = browser.new_context(viewport=VIEWPORT)
    page = context.new_page()
    page.goto(f"{site_url}en-US/about.html")
    page.locator("#locale-picker").select_option(label="العربية")
    page.wait_for_url(f"{site_url}ar/about.html")
    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    page.go_back()
    page.wait_for_url(f"{site_url}en-US/about.html")
    expect(page.locator("#locale-picker option:checked")).to_have_text("English (US)")
    context.close()
