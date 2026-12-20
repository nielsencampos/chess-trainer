"""The desktop launcher, with a stand-in window: pywebview is not in the test environment."""

import importlib
import os
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

HOLD_DATABASE = """
import sys, duckdb
connection = duckdb.connect(sys.argv[1])
print("held", flush=True)
sys.stdin.read()
"""


class FakeWindow:
    """Records what the launcher shows.

    Attributes:
        pages (list[str]): The HTML pages and addresses shown, in order.
    """

    def __init__(self) -> None:
        """Creates a window that has shown nothing."""
        self.pages: list[str] = []

    def load_html(self, page: str) -> None:
        """Records a page.

        Args:
            page (str): The HTML.
        """
        self.pages.append(page)

    load_url = load_html


@pytest.fixture
def window() -> FakeWindow:
    """The window the launcher opens.

    Returns:
        FakeWindow: The window.
    """
    return FakeWindow()


@pytest.fixture
def launcher(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, window: FakeWindow) -> ModuleType:
    """The launcher, with its data in the test's folder and a free port.

    Args:
        monkeypatch (pytest.MonkeyPatch): Replaces the modules of the desktop group.
        tmp_path (Path): The user's data folder.
        window (FakeWindow): The window it opens.

    Returns:
        ModuleType: `desktop.launcher`.
    """
    webview = SimpleNamespace(
        Window=FakeWindow,
        settings={},
        create_window=lambda *args, **kwargs: window,
        start=lambda boot, window, **kwargs: boot(window),
    )
    monkeypatch.setitem(sys.modules, "webview", webview)
    platformdirs = SimpleNamespace(user_data_dir=lambda *args, **kwargs: str(tmp_path))
    monkeypatch.setitem(sys.modules, "platformdirs", platformdirs)
    # A copy, so what the launcher sets does not reach the other tests.
    kept = {k: v for k, v in os.environ.items() if not k.startswith(("CHESS_", "STOCKFISH_"))}
    monkeypatch.setattr(os, "environ", kept)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        kept["CHESS_TRAINER_PORT"] = str(probe.getsockname()[1])
    monkeypatch.delitem(sys.modules, "desktop.launcher", raising=False)
    return importlib.import_module("desktop.launcher")


@pytest.fixture
def held_database(tmp_path: Path) -> Iterator[None]:
    """Keeps the app's database open in another process, as a first launch does.

    Args:
        tmp_path (Path): The user's data folder.

    Yields:
        None: Control while the database is held.
    """
    command = [sys.executable, "-c", HOLD_DATABASE, str(tmp_path / "chess-trainer.duckdb")]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as holder:
        assert holder.stdout.readline().strip() == b"held"
        yield
        holder.stdin.close()


@pytest.mark.usefixtures("held_database")
def test_a_locked_database_shows_the_error_page(
    launcher: ModuleType,
    window: FakeWindow,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The window leaves the starting page for the error, and the log keeps DuckDB's reason."""
    monkeypatch.setattr(launcher.sys, "platform", "linux")  # no Cocoa hooks on a Mac
    launcher.main()
    port = int(os.environ["CHESS_TRAINER_PORT"])
    log = tmp_path / "chess-trainer.log"
    assert window.pages == [launcher.message_page("desktop.launchError", port, log)]
    assert "chess-trainer.duckdb" in caplog.text
    assert "IOException" in caplog.text


@pytest.mark.parametrize(
    ("platform", "exists", "own", "expected"),
    [
        ("darwin", True, {}, "system"),
        ("darwin", False, {}, None),
        ("darwin", True, {"SSL_CERT_FILE": "mine"}, "mine"),
        ("darwin", True, {"SSL_CERT_DIR": "mine"}, None),
        ("linux", True, {}, None),
        ("win32", True, {}, None),
    ],
)
def test_certificates_come_from_the_system_on_macos(
    launcher: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    platform: str,
    exists: bool,
    own: dict[str, str],
    expected: str | None,
) -> None:
    """Only macOS gets the system's file, when it exists and the player chose nothing."""
    system = tmp_path / "cert.pem"
    if exists:
        system.touch()
    monkeypatch.setattr(launcher, "MACOS_CERTIFICATES", system)
    for name in ("SSL_CERT_FILE", "SSL_CERT_DIR"):
        os.environ.pop(name, None)
    os.environ.update(own)
    context = SimpleNamespace(get_ca_certs=list)  # no certificate is read here
    monkeypatch.setattr(launcher.ssl, "create_default_context", lambda: context)
    monkeypatch.setattr(launcher.sys, "platform", platform)
    launcher.use_system_certificates()
    assert os.environ.get("SSL_CERT_FILE") == (str(system) if expected == "system" else expected)


@pytest.fixture
def packaged(launcher: ModuleType, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The launcher as in the Linux package, with the package's library path.

    Args:
        launcher (ModuleType): The launcher.
        monkeypatch (pytest.MonkeyPatch): Makes it look packaged, on Linux.

    Returns:
        ModuleType: `desktop.launcher`.
    """
    monkeypatch.setattr(launcher.webbrowser, "open", lambda *args: ("webbrowser", args))
    monkeypatch.setattr(launcher.sys, "platform", "linux")
    monkeypatch.setattr(launcher.sys, "frozen", True, raising=False)
    os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    os.environ["LD_LIBRARY_PATH"] = "/package/_internal"
    return launcher


@pytest.mark.parametrize("own", [None, "/opt/mine"])
def test_a_link_opens_with_the_systems_libraries(
    packaged: ModuleType, monkeypatch: pytest.MonkeyPatch, own: str | None
) -> None:
    """`xdg-open` gets the player's library path, and the app keeps the package's."""
    started = []

    def popen(command: list[str], env: dict[str, str], start_new_session: bool) -> object:
        """Records a program instead of starting it.

        Args:
            command (list[str]): The program and its arguments.
            env (dict[str, str]): Its environment.
            start_new_session (bool): Whether it leaves the app's session.

        Returns:
            object: Not a process, so waiting for it would fail the test.
        """
        started.append((command, env, start_new_session))
        return object()

    if own:
        os.environ["LD_LIBRARY_PATH_ORIG"] = own
    before = dict(os.environ)
    monkeypatch.setattr(packaged.subprocess, "Popen", popen)
    packaged.open_links_with_system_libraries()
    assert packaged.webbrowser.open("https://lichess.org/", 2, True) is True
    expected = {k: v for k, v in before.items() if k != "LD_LIBRARY_PATH"}
    if own:
        expected["LD_LIBRARY_PATH"] = own
    assert started == [(["xdg-open", "https://lichess.org/"], expected, True)]
    assert dict(os.environ) == before


def test_a_link_without_xdg_open_goes_to_webbrowser(
    packaged: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A system without `xdg-open` still gets Python's own search for a browser."""
    monkeypatch.setenv("PATH", str(tmp_path))  # an empty folder
    packaged.open_links_with_system_libraries()
    opened = packaged.webbrowser.open("https://lichess.org/", 2, True)
    assert opened == ("webbrowser", ("https://lichess.org/", 2, True))
