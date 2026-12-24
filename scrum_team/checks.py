"""Deterministic checks on what agents return. Each returns a list of problems (empty = fine)."""

import ast
import sys
from pathlib import PurePosixPath

from .models import Backlog, Design, Implementation, SourceFile, TestSuite

# Everything importable in the sandbox. A generated src/pytest.py would be imported instead of the
# real one and could fake a green test run. Keep in step with sandbox/requirements.txt.
RESERVED = set(sys.stdlib_module_names) | {
    "pytest", "_pytest", "conftest", "pluggy", "iniconfig", "packaging", "pygments",
    "sitecustomize", "usercustomize", "fastapi", "starlette", "pydantic", "pydantic_core", "httpx",
    "httpx2", "httpcore", "httpcore2", "anyio", "h11", "idna", "truststore", "typing_extensions",
    "typing_inspection", "annotated_types", "annotated_doc", "opentelemetry", "py", "pip",
}  # fmt: skip


def path_problem(path: str, root: str) -> str | None:
    """Only plain relative .py paths under `root` are ever written to disk."""
    p = PurePosixPath(path)
    if "\\" in path or "\0" in path or p.is_absolute() or ".." in p.parts:
        return f"{path!r}: must be a plain relative path"
    if len(p.parts) < 2 or p.parts[0] != root or p.suffix != ".py" or str(p) != path:
        return f"{path!r}: must be a .py file under {root}/"
    if not all(part.isidentifier() for part in p.with_suffix("").parts):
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
        except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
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


def test_scopes(files: list[SourceFile]) -> list[list[str]]:
    """Tests pytest can collect, per scope: a file's top level, or a top-level Test* class."""
    scopes = []
    for f in files:
        body = ast.parse(f.content).body
        for scope in (body, *(n.body for n in body if isinstance(n, ast.ClassDef) and n.name.startswith("Test"))):
            functions = [n.name for n in scope if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
            scopes.append([name for name in functions if name.startswith("test")])
    return scopes


def check_tests(suite: TestSuite, backlog: Backlog) -> list[str]:
    """Every acceptance criterion must map to at least one test function that really exists."""
    if problems := check_files(suite.files, "tests"):
        return problems
    problems = [
        f"{f.path!r}: file name must start with test_"
        for f in suite.files
        if not PurePosixPath(f.path).name.startswith("test_")
    ]
    scopes, wanted = test_scopes(suite.files), set(backlog.criterion_ids())
    defined = {name for scope in scopes for name in scope}
    problems += [f"test name {n} is used twice" for s in scopes for n in sorted(set(s)) if s.count(n) > 1]
    covered: set[str] = set()
    for link in suite.coverage:
        if link.criterion_id not in wanted:
            problems.append(f"coverage names unknown criterion {link.criterion_id}")
        if missing := [t for t in link.test_functions if t not in defined]:
            problems.append(f"{link.criterion_id}: test functions not defined where pytest collects them: {missing}")
        elif link.test_functions:
            covered.add(link.criterion_id)
    return problems + [f"{c} has no test" for c in sorted(wanted - covered)]


def check_code(impl: Implementation) -> list[str]:
    return check_files(impl.files, "src")
