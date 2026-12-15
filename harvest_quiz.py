"""형성평가 문항 모으기 — 이수할 때 못 담은 강의까지 퀴즈 페이지에 넣는다.

형성평가는 이수(형성평가 풀이)를 돌릴 때만 담겼다. 브라우저에서 직접 풀었거나
문항 담기가 생기기 전에 끝낸 강의는 퀴즈 페이지에 문항이 없었다(컴퓨터구조 0,
자료구조 16문항).

강의마다 학습 페이지를 **창 없이** 받아 그 안의 형성평가 문항·보기·지문을
읽는다. 서버에 답을 내지 않는다 — 읽기만 한다.

⚠️ 학교 정답·해설은 답을 제출해야 내려온다. 그래서 읽어 온 문항은 정답이
   비어 있다. --ai 를 주면 AI 가 풀어 답을 적고 'AI 풀이 답(공식 정답 아님)'
   으로 표시한다. 나중에 이수로 그 강의를 풀면 학교 정답으로 바뀐다.

실행:
    .venv/Scripts/python.exe harvest_quiz.py --course 컴퓨터구조
    .venv/Scripts/python.exe harvest_quiz.py --course 자료구조 --ai
    .venv/Scripts/python.exe harvest_quiz.py --ai-only --course 자료구조
        # 로그인 없이, 정답 없는 문항(형성평가·정답표 없는 기출)만 AI 로 풀기
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001 - 콘솔이 없어도 돈다
    pass

from quizbank import correct_nos, options_missing

SOURCE = "형성평가"
SOLVE_CHUNK = 12        # 한 번에 풀게 할 문항 수
NONE_FILE = "형성평가_없음.json"   # 읽어 봤는데 형성평가가 없던 강의(퀴즈 폴더)
RECHECK_DAYS = 7        # 형성평가가 없던 강의는 이만큼 지나 다시 본다(늦게 열리는 강의)


def _log(m):
    print(m, flush=True)


def unanswered(questions) -> list:
    """정답을 모르는 객관식 문항들(보기가 있어야 풀 수 있다).

    보기가 그림인 문항은 뺀다 — AI 는 글만 받으니 그림 없이 고르면 짐작이다
    (자료구조 7강 '완전 이진 트리는?' 에 그렇게 ① 이 적혀 있었다).
    """
    return [q for q in questions or []
            if not correct_nos(q) and not str(q.get("answer_text") or "").strip()
            and (q.get("options") or []) and not options_missing(q)
            and not any(o.get("image") for o in q.get("options") or [])]


def apply_ai_answers(questions, picked: dict) -> int:
    """{순번(1부터): 고른 번호} 를 문항에 적는다 → 적은 개수.

    보기에 없는 번호는 버린다. 'AI 풀이' 로 표시해 학교 정답과 가른다.
    """
    n = 0
    for i, q in enumerate(questions or [], start=1):
        got = picked.get(i)
        nos = {int(o.get("no") or 0) for o in q.get("options") or []}
        if got is None or int(got) not in nos:
            continue
        q["answer_no"] = int(got)
        q["answer_by"] = "AI"
        n += 1
    return n


def solve_with_ai(client, questions, course: str, on_event=None) -> int:
    """정답 없는 문항을 AI 에게 풀게 해 적는다 → 적은 개수.

    문항 번호는 순번으로 다시 매겨 묻는다 — 형성평가 qid(74151 …)는 은행마다
    겹칠 수 있어 그대로 쓰면 답이 엉뚱한 문항에 붙는다.
    """
    import exam_verify as ev

    todo = unanswered(questions)
    if not todo or client is None:
        return 0
    n = 0
    for s in range(0, len(todo), SOLVE_CHUNK):
        part = todo[s:s + SOLVE_CHUNK]
        tagged = [dict(q, qid=f"x-{i}") for i, q in enumerate(part, start=1)]
        picked = ev.solve(client, tagged, course, on_event=on_event,
                          chunk=SOLVE_CHUNK)
        n += apply_ai_answers(part, picked)
    return n


def gemini_client():
    """Gemini 클라이언트(없으면 None). ⚠️ 키는 여기서만 읽고 어디에도 적지 않는다."""
    try:
        from google import genai

        from config import load_config
        return genai.Client(api_key=load_config().gemini_api_key)
    except Exception:  # noqa: BLE001
        return None


def lecture_tag(course: str, seq) -> str:
    return f"{course}|{int(seq)}"


def has_formative(cfg, course: str, seq) -> bool:
    """그 강의의 형성평가가 이미 **제대로** 퀴즈에 담겨 있는가.

    보기가 그림인데 그림을 못 받아 온 문항(보기가 모두 빈 칸)이 있으면 담기지
    않은 것으로 본다 — 다시 읽어 그림을 받아 오게.
    """
    from quizbank import bank_path, load_bank
    qs = [q for q in load_bank(bank_path(cfg, course, seq)).get("questions") or []
          if str(q.get("source") or "") == SOURCE]
    return bool(qs) and not any(options_missing(q) for q in qs)


def load_none(quiz_dir) -> dict:
    try:
        data = json.loads((Path(quiz_dir) / NONE_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_none(quiz_dir, data: dict) -> None:
    try:
        (Path(quiz_dir) / NONE_FILE).write_text(
            json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def missing_lectures(cfg, pairs, none: dict, now: float) -> list:
    """형성평가가 퀴즈에 없는 (과목, 강의) — 최근에 '없음' 을 확인한 강의는 뺀다."""
    import knouon
    from ui_prefs import keep_course, load_active_courses

    active = load_active_courses()      # 설정의 '지금 듣는 과목'(비우면 모두)
    out = []
    for course, lec in pairs:
        if knouon.is_knouon_course(course):
            continue                    # 다른 학습 사이트 — 학습 페이지가 다르다
        if not keep_course(course, active):
            continue                    # 끝난 학기 과목 — 새 학기 퀴즈 폴더에 다시 담지 않는다
        if has_formative(cfg, course, lec.seq):
            continue
        seen = none.get(lecture_tag(course, lec.seq))
        if seen and now - float(seen) < RECHECK_DAYS * 86400:
            continue
        out.append((course, lec))
    return out


def harvest_lectures(page, cfg, pairs, on_event=None, everything=False,
                     now=None) -> dict:
    """로그인된 page 로 강의들의 형성평가를 읽어 담는다(답은 내지 않는다).

    everything=False 면 형성평가가 아직 퀴즈에 없는 강의만 본다. 형성평가가
    없던 강의는 NONE_FILE 에 적어 RECHECK_DAYS 동안 다시 보지 않는다.
    → {"added": 문항 수, "lectures": [(과목, 차시, 문항 수)], "courses": {과목}}
    """
    import time

    import quiz_capture as qc
    import quiz_intro as qi
    from capture import fetch_study_html
    from quiz_page import default_quiz_paths, persist_questions

    log = on_event or _log
    now = time.time() if now is None else now
    quiz_dir = default_quiz_paths(cfg)[0]
    none = load_none(quiz_dir)
    todo = list(pairs) if everything else missing_lectures(cfg, pairs, none,
                                                          now)
    res = {"added": 0, "lectures": [], "courses": set()}
    for course, lec in todo:
        try:
            html = fetch_study_html(page, lec)
        except Exception as e:  # noqa: BLE001 - 한 강의 실패로 멈추지 않게
            log(f"   {course} {lec.seq}강: 페이지를 받지 못했습니다 — {str(e)[:60]}")
            continue
        if not html:
            continue                    # 아직 열리지 않은 강의 — 다음에 다시
        qs = qc.scan_quiz_html(page, html, SOURCE)
        if not qs:
            none[lecture_tag(course, lec.seq)] = now
            log(f"   {course} {lec.seq}강: 형성평가 없음")
            continue
        none.pop(lecture_tag(course, lec.seq), None)
        qi.download_intros(page, qs, quiz_dir, course, lec.seq,
                           requester=page.request, html=html)
        qi.download_option_images(page.request, qs, quiz_dir, course, lec.seq,
                                  on_event=log)
        persist_questions(cfg, course, lec.seq, lec.name, qs)
        res["added"] += len(qs)
        res["lectures"].append((course, lec.seq, len(qs)))
        res["courses"].add(course)
        log(f"   {course} {lec.seq}강: {len(qs)}문항 담음")
    save_none(quiz_dir, none)
    return res


def harvest(courses=None, on_event=None, everything=False) -> int:
    """로그인해 강의마다 형성평가 문항을 읽어 담는다 → 담은 문항 수.

    everything=False(기본)면 형성평가가 아직 퀴즈에 없는 강의만 본다.
    """
    import time

    from playwright.sync_api import sync_playwright

    import knouon
    from auth import LoginFailed, ensure_logged_in
    from config import load_config
    from discover import fetch_lectures, list_courses
    from quiz_page import default_quiz_paths
    from recon import launch_context

    log = on_event or _log
    cfg = load_config()
    quiz_dir = default_quiz_paths(cfg)[0]
    want = {str(c).strip() for c in courses or [] if str(c).strip()}
    total = 0
    with sync_playwright() as p:
        try:
            ctx = launch_context(p, need_screen=False)   # 페이지 글만 읽는다
        except Exception:  # noqa: BLE001 - 대개 다른 작업이 같은 프로필을 쓰는 중
            log("■ 브라우저를 열지 못했습니다 — 앱에서 이수·요약 같은 다른 작업이 "
                "브라우저를 쓰고 있으면 그 작업이 끝난 뒤 다시 실행하세요. "
                "(이수를 돌리면 끝에 형성평가 모으기도 저절로 합니다)")
            return 0
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            log("1) 로그인…")
            try:
                if not ensure_logged_in(page, cfg):
                    log("■ 로그인하지 못했습니다.")
                    return 0
            except LoginFailed as e:
                log(f"■ 로그인하지 못했습니다 — {e}")
                return 0
            pairs = []
            for course in list_courses(page):
                if want and course.name not in want:
                    continue
                if knouon.is_knouon_course(course.name):
                    log(f"■ {course.name} — 다른 학습 사이트 과목이라 건너뜁니다")
                    continue
                pairs += [(course.name, lec)
                          for lec in fetch_lectures(page, course)]
            n_all = len(pairs)
            if not everything:
                pairs = missing_lectures(cfg, pairs, load_none(quiz_dir),
                                         time.time())
                log(f"   강의 {n_all}개 중 형성평가가 퀴즈에 없는 {len(pairs)}개를 봅니다")
            got = harvest_lectures(page, cfg, pairs, on_event=log,
                                   everything=True)
            total = got["added"]
        finally:
            ctx.close()
    return total


def fill_ai_answers(courses=None, on_event=None) -> int:
    """은행 파일에서 정답 없는 문항을 찾아 AI 로 푼다 → 적은 개수(로그인 없음)."""
    from config import load_config
    from quiz_page import default_quiz_paths

    log = on_event or _log
    quiz_dir = Path(default_quiz_paths(load_config())[0])
    want = {str(c).strip() for c in courses or [] if str(c).strip()}
    client = gemini_client()
    if client is None:
        log("■ Gemini 키가 없어 풀지 못합니다.")
        return 0
    total = 0
    for p in sorted(quiz_dir.glob("*.json")):
        try:
            bank = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(bank, dict):
            continue
        course = str(bank.get("course") or "")
        if want and course not in want:
            continue
        todo = unanswered(bank.get("questions"))
        if not todo:
            continue
        n = solve_with_ai(client, bank.get("questions"), course,
                          on_event=log)
        if n:
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(bank, ensure_ascii=False, indent=1),
                           encoding="utf-8")
            tmp.replace(p)
        log(f"   {bank.get('name') or p.stem}: 정답 없는 {len(todo)}문항 중 "
            f"{n}문항을 AI 로 풀었습니다")
        total += n
    return total


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="형성평가 문항 모으기")
    ap.add_argument("--course", action="append",
                    help="이 과목만(여러 번 줄 수 있다. 기본: 모든 과목)")
    ap.add_argument("--ai", action="store_true",
                    help="모은 뒤 정답 없는 문항을 AI 로 풀어 적는다")
    ap.add_argument("--all", action="store_true",
                    help="이미 담긴 강의도 다시 읽는다(기본: 형성평가가 없는 강의만)")
    ap.add_argument("--ai-only", action="store_true",
                    help="로그인하지 않고 정답 없는 문항만 AI 로 푼다")
    a = ap.parse_args(argv)
    if not a.ai_only:
        n = harvest(a.course, everything=a.all)
        _log(f"\n■ 형성평가 {n}문항을 담았습니다(이미 있던 문항은 합쳤습니다).")
    if a.ai or a.ai_only:
        _log("\n■ 정답 없는 문항을 AI 로 풉니다…")
        n = fill_ai_answers(a.course)
        _log(f"■ {n}문항에 'AI 풀이 답(공식 정답 아님)' 을 적었습니다.")
    _log("퀴즈 화면에서 [새로고침] 하세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
