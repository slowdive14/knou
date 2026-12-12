"""학습 데스크 — 과목 하나를 브라우저 전체 화면에서 공부하는 페이지를 만들고 띄운다.

재료:
  · 예습노트 → 개념 카드·실습·한눈에 정리·예습 체크리스트 (study_notes)
  · 생성/L??.json → 헷갈리는 짝·검증된 연습 문항 (study_gen)
  · 퀴즈 은행 → 형성평가, 기출(있으면)

만드는 것: 볼트의 학습데스크/<과목>/ 에 index.html·desk.js·desk.css·data.js·img/.
기록: 서버로 열면 같은 폴더의 풀이기록.jsonl 에 쌓인다(Google Drive 로 동기화).
     파일로 바로 열면 그 브라우저에만 저장된다.

실행:
    .venv/Scripts/python.exe study_desk.py --course 오픈소스기반데이터분석        # 만들고 열기
    .venv/Scripts/python.exe study_desk.py --course 오픈소스기반데이터분석 --gen  # AI 문항부터
    .venv/Scripts/python.exe study_desk.py build --course 오픈소스기반데이터분석  # 만들기만
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import study_notes as sn
from study_gen import desk_dir

ASSET_DIR = Path(__file__).resolve().parent / "study_desk"
ASSETS = ("index.html", "desk.js", "desk.css")
LOG_FILE = "풀이기록.jsonl"
CAPTURE_DIR = "_captures"
MAX_POST = 64 * 1024

_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\(\))?|[가-힣]{2,}")
_STOP = {"다음", "것은", "설명", "옳은", "않은", "가장", "적절한", "무엇", "해당",
         "대한", "중에서", "코드", "결과", "사용", "있는", "하는", "데이터"}


def _log(m):
    print(m, flush=True)


# ---------------------------------------------------------------------------
# 순수 로직
# ---------------------------------------------------------------------------
def tokens(text) -> set:
    return {t.lower() for t in _TOKEN_RE.findall(str(text or ""))
            if t not in _STOP}


def link_concept(text: str, cards: list, min_score: int = 2) -> str:
    """문항 글과 가장 많이 겹치는 개념 카드 id(겹침이 적으면 "")."""
    want = tokens(text)
    best, best_score = "", 0
    for c in cards:
        have = tokens(c["name"]) | tokens(c.get("define"))
        score = sum(2 if re.match(r"[a-z_]", t) else 1 for t in want & have)
        if score > best_score:
            best, best_score = c["id"], score
    return best if best_score >= min_score else ""


def clean_stem(text) -> str:
    """형성평가 발문 앞의 'Q1 1.' 같은 번호를 걷어 낸다."""
    return re.sub(r"^\s*Q\d+\s*\d+\.\s*", "", str(text or "")).strip()


def from_bank(q: dict, lec: int, src: str, cards: list, n: int) -> dict:
    """퀴즈 은행 문항 → 데스크 문항."""
    opts = [str(o.get("text") or "") for o in q.get("options") or []][:4]
    stem = clean_stem(q.get("question"))
    code = str(q.get("code") or "")
    ai = str(q.get("answer_by") or "") == "AI"
    exam = src == "기출"
    out = {
        "id": f"E-{q.get('qid')}" if exam else f"F{lec:02d}-{n:02d}",
        "lec": lec, "src": src,
        "kind": "code" if code.strip() else "concept", "ctype": "",
        "concept_id": link_concept(" ".join([stem, code] + opts), cards),
        "stem": stem, "code": code,
        "intro": str(q.get("intro") or ""),
        "intro_img": str(q.get("intro_image") or ""),
        "sheet_img": str(q.get("sheet_image") or "")
                     if str(q.get("trust") or "") == "image" else "",
        "options": opts, "answer": int(q.get("answer_no") or 0),
        "why": str(q.get("explanation") or ""), "notes": [],
        "verified": "AI 풀이 답(공식 정답 아님)" if ai else
                    ("학교 정답표" if exam else "학교 정답"),
    }
    return out


def lecture_view(note: dict, gen: dict) -> dict:
    groups = []
    for g in note.get("groups") or []:
        groups.append({"name": g["name"], "practice": bool(g.get("practice")),
                       "explain": bool(g.get("explain")),
                       "items": [{k: it.get(k) for k in (
                           "id", "name", "ts", "img", "define", "why",
                           "analogy", "confuse", "code", "text")}
                           for it in g["items"]]})
    return {"lec": note["lec"], "title": note.get("title") or "",
            "summary": note.get("summary") or [],
            "checklist": note.get("checklist") or [],
            "groups": groups, "pairs": (gen or {}).get("pairs") or []}


# ---------------------------------------------------------------------------
# 만들기
# ---------------------------------------------------------------------------
def collect(cfg, course: str) -> dict:
    """과목의 데스크 데이터(dict)."""
    from quiz_page import default_quiz_paths
    from quizbank import bank_path, load_bank

    notes = sn.load_course_notes(Path(cfg.summary_dir), course)
    gen_dir = desk_dir(cfg, course) / "생성"
    lectures, questions = [], []
    for note in notes:
        lec = note["lec"]
        gen = {}
        gp = gen_dir / f"L{lec:02d}.json"
        if gp.exists():
            try:
                gen = json.loads(gp.read_text(encoding="utf-8"))
            except ValueError:
                gen = {}
        lectures.append(lecture_view(note, gen))
        cards = [c for g in note["groups"] for c in g["items"]]
        bank = load_bank(bank_path(cfg, course, lec))
        n = 0
        for q in bank.get("questions") or []:
            if q.get("source") != "형성평가" or len(q.get("options") or []) < 2:
                continue
            n += 1
            questions.append(from_bank(q, lec, "형성평가", cards, n))
        for q in gen.get("questions") or []:
            q = dict(q)
            q["src"] = "AI 문제"
            q.setdefault("intro", "")
            q.setdefault("intro_img", "")
            q.setdefault("sheet_img", "")
            questions.append(q)
    # 기출(있는 과목만)
    quiz_dir = Path(default_quiz_paths(cfg)[0])
    all_cards = [c for n in notes for g in n["groups"] for c in g["items"]]
    for p in sorted(quiz_dir.glob("*.json")):
        try:
            bank = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(bank, dict) or not bank.get("exam") \
                or bank.get("course") != course:
            continue
        for q in bank.get("questions") or []:
            lec = int(q.get("lecture") or 0)
            cards = [c for c in all_cards if c["id"].startswith(f"L{lec:02d}-")]
            item = from_bank(q, lec, "기출", cards or all_cards, 0)
            item["exam"] = str(bank.get("name") or "")
            questions.append(item)
    return {"course": course, "built": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "lectures": lectures, "questions": questions}


def _copy(src: Path, dest: Path) -> bool:
    if not src.exists():
        return False
    if dest.exists() and dest.stat().st_size == src.stat().st_size:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return True


def build(course: str, on_event=None) -> Path:
    """데스크 폴더를 만든다 → 폴더 경로."""
    from config import load_config
    from quiz_page import default_quiz_paths

    log = on_event or _log
    cfg = load_config()
    out = desk_dir(cfg, course)
    out.mkdir(parents=True, exist_ok=True)
    data = collect(cfg, course)
    # 그림 — 슬라이드 캡처와 지문·원본 그림을 img/ 로
    caps = Path(cfg.summary_dir) / CAPTURE_DIR
    quiz_img = Path(default_quiz_paths(cfg)[0]) / "지문"
    missing = 0
    for lec in data["lectures"]:
        for g in lec["groups"]:
            for it in g["items"]:
                if it.get("img") and not _copy(caps / it["img"],
                                               out / "img" / it["img"]):
                    it["img"] = ""
                    missing += 1
    for q in data["questions"]:
        for key in ("intro_img", "sheet_img"):
            name = q.get(key)
            if name and not _copy(quiz_img / name, out / "img" / name):
                q[key] = ""
                missing += 1
    (out / "data.js").write_text(
        "window.DESK = " + json.dumps(data, ensure_ascii=False) + ";\n",
        encoding="utf-8")
    for name in ASSETS:
        shutil.copy2(ASSET_DIR / name, out / name)
    n_cards = sum(len(g["items"]) for lec in data["lectures"]
                  for g in lec["groups"])
    by_src: dict = {}
    for q in data["questions"]:
        by_src[q["src"]] = by_src.get(q["src"], 0) + 1
    log(f"■ {course} 학습 데스크: 강 {len(data['lectures'])}개 · 카드 {n_cards}개 · "
        + " · ".join(f"{k} {v}개" for k, v in by_src.items())
        + (f" · 못 찾은 그림 {missing}개" if missing else ""))
    log(f"   {out / 'index.html'}")
    return out


# ---------------------------------------------------------------------------
# 서버 — 기록을 볼트에 남긴다
# ---------------------------------------------------------------------------
def read_events(path: Path) -> list:
    out = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict):
            out.append(ev)
    return out


def append_events(path: Path, events: list) -> int:
    good = [e for e in events if isinstance(e, dict) and e.get("t")]
    if not good:
        return 0
    with path.open("a", encoding="utf-8") as f:
        for e in good:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return len(good)


def make_handler(root: Path):
    from http.server import SimpleHTTPRequestHandler

    log_path = root / LOG_FILE

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(root), **k)

        def log_message(self, fmt, *args):     # 콘솔을 조용히
            return

        def _json(self, code: int, obj) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.split("?")[0] == "/api/events":
                return self._json(200, read_events(log_path))
            return super().do_GET()

        def do_POST(self):
            if self.path.split("?")[0] != "/api/events":
                return self._json(404, {"error": "없는 주소"})
            # JSON 만 받는다 — 다른 사이트가 보내는 단순 요청을 막는다
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._json(415, {"error": "JSON 만 받습니다"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_POST:
                return self._json(413, {"error": "크기가 맞지 않습니다"})
            try:
                got = json.loads(self.rfile.read(n).decode("utf-8"))
            except ValueError:
                return self._json(400, {"error": "JSON 이 아닙니다"})
            events = got if isinstance(got, list) else [got]
            return self._json(200, {"saved": append_events(log_path, events)})

        def end_headers(self):
            if self.path.endswith((".js", ".css", ".html")) or self.path == "/":
                self.send_header("Cache-Control", "no-cache")
            super().end_headers()

    return Handler


def serve(course: str, port: int = 0, open_browser: bool = True) -> None:
    import webbrowser
    from http.server import ThreadingHTTPServer

    from config import load_config

    root = desk_dir(load_config(), course)
    if not (root / "index.html").exists():
        build(course)
    srv = None
    for p in ([port] if port else range(8770, 8800)):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), make_handler(root))
            break
        except OSError:
            continue
    if srv is None:
        _log("■ 빈 포트를 찾지 못했습니다.")
        return
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    _log(f"■ 학습 데스크: {url}")
    _log("   이 창을 닫거나 [중지]를 누르면 꺼집니다. 기록은 "
         f"{root / LOG_FILE} 에 쌓입니다.")
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="학습 데스크 만들기·열기")
    ap.add_argument("action", nargs="?", default="open",
                    choices=("gen", "build", "open", "serve"),
                    help="기본 open: 만들고 브라우저로 연다")
    ap.add_argument("--course", required=True)
    ap.add_argument("--gen", action="store_true",
                    help="먼저 AI 로 헷갈리는 짝·문항을 만든다(없는 강만)")
    ap.add_argument("--lec", action="append", type=int,
                    help="gen: 이 강만(여러 번 줄 수 있다)")
    ap.add_argument("--force", action="store_true", help="gen: 있어도 다시 만든다")
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args(argv)
    if a.action == "gen" or a.gen:
        import study_gen as sg
        sg.generate_course(a.course, a.lec, force=a.force)
    if a.action == "serve":
        serve(a.course, a.port, open_browser=False)
        return 0
    build(a.course)
    if a.action == "open":
        serve(a.course, a.port, open_browser=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
