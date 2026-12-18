"""The layers of the package: the domain in the middle, the outside world at the edges.

The imports point inward (ADR-0012). The domain imports nothing else of the package,
and a port only the domain: what a posting is must not depend on how one source, one
store or one model is spoken to. An adapter may import both, and no module at the root
of the package. A step of the pipeline may import both too, and no adapter: it works
through the ports it is given. Nothing but this test would notice an import that goes the other way,
since the code would run all the same.
"""

import ast
from pathlib import Path

import pytest

from tools import ROOT

PACKAGE: Path = ROOT / "src" / "hustleops"
# for a layer, the layers of the package its modules may import
MAY_IMPORT: dict[str, set[str]] = {
    "domain": {"domain"},
    "ports": {"domain", "ports"},
    "adapters": {"domain", "ports", "adapters"},
    "pipeline": {"domain", "ports", "pipeline"},
}
MODULES: list[Path] = sorted(
    module for layer in MAY_IMPORT for module in (PACKAGE / layer).rglob(pattern="*.py")
)


def layers_imported_by(source: str) -> set[str]:
    """The layers of `hustleops` a module imports: `hustleops.domain.posting` is
    `domain`, and the package itself, or a module at its root, is its own name.
    """
    names: list[str] = []
    for node in ast.walk(ast.parse(source=source)):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module or "")
    return {
        name.removeprefix("hustleops.").split(sep=".")[0]
        for name in names
        if name == "hustleops" or name.startswith("hustleops.")
    }


def test_the_layers_are_found() -> None:
    for layer in MAY_IMPORT:
        assert (PACKAGE / layer / "__init__.py").exists(), f"{layer}/ is not a package"
    assert MODULES


def test_the_imports_of_a_module_are_read_by_their_layer() -> None:
    source: str = (
        "import json\n"
        "import hustleops\n"
        "import hustleops.adapters.sources.greenhouse\n"
        "from hustleops import cli\n"
        "from hustleops.domain.posting import Posting\n"
        "from hustleopsless import other\n"
        "def later() -> None:\n"
        "    from hustleops.ports import source\n"
    )
    assert layers_imported_by(source=source) == {
        "hustleops",
        "adapters",
        "domain",
        "ports",
    }


@pytest.mark.parametrize(
    argnames="module",
    argvalues=MODULES,
    ids=lambda module: module.relative_to(PACKAGE).as_posix(),
)
def test_a_module_imports_only_the_layers_inside_its_own(module: Path) -> None:
    layer: str = module.relative_to(PACKAGE).parts[0]
    imported: set[str] = layers_imported_by(source=module.read_text(encoding="utf-8"))
    outside: set[str] = imported - MAY_IMPORT[layer]
    assert not outside, f"{layer}/ must not import {sorted(outside)}"
