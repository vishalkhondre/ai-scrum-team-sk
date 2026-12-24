"""Deterministic checks on what agents return. Each returns a list of problems (empty = fine)."""

import ast
import sys
from pathlib import PurePosixPath

from .models import Backlog, Design, Implementation, SourceFile, TestSuite

# A generated src/pytest.py or src/sitecustomize.py would be imported instead of the real one
# and could fake a green test run.
RESERVED = set(sys.stdlib_module_names) | {
    "pytest", "_pytest", "conftest", "pluggy", "iniconfig", "packaging", "pygments",
    "sitecustomize", "usercustomize", "fastapi", "starlette", "pydantic", "httpx", "httpx2", "anyio",
}  # fmt: skip


def path_problem(path: str, root: str) -> str | None:
    """Only plain relative .py paths under `root` are ever written to disk."""
    p = PurePosixPath(path)
    if "\\" in path or "\0" in path or p.is_absolute() or ".." in p.parts:
        return f"{path!r}: must be a plain relative path"
    if len(p.parts) < 2 or p.parts[0] != root or p.suffix != ".py" or str(p) != path:
        return f"{path!r}: must be a .py file under {root}/"
    if not all(part.replace(".py", "").isidentifier() for part in p.parts):
        return f"{path!r}: every path part must be a valid Python identifier"
    if root == "src" and p.parts[1].removesuffix(".py") in RESERVED:
        return f"{path!r}: name shadows an installed or standard library module"
    return None


def check_files(files: list[SourceFile], root: str) -> list[str]:
    problems = [] if files else [f"return at least one file under {root}/"]
    seen: set[str] = set()
    for f in files:
        if bad := path_problem(f.path, root):
            problems.append(bad)
        if f.path in seen:
            problems.append(f"{f.path!r}: returned twice")
        seen.add(f.path)
        try:
            ast.parse(f.content)
        except (SyntaxError, ValueError) as e:
            problems.append(f"{f.path!r}: does not parse: {e}")
    return problems


def check_backlog(backlog: Backlog) -> list[str]:
    ids = [s.id for s in backlog.stories] + backlog.criterion_ids()
    problems = [f"duplicate id {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    problems += [f"{s.id} has no acceptance criteria" for s in backlog.stories if not s.acceptance_criteria]
    return problems if backlog.stories else ["the backlog has no stories"]


def check_design(design: Design) -> list[str]:
    if not design.modules:
        return ["the design has no modules"]
    return [bad for m in design.modules if (bad := path_problem(m.path, "src"))]


def test_functions(files: list[SourceFile]) -> set[str]:
    return {
        node.name
        for f in files
        for node in ast.walk(ast.parse(f.content))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test")
    }


def check_tests(suite: TestSuite, backlog: Backlog) -> list[str]:
    """Every acceptance criterion must map to at least one test function that really exists."""
    if problems := check_files(suite.files, "tests"):
        return problems
    problems = [
        f"{f.path!r}: file name must start with test_"
        for f in suite.files
        if not PurePosixPath(f.path).name.startswith("test_")
    ]
    defined, wanted = test_functions(suite.files), set(backlog.criterion_ids())
    covered: set[str] = set()
    for link in suite.coverage:
        if link.criterion_id not in wanted:
            problems.append(f"coverage names unknown criterion {link.criterion_id}")
        if missing := [t for t in link.test_functions if t not in defined]:
            problems.append(f"{link.criterion_id}: test functions not defined: {missing}")
        elif link.test_functions:
            covered.add(link.criterion_id)
    return problems + [f"{c} has no test" for c in sorted(wanted - covered)]


def check_code(impl: Implementation) -> list[str]:
    return check_files(impl.files, "src")
