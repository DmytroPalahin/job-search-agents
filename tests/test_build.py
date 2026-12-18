"""What a build of the package carries: the wheel and the source archive, built for real.

A file that is in the folder and not in git never reaches a checkout of CI, so no run
of CI would notice that a build ships it: the `.DS_Store` Finder writes into a folder it
has shown went into every wheel built on a Mac. The tests build a copy of the project
that holds such files, and read the two archives.

The build asks no network: the build backend is the one `uv sync` already brought.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tarfile
import tomllib
from typing import Any
import zipfile

import pytest

from hustleops.adapters.postgres.schema import migrations
from tools import ROOT

UV: str | None = shutil.which(cmd="uv")

pytestmark: pytest.MarkDecorator = pytest.mark.skipif(
    condition=UV is None, reason="uv is needed"
)

PACKAGE = "hustleops"
# what Finder leaves in a folder it has shown
FINDER = ".DS_Store"
# where the copy of the project holds one: beside the project, above the package, in
# the package and in a folder of it
PLANTED: tuple[str, ...] = (".", "src", f"src/{PACKAGE}", f"src/{PACKAGE}/domain")
# what Python and Finder write beside the code, and a build must not copy
LEFT_OUT: tuple[str, ...] = ("__pycache__", "*.pyc", FINDER)


def project() -> dict[str, Any]:
    """The `[project]` table of pyproject.toml."""
    with (ROOT / "pyproject.toml").open(mode="rb") as file:
        return tomllib.load(file)["project"]


def build(*arguments: str, folder: Path, out: Path) -> None:
    """Build a folder with uv, without the network, into another folder."""
    subprocess.run(
        args=[str(object=UV), "build", "--offline", *arguments, "--out-dir", str(out)],
        cwd=folder,
        capture_output=True,
        text=True,
        check=True,
    )


@pytest.fixture(scope="module")
def copy(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A copy of what a build reads, with a file of Finder in each of its folders."""
    folder: Path = tmp_path_factory.mktemp(basename="build") / "project"
    folder.mkdir()
    named: list[str] = [project()["readme"], *project()["license-files"]]
    for name in ("pyproject.toml", *named):
        shutil.copy2(src=ROOT / name, dst=folder / name)
    shutil.copytree(
        src=ROOT / "src",
        dst=folder / "src",
        ignore=shutil.ignore_patterns(*LEFT_OUT),
    )
    for place in PLANTED:
        (folder / place / FINDER).write_bytes(data=b"\x00\x00\x00\x01Bud1")
    return folder


@pytest.fixture(scope="module")
def built(copy: Path) -> dict[str, Path]:
    """The archives of the copy: the source archive, the wheel uv builds from it, and
    the wheel built straight from the folder (`uv build --wheel`).
    """
    both: Path = copy.parent / "both"
    direct: Path = copy.parent / "direct"
    build(folder=copy, out=both)
    build("--wheel", folder=copy, out=direct)
    return {
        "archive": next(both.glob(pattern="*.tar.gz")),
        "wheel of the archive": next(both.glob(pattern="*.whl")),
        "wheel of the folder": next(direct.glob(pattern="*.whl")),
    }


def files_of_the_package(copy: Path) -> set[str]:
    """The files of the package in the copy, from `src/`, without those of Finder."""
    return {
        file.relative_to(copy / "src").as_posix()
        for file in (copy / "src" / PACKAGE).rglob(pattern="*")
        if file.is_file() and file.name != FINDER
    }


def test_the_folder_that_is_built_holds_files_of_finder(copy: Path) -> None:
    """Otherwise the tests below would pass on a build that leaves nothing out."""
    found: list[Path] = sorted(copy.rglob(pattern=FINDER))
    assert len(found) == len(PLANTED)
    assert (copy / "src" / PACKAGE / FINDER) in found


@pytest.mark.parametrize(
    argnames="wheel", argvalues=["wheel of the archive", "wheel of the folder"]
)
def test_a_wheel_holds_the_files_of_the_package_and_nothing_else(
    wheel: str, copy: Path, built: dict[str, Path]
) -> None:
    with zipfile.ZipFile(file=built[wheel]) as archive:
        members: set[str] = {
            name for name in archive.namelist() if not name.endswith("/")
        }
    information: str = f"{PACKAGE}-{project()['version']}.dist-info/"
    carried: set[str] = {name for name in members if not name.startswith(information)}
    assert carried == files_of_the_package(copy=copy)
    assert f"{PACKAGE}/py.typed" in carried
    # the migrations are files that are not Python: the store of an installed package
    # reads them from the package (ADR-0023)
    assert [name for name in carried if name.endswith(".sql")] == [
        f"{PACKAGE}/adapters/postgres/migrations/{migration.name}.sql"
        for migration in migrations()
    ]
    assert {name.removeprefix(information) for name in members - carried} == {
        "METADATA",
        "RECORD",
        "WHEEL",
        "entry_points.txt",
        *(f"licenses/{name}" for name in project()["license-files"]),
    }


def test_the_source_archive_holds_what_a_build_reads_and_nothing_else(
    copy: Path, built: dict[str, Path]
) -> None:
    with tarfile.open(name=built["archive"]) as archive:
        members: set[str] = {
            member.name for member in archive.getmembers() if member.isfile()
        }
    top: str = f"{PACKAGE}-{project()['version']}/"
    assert {name.removeprefix(top) for name in members} == {
        "PKG-INFO",
        "pyproject.toml",
        # uv rewrites pyproject.toml for older tools, and keeps the one that was written
        "pyproject.toml.orig",
        project()["readme"],
        *project()["license-files"],
        *(f"src/{name}" for name in files_of_the_package(copy=copy)),
    }


def test_no_archive_holds_a_file_of_finder(built: dict[str, Path]) -> None:
    """Said once more, by its name: this is the file that was shipped."""
    with tarfile.open(name=built["archive"]) as archive:
        names: list[str] = archive.getnames()
    for wheel in ("wheel of the archive", "wheel of the folder"):
        with zipfile.ZipFile(file=built[wheel]) as archive:
            names.extend(archive.namelist())
    assert names
    assert not [name for name in names if Path(name).name == FINDER]
