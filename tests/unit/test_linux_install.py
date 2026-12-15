"""The Linux install script: what `--uninstall` removes and what it keeps."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "desktop" / "linux" / "install.sh"
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell script")


def run(script: Path, home: Path, *args: str, **xdg: str) -> None:
    """Runs the script with its own home folder.

    Args:
        script (Path): The copy to run.
        home (Path): The home folder.
        *args (str): The script's arguments.
        **xdg (str): XDG variables to set.
    """
    env = {"PATH": os.environ["PATH"], "HOME": str(home), **xdg}
    subprocess.run(["sh", str(script), *args], env=env, check=True, capture_output=True)


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """An unpacked package with a stand-in program.

    Args:
        tmp_path (Path): The test's folder.

    Returns:
        Path: The package's install script.
    """
    folder = tmp_path / "package"
    folder.mkdir()
    shutil.copy(SCRIPT, folder)
    (folder / "chess-trainer").touch(mode=0o755)
    return folder / "install.sh"


@pytest.mark.parametrize("custom", [False, True])
def test_uninstall_removes_the_app_and_cache_and_keeps_the_data(
    package: Path, tmp_path: Path, custom: bool
) -> None:
    """The program, menu entry and cache go, in the default and the XDG folders; the data stays."""
    home = tmp_path / "home"
    cache, data = home / ".cache", home / ".local" / "share"
    xdg = {}
    if custom:
        cache, data = tmp_path / "my cache", tmp_path / "my data"
        xdg = {"XDG_CACHE_HOME": str(cache), "XDG_DATA_HOME": str(data)}
    database = data / "chess-trainer" / "chess-trainer.duckdb"
    for file in (database, cache / "chess-trainer" / "qt", cache / "other-app" / "file"):
        file.parent.mkdir(parents=True)
        file.touch()

    run(package, home, **xdg)
    target = home / ".local" / "opt" / "chess-trainer"
    entry = data / "applications" / "chess-trainer.desktop"
    assert (target / "chess-trainer").exists()
    assert entry.exists()

    run(target / "install.sh", home, "--uninstall", **xdg)
    assert not target.exists()
    assert not entry.exists()
    assert not (cache / "chess-trainer").exists()
    assert (cache / "other-app" / "file").exists()
    assert database.exists()


def test_uninstall_keeps_a_data_folder_that_is_also_the_cache(
    package: Path, tmp_path: Path
) -> None:
    """With both XDG folders in the same place, the games are not deleted as cache."""
    shared = tmp_path / "shared"
    database = shared / "chess-trainer" / "chess-trainer.duckdb"
    database.parent.mkdir(parents=True)
    database.touch()
    run(
        package,
        tmp_path / "home",
        "--uninstall",
        XDG_CACHE_HOME=str(shared),
        XDG_DATA_HOME=str(shared),
    )
    assert database.exists()
