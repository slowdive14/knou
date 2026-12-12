"""노트 코드 '한 줄씩 풀이' — 돌릴 수 없는 코드도 무엇을 하는지는 알 수 있게.

노트의 실습 코드는 강의 데이터(따릉이·Kaggle·공공데이터 API)가 있어야 돌아가는
조각이 많다. 개념을 익히는 데는 출력보다 '이 줄이 무엇을 하는가' 가 중요하므로
AI 가 줄마다 하는 일을 쉬운 말로 풀고, 실행하면 무엇이 나오는지 적는다.
실제로 돌린 출력이 있으면 그 출력을 보여 주고 거기에 맞춰 쓰게 한다.

⚠️ 풀이의 코드 줄은 원래 코드에 있는 줄이어야 남긴다(지어낸 줄은 버린다).

결과는 학습데스크/<과목>/생성/풀이_L07.json 에 블록마다 둔다(코드가 같으면
다시 만들지 않는다).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

PROMPT = """너는 한국방송통신대학교 '{course}' 조교다. {lec}강 '{title}' 의 코드(파이썬·C 등)를
컴퓨터를 전공하지 않은 학생도 이해하게 한 줄씩 풀어 준다.

코드 블록마다 다음을 만든다:
  · lines: [["코드 줄(원래 코드에서 그대로 복사)", "이 줄이 하는 일 — 쉬운 말 한두 문장"], ...]
      - 주석(#)과 빈 줄은 넣지 않는다. import 처럼 뻔한 줄은 짧게 쓴다.
      - 메서드와 옵션의 뜻을 짚는다(예: axis=1 은 행 방향으로, index=False 는 인덱스를 빼고 저장).
      - 여러 줄에 걸친 한 문장(괄호가 이어지는 줄)은 첫 줄만 쓰고 한꺼번에 설명한다.
  · result: 실행하면 무엇이 나오는지 한두 문장(표의 모양·열·값의 뜻).
      [실제 출력]이 있으면 그 출력에 맞게 쓰고, 없으면 "~ 모양의 표가 나온다" 처럼 쓴다.
강의 노트에 없는 내용을 지어내지 마라.

[강의 노트 요약]
{summary}

[코드 블록]
{blocks}

JSON 하나만 출력하라: {{"blocks": [{{"i": 0, "lines": [["…", "…"]], "result": "…"}}]}}"""

OUT_LIMIT = 700          # AI 에게 보여 줄 실제 출력 글자 수


def block_key(src: str) -> str:
    return hashlib.sha1(str(src or "").encode("utf-8")).hexdigest()[:16]


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def clean_lines(src: str, lines) -> list:
    """AI 가 쓴 [코드 줄, 설명] 중 원래 코드에 있는 줄만 남긴다."""
    whole = _squash(src)
    out = []
    for row in lines or []:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        code, what = str(row[0] or "").strip(), str(row[1] or "").strip()
        if not code or not what or code.startswith("#"):
            continue
        if _squash(code) and _squash(code) in whole:
            out.append([code, what])
    return out


def lecture_blocks(lec: dict) -> list:
    """강의 데이터(lecture_view+run 결과) → [(카드 이름, 블록)]."""
    out = []
    for g in lec.get("groups") or []:
        for it in g.get("items") or []:
            for b in it.get("code") or []:
                if isinstance(b, dict) and str(b.get("src") or "").strip():
                    out.append((it.get("name") or "", b))
    return out


def blocks_text(items: list) -> str:
    parts = []
    for i, (name, b) in enumerate(items):
        s = f"### 블록 {i} — {name}\n```\n{b['src']}\n```"
        if b.get("ok") and str(b.get("out") or "").strip():
            s += f"\n[실제 출력]\n{str(b['out'])[:OUT_LIMIT]}"
        parts.append(s)
    return "\n\n".join(parts)


def explain_lecture(client, course: str, lec: dict, cache: dict,
                    on_event=None) -> int:
    """한 강에서 풀이가 없는 블록만 AI 에게 풀게 한다 → 새로 만든 블록 수."""
    from google.genai import types

    from study_gen import ASK_TRIES, parse_json
    from summarize import MAX_OUTPUT_TOKENS, _resp_text, generate

    log = on_event or (lambda _m: None)
    todo = [(n, b) for n, b in lecture_blocks(lec)
            if block_key(b["src"]) not in cache]
    if not todo:
        return 0
    made = 0
    for start in range(0, len(todo), 12):       # 한 번에 12블록씩
        part = todo[start:start + 12]
        prompt = PROMPT.format(course=course, lec=lec["lec"], title=lec.get("title"),
                               summary="\n".join("- " + s for s in lec.get("summary") or [])
                               or "(없음)", blocks=blocks_text(part))
        got = {}
        for _ in range(ASK_TRIES):
            resp = generate(client, [prompt], on_event=on_event,
                            config=types.GenerateContentConfig(
                                max_output_tokens=MAX_OUTPUT_TOKENS,
                                response_mime_type="application/json"))
            got = parse_json(_resp_text(resp))
            if got.get("blocks"):
                break
        for row in got.get("blocks") or []:
            try:
                i = int(row.get("i"))
            except (TypeError, ValueError, AttributeError):
                continue
            if not 0 <= i < len(part):
                continue
            src = part[i][1]["src"]
            lines = clean_lines(src, row.get("lines"))
            if not lines:
                continue
            cache[block_key(src)] = {"lines": lines,
                                     "result": str(row.get("result") or "").strip()}
            made += 1
    log(f"   {lec['lec']}강: 코드 {len(todo)}개 중 {made}개 풀이를 만들었습니다")
    return made


def cache_path(out: Path, lec: int) -> Path:
    return out / "생성" / f"풀이_L{int(lec):02d}.json"


def load_cache(out: Path, lec: int) -> dict:
    try:
        got = json.loads(cache_path(out, lec).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def attach(data: dict, out: Path) -> int:
    """만들어 둔 풀이를 블록에 붙인다 → 붙인 블록 수."""
    n = 0
    for lec in data.get("lectures") or []:
        cache = load_cache(out, lec["lec"])
        if not cache:
            continue
        for _name, b in lecture_blocks(lec):
            got = cache.get(block_key(b["src"]))
            if got:
                b["explain"] = got
                n += 1
    return n


def explain_course(course: str, lectures=None, on_event=None) -> int:
    """과목의 데스크(data.js)를 읽어, 풀이가 없는 코드에 풀이를 만든다 → 만든 수."""
    import harvest_quiz as hq
    from config import load_config

    import study_desk as sd
    from study_gen import desk_dir

    log = on_event or print
    out = desk_dir(load_config(), course)
    data = sd.load_desk_data(out)
    if not data:
        log("■ 데스크를 먼저 만들어 주세요(study_desk.py build).")
        return 0
    client = hq.gemini_client()
    if client is None:
        log("■ Gemini 키를 읽지 못했습니다.")
        return 0
    want = set(lectures or [])
    total = 0
    for lec in data.get("lectures") or []:
        if want and lec["lec"] not in want:
            continue
        cache = load_cache(out, lec["lec"])
        try:
            total += explain_lecture(client, course, lec, cache, on_event=log)
        except Exception as e:  # noqa: BLE001 - 한 강 실패가 전체를 막지 않게
            log(f"   {lec['lec']}강 풀이 실패: {str(e)[:120]}")
            continue
        p = cache_path(out, lec["lec"])
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cache, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    return total
