"""기출 은행 검사 — AI 에게 묻지 않고 **규칙으로** 잡는 오류.

기출은 시험지를 AI 가 읽어 만들었다. AI 판정('두 문항이 같은가')으로 바로잡아도
한 글자짜리 차이는 계속 빠져나갔다:

  · 2019-1 C프로그래밍 12~14번은 한 코드 상자를 함께 쓰는데, 줄 끝의 ㉠~㉥
    표시가 문항마다 다르게 들어갔다(12번은 ㉤·㉥ 두 개뿐). 보기도 원본
    '㉡ ㉢ ㉣ ㉤' 이 '㉠ ㉡ ㉢ ㉣' 로 바뀌어, 정답 번호가 엉뚱한 줄을 가리켰다.
  · 바로잡기(verify)는 글이 90% 넘게 같으면 '같다' 고 보았다. 표시 한 글자는
    비율로는 거의 드러나지 않는다.

그래서 시험지의 구조에서 나오는 규칙으로 본다. 어긋나면 그 문항은 믿을 수 없다.

  1. marker_missing  보기가 가리키는 ㉠·(가) 같은 표시가 상자·지문·물음 어디에도 없다
  2. marker_order    상자의 표시가 ㉠ 부터 빠짐없이 이어지지 않는다(㉤·㉥ 만 있다)
  3. shared_box      같은 상자를 함께 쓰는 문항끼리 표시(종류·자리)가 다르다
  4. intro_range     '※ (12~14)' 범위에 그 문항 번호가 없다 / 범위 안 문항의 지문이 다르다
  5. options         보기가 4개가 아니거나 같은 보기가 두 번 있다
  6. numbering       문항 번호가 겹치거나 중간이 빈다

순수 로직만 있다(단위테스트 대상). 실행:
    .venv/Scripts/python.exe exam_lint.py                 # 모든 기출
    .venv/Scripts/python.exe exam_lint.py --course C프로그래밍
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# 시험지가 줄·칸에 붙이는 표시: ㉠~㉭(동그라미 자모) · ㉮~㉻ · (가)~(하) · [가]~[하]
CIRCLED = "㉠㉡㉢㉣㉤㉥㉦㉧㉨㉩㉪㉫㉬㉭"
CIRCLED_SYL = "㉮㉯㉰㉱㉲㉳㉴㉵㉶㉷㉸㉹㉺㉻"   # ㉮ ㉯ … (컴퓨터구조 블록도)
HANGUL = "가나다라마바사아자차카타파하"
# ⚠️ [가-하] 로 쓰면 그 사이의 모든 글자(은·는…)가 걸린다 — 14자만 적는다
_MARK_RE = re.compile(r"[㉠-㉭]|[㉮-㉻]|\(\s*[가나다라마바사아자차카타파하]\s*\)"
                      r"|\[\s*[가나다라마바사아자차카타파하]\s*\]")
_RANGE_RE = re.compile(r"\(\s*(\d{1,3})\s*[~∼～\-]\s*(\d{1,3})\s*\)")
_QNO_RE = re.compile(r"(\d{1,3})\s*$")
OPTION_COUNT = 4
_CIRCLED_RE = re.compile(r"[①-⑳]")
_HANGUL_MARK_RE = re.compile(r"[㉠-㉭㉮-㉻]")
# 표시가 빠지고 괄호만 남은 자리 — '[ ]에는' (함수 호출 'main()' 은 제외)
_EMPTY_MARK_RE = re.compile(r"(?:^|[^\w\)\]])[\[\(]\s*[\]\)]")
# 보기·물음의 '⑦ :' — ㉠(ㄱ) 을 7 로 읽은 것(2017-2-59 '빈 칸 ⑦, ㉠')
_NUM_LABEL_RE = re.compile(r"[①-⑳]\s*[:：,]")
# 그림 보기를 글로 못 옮겨 채워 둔 말 — 빈 보기와 같다
_PLACEHOLDER_RE = re.compile(r"[\(\[]?\s*그림\s*(참조|참고)?\s*[\)\]]?")


def q_no(q):
    """'2019-1-12' → 12."""
    m = _QNO_RE.search(str((q or {}).get("qid") or ""))
    return int(m.group(1)) if m else None


def norm_mark(m: str) -> str:
    """'( 가 )' · '[가]' · '(가)' 를 한 모양으로 — 종류는 지킨다."""
    s = re.sub(r"\s+", "", m)
    return s


def marks(text) -> list:
    """글 속 표시들을 나온 차례대로(중복은 처음 것만)."""
    out = []
    for m in _MARK_RE.findall(str(text or "")):
        k = norm_mark(m)
        if k not in out:
            out.append(k)
    return out


def _rank(mark: str):
    """표시의 (종류, 순번) — ㉠=('c',0), (가)=('p',0), [가]=('b',0)."""
    if mark in CIRCLED:
        return ("c", CIRCLED.index(mark))
    if mark in CIRCLED_SYL:
        return ("s", CIRCLED_SYL.index(mark))
    inner = mark.strip("()[]")
    kind = "p" if mark.startswith("(") else "b"
    return (kind, HANGUL.index(inner)) if inner in HANGUL else (kind, -1)


def option_marks(q) -> list:
    """보기가 **표시 자체**를 고르는 문항이면 그 표시들(아니면 빈 목록).

    '㉡' · '㉠, ㉢' · '(가)' 처럼 보기 글이 거의 표시로만 되어 있을 때만 센다 —
    '(가) 자료형, (나) 프로그램' 같은 보기는 표시가 있어도 내용을 고르는 것이다.
    """
    out = []
    for o in (q or {}).get("options") or []:
        t = str(o.get("text") or "")
        found = marks(t)
        rest = _MARK_RE.sub("", t)
        if found and not re.sub(r"[\s,·、및과와]", "", rest):
            out += [m for m in found if m not in out]
    return out


def box_marks(q) -> list:
    """상자(코드)에 붙은 표시들."""
    return marks((q or {}).get("code"))


def strip_marks(text) -> str:
    """표시와 그 앞의 줄표(-----)를 걷어 낸 상자 — 같은 상자인지 견줄 때."""
    s = _MARK_RE.sub("", str(text or ""))
    s = re.sub(r"[-–—]{3,}", "", s)
    return re.sub(r"\s+", "", s)


def mark_lines(code) -> list:
    """상자에서 표시가 붙은 줄의 (표시, 줄 내용) — 표시의 **자리**까지 견준다."""
    out = []
    for line in str(code or "").split("\n"):
        for m in marks(line):
            out.append((m, strip_marks(line)))
    return out


def image_trusted(q) -> bool:
    """원본 시험지 그림으로 내는 문항인가(잘라 둔 그림이 있어야 한다)."""
    q = q or {}
    return str(q.get("trust") or "") == "image" and bool(q.get("sheet_image"))


def figure_marks(q) -> list:
    """물음·보기가 가리키는데 글(상자·지문)에는 없는 표시 — 그림 속 표시다."""
    q = q or {}
    asked = marks(" ".join([str(q.get("question") or "")]
                           + [str(o.get("text") or "")
                              for o in q.get("options") or []]))
    have = set(marks(f"{q.get('code') or ''} {q.get('intro') or ''}"))
    return [m for m in asked if m not in have]


def is_variant(bank) -> bool:
    """변형 문제 은행인가 — 시험지를 옮긴 것이 아니라 검사 대상이 아니다."""
    qs = (bank or {}).get("questions") or []
    return ("변형" in str((bank or {}).get("name") or "")
            or any(re.search(r"-v\d+$", str(q.get("qid") or "")) for q in qs))


def check_question(q) -> list:
    """한 문항만 보고 알 수 있는 문제들 → [(종류, 설명)]."""
    out = []
    has_image = bool((q or {}).get("intro_image"))
    texts = " ".join(str(q.get(k) or "") for k in ("code", "intro", "question"))
    have = set(marks(texts))
    picked = option_marks(q)
    missing = [m for m in picked if m not in have]
    if missing and not has_image:
        out.append(("marker_missing",
                    f"보기의 {' '.join(missing)} 표시가 상자·지문에 없습니다"))
    # 물음·보기가 **그림 속** 표시를 가리키면 글로 옮긴 것은 믿을 수 없다.
    # 블록도의 ㉮·㉰·㉲ 가 ㉠·㉢ 으로 옮겨졌고(컴퓨터구조 2019-2 18·19번), 두
    # 모델이 **똑같이** ㉲ 를 ㉢ 으로 읽어 '두 번 같다' 도 통과했다(2014-2-18).
    # 이런 문항은 원본 시험지 그림으로만 낸다.
    unseen = figure_marks(q)
    if unseen and has_image and not image_trusted(q):
        out.append(("marker_in_image",
                    f"그림 속 표시({' '.join(unseen)})를 가리킵니다 — 원본 "
                    "그림으로 내야 합니다"))
    bm = box_marks(q)
    by_kind: dict = {}
    for m in bm:
        kind, n = _rank(m)
        by_kind.setdefault(kind, []).append(n)
    for kind, ns in by_kind.items():
        if len(ns) >= 2 and sorted(ns) != list(range(len(ns))):
            shown = " ".join(m for m in bm if _rank(m)[0] == kind)
            out.append(("marker_order",
                        f"상자의 표시가 처음부터 이어지지 않습니다({shown})"))
    opts = [str(o.get("text") or "").strip() for o in q.get("options") or []]
    if opts and len(opts) != OPTION_COUNT:
        out.append(("options", f"보기가 {len(opts)}개입니다"))
    filled = [o for o in opts if o and not _PLACEHOLDER_RE.fullmatch(o)]
    if len(set(filled)) != len(filled):
        out.append(("options", "같은 보기가 두 번 있습니다"))
    # 보기가 빈 글자 — 보기가 그림(큐·스택 모습 등)이라 글로 못 옮긴 것이다.
    # 빈 보기로는 풀 수 없으니 원본 그림으로 내야 한다(자료구조 2019-2-50:
    # 보기 ①~④ 가 큐 그림인데 모두 빈 칸으로 나왔다).
    if len(filled) < len(opts) and not image_trusted(q):
        out.append(("options_blank",
                    f"보기 {len(opts) - len(filled)}개가 비어 있습니다 — 보기가 "
                    "그림이면 원본 그림으로 내야 합니다"))
    # 표시가 빠지고 괄호만 남았다(자료구조 2019-2-54 '② [ ]에는' ← '㉡에는')
    if any(_EMPTY_MARK_RE.search(o) for o in opts) and not image_trusted(q):
        out.append(("marker_dropped",
                    "보기에 빈 괄호가 있습니다 — 그림 속 표시가 빠졌습니다"))
    # 동그라미 숫자와 ㉠ 계열을 섞어 빈 칸을 가리킨다 — ㉠ 을 ⑦ 로 읽은 것이다
    asked = " ".join([str(q.get("question") or "")] + opts)
    if (_NUM_LABEL_RE.search(asked) and _HANGUL_MARK_RE.search(asked)
            and not image_trusted(q)):
        out.append(("mixed_marks",
                    "물음·보기가 ⑦ 같은 숫자와 ㉠ 같은 표시를 섞어 씁니다 — "
                    "㉠ 을 ⑦ 로 잘못 읽었을 수 있습니다"))
    # 물음이 가리키는 ⑦ 이 상자의 **줄 번호**가 아니다 — 빈칸 표시 ㉠ 을 ⑦ 로
    # 읽은 것이다(2018-2-56 '빈칸 ⑦' + 상자 '[ ⑦ ]'). 2017-2-58 '⑦ 코드' 처럼
    # 상자에 '⑦ DFS(w);' 줄이 있으면 맞다.
    code = str(q.get("code") or "")
    labels = {m.group(1) for m in re.finditer(r"(?m)^[ \t]*([①-⑳])[ \t]*\S", code)}
    stray = [c for c in _CIRCLED_RE.findall(str(q.get("question") or ""))
             if code.strip() and c not in labels]
    if stray and not image_trusted(q):
        out.append(("circled_ref",
                    f"물음의 {' '.join(stray)} 이 상자의 줄 번호가 아닙니다 — "
                    "㉠ 을 ⑦ 로 읽었을 수 있습니다"))
    # 시험지에서 줄마다 놓인 ①②③… 목록이 한 줄로 붙었다(2019-2-50 연산 목록).
    for line in str(q.get("code") or "").split("\n"):
        if len(_CIRCLED_RE.findall(line)) >= 3 and not image_trusted(q):
            out.append(("box_flattened",
                        "상자에서 줄마다 있던 ①②③… 이 한 줄로 붙었습니다"))
            break
    rng = _RANGE_RE.search(str(q.get("intro") or ""))
    n = q_no(q)
    if rng and n is not None and not (int(rng.group(1)) <= n <= int(rng.group(2))):
        out.append(("intro_range",
                    f"지문 범위 ({rng.group(1)}~{rng.group(2)}) 에 {n}번이 없습니다"))
    return out


def check_bank(bank) -> dict:
    """은행 하나 → {qid: [(종류, 설명)]} (문제가 없는 문항은 빠진다)."""
    qs = list((bank or {}).get("questions") or [])
    found: dict = {}

    def add(q, kind, why):
        found.setdefault(str(q.get("qid")), []).append((kind, why))

    for q in qs:
        for kind, why in check_question(q):
            add(q, kind, why)

    # 같은 상자를 함께 쓰는 문항끼리 표시가 같아야 한다
    groups: dict = {}
    for q in qs:
        base = strip_marks(q.get("code"))
        if len(base) >= 20 and box_marks(q):
            groups.setdefault(base, []).append(q)
        elif len(base) >= 20 and option_marks(q):
            groups.setdefault(base, []).append(q)
    for members in groups.values():
        if len(members) < 2:
            continue
        shapes = {tuple(mark_lines(q.get("code"))) for q in members}
        if len(shapes) > 1:
            nos = ", ".join(str(q_no(q)) for q in members)
            for q in members:
                add(q, "shared_box",
                    f"같은 상자({nos}번)인데 문항마다 표시가 다릅니다")

    # 같은 범위 지문을 쓰는 문항은 지문 글이 같아야 한다. (상자는 문항마다
    # 따로 있을 수 있다 — 공통 자료는 지문에, 문항별 코드는 상자에.)
    ranges: dict = {}
    for q in qs:
        m = _RANGE_RE.search(str(q.get("intro") or ""))
        if m:
            ranges.setdefault((int(m.group(1)), int(m.group(2))), []).append(q)
    for (lo, hi), members in ranges.items():
        intros = {strip_marks(q.get("intro")) for q in members}
        if len(intros) > 1:
            for q in members:
                add(q, "intro_range",
                    f"({lo}~{hi}) 지문을 함께 쓰는데 지문 글이 다릅니다")

    # 번호 — 겹치거나 중간이 비면 읽다 놓치거나 밀린 것이다
    nos = [q_no(q) for q in qs if q_no(q) is not None]
    seen = set()
    for q in qs:
        n = q_no(q)
        if n in seen:
            add(q, "numbering", f"{n}번이 두 번 있습니다")
        seen.add(n)
    if nos:
        gaps = sorted(set(range(min(nos), max(nos) + 1)) - set(nos))
        if gaps and qs:
            add(qs[0], "numbering",
                f"빠진 번호: {', '.join(map(str, gaps))}")
    return found


def lint_banks(quiz_dir, course=None) -> list:
    """[(은행 파일, 은행 이름, {qid: 문제들})] — 문제가 있는 은행만."""
    out = []
    for p in sorted(Path(quiz_dir).glob("*.json")):
        try:
            bank = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(bank, dict) or not bank.get("exam"):
            continue
        if is_variant(bank):
            continue            # 변형 문제는 시험지에서 읽은 것이 아니다
        if course and str(bank.get("course") or "") != course:
            continue
        got = check_bank(bank)
        if got:
            out.append((p, str(bank.get("name") or p.stem), got))
    return out


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="기출 은행을 규칙으로 검사")
    ap.add_argument("--course", help="이 과목만")
    a = ap.parse_args(argv)
    from config import load_config
    from quiz_page import default_quiz_paths
    quiz_dir = default_quiz_paths(load_config())[0]
    total = 0
    for p, name, got in lint_banks(quiz_dir, a.course):
        print(f"■ {name} ({p.name})")
        for qid, probs in got.items():
            for kind, why in probs:
                print(f"   {qid:<12} [{kind}] {why}")
                total += 1
    print(f"\n■ 문제 {total}건" if total else "\n■ 규칙에 어긋난 문항이 없습니다")
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
