import io
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_python_files_have_no_comments():
    offenders = []
    for folder in ("src", "tests", "benchmarks"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            for token in tokenize.generate_tokens(io.StringIO(text).readline):
                if token.type != tokenize.COMMENT:
                    continue
                if token.start == (1, 0) and token.string.startswith("#!"):
                    continue
                offenders.append(f"{path.relative_to(ROOT)}:{token.start[0]}: {token.string}")
    assert offenders == []
