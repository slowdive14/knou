"""[desk_view] 학습 데스크 — 과목을 골라 브라우저 전체 화면으로 연다.

도구 탭을 거치지 않고 사이드바에서 바로 연다. 과목마다:
  · [열기]      study_desk.py 를 숨은 창으로 띄워(만들기 → 서버 → 브라우저)
                이미 열려 있으면 그 주소를 브라우저로 다시 보여 준다
  · [닫기]      그 과목 서버를 끈다(앱을 닫아도 함께 꺼진다)
  · [AI 문항 만들기] 헷갈리는 짝·연습 문항을 만든다(없는 강만, 몇 분)

서버는 앱이 켜져 있는 동안 계속 돈다 — 화면을 바꿔도 끊기지 않게 모듈에 둔다.
"""
from __future__ import annotations

import atexit
import json
import re
import socket
import sys
import threading
import webbrowser
from pathlib import Path

import flet as ft

MINT = "#00a37a"
MINT_BG = "#e3f6ef"
APRI = "#d98324"
ROSE = "#c8452f"
MUTE = "#8b9198"

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DESK_PY = PROJECT_ROOT / "study_desk.py"
PORTS = range(8770, 8800)

# 과목 → {"proc": Popen, "port": int} — 화면을 다시 만들어도 남아 있어야 한다
RUNNING: dict = {}
MAKING: dict = {}          # 과목 → Popen (AI 문항 만드는 중)
STATUS: dict = {}          # 과목 → 지금 화면의 상태 글(진행 표시를 여기에 쓴다)
WATCHING: set = set()      # 앱을 다시 켜기 전에 시작한 만들기를 지켜보는 중인 과목

_NOTE_RE = re.compile(r"^(.+?)\s+(\d{1,2})강\s*[-–—]")


# ---------------------------------------------------------------------------
# 순수 헬퍼
# ---------------------------------------------------------------------------
def note_courses(notes_dir) -> dict:
    """예습노트 폴더 → {과목: 노트가 있는 강 수}."""
    out: dict = {}
    try:
        files = list(Path(notes_dir).glob("*강*.md"))
    except OSError:
        return out
    for p in files:
        m = _NOTE_RE.match(p.stem)
        if m:
            out.setdefault(m.group(1), set()).add(int(m.group(2)))
    return {c: len(v) for c, v in out.items()}


def desk_courses(cfg) -> dict:
    """데스크에 보일 과목 → {과목: (노트가 있는 강 수, 전체 강 수)}.

    노트가 한 편도 없어도 형성평가나 받아 둔 강의록이 있으면 넣는다(알고리즘처럼
    이제 막 시작한 과목). 전체 강 수는 강의 목록(lectures.json)에서 — 모르면 0.
    """
    from study_desk import course_catalog
    notes = note_courses(cfg.summary_dir)
    names = set(notes)
    try:
        snap = json.loads((Path(cfg.base_dir) / "lectures.json").read_text(encoding="utf-8"))
        names |= {str(c.get("name") or "") for c in snap.get("courses") or []}
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    from ui_prefs import keep_course, load_active_courses
    active = load_active_courses()          # 설정의 '지금 듣는 과목'(비우면 모두)
    out = {}
    for course in sorted(n for n in names if n and keep_course(n, active)):
        catalog = course_catalog(cfg, course)
        if not notes.get(course):
            # 노트도 문항도 강의록도 없는 과목(교양 교육 등)은 뺀다
            has_material = any(Path(cfg.downloads_dir).glob(f"{course}_*강.pdf")) or \
                course_summary(cfg, course, 0)["formative"]
            if not has_material:
                continue
        out[course] = (notes.get(course, 0), len(catalog))
    return out


def course_summary(cfg, course: str, n_notes: int, n_total: int = 0) -> dict:
    """과목 한 줄 요약 — 형성평가·기출 문항 수, AI 문항이 있는 강 수, 풀이 기록 수."""
    from quiz_page import default_quiz_paths
    from study_gen import desk_dir

    quiz_dir = Path(default_quiz_paths(cfg)[0])
    formative = exam = 0
    for p in quiz_dir.glob("*.json"):
        if not p.name.startswith(course):
            continue
        try:
            bank = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(bank, dict) or bank.get("course") != course:
            continue
        qs = bank.get("questions") or []
        if bank.get("exam"):
            exam += len(qs)
        else:
            formative += sum(1 for q in qs if q.get("source") == "형성평가")
    desk = desk_dir(cfg, course)
    ai = len(list((desk / "생성").glob("L*.json"))) if (desk / "생성").exists() else 0
    try:
        logs = sum(1 for _ in (desk / "풀이기록.jsonl").open(encoding="utf-8"))
    except OSError:
        logs = 0
    return {"course": course, "notes": n_notes, "total": n_total, "formative": formative,
            "exam": exam, "ai": ai, "logs": logs,
            "built": (desk / "index.html").exists()}


def summary_text(s: dict) -> str:
    total = s.get("total") or 0
    parts = [f"노트 {s['notes']}/{total}강" if total > s["notes"] else f"노트 {s['notes']}강"]
    if s["exam"]:
        parts.append(f"기출 {s['exam']}문항")
    parts.append(f"형성평가 {s['formative']}문항")
    parts.append(f"AI 문항 {s['ai']}강" if s["ai"] else "AI 문항 없음")
    if s["logs"]:
        parts.append(f"풀이 기록 {s['logs']}건")
    return " · ".join(parts)


def gen_log(course: str) -> Path:
    """AI 문항 만들기 진행 기록 파일."""
    return PROJECT_ROOT / "logs" / f"desk_gen_{course}.log"


def last_progress(path) -> str:
    """진행 기록의 마지막 의미 있는 줄(없으면 "")."""
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        t = line.strip()
        if t and not t.startswith(("G:\\", "C:\\")):
            return t[:140]
    return ""


def console_python() -> str:
    """기록을 받으려면 콘솔 파이썬(python.exe) — pythonw 는 출력을 버린다."""
    exe = Path(_python())
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def free_port(used=()) -> int | None:
    for p in PORTS:
        if p in used:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
            except OSError:
                continue
        return p
    return None


def url_of(port: int) -> str:
    return f"http://127.0.0.1:{port}/"


def is_running(course: str) -> bool:
    r = RUNNING.get(course)
    return bool(r) and r["proc"].poll() is None


def _python() -> str:
    return sys.executable or "python"


def open_desk(course: str) -> str:
    """그 과목 데스크를 연다 → 주소. 이미 떠 있으면 브라우저로만 다시 연다."""
    from proc_util import popen_hidden

    if is_running(course):
        url = url_of(RUNNING[course]["port"])
        webbrowser.open(url)
        return url
    port = free_port({r["port"] for r in RUNNING.values()})
    if port is None:
        raise RuntimeError("빈 포트(8770~8799)를 찾지 못했습니다")
    proc = popen_hidden([_python(), str(DESK_PY), "--course", course,
                         "--port", str(port)], cwd=str(PROJECT_ROOT))
    RUNNING[course] = {"proc": proc, "port": port}
    return url_of(port)


def close_desk(course: str) -> None:
    r = RUNNING.pop(course, None)
    if r and r["proc"].poll() is None:
        r["proc"].terminate()


def close_all() -> None:
    # 데스크 서버는 끄지만 AI 문항 만들기는 끝까지 둔다 — 앱을 껐다 켜면 만들던
    # 것이 통째로 사라졌다(13:37 에 누른 알고리즘이 아무것도 남기지 못한 까닭).
    # 다시 켠 앱은 pid 파일로 이어서 지켜본다(gen_pid_alive).
    for c in list(RUNNING):
        close_desk(c)


def gen_pid_file(course: str) -> Path:
    return gen_log(course).with_suffix(".pid")


def pid_alive(pid: int) -> bool:
    """그 프로세스가 아직 도는가(Windows: 종료 코드가 STILL_ACTIVE)."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259
    except Exception:  # noqa: BLE001 - Windows 가 아니면 모른다고 본다
        return False


def gen_pid_alive(course: str) -> int | None:
    """앱을 다시 켜기 전에 시작한 AI 문항 만들기가 아직 돌면 그 pid."""
    try:
        pid = int(gen_pid_file(course).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return pid if pid_alive(pid) else None


atexit.register(close_all)


# ---------------------------------------------------------------------------
# 화면
# ---------------------------------------------------------------------------
def build_desk_view(page=None) -> ft.Control:
    """학습 데스크 화면 — 과목 목록과 [열기]."""
    title = ft.Text("학습 데스크", size=26, weight=ft.FontWeight.BOLD)
    sub = ft.Text("과목을 고르면 개념 카드·헷갈리는 짝·연습·세트·복습이 있는 페이지를 "
                  "브라우저 전체 화면으로 엽니다. 풀이 기록은 볼트의 "
                  "학습데스크/<과목>/풀이기록.md 에 쌓입니다.",
                  size=13, color=MUTE)
    body = ft.Column(spacing=10, expand=True, scroll=ft.ScrollMode.AUTO)

    def _update():
        if page is not None:
            try:
                page.update()
            except Exception:  # noqa: BLE001 - 화면이 닫혔으면 무시
                pass

    def _rows() -> list:
        try:
            from config import load_config
            cfg = load_config()
            courses = desk_courses(cfg)
        except Exception as e:  # noqa: BLE001 - 설정 전
            return [ft.Text(f"설정을 먼저 마쳐 주세요 — {e}", color=ROSE)]
        if not courses:
            return [ft.Text("예습노트나 형성평가·강의록이 있는 과목이 없습니다. 실행 탭에서 "
                            "요약을 먼저 돌려 주세요.", color=MUTE)]
        rows = []
        for course in sorted(courses):
            s = course_summary(cfg, course, *courses[course])
            rows.append(_row(s))
        return rows

    def _row(s: dict) -> ft.Control:
        course = s["course"]
        status = ft.Text("", size=12, color=MINT)
        if is_running(course):
            status.value = f"열려 있음 · {url_of(RUNNING[course]['port'])}"
        if course in MAKING and MAKING[course].poll() is None:
            status.value = "AI 문항을 만드는 중… · " + (last_progress(gen_log(course)) or "시작하는 중…")
            status.color = APRI
        # 화면을 다시 그려도 진행 표시가 새 줄에 이어지게 — 지켜보는 쪽은 이 표를 본다
        STATUS[course] = status
        orphan = None if course in MAKING else gen_pid_alive(course)
        if orphan:
            status.value = "AI 문항을 만드는 중…(앱을 다시 켜기 전에 시작) · " + \
                (last_progress(gen_log(course)) or "")
            status.color = APRI
            if course not in WATCHING:
                WATCHING.add(course)

                def follow():
                    import time
                    while pid_alive(orphan):
                        STATUS[course].value = ("AI 문항을 만드는 중…(앱을 다시 켜기 전에 시작) · "
                                                + (last_progress(gen_log(course)) or ""))
                        _update()
                        time.sleep(3)
                    WATCHING.discard(course)
                    st = STATUS[course]
                    st.value = "끝났습니다 — [열기]로 확인하세요 · " + last_progress(gen_log(course))
                    st.color = MINT
                    _update()
                threading.Thread(target=follow, daemon=True).start()

        def on_open(_):
            try:
                url = open_desk(course)
            except Exception as e:  # noqa: BLE001
                status.value = f"열지 못했습니다 — {e}"
                status.color = ROSE
                _update()
                return
            status.value = (f"여는 중… 처음엔 코드를 돌려 보느라 몇 분 걸릴 수 있습니다 · {url}"
                            if not s["built"] else f"열려 있음 · {url}")
            status.color = MINT
            close_btn.visible = True
            _update()

        def on_close(_):
            close_desk(course)
            status.value = "닫았습니다"
            status.color = MUTE
            close_btn.visible = False
            _update()

        def on_make(_):
            import os
            import subprocess
            import time

            from proc_util import popen_hidden
            if (course in MAKING and MAKING[course].poll() is None) or gen_pid_alive(course):
                return                          # 이미 만드는 중(앱을 다시 켜기 전 것 포함)
            log = gen_log(course)
            log.parent.mkdir(parents=True, exist_ok=True)
            out = log.open("w", encoding="utf-8")
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            proc = popen_hidden([console_python(), "-u", str(DESK_PY), "build", "--gen",
                                 "--course", course], cwd=str(PROJECT_ROOT),
                                stdout=out, stderr=subprocess.STDOUT, env=env)
            MAKING[course] = proc
            try:
                gen_pid_file(course).write_text(str(proc.pid), encoding="utf-8")
            except OSError:
                pass
            started = time.time()
            status.value = "AI 문항을 만드는 중… (노트가 있는 강마다 1~2분, 다른 화면에 가 있어도 계속)"
            status.color = APRI
            make_btn.disabled = True
            log_btn.visible = True
            _update()

            def watch():
                # 진행 기록의 마지막 줄을 몇 초마다 보여 준다 — 멈춘 것인지 도는 것인지 알 수 있게
                while proc.poll() is None:
                    mins = int((time.time() - started) // 60)
                    last = last_progress(log) or "시작하는 중…"
                    STATUS.get(course, status).value = f"AI 문항을 만드는 중… {mins}분째 · {last}"
                    _update()
                    time.sleep(3)
                out.close()
                code = proc.returncode
                last = last_progress(log)
                st = STATUS.get(course, status)
                st.value = (f"다 만들었습니다 — [열기]로 확인하세요 · {last}" if code == 0
                            else f"만들다 멈췄습니다(종료 코드 {code}) · {last}")
                st.color = MINT if code == 0 else ROSE
                make_btn.disabled = False
                _update()
            threading.Thread(target=watch, daemon=True).start()

        def on_log(_):
            import os
            try:
                os.startfile(str(gen_log(course)))      # noqa: S606 - 사용자가 누른 기록 열기
            except OSError:
                pass

        open_btn = ft.FilledButton("열기", icon=ft.Icons.OPEN_IN_BROWSER,
                                   on_click=on_open,
                                   style=ft.ButtonStyle(bgcolor=MINT))
        close_btn = ft.OutlinedButton("닫기", on_click=on_close,
                                      visible=is_running(course))
        make_btn = ft.OutlinedButton(
            "AI 문항 만들기", icon=ft.Icons.AUTO_AWESOME, on_click=on_make,
            tooltip="헷갈리는 짝 대조표와 연습 문항을 만듭니다(아직 없는 강만). "
                    "코드 문항은 실제로 돌려 확인한 것만 남깁니다.",
            disabled=(course in MAKING and MAKING[course].poll() is None) or bool(orphan))
        log_btn = ft.TextButton("진행 기록", icon=ft.Icons.RECEIPT_LONG, on_click=on_log,
                                tooltip="AI 문항 만들기에서 무엇을 하고 있는지(했는지) 기록 파일로 봅니다",
                                visible=gen_log(course).exists())
        return ft.Container(
            padding=ft.Padding(16, 12, 16, 12),
            border_radius=12,
            border=ft.Border.all(1, ft.Colors.with_opacity(.12, ft.Colors.ON_SURFACE)),
            content=ft.Column([
                ft.Row([
                    ft.Column([
                        ft.Text(course, size=16, weight=ft.FontWeight.BOLD),
                        ft.Text(summary_text(s), size=12, color=MUTE),
                    ], spacing=2, expand=True),
                    open_btn, close_btn, make_btn, log_btn,
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                status,
            ], spacing=4))

    def refresh(_=None):
        body.controls = _rows()
        _update()

    body.controls = _rows()
    return ft.Column([
        ft.Row([title, ft.IconButton(ft.Icons.REFRESH, tooltip="새로고침",
                                     on_click=refresh)]),
        sub, ft.Divider(height=8, color=ft.Colors.TRANSPARENT), body,
    ], expand=True, spacing=6)
