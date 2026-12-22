"""[quizbank] 강의 퀴즈 복습용 문제은행 — 데이터 모델 · 병합 · 저장/로드 (순수).

돌발퀴즈/형성평가에서 캡처한 문항을 표준 형식으로 정규화하고, 같은 문항(qid)은
중복 없이 병합해, 과목·차시별 JSON 으로 보관한다. LMS 스캔(Phase 2)·HTML 생성
(Phase 3)·파이프라인 연동(Phase 4)은 별도 모듈에서 이 모델을 사용한다.

문항 표준 형식(canonical):
    {
      "qid": str,            # 안정 식별자(LMS exqsId 등)
      "source": str,         # "형성평가" | "돌발퀴즈" | ""
      "qtype": str,          # 문항 유형(객관식 등, 선택)
      "question": str,       # 문항 본문
      "options": [{"no": int|None, "text": str}, ...],
      "answer_no": int|None, # 정답 보기 번호
      "answer_text": str,    # 정답 텍스트
      "explanation": str,    # 해설
    }

은행(bank) 형식: {"course", "seq", "name", "questions": [문항...]}.
⚠️ 표준 라이브러리만 사용. 비밀값은 절대 담기지 않는다(문항·정답·해설만).
"""
from __future__ import annotations

import json
from pathlib import Path

# 정답/해설이 '비어있다'고 볼 값들(병합 시 이 값으로는 기존을 덮어쓰지 않는다).
_EMPTY = (None, "", [], {})

# 표준 칸 말고 **있으면 지키는** 칸들(지문·지문그림·걸러낸 사유). 문제를 풀려면
# 있어야 하는 것이라 한 번 채우면 다시 담아도 남아야 한다.
EXTRA_KEYS = ("intro", "code", "intro_image", "suspect", "answer_by",
              "no_figure", "sheet_image", "trust", "double_read",
              "off_scope")      # 지금 강의록에 없는 주제(옛 시험 범위)

# 글이 아니라 **목록**으로 지키는 칸(문항별 후속 질문 대화). 위의 칸들처럼
# str() 로 다루면 목록이 통째로 글자가 되어 버린다.
LIST_KEYS = ("chat",)


def correct_nos(q) -> list:
    """이 문항의 정답 번호들 — **중복정답이면 여럿**이다(모르면 빈 목록).

    방송대 정답표는 중복정답을 A~K 로 적는다(C=1,4 / K=전항정답 …). 정답이
    하나뿐이라고 보면 나머지 정답을 고른 사람이 오답으로 채점된다.
    """
    q = q or {}
    got = q.get("answer_nos")
    if isinstance(got, (list, tuple)):
        out = []
        for x in got:
            try:
                n = int(x)
            except (TypeError, ValueError):
                continue
            if n > 0:
                out.append(n)
        if out:
            return out
    try:
        n = int(q.get("answer_no") or 0)
    except (TypeError, ValueError):
        return []
    return [n] if n > 0 else []


def is_correct(q, no) -> bool:
    """고른 보기가 정답인가(정답을 모르면 False)."""
    nos = correct_nos(q)
    try:
        return bool(nos) and int(no) in nos
    except (TypeError, ValueError):
        return False


def answer_text(q: dict) -> str:
    """정답 줄 문구 — 번호와 보기글이 있으면 함께.

    중복정답이면 번호를 모두 적는다. '정답: 1번' 만 보이면 4를 고르고 맞힌
    사람이 자기가 틀린 줄 안다.
    """
    nos = correct_nos(q)
    txt = q.get("answer_text")
    if not nos:
        return f"정답: {txt}" if txt else "정답 정보 없음"
    opts = {int(o.get("no") or 0): str(o.get("text") or "")
            for o in (q.get("options") or [])}
    head = AI_ANSWER_HEAD if is_ai_answer(q) else "정답"
    if len(nos) == 1:
        return f"{head}: {nos[0]}. {opts.get(nos[0]) or txt or ''}".strip()
    body = " · ".join(f"{n}. {opts.get(n, '')}".strip() for n in nos)
    return f"{head}(중복정답): {body}"


AI_ANSWER_HEAD = "AI 풀이 답(공식 정답 아님)"


def is_ai_answer(q) -> bool:
    """학교 정답이 아니라 AI 가 풀어 적은 답인가.

    정답표가 없는 기출(2012·2013)과, 답을 내지 않고 읽어 온 형성평가는
    학교 정답이 없다. 그래도 맞춰 볼 수는 있게 AI 가 풀어 두되, 틀릴 수
    있으니 화면과 PDF 에 그렇다고 적는다.
    """
    return str((q or {}).get("answer_by") or "") == "AI"


def _squash(text) -> str:
    return "".join(str(text or "").split())


def drop_echoed_options(question, options) -> str:
    """물음 글 끝에 보기(①②…)가 한 번 더 붙어 있으면 떼어 낸다.

    기출을 AI 가 옮길 때 보기를 물음 글에도 적고 보기 칸에도 적은 문항이
    있었다(자료구조 2017-2-47 등). 화면에 보기가 두 번 나오고, 글이 길어져
    '자료가 이미 글로 들어왔다' 로 잘못 읽혀 그림도 붙지 않았다. 떼어 낸
    부분에 **첫 보기의 글이 그대로** 있을 때만 뗀다.
    """
    q = str(question or "")
    first = next((o for o in (options or []) if str(o.get("no")) == "1"), None)
    at = q.find("①")
    if first is None or at < 0:
        return q
    head = _squash(first.get("text"))[:12]
    if not head or head not in _squash(q[at + 1:])[:len(head) + 2]:
        return q
    return q[:at].rstrip()


# 보기 칸에서 글 말고 지키는 것: 보기가 그림인 문항의 그림 파일명(image)과,
# 받아 오기 전 화면의 그림 주소(src).
OPTION_KEYS = ("image", "src")
_O_MARKS = ("O", "o", "○", "⭕")
_X_MARKS = ("X", "x", "×", "✕", "❌")


def _blank_option(o) -> bool:
    return not str(o.get("text") or "").strip() and not any(
        str(o.get(k) or "").strip() for k in OPTION_KEYS)


def fill_ox(options, answer_text="", answer_no=None):
    """보기 두 개가 글도 그림도 없이 비어 있으면 O/X 문항이다 → (보기, 정답 번호).

    학습 페이지의 O/X 문항은 보기 글이 비어 있고 정답만 'O'/'X' 로 온다. 그대로
    두면 화면에 ①② 빈 칸 두 개만 보였다(자료구조 1강·3강). 보기 글을 O·X 로
    채우고, 정답 번호가 없으면 정답 글로 정한다.
    """
    opts = list(options or [])
    if len(opts) != 2 or not all(_blank_option(o) for o in opts):
        return opts, answer_no
    opts = [{**opts[0], "text": "O"}, {**opts[1], "text": "X"}]
    at = str(answer_text or "").strip()
    if answer_no is None and at in _O_MARKS + _X_MARKS:
        answer_no = opts[0]["no"] if at in _O_MARKS else opts[1]["no"]
    return opts, answer_no


def options_missing(q) -> bool:
    """보기가 모두 비어 있는가 — 보기가 그림인데 그림을 못 받아 온 문항.

    이런 문항은 풀 수 없다(AI 도 그림 없이 고르면 짐작일 뿐이다). 시험지
    그림(sheet_image)으로 푸는 기출은 해당하지 않는다.
    """
    q = q or {}
    opts = q.get("options") or []
    return bool(opts) and not str(q.get("sheet_image") or "").strip() and \
        all(_blank_option(o) for o in opts)


def normalize_question(raw: dict) -> dict:
    """임의의 스캔/입력 dict → 표준 문항 dict. 이미 표준이면 멱등.

    qid(또는 exqsId/id)는 필수(식별·중복판정 키). 없으면 ValueError.
    별칭: exqsId/id→qid, stem→question. 누락 필드는 기본값으로 채운다.
    """
    raw = raw or {}
    qid = raw.get("qid") or raw.get("exqsId") or raw.get("id")
    if qid in (None, ""):
        raise ValueError("문항 식별자(qid/exqsId)가 필요합니다")

    options = []
    for o in (raw.get("options") or []):
        o = o or {}
        try:
            no = int(o.get("no"))
        except (TypeError, ValueError):
            no = None
        text = o.get("text")
        opt = {"no": no, "text": "" if text is None else str(text)}
        for k in OPTION_KEYS:
            v = str(o.get(k) or "").strip()
            if v:
                opt[k] = v
        options.append(opt)

    ans_no = raw.get("answer_no")
    try:
        answer_no = int(ans_no) if ans_no not in (None, "") else None
    except (TypeError, ValueError):
        answer_no = None
    options, answer_no = fill_ox(options, raw.get("answer_text"), answer_no)

    out = {
        "qid": str(qid),
        "source": str(raw.get("source") or ""),
        "qtype": str(raw.get("qtype") or ""),
        "question": drop_echoed_options(
            str(raw.get("question") or raw.get("stem") or "").strip(), options),
        "options": options,
        "answer_no": answer_no,
        "answer_text": str(raw.get("answer_text") or "").strip(),
        "explanation": str(raw.get("explanation") or "").strip(),
    }
    # 나중에 붙인 것들(지문·지문그림·강)은 **값이 있을 때만** 싣는다.
    # ⚠️ 여기서 빠뜨리면 같은 차시를 다시 담을 때(merge_questions 가 기존 문항도
    #    이 함수에 통과시킨다) 채워 둔 지문이 통째로 지워진다.
    for k in EXTRA_KEYS:
        v = str(raw.get(k) or "").strip()
        if v:
            out[k] = v
    for k in LIST_KEYS:
        v = raw.get(k)
        if isinstance(v, (list, tuple)) and v:
            out[k] = list(v)
    try:
        lec = int(raw.get("lecture") or 0)
    except (TypeError, ValueError):
        lec = 0
    if lec > 0:
        out["lecture"] = lec
    nos = correct_nos(raw)
    if len(nos) > 1:            # 중복정답은 목록으로 지켜야 한다
        out["answer_nos"] = nos
    return out


def _prefer(new, old):
    """새 값이 비어있지 않으면 새 값, 아니면 기존 값(최신 우선·빈 값은 무시)."""
    return new if new not in _EMPTY else old


def _merge_one(old: dict, new: dict) -> dict:
    """같은 qid 두 문항 병합 — 새 값이 채워졌으면 갱신, 비었으면 기존 유지."""
    merged = {
        "qid": old["qid"],
        "source": _prefer(new["source"], old["source"]),
        "qtype": _prefer(new["qtype"], old["qtype"]),
        "question": _prefer(new["question"], old["question"]),
        "options": _prefer(new["options"], old["options"]),
        "answer_no": new["answer_no"] if new["answer_no"] is not None
        else old["answer_no"],
        "answer_text": _prefer(new["answer_text"], old["answer_text"]),
        "explanation": _prefer(new["explanation"], old["explanation"]),
    }
    for k in EXTRA_KEYS + LIST_KEYS + ("lecture", "answer_nos"):
        v = _prefer(new.get(k), old.get(k))
        if v:
            merged[k] = v
    # 학교가 준 정답이 들어오면 AI 가 짐작한 답이라는 표시는 뗀다
    if new["answer_no"] is not None and not new.get("answer_by"):
        merged.pop("answer_by", None)
    return merged


def merge_questions(existing, new) -> list:
    """두 문항 목록을 qid 기준으로 병합(등장 순서 보존, 중복 제거).

    기존 → 신규 순으로 훑어, 같은 qid 는 _merge_one 으로 합치고 처음 본 qid 는
    그 순서대로 결과에 추가한다. 신규의 정답/해설이 기존의 빈 칸을 메운다.
    """
    by_id: dict[str, dict] = {}
    order: list[str] = []
    for q in list(existing or []) + list(new or []):
        q = normalize_question(q)
        if q["qid"] in by_id:
            by_id[q["qid"]] = _merge_one(by_id[q["qid"]], q)
        else:
            order.append(q["qid"])
            by_id[q["qid"]] = q
    return [by_id[i] for i in order]


def make_bank(course: str, seq, name: str, questions) -> dict:
    """과목·차시·이름 + 정규화된 문항 목록으로 은행 dict 생성."""
    return {
        "course": course,
        "seq": int(seq),
        "name": name or "",
        "questions": [normalize_question(q) for q in (questions or [])],
    }


def load_bank(path) -> dict:
    """은행 JSON 로드. 없거나 깨졌으면 빈 은행 반환(questions=[])."""
    p = Path(path)
    empty = {"course": "", "seq": 0, "name": "", "questions": []}
    if not p.exists():
        return empty
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty
    if not isinstance(data, dict):
        return empty
    data.setdefault("questions", [])
    return data


def save_bank(path, bank: dict) -> Path:
    """은행을 UTF-8 JSON 으로 저장(한글 보존). 상위 폴더 자동 생성."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(bank, ensure_ascii=False, indent=1),
                 encoding="utf-8")
    return p


def bank_path(cfg, course: str, seq) -> Path:
    """과목·차시별 은행 경로: {볼트 요약폴더}/퀴즈/{과목}_{seq}강.json."""
    from download import sanitize  # 파일명 안전화 재사용(지연 임포트)
    return Path(cfg.summary_dir) / "퀴즈" / f"{sanitize(course)}_{int(seq)}강.json"
