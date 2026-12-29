import io
import re
import subprocess
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _tracked_files():
    result = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if result.returncode == 0:
        return [
            ROOT / name for name in result.stdout.splitlines()
            if name and (ROOT / name).is_file()
        ]
    return [path for folder in ("src", "tests", "benchmarks") for path in (ROOT / folder).rglob("*") if path.is_file()]


def test_python_files_have_no_comments():
    offenders = []
    for path in _tracked_files():
        if path.suffix != ".py":
            continue
        text = path.read_text(encoding="utf-8")
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type != tokenize.COMMENT:
                continue
            if token.start == (1, 0) and token.string.startswith("#!"):
                continue
            offenders.append(f"{path.relative_to(ROOT)}:{token.start[0]}: {token.string}")
    assert offenders == []


def test_other_code_files_have_no_comments():
    offenders = []
    for path in _tracked_files():
        name = path.name
        suffix = path.suffix
        if suffix in {".ts", ".qml"}:
            markers = ("//", "/*")
        elif (
            suffix in {".sh", ".yml", ".yaml", ".toml"}
            or name in {"code2img", "term2img", ".gitignore"}
        ):
            markers = ("#",)
        else:
            continue
        line_only = suffix in {".toml", ".yml", ".yaml"} or name == ".gitignore"
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith("#!"):
                continue
            bad = stripped.startswith(markers) or (
                not line_only and any(f" {marker} " in line for marker in markers)
            )
            if bad:
                offenders.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
    assert offenders == []


def test_runtime_dependencies_are_exact_pins():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = text.split("dependencies = [", 1)[1].split("]", 1)[0]
    deps = re.findall(r'"([^"]+)"', block)
    assert deps
    assert all("==" in dep for dep in deps)
