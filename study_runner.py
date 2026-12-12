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
import re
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


def check_safe(code: str, allow_open: bool = False) -> None:
    """허용 목록 밖의 import, 금지한 내장 호출, 밑줄 두 개 속성이 있으면 UnsafeCode.

    allow_open=True 면 open() 을 허용한다 — 노트의 파일 읽기·쓰기 실습용.
    (임시 폴더에서 돌리므로 상대 경로는 그 안에 머문다. AI 가 만든 문항 코드는
    허용하지 않는다.)
    """
    banned = BANNED_CALLS - {"open"} if allow_open else BANNED_CALLS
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
            if node.func.id in banned:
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


SPLIT = "<<<KNOU-SPLIT>>>"
# 노트 조각은 앞 칸의 import 를 전제로 한다 — 흔한 두 줄은 늘 먼저 넣는다
BASE_PRELUDE = "import pandas as pd\nimport numpy as np\n"
# 그림: plt.show() 를 가로채 PNG 로 저장한다. 한글 글꼴은 윈도우의 맑은 고딕.
PLOT_PRELUDE = '''
import matplotlib as _knou_mpl
_knou_mpl.use("Agg")
import matplotlib.pyplot as _knou_plt
_knou_plt.rcParams["font.family"] = "Malgun Gothic"
_knou_plt.rcParams["axes.unicode_minus"] = False
_knou_n = [0]
def _knou_save(*a, **k):
    for num in _knou_plt.get_fignums():
        _knou_n[0] += 1
        _knou_plt.figure(num).savefig("fig_%02d.png" % _knou_n[0], dpi=80,
                                      bbox_inches="tight")
    _knou_plt.close("all")
_knou_plt.show = _knou_save
'''
MARK = '''
import glob as _knou_glob, os as _knou_os
for _f in _knou_glob.glob("fig_*.png"):
    _knou_os.remove(_f)
print("%s", flush=True)
''' % SPLIT
_FONT_RE = re.compile(r"Nanum[A-Za-z]*")
_PLOT_RE = re.compile(r"\b(plt|matplotlib|seaborn|sns)\b|\.plot\(|\.hist\(")


def exec_source(code: str) -> str:
    """실행용 코드 — 코랩 전용 줄('!pip …', '%matplotlib …')을 빼고 나눔 글꼴을 바꾼다."""
    lines = [ln for ln in str(code or "").splitlines()
             if not ln.lstrip().startswith(("!", "%"))]
    return _FONT_RE.sub("Malgun Gothic", "\n".join(lines))


def uses_plot(code: str) -> bool:
    return bool(_PLOT_RE.search(str(code or "")))


def run_code(code: str, timeout: int = TIMEOUT, prefix: str = "",
             figs: bool = False, data_files=(), allow_open: bool = False) -> dict:
    """코드를 돌린다 → {"ok", "out", "err", "figs": [PNG bytes]}.

    prefix 를 주면 그 코드를 먼저 돌린 뒤(출력은 버린다) code 를 돌린다 —
    노트북에서 앞 칸을 실행해 둔 것과 같다. figs=True 면 그림을 PNG 로 받는다.
    data_files 는 실행 폴더에 복사해 둘 데이터 파일(코드가 이름만으로 읽는다).
    안전하지 않으면 ok=False, err 에 까닭.
    """
    try:
        check_safe(code, allow_open)
        if prefix:
            check_safe(prefix, allow_open)
    except UnsafeCode as e:
        return {"ok": False, "out": "", "err": str(e), "figs": []}
    py = data_python()
    if py is None:
        return {"ok": False, "out": "", "figs": [],
                "err": "pandas 가 있는 파이썬을 찾지 못했습니다"}
    script = BASE_PRELUDE + (PLOT_PRELUDE if figs else "")
    if prefix:
        script += prefix + "\n" + MARK
    script += code + ("\n_knou_save()\n" if figs else "\n")
    env = dict(os.environ, MPLBACKEND="Agg", PYTHONIOENCODING="utf-8",
               PYTHONWARNINGS="ignore")
    with tempfile.TemporaryDirectory(prefix="knou_run_") as tmp:
        for f in data_files:            # 강의 데이터(students.csv 등)를 실행 폴더에
            shutil.copy2(f, Path(tmp) / Path(f).name)
        src = Path(tmp) / "q.py"
        src.write_text(script, encoding="utf-8")
        try:
            # -I(격리)는 PYTHONIOENCODING 을 무시한다 — -X utf8 로 출력을 UTF-8 로
            # 고정한다. 없으면 한글 출력이 cp949 로 나와 깨졌다(2026-12-12).
            r = subprocess.run([py, "-I", "-X", "utf8", str(src)], cwd=tmp,
                               env=env, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"ok": False, "out": "", "figs": [],
                    "err": f"{timeout}초 안에 끝나지 않았습니다"}
        out = r.stdout.decode("utf-8", "replace")
        err = r.stderr.decode("utf-8", "replace")
        pngs = [f.read_bytes() for f in sorted(Path(tmp).glob("fig_*.png"))]
    if prefix:
        if SPLIT not in out:            # 앞 칸에서 이미 멈췄다
            return {"ok": False, "out": "", "err": err[-600:], "figs": []}
        out = out.split(SPLIT, 1)[1].lstrip("\r\n")
    return {"ok": r.returncode == 0, "out": out, "err": err[-600:],
            "figs": pngs}


def norm_out(text: str) -> str:
    """출력 비교용 — 공백·줄바꿈 차이를 없앤다."""
    return "".join(str(text or "").split())
