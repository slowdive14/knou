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
RUN_CACHE = "실행캐시.json"   # 코드를 돌린 결과(같은 코드는 다시 돌리지 않는다)
RUN_WORKERS = 4               # 강 여러 개를 함께 돌린다(한 강 안은 차례대로)
RUN_TIMEOUT = 60
RUN_VERSION = "2"     # 실행 방식이 바뀌면 올린다 — 캐시를 새로 만든다(2: 한글 출력 UTF-8)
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


FIXED_BY = "직접"               # 은행의 answer_by — 사용자가 데스크에서 고친 답
FIXED_LABEL = "직접 고친 답"


def clean_stem(text) -> str:
    """형성평가 발문 앞의 'Q1 1.' 같은 번호를 걷어 낸다."""
    return re.sub(r"^\s*Q\d+\s*(?:\d+\.\s*)?", "", str(text or "")).strip()


def from_bank(q: dict, lec: int, src: str, cards: list, n: int,
              bank_file: str = "") -> dict:
    """퀴즈 은행 문항 → 데스크 문항. bank_file·bank_qid 는 정답을 고칠 때 은행을 찾는 데 쓴다."""
    opts = [str(o.get("text") or "") for o in q.get("options") or []][:4]
    stem = clean_stem(q.get("question"))
    code = str(q.get("code") or "")
    by = str(q.get("answer_by") or "")
    ai = by == "AI"
    exam = src == "기출"
    out = {
        "id": f"E-{q.get('qid')}" if exam else f"F{lec:02d}-{n:02d}",
        "lec": lec, "src": src,
        "kind": "code" if code.strip() else "concept", "ctype": "",
        "concept_id": link_concept(" ".join([stem, code] + opts), cards),
        "stem": stem, "code": code,
        "intro": str(q.get("intro") or ""),
        "intro_img": str(q.get("intro_image") or ""),
        # 기출은 원본 시험지 조각이 있으면 늘 그것으로 낸다(옮겨 적은 글은 검색·연결용).
        # 형성평가는 원본 그림으로 내기로 한 문항만.
        "sheet_img": str(q.get("sheet_image") or "")
                     if exam or str(q.get("trust") or "") == "image" else "",
        "options": opts, "answer": int(q.get("answer_no") or 0),
        "why": str(q.get("explanation") or ""), "notes": [],
        # 보기가 그림인 문항 — 보기마다 그림 파일(없으면 빈 칸)
        "opt_imgs": [str(o.get("image") or "") for o in q.get("options") or []][:4],
        "verified": "AI 풀이 답(공식 정답 아님)" if ai else
                    FIXED_LABEL if by == FIXED_BY else
                    ("학교 정답표" if exam else "학교 정답"),
        "bank": bank_file, "bank_qid": str(q.get("qid") or ""),
    }
    if not any(out["opt_imgs"]):
        del out["opt_imgs"]
    many = [int(n) for n in q.get("answer_nos") or []]
    if len(many) > 1:
        out["answers"] = many                 # 복수 정답 — 어느 것을 골라도 맞다
    if q.get("off_scope"):
        out["off"] = str(q["off_scope"])      # 지금 강의에 없는 주제 — 강별 연습에서 뺀다
    return out


def exam_label(bank: dict) -> str:
    """'2019학년도 2학기 기말시험' → '2019-2 기말'."""
    ex = bank.get("exam") or {}
    kind = str(ex.get("kind") or bank.get("name") or "")
    kind = kind.replace("시험", "").replace("출석수업대체", "출석대체").strip()
    if ex.get("year") and ex.get("term"):
        return f"{ex['year']}-{ex['term']} {kind}".strip()
    return str(bank.get("name") or "")


def sheet_no(q: dict) -> int:
    """시험지의 문항 번호(qid '2019-2-50' → 50)."""
    m = re.search(r"(\d{1,3})\s*$", str(q.get("qid") or ""))
    return int(m.group(1)) if m else 0


def lecture_view(note: dict, gen: dict) -> dict:
    from open_target import obsidian_heading_uri, obsidian_uri

    path = note.get("path") or ""
    groups = []
    for g in note.get("groups") or []:
        items = []
        for it in g["items"]:
            item = {k: it.get(k) for k in (
                "id", "name", "ts", "img", "define", "why", "analogy",
                "confuse", "code", "text")}
            # 카드마다 노트의 그 소제목으로 바로 가는 링크
            own = it.get("path") or path      # 영상이 둘인 강은 카드마다 노트가 다르다
            item["uri"] = obsidian_heading_uri(own, it["name"]) if own else ""
            items.append(item)
        groups.append({"name": g["name"], "practice": bool(g.get("practice")),
                       "explain": bool(g.get("explain")), "items": items})
    return {"lec": note["lec"], "title": note.get("title") or "",
            "note_uri": obsidian_uri(path) if path else "",
            "summary": note.get("summary") or [],
            "checklist": note.get("checklist") or [],
            "groups": groups, "pairs": (gen or {}).get("pairs") or []}


# ---------------------------------------------------------------------------
# 코드 실행 — 만들 때 미리 돌려 결과·그림을 담는다
# ---------------------------------------------------------------------------
def why_not_run(err: str) -> str:
    """실행 실패 → 사람에게 보일 까닭 한 줄."""
    e = str(err or "")
    if "허용하지 않은" in e:
        return "파일·인터넷을 다루는 코드라 여기서는 돌리지 않습니다"
    if "FileNotFoundError" in e or "No such file" in e:
        return "강의 데이터 파일이 있어야 돌아갑니다"
    if "ModuleNotFoundError" in e:
        m = re.search(r"No module named '([^']+)'", e)
        return f"{m.group(1) if m else '라이브러리'} 가 설치되어 있지 않아 돌리지 못했습니다"
    if "NameError" in e:
        return "앞 실습에서 만든 데이터가 있어야 돌아갑니다"
    if "끝나지 않았습니다" in e:
        return "실행이 너무 오래 걸려 멈췄습니다"
    if "SyntaxError" in e or "문법 오류" in e:
        return "코드 조각이라 그대로는 실행되지 않습니다"
    return "여기서는 실행하지 못했습니다"


def _key(*parts) -> str:
    import hashlib
    return hashlib.sha1("\x00".join(parts).encode("utf-8")).hexdigest()[:16]


DATA_DIR = "data"     # 강의 데이터 파일(강의 저장소에서 받은 것) — 하위 폴더 포함


def data_files(out: Path) -> list:
    """데스크 폴더의 data/ 아래 파일들(이름이 같으면 하나만)."""
    seen, files = set(), []
    root = out / DATA_DIR
    if not root.exists():
        return files
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.name not in seen and f.name != "desktop.ini":
            seen.add(f.name)
            files.append(f)
    return files


def _run_cached(cache: dict, img_dir: Path, code: str, prefix: str = "",
                data=(), allow_open: bool = False) -> dict:
    import study_runner as sr

    # 데이터 파일이 바뀌면 다시 돌린다(이름·크기를 열쇠에 넣는다)
    sig = "|".join(f"{Path(f).name}:{Path(f).stat().st_size}" for f in data)
    key = _key(RUN_VERSION, prefix, code, sig, "open" if allow_open else "")
    if key in cache:
        return cache[key]
    figs = sr.uses_plot(prefix + code)
    r = sr.run_code(code, timeout=RUN_TIMEOUT, prefix=prefix, figs=figs,
                    data_files=data, allow_open=allow_open)
    names = []
    for i, png in enumerate(r.get("figs") or [], start=1):
        name = f"run/{key}-{i}.png"
        (img_dir / "run").mkdir(parents=True, exist_ok=True)
        (img_dir / name).write_bytes(png)
        names.append(name)
    got = {"ok": bool(r["ok"]), "out": (r["out"] or "")[-4000:], "figs": names,
           "why": "" if r["ok"] else why_not_run(r["err"])}
    cache[key] = got
    return got


SECOND_TRIES = 3      # 두 번째 바퀴에서 앞에 붙여 볼 실습 수


def names_set(code: str) -> set:
    """코드가 만드는(대입하는) 이름들."""
    import ast
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return set()
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            out.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            out.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            out |= {(a.asname or a.name).split(".")[0] for a in node.names}
    return out


def names_used(code: str) -> set:
    """코드가 읽는 이름들."""
    import ast
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return set()
    return {n.id for n in ast.walk(tree)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def run_lecture(lec: dict, cache: dict, img_dir: Path, data=()) -> int:
    """강 하나의 코드를 노트북처럼 차례로 돌린다 → 돌아간 블록 수.

    혼자 돌려 보고, 안 되면 앞에서 돌아간 코드를 먼저 돌린 뒤 다시 돌린다.
    card["code"] 는 {"src", "ok", "out", "figs", "why"} 목록이 된다.
    """
    import study_runner as sr

    done: list = []          # 지금까지 돌아간 코드(실행용)
    n = 0
    for g in lec["groups"]:
        for it in g["items"]:
            blocks = []
            for src in it.get("code") or []:
                src = src["src"] if isinstance(src, dict) else src
                code = sr.exec_source(src)
                r = _run_cached(cache, img_dir, code, data=data, allow_open=True)
                if not r["ok"] and done:
                    # 앞 칸이 만든 것을 쓰는 조각 — 앞에서 돌아간 코드를 먼저 돌린다
                    r2 = _run_cached(cache, img_dir, code, "\n".join(done),
                                     data=data, allow_open=True)
                    if r2["ok"] or r["why"].startswith("앞 실습"):
                        r = r2
                if r["ok"]:
                    done.append(code)
                    n += 1
                blocks.append(dict(r, src=src, _code=code))
            it["code"] = blocks
    # 두 번째 바퀴: 개념 카드의 예시 코드(df['점수'] …)는 그 df 를 만드는 실습보다
    # 노트 앞쪽에 있다. 이 조각이 쓰는 변수를 만드는 실습(가까운 것부터)을 골라
    # 앞에 붙여 본다. 전부 이어 붙이면 뒤쪽 실습이 df 를 다른 표로 덮어쓴다.
    flat = [b for g in lec["groups"] for it in g["items"] for b in it["code"]]
    good = [(i, b["_code"]) for i, b in enumerate(flat) if b["ok"]]
    for i, b in enumerate(flat):
        code = b["_code"]
        if b["ok"] or not b["why"].startswith("앞 실습") or not good:
            continue
        need = names_used(code) - names_set(code)
        cands = sorted((abs(j - i), c) for j, c in good
                       if j != i and need & names_set(c))
        for _dist, pre in cands[:SECOND_TRIES]:
            r = _run_cached(cache, img_dir, code, pre, data=data, allow_open=True)
            if r["ok"]:
                b.update(r)
                n += 1
                break
    for b in flat:
        b.pop("_code", None)
    return n


def run_all(data: dict, out: Path, on_event=None) -> None:
    """강마다 코드를 돌리고, 코드 문항도 돌려 결과를 담는다(캐시를 쓴다)."""
    from concurrent.futures import ThreadPoolExecutor

    import study_runner as sr

    log = on_event or _log
    if sr.data_python() is None:
        log("   (pandas 가 있는 파이썬이 없어 코드 실행 결과는 넣지 않습니다)")
        return
    cache_path = out / RUN_CACHE
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    before = len(cache)
    img_dir = out / "img"
    if before == 0:
        log("   코드를 처음 돌려 봅니다 — 몇 분 걸립니다(다음부터는 바로 됩니다)")
    files = data_files(out)
    with ThreadPoolExecutor(max_workers=RUN_WORKERS) as ex:
        counts = list(ex.map(lambda lec: run_lecture(lec, cache, img_dir, files),
                             data["lectures"]))
    for q in data["questions"]:
        code = sr.exec_source(q.get("code") or "")
        if code.strip() and "㉠" not in code:
            q["run"] = _run_cached(cache, img_dir, code)
    try:
        cache_path.write_text(json.dumps(cache, ensure_ascii=False),
                              encoding="utf-8")
    except OSError:
        pass
    total = sum(len(it.get("code") or []) for lec in data["lectures"]
                for g in lec["groups"] for it in g["items"])
    log(f"   코드 {total}개 중 {sum(counts)}개를 돌려 결과를 담았습니다"
        f"(새로 돌린 것 {len(cache) - before}개)")


# ---------------------------------------------------------------------------
# 만들기
# ---------------------------------------------------------------------------
EXAM_NOTES = "기출해설.json"    # 기출 보기별 해설(생성/ 폴더) — 원본 그림을 보고 쓴 것


def load_exam_notes(gen_dir: Path) -> dict:
    """생성/기출해설.json → {qid: {"why", "notes", "concept", "flag"?}}."""
    try:
        got = json.loads((Path(gen_dir) / EXAM_NOTES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    items = got.get("items") if isinstance(got, dict) else None
    return items if isinstance(items, dict) else {}


def add_exam_note(item: dict, note, card_ids: set) -> None:
    """기출 문항에 해설·보기별 판단·개념을 붙인다(정답은 학교 정답표 그대로)."""
    if not isinstance(note, dict) or not note.get("why"):
        return
    item["why"] = str(note["why"])
    notes = [str(n or "") for n in (note.get("notes") or [])][:4]
    item["notes"] = notes + [""] * (4 - len(notes))
    if note.get("concept") in card_ids:
        item["concept_id"] = note["concept"]
    elif note.get("concept") == "":
        item["concept_id"] = ""        # 맞는 개념이 노트에 없다 — 비슷한 말로 이은 것을 끊는다
    item["verified"] = "학교 정답표 · 해설은 원본 시험지를 보고 작성"
    if note.get("flag"):
        # 화면이 '정답표 확인 필요' 제목을 달므로 같은 머리말은 뗀다
        item["flag"] = re.sub(r"^정답표 확인 필요\s*[—–-]\s*", "", str(note["flag"]))


def course_catalog(cfg, course: str) -> dict:
    """그 과목의 강 {번호: 강 이름} — 노트가 없는 강도 데스크에 넣으려고.

    강의 목록(lectures.json, 이수·요약을 돌리면 갱신)을 먼저 보고, 없으면 퀴즈 은행
    이름·받아 둔 강의록 파일에서 번호라도 찾는다.
    """
    out: dict = {}
    base = Path(getattr(cfg, "base_dir", "") or ".")
    try:
        snap = json.loads((base / "lectures.json").read_text(encoding="utf-8"))
        for c in snap.get("courses") or []:
            if c.get("name") == course:
                for lec in c.get("lectures") or []:
                    if int(lec.get("seq") or 0) > 0:
                        out[int(lec["seq"])] = str(lec.get("name") or "")
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        from quiz_page import default_quiz_paths
        for p in Path(default_quiz_paths(cfg)[0]).glob(f"{course}_*강.json"):
            m = re.fullmatch(re.escape(course) + r"_(\d+)강", p.stem)
            if m:
                try:
                    name = str(json.loads(p.read_text(encoding="utf-8")).get("name") or "")
                except (OSError, ValueError, AttributeError):
                    name = ""
                out.setdefault(int(m.group(1)), name)
                if name and not out[int(m.group(1))]:
                    out[int(m.group(1))] = name
    except Exception:  # noqa: BLE001 - 목록이 없어도 노트 있는 강은 나온다
        pass
    try:
        for p in Path(getattr(cfg, "downloads_dir", "") or "").glob(f"{course}_*강.pdf"):
            m = re.fullmatch(re.escape(course) + r"_(\d+)강", p.stem)
            if m:
                out.setdefault(int(m.group(1)), "")
    except (OSError, TypeError):
        pass
    return out


def empty_lecture(lec: int, title: str) -> dict:
    """노트가 아직 없는 강 — 데스크에 회색으로 두고 '노트 만들기' 를 띄운다."""
    return {"lec": lec, "title": title, "no_note": True, "note_uri": "",
            "summary": [], "checklist": [], "groups": [], "pairs": []}


def collect(cfg, course: str) -> dict:
    """과목의 데스크 데이터(dict). 노트가 없는 강도 넣는다(형성평가는 풀 수 있다)."""
    from quiz_page import default_quiz_paths
    from quizbank import (bank_path, correct_nos, load_bank, normalize_question,
                          options_missing)

    notes = sn.load_course_notes(Path(cfg.summary_dir), course)
    left_out: list = []
    gen_dir = desk_dir(cfg, course) / "생성"
    lectures, questions = [], []
    by_lec = {n["lec"]: n for n in notes}
    catalog = course_catalog(cfg, course)
    for lec in sorted(set(by_lec) | set(catalog)):
        note = by_lec.get(lec)
        if note is None:
            lectures.append(empty_lecture(lec, catalog.get(lec) or ""))
            note = {"lec": lec, "groups": []}
        gen = {}
        gp = gen_dir / f"L{lec:02d}.json"
        if gp.exists():
            try:
                gen = json.loads(gp.read_text(encoding="utf-8"))
            except ValueError:
                gen = {}
        if lec in by_lec:
            lectures.append(lecture_view(note, gen))
        cards = [c for g in note["groups"] for c in g["items"]]
        bank = load_bank(bank_path(cfg, course, lec))
        n = 0
        for q in bank.get("questions") or []:
            if q.get("source") != "형성평가" or len(q.get("options") or []) < 2:
                continue
            q = normalize_question(q)            # O/X 문항의 빈 보기를 O·X 로
            # 번호(F07-03)는 뺀 문항까지 세어 매긴다 — 풀이 기록이 번호로 이어져 있어
            # 한 문항을 빼면 뒤 문항 기록이 엉뚱한 문항에 붙는다
            n += 1
            if options_missing(q) or (q.get("answer_no") is None and not correct_nos(q)):
                # 보기가 그림인데 그림을 못 받아 왔거나 정답을 모르는 문항 — 풀 수 없다
                left_out.append(f"{lec}강 {clean_stem(q.get('question'))[:30]}")
                continue
            questions.append(from_bank(q, lec, "형성평가", cards, n,
                                       bank_path(cfg, course, lec).name))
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
    card_ids = {c["id"] for c in all_cards}
    explained = load_exam_notes(gen_dir)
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
            item = from_bank(q, lec, "기출", cards or all_cards, 0, p.name)
            item["exam"] = exam_label(bank)
            item["no"] = sheet_no(q)
            add_exam_note(item, explained.get(str(q.get("qid"))), card_ids)
            questions.append(item)
    return {"course": course, "built": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "lectures": lectures, "questions": questions, "left_out": left_out}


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
        for i, name in enumerate(q.get("opt_imgs") or []):
            if name and not _copy(quiz_img / name, out / "img" / name):
                q["opt_imgs"][i] = ""
                missing += 1
    for item in data.get("left_out") or []:
        log(f"   풀 수 없어 뺀 형성평가: {item} — 보기가 그림이면 '형성평가 모으기'를 "
            "다시 돌리면 그림을 받아 옵니다")
    run_all(data, out, on_event=log)
    import study_explain as se
    n_exp = se.attach(data, out)
    if n_exp:
        log(f"   한 줄씩 풀이가 있는 코드 {n_exp}개")
    (out / "data.js").write_text(
        "window.DESK = " + json.dumps(data, ensure_ascii=False) + ";\n",
        encoding="utf-8")
    for name in ASSETS:
        shutil.copy2(ASSET_DIR / name, out / name)
    # 수식 렌더러(KaTeX) — 인터넷 없이 그리도록 데스크 옆에 둔다
    if (ASSET_DIR / "katex").is_dir():
        shutil.copytree(ASSET_DIR / "katex", out / "katex", dirs_exist_ok=True)
    n_cards = sum(len(g["items"]) for lec in data["lectures"]
                  for g in lec["groups"])
    by_src: dict = {}
    for q in data["questions"]:
        by_src[q["src"]] = by_src.get(q["src"], 0) + 1
    no_note = sum(1 for lec in data["lectures"] if lec.get("no_note"))
    parts = [f"강 {len(data['lectures'])}개"
             + (f"(노트 없는 강 {no_note}개)" if no_note else ""), f"카드 {n_cards}개"]
    parts += [f"{k} {v}개" for k, v in by_src.items()]
    if missing:
        parts.append(f"못 찾은 그림 {missing}개")
    log(f"■ {course} 학습 데스크: " + " · ".join(parts))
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


LOG_NOTE = "풀이기록.md"     # 옵시디언에서 보이는 기록(.jsonl 은 목록에 안 보인다)
LEVELS = ("모름", "헷갈림", "앎")
CIRCLED = "①②③④"


def load_desk_data(root: Path) -> dict:
    """data.js → dict(없거나 깨졌으면 빈 dict)."""
    try:
        text = (root / "data.js").read_text(encoding="utf-8")
        return json.loads(text[text.index("{"):text.rstrip().rstrip(";").rindex("}") + 1])
    except (OSError, ValueError):
        return {}


def _pct(a: int, b: int) -> str:
    return f"{round(a * 100 / b)}%" if b else "–"


def fixable(q: dict) -> bool:
    """사용자가 정답을 고칠 수 있는 문항인가 — AI 가 정한 답이거나 이미 고친 답."""
    v = str((q or {}).get("verified") or "")
    return (q or {}).get("src") == "AI 문제" or v.startswith(("AI 풀이", FIXED_LABEL))


def apply_fixes(data: dict, events: list) -> list:
    """'fix' 기록(직접 고친 정답)대로 풀이 기록을 다시 채점한 새 목록(원본은 그대로)."""
    qs = {q["id"]: q for q in data.get("questions") or []}
    fixes = {}
    for e in events:
        q = qs.get(e.get("qid"))
        if e.get("t") != "fix" or not q or not fixable(q):
            continue
        try:
            ans = int(e.get("answer") or 0)
        except (TypeError, ValueError):
            continue
        if 1 <= ans <= len(q.get("options") or []):
            fixes[e["qid"]] = ans
    if not fixes:
        return events
    out = []
    for e in events:
        if e.get("t") == "attempt" and e.get("qid") in fixes:
            ans = fixes[e["qid"]]
            e = dict(e, answer=ans, correct=int(e.get("chosen") or 0) == ans)
        out.append(e)
    return out


def fix_bank(quiz_dir, bank_file: str, qid: str, answer: int) -> bool:
    """퀴즈 은행 파일의 그 문항 정답을 고친다(answer_by='직접'). 못 하면 False.

    은행 이름은 데스크 데이터에 적힌 것만 쓰고, 경로가 섞인 이름은 받지 않는다.
    """
    name = str(bank_file or "")
    if not quiz_dir or not name or Path(name).name != name or not name.endswith(".json"):
        return False
    path = Path(quiz_dir) / name
    try:
        bank = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    for q in bank.get("questions") or [] if isinstance(bank, dict) else []:
        if str(q.get("qid")) != str(qid):
            continue
        if q.get("answer_by") not in ("AI", FIXED_BY) or \
                not 1 <= int(answer) <= len(q.get("options") or []):
            return False             # 학교 정답은 고치지 않는다
        q["answer_no"] = int(answer)
        q["answer_by"] = FIXED_BY
        q.pop("answer_nos", None)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(bank, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
        return True
    return False


def log_note(data: dict, events: list) -> str:
    """풀이 기록 → 옵시디언 노트(마크다운)."""
    events = apply_fixes(data, events)
    qs = {q["id"]: q for q in data.get("questions") or []}
    cards = {c["id"]: dict(c, lec=lec["lec"]) for lec in data.get("lectures") or []
             for g in lec["groups"] for c in g["items"]}
    titles = {lec["lec"]: lec["title"] for lec in data.get("lectures") or []}
    att = [e for e in events if e.get("t") == "attempt"]
    ok = sum(1 for a in att if a.get("correct"))
    unsure = [a for a in att if a.get("unsure")]
    code = [a for a in att if a.get("kind") == "code"]
    con = [a for a in att if a.get("kind") != "code"]
    course = data.get("course") or ""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    out = ["---", f"과목: {course}", "유형: 풀이기록", f"갱신: {now}", "---", "",
           f"# {course} 풀이 기록", "",
           "> 학습 데스크에서 풀 때마다 저절로 고쳐 쓰는 노트입니다. 원본 기록은 같은 폴더의 풀이기록.jsonl.",
           "",
           f"- 푼 횟수 **{len(att)}** · 정답률 **{_pct(ok, len(att))}**"
           f" (개념 {_pct(sum(a.get('correct', False) for a in con), len(con))}"
           f" · 코드 {_pct(sum(a.get('correct', False) for a in code), len(code))})",
           f"- ? 표시 {len(unsure)}문항 중 맞힌 것 {sum(1 for a in unsure if a.get('correct'))}",
           ""]
    # 강별
    by_lec: dict = {}
    for a in att:
        by_lec.setdefault(a.get("lec"), []).append(a)
    if by_lec:
        out += ["## 강별", "", "| 강 | 푼 횟수 | 정답률 | 개념 | 코드 |", "|---|---|---|---|---|"]
        for lec in sorted(k for k in by_lec if k is not None):
            a = by_lec[lec]
            c = [x for x in a if x.get("kind") == "code"]
            n = [x for x in a if x.get("kind") != "code"]
            out.append(f"| {lec}강 {titles.get(lec, '')} | {len(a)} | "
                       f"{_pct(sum(x.get('correct', False) for x in a), len(a))} | "
                       f"{_pct(sum(x.get('correct', False) for x in n), len(n))} | "
                       f"{_pct(sum(x.get('correct', False) for x in c), len(c))} |")
        out.append("")
    # 틀린 문제와 헷갈린 문제(문항마다 가장 최근 풀이)
    last: dict = {}
    for a in att:
        last[a.get("qid")] = a
    def item(a):
        q = qs.get(a.get("qid")) or {}
        opts = q.get("options") or []
        def opt(n):
            return f"{CIRCLED[n - 1]} {opts[n - 1]}" if 1 <= n <= len(opts) else str(n)
        lines = [f"### {a.get('lec')}강 · {q.get('src', '')} · {a.get('date', '')}"
                 + (" · ?" if a.get("unsure") else ""), "",
                 str(q.get("stem") or a.get("qid")), ""]
        if q.get("code"):
            lines += ["```python", q["code"], "```", ""]
        lines.append(f"- 고른 답: {opt(int(a.get('chosen') or 0))}")
        lines.append(f"- 정답: {opt(int(a.get('answer') or 0))}")
        notes = q.get("notes") or []
        ch = int(a.get("chosen") or 0)
        if not a.get("correct") and 1 <= ch <= len(notes) and notes[ch - 1]:
            lines.append(f"- 고른 보기는: {notes[ch - 1]}")
        if q.get("why"):
            lines.append(f"- 해설: {q['why']}")
        card = cards.get(a.get("concept"))
        if card:
            lines.append(f"- 개념: {card['lec']}강 {card['name']}")
        return lines + [""]
    wrong = [a for a in last.values() if not a.get("correct")]
    shaky = [a for a in last.values() if a.get("correct") and a.get("unsure")]
    out += [f"## 지금 틀린 상태인 문제 ({len(wrong)})", ""]
    for a in sorted(wrong, key=lambda x: -(x.get("at") or 0)):
        out += item(a)
    if shaky:
        out += [f"## 맞혔지만 헷갈린 문제 ({len(shaky)})", ""]
        for a in sorted(shaky, key=lambda x: -(x.get("at") or 0)):
            out += item(a)
    # 개념 상태(가장 최근 표시나 풀이)
    state: dict = {}
    for e in sorted(events, key=lambda x: x.get("at") or 0):
        if e.get("t") == "mark" and e.get("card"):
            state[e["card"]] = int(e.get("level") or 0)
        elif e.get("t") == "attempt" and e.get("concept"):
            state[e["concept"]] = 0 if not e.get("correct") else 1 if e.get("unsure") else 2
    if state:
        out += ["## 개념 상태", ""]
        for lv in (0, 1, 2):
            ids = [cid for cid, v in state.items() if v == lv and cid in cards]
            if ids:
                names = ", ".join(f"{cards[i]['lec']}강 {cards[i]['name']}"
                                  for i in sorted(ids))
                out.append(f"- **{LEVELS[lv]}** ({len(ids)}): {names}")
        out.append("")
    return "\n".join(out)


def write_log_note(root: Path) -> None:
    try:
        text = log_note(load_desk_data(root), read_events(root / LOG_FILE))
        (root / LOG_NOTE).write_text(text, encoding="utf-8")
    except Exception:  # noqa: BLE001 - 노트가 안 써져도 기록은 남았다
        pass


# ---- 데스크에서 '이 강 노트 만들기' — main.py 요약을 그 강만 돌린다 ----
PROJECT_DIR = Path(__file__).resolve().parent


class NoteJobs:
    """노트 만들기 작업(한 번에 하나 — 브라우저 프로필을 같이 쓸 수 없다)."""

    def __init__(self, course: str, logs_dir=None, launcher=None):
        self.course = course
        self.logs_dir = Path(logs_dir) if logs_dir else PROJECT_DIR / "logs"
        self.launcher = launcher or self._launch
        self.proc = None
        self.lec = None
        self.last: dict = {}          # 끝난 작업 {"lec", "ok"}

    def _launch(self, lec: int, log_path: Path):
        import subprocess
        cmd = [sys.executable, str(PROJECT_DIR / "main.py"), "--mode", "요약",
               "--course", self.course, "--seq", str(int(lec))]
        log_path.parent.mkdir(parents=True, exist_ok=True)
        f = log_path.open("w", encoding="utf-8")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.Popen(cmd, cwd=str(PROJECT_DIR), stdout=f,
                                stderr=subprocess.STDOUT, creationflags=flags)

    def status(self) -> dict:
        if self.proc is not None and self.proc.poll() is not None:
            self.last = {"lec": self.lec, "ok": self.proc.returncode == 0}
            self.proc, self.lec = None, None
        return {"running": self.lec, "last": self.last or None}

    def start(self, lec: int) -> tuple[bool, str]:
        if self.status()["running"] is not None:
            return False, f"{self.lec}강 노트를 만드는 중입니다 — 끝난 뒤 다시 눌러 주세요"
        log = self.logs_dir / f"desk_note_{self.course}_{int(lec)}.log"
        try:
            self.proc = self.launcher(int(lec), log)
        except OSError as e:
            return False, f"시작하지 못했습니다: {e}"
        self.lec = int(lec)
        return True, str(log)


def make_handler(root: Path, quiz_dir=None, jobs=None):
    from http.server import SimpleHTTPRequestHandler

    log_path = root / LOG_FILE

    def apply_bank_fixes(events: list) -> None:
        """정답을 고친 기록이면 퀴즈 은행 파일도 고친다(데스크 데이터에 적힌 은행만)."""
        fixes = [e for e in events if isinstance(e, dict) and e.get("t") == "fix"]
        if not fixes or not quiz_dir:
            return
        qs = {q["id"]: q for q in load_desk_data(root).get("questions") or []}
        for e in fixes:
            q = qs.get(e.get("qid"))
            if q and fixable(q) and q.get("bank"):
                try:
                    fix_bank(quiz_dir, q["bank"], q.get("bank_qid"), int(e.get("answer") or 0))
                except (TypeError, ValueError, OSError):
                    pass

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
            if self.path.split("?")[0] == "/api/note":
                return self._json(200, jobs.status() if jobs else {"running": None, "last": None})
            return super().do_GET()

        def _note(self, got):
            """{"lec": N} — 노트가 없는 강(데스크 데이터에 적힌 강)만 만든다."""
            if jobs is None:
                return self._json(503, {"error": "노트 만들기를 쓸 수 없습니다"})
            try:
                lec = int((got or {}).get("lec"))
            except (TypeError, ValueError, AttributeError):
                return self._json(400, {"error": "강 번호가 필요합니다"})
            lecs = {int(l.get("lec") or 0): l for l in load_desk_data(root).get("lectures") or []}
            if lec not in lecs or not lecs[lec].get("no_note"):
                return self._json(400, {"error": f"{lec}강은 노트를 만들 강이 아닙니다"})
            ok, msg = jobs.start(lec)
            return self._json(200 if ok else 409, {"started": ok, "message": msg})

        def _open(self, got):
            """옵시디언 노트를 서버가 직접 연다 — 브라우저가 '여시겠습니까?' 를 묻지 않게.

            긴 노트는 처음 열 때 소제목 근처에서 멈추므로 1.5초 뒤 한 번 더 보낸다.
            obsidian://open 주소만 받는다.
            """
            import os
            import threading
            uri = str((got or {}).get("uri") or "") if isinstance(got, dict) else ""
            if not uri.startswith("obsidian://open?"):
                return self._json(400, {"error": "옵시디언 주소가 아닙니다"})
            try:
                os.startfile(uri)                     # noqa: S606 - 확인한 obsidian:// 주소만
                threading.Timer(1.5, lambda: os.startfile(uri)).start()
            except (OSError, AttributeError) as e:
                return self._json(500, {"error": str(e)[:120]})
            return self._json(200, {"opened": True})

        def do_POST(self):
            route = self.path.split("?")[0]
            if route not in ("/api/events", "/api/note", "/api/open"):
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
            if route == "/api/note":
                return self._note(got)
            if route == "/api/open":
                return self._open(got)
            events = got if isinstance(got, list) else [got]
            saved = append_events(log_path, events)
            if saved:
                apply_bank_fixes(events)
                write_log_note(root)
            return self._json(200, {"saved": saved})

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
    from quiz_page import default_quiz_paths
    quiz_dir = Path(default_quiz_paths(load_config())[0])
    for p in ([port] if port else range(8770, 8800)):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), make_handler(
                root, quiz_dir, NoteJobs(course, Path(load_config().logs_dir))))
            break
        except OSError:
            continue
    if srv is None:
        _log("■ 빈 포트를 찾지 못했습니다.")
        return
    write_log_note(root)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    _log(f"■ 학습 데스크: {url}")
    _log("   [멈춤]을 누르면 꺼집니다. 기록은 볼트의 "
         f"{root / LOG_NOTE}(옵시디언에서 보임)와 {LOG_FILE} 에 쌓입니다.")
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
                    choices=("gen", "explain", "build", "open", "serve"),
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
    if a.action in ("gen", "explain") or a.gen:
        # 코드 풀이는 실행 결과를 보고 쓰므로, 한 번 만든 뒤 풀이를 붙여 다시 만든다
        import study_explain as se
        build(a.course)
        se.explain_course(a.course, a.lec)
    if a.action == "serve":
        serve(a.course, a.port, open_browser=False)
        return 0
    build(a.course)
    if a.action == "open":
        serve(a.course, a.port, open_browser=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
