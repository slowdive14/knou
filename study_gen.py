"""강마다 '헷갈리는 짝' 대조표와 연습 문항을 만든다 — 기출이 없는 과목용.

출제 방식은 사용자가 다른 대화에서 오픈소스기반데이터분석을 공부하며 다듬은
규칙을 그대로 따른다(KNOU 4지선다, 문항마다 완결, 힌트 금지, 코드 문항 1/3,
실행 결과·빈칸·코드 설명·옵션 의미·결과 해석 5유형, 착각에서 나온 오답 보기,
정답 번호 균형).

⚠️ 코드 문항은 **실제로 돌려** 정답을 확인한 것만 남긴다(study_runner).
   - 실행 결과: 코드를 돌린 출력이 정답 보기와 같고, 다른 보기와는 달라야 한다
   - 빈칸 채우기: 정답을 채운 코드(filled)가 돌아가고, 기대 출력이 있으면 같아야 한다
   - 그 밖의 코드 문항: 코드가 오류 없이 돌아야 한다
   개념 문항은 강의 노트에 근거(노트 속 개념 이름)가 있어야 남긴다.

결과는 학습데스크/<과목>/생성/L07.json 에 둔다(다시 만들지 않으려면 그대로 쓴다).
"""
from __future__ import annotations

import json
import random
import re
from datetime import date
from pathlib import Path

import study_notes as sn
import study_runner as sr

PER_LECTURE = 14        # AI 에게 청할 문항 수(검증에서 몇 개는 빠진다)
CODE_EXTRA = 3          # 코드 문항을 남길 수보다 더 청하는 개수
KEEP = 10               # 강마다 남길 문항 수
ASK_TRIES = 3           # 응답을 읽지 못하면 다시 물을 횟수
CTYPES = ("실행 결과", "빈칸 채우기", "코드 설명", "옵션 의미", "결과 해석")
NOTE_LIMIT = 22000      # 노트 글자 수 상한(그림·시간 표시는 미리 뺀다)

PROMPT = """너는 한국방송통신대학교 '{course}' 기말시험 출제위원이다.
아래 {lec}강 '{title}' 강의 노트와 형성평가를 보고 두 가지를 만들어라.

[1] 헷갈리는 짝 (pairs) 2~4개
  학습자가 서로 바꿔 쓰기 쉬운 개념·함수·옵션을 한 표로 비교한다.
  예: isnull·notnull·dropna·fillna / merge how 의 inner·outer·left·right /
      정제·통합·축소·변환. 노트에 실제로 나오는 것만 쓴다.
  {{"title": "짝 이름", "cols": ["구분", "하는 일", "돌려주는 것", "예"],
    "rows": [["isnull()", "…", "…", "…"], …], "trap": "시험이 노리는 함정 한 줄"}}

[2] 문항 (questions) 정확히 {n}개 — 그중 코드 문항 {n_code}개
  {{"kind": "concept" 또는 "code",
    "ctype": 코드 문항이면 "실행 결과"|"빈칸 채우기"|"코드 설명"|"옵션 의미"|"결과 해석", 개념 문항이면 "",
    "concept": "이 문항이 묻는 노트의 ### 소제목(노트에 있는 이름 그대로)",
    "stem": "발문", "code": "문항에 보여 줄 코드(없으면 \\"\\")",
    "options": ["보기1", "보기2", "보기3", "보기4"], "answer": 1~4,
    "why": "정답 해설 — 쉬운 말로, 필요하면 숫자 예시·단계",
    "notes": ["보기1 판단", "보기2 판단", "보기3 판단", "보기4 판단"],
    "filled": "빈칸 채우기만: 정답을 채워 넣은 실행 가능한 코드",
    "expect": "빈칸 채우기만: filled 를 돌렸을 때 print 로 나올 출력(없으면 \\"\\")"}}

문항 규칙 — 반드시 지킨다:
  · KNOU 4지선다. 보기 앞에 ①②③④ 를 붙이지 않는다. 보기끼리 서로를 가리키지 않는다.
  · 문항마다 완결: 코드와 데이터를 문항 안에 전부 넣는다. "위 문제의 df" 처럼
    다른 문항을 가리키지 않는다. 외부 파일·인터넷 없이 실행되게 데이터는 코드 안에서 만든다.
  · 힌트 금지: 풀이 요령이나 정답을 암시하는 말을 발문에 넣지 않는다.
  · 부정형 발문은 **않은** 처럼 굵게 쓴다.
  · 지엽적인 코드(폰트 설치, 시각화 세부 옵션 등)는 피하고 실습의 핵심 흐름을 묻는다.
  · 노트에 없는 내용으로 문제를 내지 않는다.
  · 코드 문항 5유형: 실행 결과(다음 코드의 실행 결과는? — len(), .shape, .tolist(), 출력문) /
    빈칸 채우기(㉠, ㉡에 들어갈 것은? — 코드에 ㉠ ㉡ 표시) / 코드 설명(설명으로 옳은 것은?) /
    옵션 의미(index=False 의 역할은?) / 결과 해석(가장 성능이 좋은 모델은? — 출력값을 문항에 제시).
  · 실행 결과 문항은 print 로 한두 줄만 나오게 하고, 정답 보기는 그 출력과 글자까지 같게 쓴다.
  · 오답 보기는 학습자가 실제로 착각하는 값으로 만든다:
    경계값(> 와 >=), 인덱스(0부터와 1부터, 값과 인덱스, ignore_index 유무),
    순서 뒤집기(shape (5, 4)와 (4, 5), compile 과 fit 순서), 다른 함수의 결과(mean 문제에 sum·count 결과),
    비슷한 이름(bar/barh, 라쏘/릿지), 기본값 함정(describe()는 숫자 열만, value_counts()는 많은 순).
  · notes 에는 보기마다 왜 맞고 틀린지, 오답이면 "이건 sum 의 결과" 처럼 무엇에서 나온 값인지 쓴다.

[강의 노트]
{note}

[형성평가 — 같은 교수가 낸 문제(문체·난이도 기준)]
{formative}

JSON 하나만 출력하라: {{"pairs": [...], "questions": [...]}}"""


# ---------------------------------------------------------------------------
# 순수 로직
# ---------------------------------------------------------------------------
def note_text(md: str) -> str:
    """AI 에게 줄 노트 글 — 그림·시간 표시·속성을 뺀다."""
    lines = []
    for line in str(md or "").splitlines():
        s = line.strip()
        if s.startswith("![[") or s.startswith("🎬"):
            continue
        lines.append(line)
    text = "\n".join(lines)
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
    return text[:NOTE_LIMIT]


def code_share(note: dict) -> float:
    """코드 문항 비율 — 기본 1/3, 실습이 개념보다 많은 강은 1/2."""
    n_con = len(sn.concepts(note))
    n_pr = sum(len(g["items"]) for g in note.get("groups") or []
               if g.get("practice"))
    return 0.5 if n_pr > n_con else 1 / 3


def parse_json(text: str) -> dict:
    """AI 응답 → dict. 코드 속 '\\d' 같은 잘못된 이스케이프나 문자열 안의
    줄바꿈 때문에 깨진 JSON 도 고쳐서 읽는다(8강 응답이 세 번 이렇게 깨졌다)."""
    s = str(text or "").strip()
    s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
    s = re.sub(r"\n?```$", "", s).strip()
    m = re.search(r"\{.*\}", s, flags=re.S)
    cands = [s] + ([m.group(0)] if m and m.group(0) != s else [])
    for c in cands:
        for fix in (lambda t: t, _fix_escapes):
            try:
                got = json.loads(fix(c), strict=False)
            except ValueError:
                continue
            if isinstance(got, dict):
                return got
    return {}


def _fix_escapes(text: str) -> str:
    """JSON 에서 허용하지 않는 백슬래시(\\d, \\s, \\.)를 두 개로 만든다."""
    return re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", text)


_CIRCLED = "①②③④"


def clean_option(text) -> str:
    """보기 앞의 ①·1)·(1) 같은 번호를 걷어 낸다."""
    s = str(text or "").strip()
    return re.sub(r"^(?:[①②③④]|\(?[1-4][.)])\s*", "", s).strip()


def well_formed(q: dict) -> str:
    """문항 꼴이 맞는가 → 문제가 있으면 까닭(맞으면 "")."""
    opts = q.get("options")
    if not isinstance(opts, list) or len(opts) != 4:
        return "보기가 4개가 아닙니다"
    texts = [clean_option(o) for o in opts]
    if any(not t for t in texts):
        return "빈 보기가 있습니다"
    if len(set(texts)) != 4:
        return "같은 보기가 두 번 있습니다"
    try:
        a = int(q.get("answer"))
    except (TypeError, ValueError):
        return "정답 번호가 없습니다"
    if not 1 <= a <= 4:
        return "정답 번호가 1~4 가 아닙니다"
    if not str(q.get("stem") or "").strip():
        return "발문이 없습니다"
    if re.search(r"위\s*(문제|문항)의", str(q.get("stem") or "")):
        return "다른 문항을 가리킵니다"
    if q.get("kind") == "code" and not str(q.get("code") or "").strip():
        return "코드 문항인데 코드가 없습니다"
    return ""


def verify(q: dict, run=sr.run_code) -> tuple[str, str]:
    """코드 문항을 돌려 본다 → (검증 단계, 까닭).

    단계: "실행 확인"(출력까지 맞음) / "실행됨"(오류 없이 돎) / "AI"(개념 문항)
          / ""(버린다 — 까닭에 이유)
    """
    if q.get("kind") != "code":
        return "AI", ""
    ctype = str(q.get("ctype") or "")
    opts = [clean_option(o) for o in q["options"]]
    ans = int(q["answer"])
    if ctype == "실행 결과":
        r = run(q["code"])
        if not r["ok"]:
            return "", "코드가 돌지 않습니다: " + r["err"][-160:]
        got = sr.norm_out(r["out"])
        same = [i + 1 for i, o in enumerate(opts) if sr.norm_out(o) == got]
        if same != [ans]:
            return "", (f"출력 {r['out'].strip()[:80]!r} 이 정답 보기와 다릅니다"
                        if not same else f"출력이 {same}번 보기와 같습니다")
        return "실행 확인", ""
    if ctype == "빈칸 채우기":
        filled = str(q.get("filled") or "").strip()
        if not filled:
            return "", "정답을 채운 코드가 없습니다"
        r = run(filled)
        if not r["ok"]:
            return "", "정답을 채운 코드가 돌지 않습니다: " + r["err"][-160:]
        expect = str(q.get("expect") or "").strip()
        if expect and sr.norm_out(expect) != sr.norm_out(r["out"]):
            return "", "정답을 채운 코드의 출력이 기대와 다릅니다"
        return ("실행 확인" if expect else "실행됨"), ""
    r = run(q["code"])
    if not r["ok"]:
        return "", "코드가 돌지 않습니다: " + r["err"][-160:]
    return "실행됨", ""


def find_concept(name: str, cards: list) -> str:
    """문항이 가리킨 소제목 → 개념 카드 id(못 찾으면 "")."""
    key = re.sub(r"\s+", "", str(name or ""))
    if not key:
        return ""
    for c in cards:
        if re.sub(r"\s+", "", c["name"]) == key:
            return c["id"]
    for c in cards:
        n = re.sub(r"\s+", "", c["name"])
        if key in n or n in key:
            return c["id"]
    return ""


def balance(questions: list, seed: int = 0) -> list:
    """정답 번호가 ①~④ 에 고르게 가도록 보기 차례를 바꾼다(notes 도 함께).

    정답 보기 자체와 해설은 그대로다 — 자리만 옮긴다.
    """
    rng = random.Random(seed)
    n = len(questions)
    # 4로 나누어떨어지지 않을 때 남는 번호가 늘 ①②가 되지 않게 시작을 seed 로 돌린다
    targets = [((i + seed) % 4) + 1 for i in range(n)]
    rng.shuffle(targets)
    out = []
    for q, t in zip(questions, targets):
        q = dict(q)
        opts = list(q["options"])
        notes = list(q.get("notes") or ["", "", "", ""])[:4]
        notes += [""] * (4 - len(notes))
        a = int(q["answer"]) - 1
        order = [i for i in range(4) if i != a]
        rng.shuffle(order)
        order.insert(t - 1, a)
        q["options"] = [opts[i] for i in order]
        q["notes"] = [notes[i] for i in order]
        q["answer"] = t
        out.append(q)
    return out


def pick(questions: list, keep: int, share: float) -> list:
    """검증을 통과한 문항에서 keep 개 — 코드 문항 비율을 맞춘다."""
    code = [q for q in questions if q.get("kind") == "code"]
    con = [q for q in questions if q.get("kind") != "code"]
    want_code = min(len(code), round(keep * share))
    chosen = code[:want_code] + con[:keep - want_code]
    if len(chosen) < keep:          # 한쪽이 모자라면 다른 쪽으로 채운다
        rest = [q for q in questions if q not in chosen]
        chosen += rest[:keep - len(chosen)]
    return chosen


# ---------------------------------------------------------------------------
# AI 호출
# ---------------------------------------------------------------------------
def formative_text(questions: list) -> str:
    out = []
    for q in questions:
        stem = re.sub(r"^Q\d+\s*\d+\.\s*", "", str(q.get("question") or ""))
        opts = " / ".join(f"{_CIRCLED[i]} {o.get('text')}"
                          for i, o in enumerate((q.get("options") or [])[:4]))
        out.append(f"- {stem}\n  {opts}")
    return "\n".join(out) or "(없음)"


def generate_lecture(client, course: str, note: dict, md: str,
                     formative: list, on_event=None) -> dict:
    """한 강 → {"pairs", "questions", "dropped"} (검증·균형까지 마친 것)."""
    from google.genai import types

    from summarize import MAX_OUTPUT_TOKENS, _resp_text, generate

    log = on_event or (lambda _m: None)
    share = code_share(note)
    # 코드 문항은 실행 검증에서 더 많이 빠진다 — 남길 수보다 넉넉히 청한다
    n_code = round(KEEP * share) + CODE_EXTRA
    prompt = PROMPT.format(course=course, lec=note["lec"], title=note["title"],
                           n=PER_LECTURE, n_code=n_code, note=note_text(md),
                           formative=formative_text(formative))
    got, raw = {}, ""
    for attempt in range(ASK_TRIES):
        resp = generate(client, [prompt], on_event=on_event,
                        config=types.GenerateContentConfig(
                            max_output_tokens=MAX_OUTPUT_TOKENS,
                            response_mime_type="application/json"))
        raw = _resp_text(resp)
        got = parse_json(raw)
        if got.get("questions"):
            break
        # 응답이 잘렸거나 JSON 이 깨졌다 — 다시 묻는다
        log(f"   {note['lec']}강: 응답을 읽지 못해 다시 묻습니다({attempt + 1}/{ASK_TRIES})")
    cards = [c for g in note["groups"] for c in g["items"]]
    kept, dropped = [], []
    for q in got.get("questions") or []:
        if not isinstance(q, dict):
            continue
        why = well_formed(q)
        if why:
            dropped.append({"stem": q.get("stem"), "why": why})
            continue
        q["options"] = [clean_option(o) for o in q["options"]]
        q["kind"] = "code" if q.get("kind") == "code" else "concept"
        q["concept_id"] = find_concept(q.get("concept"), cards)
        if q["kind"] == "concept" and not q["concept_id"]:
            dropped.append({"stem": q.get("stem"),
                            "why": "노트에서 근거 개념을 찾지 못했습니다"})
            continue
        level, why = verify(q)
        if not level:
            dropped.append({"stem": q.get("stem"), "why": why})
            log(f"   {note['lec']}강 버림: {why[:70]}")
            continue
        q["verified"] = level
        kept.append(q)
    chosen = balance(pick(kept, KEEP, share), seed=note["lec"])
    for i, q in enumerate(chosen, start=1):
        q["id"] = f"G{note['lec']:02d}-{i:02d}"
        q["lec"] = note["lec"]
        q.pop("filled", None)
        q.pop("expect", None)
    pairs = [p for p in got.get("pairs") or []
             if isinstance(p, dict) and p.get("rows") and p.get("cols")]
    return {"pairs": pairs, "questions": chosen, "dropped": dropped,
            "raw": "" if got.get("questions") else raw}


def generate_course(course: str, lectures=None, force=False,
                    on_event=None) -> dict:
    """과목의 강마다 생성해 학습데스크/<과목>/생성/L??.json 에 둔다 → {강: 문항 수}."""
    import harvest_quiz as hq
    from config import load_config
    from quizbank import bank_path, load_bank

    log = on_event or print
    cfg = load_config()
    out_dir = desk_dir(cfg, course) / "생성"
    out_dir.mkdir(parents=True, exist_ok=True)
    client = hq.gemini_client()
    if client is None:
        log("■ Gemini 키를 읽지 못했습니다.")
        return {}
    want = set(lectures or [])
    done = {}
    for lec, path in sn.note_files(Path(cfg.summary_dir), course):
        if want and lec not in want:
            continue
        dest = out_dir / f"L{lec:02d}.json"
        if dest.exists() and not force:
            log(f"   {lec}강: 이미 있습니다(다시 만들려면 --force)")
            continue
        md = path.read_text(encoding="utf-8")
        note = sn.parse_note(md)
        note["lec"] = note.get("lec") or lec
        formative = [q for q in load_bank(bank_path(cfg, course, lec))
                     .get("questions") or [] if q.get("source") == "형성평가"]
        log(f"■ {lec}강 {note['title']} — 만드는 중…")
        try:
            res = generate_lecture(client, course, note, md, formative,
                                   on_event=log)
        except Exception as e:  # noqa: BLE001 - 한 강 실패가 전체를 막지 않게
            log(f"   {lec}강 실패: {str(e)[:120]}")
            continue
        if not res["questions"]:
            # 빈 결과는 남기지 않는다 — 다음에 다시 만든다. 원인을 보도록 응답 끝만 둔다.
            (out_dir / f"L{lec:02d}.실패.txt").write_text(res.get("raw") or "",
                                                         encoding="utf-8")
            log(f"   {lec}강: 문항을 만들지 못했습니다(응답은 L{lec:02d}.실패.txt)")
            continue
        res.pop("raw", None)
        res.update({"course": course, "lec": lec, "title": note["title"],
                    "made": date.today().isoformat()})
        dest.write_text(json.dumps(res, ensure_ascii=False, indent=1),
                        encoding="utf-8")
        n_code = sum(1 for q in res["questions"] if q["kind"] == "code")
        log(f"   {lec}강: 문항 {len(res['questions'])}개(코드 {n_code}) · "
            f"짝 {len(res['pairs'])}개 · 버림 {len(res['dropped'])}개")
        done[lec] = len(res["questions"])
    return done


def desk_dir(cfg, course: str) -> Path:
    """학습 데스크 폴더 — 볼트 요약 폴더 아래 학습데스크/<과목>."""
    return Path(cfg.summary_dir) / "학습데스크" / course
