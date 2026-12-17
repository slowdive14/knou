"""예습노트를 옵시디언에서 잘 보이게 다듬는다 — 저장 직전에 한 번 거친다.

  · 표: 옵시디언은 표 바로 앞 줄에 글이 붙어 있으면 표로 그리지 않는다
        ('**주요 문법**:' 다음 줄에 '| 문법 | 설명 |' → 글자 그대로 보였다).
        표 앞뒤에 빈 줄을 넣는다.
  · 칸 이름(쉬운 정의·왜 필요한가·직관·헷갈리기 쉬운 점·실행 결과…)을 굵은
        글씨 대신 **콜아웃**으로: '> [!info] 쉬운 정의'. 칸이 눈에 바로 들어온다.
  · 굵게(**) 표시를 걷어 낸다: '**스택(Stack)**이라는' 처럼 닫는 ** 뒤에 글자가
        바로 붙으면 옵시디언이 굵게로 읽지 못해 별표가 그대로 보였고, 굵은 글씨가
        많으면 오히려 어지럽다(사용자 의견). 코드·수식 안은 건드리지 않는다.
  · 칸 이름이 아니어도 '**코드 포인트:**' 처럼 이름만 있는 줄 아래에 목록이
        이어지면 콜아웃으로 묶는다(실습 단계는 강마다 이름이 제각각이다).
  · 기울임(*…*)도 걷어 낸다.
  · 교재 p.N → 그 쪽을 바로 여는 링크 [[_강의록/과목_N강.pdf#page=N|교재 p.N]]
        (강의록 PDF 를 노트 폴더의 _강의록/ 에 복사해 둘 때). 폴더까지 적으면
        볼트에 같은 이름 파일이 있어도 노트 옆의 것을 연다.

순수 함수만 있다(파일 쓰기는 부르는 쪽).
"""
from __future__ import annotations

import re

# 칸 이름 → 콜아웃 종류. 앞에서부터 맞춰 본다(긴 이름 먼저).
CALLOUTS = (
    ("쉬운 정의", "info"),
    ("왜 필요한가", "question"),
    ("직관·비유·예시", "example"),
    ("직관·비유", "example"),
    ("헷갈리기 쉬운 점", "warning"),
    ("실행 결과", "tip"),
    ("눈여겨볼 점", "tip"),
    ("코드 설명", "note"),
    ("한 줄로 정리하면", "summary"),
)
_LABELS = "|".join(re.escape(k) for k, _ in CALLOUTS)
# '**쉬운 정의**: …', '- **쉬운 정의**: …', '*   **실행 결과 및 팁:**' 모두.
# 들여 쓴 줄(목록 속 항목)은 상자로 빼면 목록이 끊기므로 맨 앞에 있는 줄만.
_FIELD_RE = re.compile(
    r"^(?P<indent>)(?:[-*+]\s+)?\*\*(?P<label>(?:" + _LABELS + r")[^*]*?)\s*[:：]?\s*\*\*"
    r"\s*[:：]?\s*(?P<rest>.*)$")
# 굵게 없이 쓴 칸: '- 쉬운 정의: …'(알고리즘 2강 — 지시문의 '굵게 쓰지 마라' 를 칸 이름에까지
# 적용했다). 칸 이름 목록에 있는 것만, 쌍점이 있어야 한다. 맨 앞 줄만.
_PLAIN_FIELD_RE = re.compile(
    r"^(?P<indent>)(?:[-*+]\s+)?(?P<label>(?:" + _LABELS + r")[^:：*\n]{0,20}?)\s*[:：]\s*(?P<rest>.*)$")
# 이름만 있는 줄: '**코드 포인트:**' (쌍점이 있어야 한다). 목록 속 '*   **네 단계**:'
# 는 목록의 한 항목이라 상자로 빼지 않는다.
_LABEL_ONLY_RE = re.compile(
    r"^(?P<indent>)\*\*(?P<label>[^*\n]{1,30}?)\s*"
    r"(?P<c1>[:：])?\s*\*\*\s*(?P<c2>[:：])?\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")
_HEAD_RE = re.compile(r"^#{1,6}\s")
_BOLD_RE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_UNDER_BOLD_RE = re.compile(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)")
_CODE_SPAN_RE = re.compile(r"(`+)(.+?)\1|\$[^$\n]+\$")
# 여는 * 앞에 글자가 붙어 있으면 기울임이 아니다('B*트리는 … B* 트리' 의 별표는 이름)
_ITALIC_RE = re.compile(r"(?<![\w*\\])\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*(?!\*)")
# '교재 p.5', '교재 p.34-35', '교재 p. 13~17' — 괄호 안팎 모두
_PAGE_RE = re.compile(r"교재\s*p\.?\s*(\d{1,3})(?:\s*[~∼\-–]\s*\d{1,3})?")
PDF_DIR = "_강의록"           # 노트 폴더 안 강의록 PDF 를 두는 곳


def _segments(lines):
    """[(코드 블록인가, 줄)] — 코드 블록 안은 건드리지 않으려고."""
    out, code = [], False
    for ln in lines:
        if _FENCE_RE.match(ln):
            out.append((True, ln))
            code = not code
            continue
        out.append((code, ln))
    return out


def _quote(ln: str):
    """('> ' 머리, 나머지) — 콜아웃 안 줄이면 머리가 붙는다."""
    m = re.match(r"^>[ \t]?", ln)
    return (m.group(0), ln[m.end():]) if m else ("", ln)


def fix_tables(md: str) -> str:
    """표 앞뒤에 빈 줄을 넣는다(옵시디언은 붙어 있으면 표로 그리지 않는다).

    콜아웃 안의 표도 같다 — 빈 줄 대신 '>' 줄을 넣는다.
    목록 항목 아래 들여 쓴 표('*   2x2 분할표:' 다음 '    | | 환자군 |')는 빈
    줄을 넣어도 옵시디언이 글자로 보여 주었다(실측) → 들여쓰기를 걷어 맨 앞으로 뺀다.
    """
    lines = str(md or "").split("\n")
    segs = [(code, *_quote(ln)) for code, ln in _segments(lines)]
    row = lambda i: (not segs[i][0] and _TABLE_ROW_RE.match(segs[i][2]))  # noqa: E731
    out = []
    in_table = False
    for i, (code, head, body) in enumerate(segs):
        starts = (row(i) and i + 1 < len(segs) and segs[i + 1][1] == head
                  and _TABLE_SEP_RE.match(segs[i + 1][2])
                  and not (i and row(i - 1) and segs[i - 1][1] == head))
        if starts:
            in_table = True
            # 상자 제목 줄 바로 아래 표는 그대로 그려진다(실측) — 그때는 넣지 않는다
            if (out and _quote(out[-1])[1].strip()
                    and not re.match(r"^>\s*\[!", out[-1])):
                out.append(head.rstrip())
        elif in_table and not row(i):
            in_table = False
        out.append(head + body.strip() if in_table else head + body)
        ends = (in_table and i + 1 < len(segs) and segs[i + 1][2].strip()
                and not row(i + 1))
        if ends:
            out.append(head.rstrip())
    return "\n".join(out)


_IMG_LINE_RE = re.compile(r"^\s*!\[")


def _sandwich_end(lines, j) -> int:
    """j 부터 다음 칸 줄 바로 앞까지가 두 칸 사이에 낀 글이면 그 칸 줄 번호, 아니면 j.

    '**쉬운 정의**: 한 문장.' 다음 빈 줄 뒤에 '이어서 풀어 쓴 문단' 이 오고 그 뒤에
    '**왜 필요한가**:' 가 오면, 그 문단은 쉬운 정의의 풀이다(지시문이 그렇게 쓰게
    한다). 제목·코드·그림·🎬·다른 상자·이름 줄이 먼저 나오면 낀 글이 아니다.
    """
    k, seen = j, False
    while k < len(lines):
        ln = lines[k]
        if _FIELD_RE.match(ln) or _PLAIN_FIELD_RE.match(ln):
            return k if seen else j
        if (_HEAD_RE.match(ln) or _FENCE_RE.match(ln) or _IMG_LINE_RE.match(ln)
                or "🎬" in ln or ln.lstrip().startswith(">") or _is_label(ln)
                or ln.strip() in ("---", "***")):
            return j
        seen = seen or bool(ln.strip())
        k += 1
    return j


def _is_label(line: str):
    """쌍점이 붙은 이름만 있는 줄인가('**코드 포인트:**')."""
    m = _LABEL_ONLY_RE.match(line)
    return m if m and (m.group("c1") or m.group("c2")) else None


def _kind(label: str) -> str:
    for k, kind in CALLOUTS:
        if label.startswith(k):
            return kind
    return "note"


def fields_to_callouts(md: str) -> str:
    """'**쉬운 정의**: …' 같은 칸을 옵시디언 콜아웃으로 바꾼다.

    칸 내용은 같은 줄의 나머지 + 빈 줄·다음 칸·제목·코드 블록 전까지 이어진 줄.
    """
    lines = str(md or "").split("\n")
    out: list = []
    i, code = 0, False
    while i < len(lines):
        ln = lines[i]
        if _FENCE_RE.match(ln):
            code = not code
            out.append(ln)
            i += 1
            continue
        m = None if code else (_FIELD_RE.match(ln) or _PLAIN_FIELD_RE.match(ln))
        # 쌍점 없는 굵은 줄은 소제목일 수 있어 상자로 만들지 않는다
        lone = None if m or code else _is_label(ln)
        if not m and not lone:
            out.append(ln)
            i += 1
            continue
        m = m or lone
        label = m.group("label").strip().rstrip(":：").strip()
        rest = m.group("rest").strip() if "rest" in m.groupdict() else ""
        body = [rest] if rest else []
        base = len(m.group("indent"))
        j = i + 1
        while j < len(lines):
            nxt = lines[j]
            # 칸 안의 '*   **예시 (표)**:' 같은 목록 속 이름 줄은 칸에 함께 담고,
            # 맨 앞의 '**주요 문법**:' 같은 이름 줄에서는 새 상자를 연다
            if (not nxt.strip() or _FIELD_RE.match(nxt) or _PLAIN_FIELD_RE.match(nxt)
                    or _HEAD_RE.match(nxt)
                    or _is_label(nxt) or _FENCE_RE.match(nxt) or nxt.lstrip().startswith(">")
                    or nxt.strip() in ("---", "***")):
                break
            # 칸 아래 들여 쓴 목록(1. 2. …)은 들여쓰기를 걷어 함께 담는다
            body.append(nxt[base:] if nxt[:base].strip() == "" else nxt.strip())
            j += 1
        if m is not lone and body:
            k = _sandwich_end(lines, j)
            if k > j:
                mid = [b.rstrip() for b in lines[j:k]]
                while mid and not mid[0].strip():
                    mid.pop(0)
                body += [""] + mid
                while body and not body[-1].strip():
                    body.pop()
                j = k
        # 상자 안에서 4칸 들여 쓴 줄은 코드 블록으로 보이므로 공통 들여쓰기를 걷는다
        tail = body[1:] if rest else body
        pad = min((len(b) - len(b.lstrip()) for b in tail if b.strip()), default=0)
        if pad:
            tail = [b[pad:] if b[:pad].strip() == "" else b.lstrip() for b in tail]
            body = ([body[0]] if rest else []) + tail
        if not body:
            # 내용 없는 이름 줄(바로 아래가 코드 블록 등) — 콜아웃으로 만들면
            # 빈 상자만 남는다. 그대로 두면 굵게만 걷힌다.
            out.append(ln)
            i += 1
            continue
        if out and out[-1].strip():
            out.append("")                     # 콜아웃끼리·글과 붙지 않게
        out.append(f"> [!{_kind(label)}] {label}")
        for b in body:
            out.append("> " + b.rstrip() if b.strip() else ">")
        out.append("")
        i = j
        # 다음 줄이 빈 줄이면 하나만 남긴다
        while i < len(lines) and not lines[i].strip() and out and not out[-1].strip():
            i += 1
    return "\n".join(out)


def drop_emphasis(md: str) -> str:
    """굵게(**·__)·기울임(*) 표시를 걷어 낸다 — 코드 블록·인라인 코드·수식 안은 그대로."""
    out = []
    for code, ln in _segments(str(md or "").split("\n")):
        if code or "*" not in ln and "__" not in ln:
            out.append(ln)
            continue
        keep: list = []

        def hold(m):
            keep.append(m.group(0))
            return f"\x00{len(keep) - 1}\x00"
        s = _CODE_SPAN_RE.sub(hold, ln)
        s = _BOLD_RE.sub(r"\1", s)
        s = _UNDER_BOLD_RE.sub(r"\1", s)
        s = _ITALIC_RE.sub(r"\1", s)
        s = re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], s)
        out.append(s)
    return "\n".join(out)


def pdf_target(pdf_name: str) -> str:
    """링크에 쓸 PDF 자리 — 노트 폴더 기준 '_강의록/파일명'."""
    return f"{PDF_DIR}/{pdf_name}" if pdf_name else ""


def link_pages(md: str, pdf_name: str) -> str:
    """교재 p.N → [[_강의록/pdf_name#page=N|교재 p.N]] — 이미 링크인 줄·제목·코드는 그대로."""
    if not pdf_name:
        return md
    target = pdf_target(pdf_name)

    def link(m, bar="|"):
        return f"[[{target}#page={int(m.group(1))}{bar}{m.group(0)}]]"
    out = []
    for code, ln in _segments(str(md or "").split("\n")):
        if code or "#page=" in ln or _HEAD_RE.match(ln) or "교재" not in ln:
            out.append(ln)
            continue
        keep: list = []

        def hold(m):
            keep.append(m.group(0))
            return f"\x00{len(keep) - 1}\x00"
        s = _CODE_SPAN_RE.sub(hold, ln)
        # 표 칸 안에서는 링크의 '|' 가 칸 나눔으로 읽히므로 '\|' 로 적는다
        bar = "\\|" if _TABLE_ROW_RE.match(ln.lstrip("> ")) else "|"
        s = _PAGE_RE.sub(lambda m: link(m, bar), s)
        out.append(re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], s))
    return "\n".join(out)


def to_obsidian(md: str, pdf_name: str = "") -> str:
    """저장 직전 정리: 칸 → 콜아웃, 굵게 걷기, 표 빈 줄, 교재 쪽 링크."""
    md = fields_to_callouts(md)
    md = drop_emphasis(md)
    md = fix_tables(md)
    return link_pages(md, pdf_name)
