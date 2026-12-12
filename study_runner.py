"""문항 코드 실행 — AI 가 만든 코드 문항의 정답을 **실제로 돌려** 확인한다.

앱의 .venv 에는 pandas 가 없으므로, pandas 가 있는 다른 파이썬(Anaconda 등)을
찾아 따로 띄운다. AI 가 쓴 코드이므로:
  · 허용한 라이브러리만 import 할 수 있다(파일·프로세스·네트워크 모듈 금지)
  · open/exec/eval/__import__ 같은 내장 함수를 부르지 못한다
  · 임시 폴더에서, 시간 제한을 걸어 돌린다
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ALLOWED_IMPORTS = {
    "pandas", "numpy", "math", "statistics", "re", "json", "datetime",
    "collections", "itertools", "functools", "random", "string", "io",
    "decimal", "fractions", "operator", "textwrap", "sklearn", "statsmodels",
    "scipy", "matplotlib", "seaborn", "warnings",
}
BANNED_CALLS = {"open", "exec", "eval", "compile", "__import__", "input",
                "breakpoint", "exit", "quit", "globals", "locals", "vars",
                "getattr", "setattr", "delattr"}
TIMEOUT = 30

_CANDIDATES = (
    Path.home() / "anaconda3" / "python.exe",
    Path.home() / "miniconda3" / "python.exe",
    Path.home() / "AppData" / "Local" / "Python" / "bin" / "python.exe",
)
_found: list = []


class UnsafeCode(ValueError):
    """허용하지 않은 import·호출이 있는 코드."""


def check_safe(code: str) -> None:
    """허용 목록 밖의 import, 금지한 내장 호출, 밑줄 두 개 속성이 있으면 UnsafeCode."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise UnsafeCode(f"문법 오류: {e.msg} ({e.lineno}행)") from None
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    raise UnsafeCode(f"허용하지 않은 import: {a.name}")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                raise UnsafeCode(f"허용하지 않은 import: {node.module}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in BANNED_CALLS:
                raise UnsafeCode(f"허용하지 않은 호출: {node.func.id}()")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise UnsafeCode(f"허용하지 않은 속성: {node.attr}")


def data_python() -> str | None:
    """pandas 가 있는 파이썬 실행 파일(없으면 None). 환경변수 KNOU_DATA_PYTHON 이 먼저."""
    if _found:
        return _found[0]
    want = os.environ.get("KNOU_DATA_PYTHON")
    cands = ([Path(want)] if want else []) + list(_CANDIDATES)
    py = shutil.which("python")
    if py:
        cands.append(Path(py))
    for c in cands:
        if not c or not Path(c).exists():
            continue
        try:
            r = subprocess.run([str(c), "-c", "import pandas, numpy"],
                               capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0:
            _found.append(str(c))
            return str(c)
    return None


def run_code(code: str, timeout: int = TIMEOUT) -> dict:
    """코드를 돌린다 → {"ok", "out", "err"}. 안전하지 않으면 ok=False, err 에 까닭."""
    try:
        check_safe(code)
    except UnsafeCode as e:
        return {"ok": False, "out": "", "err": str(e)}
    py = data_python()
    if py is None:
        return {"ok": False, "out": "", "err": "pandas 가 있는 파이썬을 찾지 못했습니다"}
    env = dict(os.environ, MPLBACKEND="Agg", PYTHONIOENCODING="utf-8",
               PYTHONWARNINGS="ignore")
    with tempfile.TemporaryDirectory(prefix="knou_run_") as tmp:
        src = Path(tmp) / "q.py"
        src.write_text(code, encoding="utf-8")
        try:
            r = subprocess.run([py, "-I", str(src)], cwd=tmp, env=env,
                               capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"ok": False, "out": "", "err": f"{timeout}초 안에 끝나지 않았습니다"}
        out = r.stdout.decode("utf-8", "replace")
        err = r.stderr.decode("utf-8", "replace")
    return {"ok": r.returncode == 0, "out": out, "err": err[-600:]}


def norm_out(text: str) -> str:
    """출력 비교용 — 공백·줄바꿈 차이를 없앤다."""
    return "".join(str(text or "").split())
