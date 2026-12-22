"""의심 기출 문항을 **그 문항만 잘라 두 번 읽어** 바로잡는다 — 안 되면 원본 그림으로.

기출은 시험지 한 쪽(2단 조판)을 통째로 한 번 읽어 만들었다. 작은 ㉠~㉥ 표시를
놓치거나, 비슷한 다른 해 문제로 채워 넣은 문항이 있었다(2019-1 C프로그래밍
12~14번: 상자 표시가 문항마다 다르고 보기가 '㉠~㉣' 로 바뀜). 그래서:

  1. exam_lint 로 규칙에 어긋난 문항을 고른다(같은 상자를 쓰는 문항은 함께)
  2. 시험지에서 그 문항 자리(번호 줄 ~ 마지막 보기, 함께 쓰는 지문 포함)를 찾아
     크게 잘라 낸다 — 이 그림이 **원본**이다. 문항에 sheet_image 로 남긴다
  3. 잘라 낸 그림을 AI 에게 **두 번 따로** 읽힌다
  4. 두 번이 글자 하나까지 같고(표시·보기·상자) 규칙 검사도 통과하면 그것으로
     고친다. 아니면 글을 믿지 않는다 — trust='image' 로 두어 화면·PDF 가
     **원본 그림을 문제로** 보여 준다

순수 로직(단위테스트 대상): signature · agree · apply_reading · crop_rect
IO: question_boxes · crop_question · read_crop · regrade_bank
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import exam_lint as lint

SHEET_FIELD = "sheet_image"     # 문항 자리를 잘라 낸 원본 그림 파일 이름
TRUST_FIELD = "trust"           # 'image' 면 글을 믿지 않고 원본 그림으로 푼다
BOX_CACHE = "문항자리.json"      # AI 가 찾은 문항 자리(시험지 옆에 둔다)
CROP_ZOOM = 3.0                 # 잘라 낸 문항을 그리는 배율
TOP_PAD = 6.0                   # 문항 위로 더 둘 폭(pt)
NEXT_GAP = 3.0                  # 다음 문항 바로 위에서 멈출 폭(pt)
BOTTOM_PAD = 30.0               # 단의 마지막 문항 아래로 더 볼 폭(pt)
FLOOR_PAD = 8.0                 # 본문 마지막 네모 아래로 더 볼 폭(pt) — 꼬리말 앞까지
SUBJECT_PAGE = 0.17             # 왼쪽 단 첫 문항이 이보다 아래면 과목이 시작하는 쪽(높이 비율)
SHEET_HEAD = 0.115              # 그런 쪽의 머리글 표가 끝나는 자리(높이 비율)
CONTINUE_GAP = 20.0             # 다음 단 첫 문항이 이만큼 내려와 있으면 앞 문항이 넘어온 것(pt)
# 고쳐 쓰면 함께 버리는 것 — 틀린 문항을 두고 만든 것이다
STALE_KEYS = ("explanation", "chat")
NOT_REGRADE = ("numbering",)    # 다시 읽어서는 고칠 수 없는 문제

QBOX_PROMPT = """이것은 한국방송통신대학교 기말시험 문제지 한 쪽이다(보통 2단 조판).

이 쪽의 **모든 문항**과, 여러 문항이 함께 쓰는 **지문**의 자리를 찾아라.
  · 문항: 문항 번호가 있는 줄부터 그 문항의 마지막 보기(④)까지
      {{"no": 12, "box": [y0, x0, y1, x1]}}
  · 지문: '※ (12~14) …' 줄부터 그 지문의 상자·그림 끝까지
      {{"lo": 12, "hi": 14, "box": [y0, x0, y1, x1]}}

box 는 쪽 전체를 0~1000 으로 본 값으로, [위, 왼쪽, 아래, 오른쪽] 차례다.
머리말·쪽 번호·과목 안내 상자는 넣지 마라. JSON 배열만 출력하라."""

READ_PROMPT = """이 그림은 한국방송통신대학교 '{course}' 기말시험 문제지에서 {no}번
문항 부분만 잘라 낸 것이다(위에 함께 쓰는 지문이 있을 수 있다).

{no}번 문항을 **보이는 그대로** JSON 하나로 옮겨라:
{{"no": {no}, "intro": "", "question": "", "code": "",
  "options": [{{"no": 1, "text": ""}}, {{"no": 2, "text": ""}},
              {{"no": 3, "text": ""}}, {{"no": 4, "text": ""}}],
  "options_are_images": false}}

반드시 지킬 것:
1. 글자를 한 자도 바꾸지 마라. 고쳐 쓰거나 다른 해 시험에서 본 문제로 채우지 마라.
2. 상자(코드) 줄 끝의 ㉠·㉡ 같은 표시, (가)·[가] 표시는 **그 줄 끝에 그대로** 적는다.
   동그라미 안 글자를 똑똑히 가려라: ㉠㉡㉢㉣㉤ 은 'ㄱㄴㄷㄹㅁ'(자음),
   ㉮㉯㉰㉱㉲ 는 '가나다라마'(글자)다. 그림·물음에 ㉮ 가 있으면 ㉠ 으로 쓰지 마라.
   표시 앞의 '-----' 줄표는 적지 않는다. 표시가 없는 줄에 표시를 붙이지 마라.
3. 보기는 ①②③④ 의 글을 그대로. 보기가 ㉡·㉢ 처럼 표시이면 그 표시를 그대로 적는다.
4. 보기가 그림이라 글로 옮길 수 없으면 text 를 "" 로 두고 options_are_images 를 true 로.
5. intro 에는 '※ (12~14) …' 같은 함께 쓰는 지문의 글을, code 에는 상자 안 코드를 넣는다.
6. 문항 번호·배점 '(2점)' 은 question 에 넣지 않는다.
JSON 만 출력하라."""


# ---------------------------------------------------------------------------
# 순수 로직
# ---------------------------------------------------------------------------
def _norm(text) -> str:
    """견줄 때의 모양 — 띄어쓰기·줄표·배점은 따지지 않는다."""
    s = str(text or "")
    s = re.sub(r"\(\s*\d+\s*점\s*\)", "", s)
    s = re.sub(r"[-–—]{3,}", "", s)
    return re.sub(r"\s+", "", s)


def signature(q) -> tuple:
    """두 읽기가 같은지 견줄 열쇠 — 물음·상자(표시의 자리까지)·지문·보기."""
    q = q or {}
    return (_norm(q.get("question")),
            lint.strip_marks(q.get("code")),
            tuple(lint.mark_lines(q.get("code"))),
            _norm(q.get("intro")),
            tuple(_norm(o.get("text")) for o in q.get("options") or []),
            bool(q.get("options_are_images")))


def agree(a, b) -> bool:
    """두 번 읽은 것이 글자 하나까지 같은가(띄어쓰기·줄표는 빼고)."""
    return bool(a) and bool(b) and signature(a) == signature(b)


_CIRCLED = re.compile(r"[①-⑳]")


def _bare(q) -> str:
    """표시(㉠·⑦·(가)…)와 빈칸을 모두 걷어 낸 문항 글 — 표시 밖 글자만 견준다."""
    q = q or {}
    parts = [str(q.get(k) or "") for k in ("question", "code", "intro")]
    parts += [str(o.get("text") or "") for o in q.get("options") or []]
    text = re.sub(r"\(\s*\d+\s*점\s*\)", "", "\n".join(parts))   # 배점
    return _CIRCLED.sub("", lint.strip_marks(text))


def same_but_marks(old, new) -> bool:
    """두 문항이 표시만 다르고 나머지 글자는 같은가."""
    return _bare(old) == _bare(new)


def apply_reading(q, got) -> dict:
    """믿을 만한 읽기로 문항을 고친 **새 dict**. 정답 번호·강은 지킨다.

    물음·상자·보기가 바뀌었으면 해설과 대화는 버린다 — 틀린 문항을 두고 쓴 것이다.
    """
    new = dict(q)
    for k in ("question", "code", "intro"):
        new[k] = str(got.get(k) or "").strip()
    new["options"] = [{"no": int(o.get("no") or i + 1),
                       "text": str(o.get("text") or "").strip()}
                      for i, o in enumerate(got.get("options") or [])]
    if signature(new) != signature(q):
        for k in STALE_KEYS:
            new.pop(k, None)
    new.pop(TRUST_FIELD, None)
    new["double_read"] = "Y"        # 원본에서 두 번 읽어 확인했다
    return new


def _column(box, width: float):
    """그 네모가 든 단 — 왼쪽 0, 오른쪽 1(가운데를 크게 걸치면 None)."""
    mid = width / 2
    if box[0] < mid - 30 and box[2] > mid + 30:
        return None
    return 0 if (box[0] + box[2]) / 2 < mid else 1


def crop_rects(no, boxes, width: float, height: float) -> list:
    """잘라 낼 네모들 [(x0, y0, x1, y1)] — 위에서 아래로 이어 붙일 차례.

    boxes = {"q": {번호: (x0,y0,x1,y1)}, "shared": [(lo, hi, (x0,y0,x1,y1))]}

    문항 자리는 그 문항의 위에서 **같은 단 다음 문항의 위** 바로 앞까지 —
    AI 네모가 아래를 덜 잡아도 보기가 잘리지 않는다. 함께 쓰는 지문이 있으면
    지문을 따로 잘라 앞에 붙인다(13번 그림에 12번이 끼어들지 않게).
    """
    qb = (boxes or {}).get("q") or {}
    box = qb.get(no)
    if box is None:
        return []
    col = _column(box, width)
    if col is None:
        cx0, cx1 = 8.0, width - 8.0
    else:
        cx0, cx1 = (8.0, width / 2 - 4) if col == 0 else (width / 2 + 4,
                                                         width - 8.0)
    tops = [b[1] for n, b in qb.items()
            if n != no and _column(b, width) == col and b[1] > box[1] + 5]
    shared = [(lo, hi, sb) for lo, hi, sb in (boxes or {}).get("shared") or []
              if _column(sb, width) == col]
    tops += [sb[1] for lo, hi, sb in shared
             if not lo <= no <= hi and sb[1] > box[1] + 5]
    # 단의 마지막 문항은 본문 끝(height — crop_question 이 꼬리말 앞 위치를 준다)까지.
    # AI 네모는 아래를 덜 잡는다: 자료구조 2016-2 45번은 네모가 보기 ①에서 끝나
    # ②~④ 가 잘렸다.
    bottom = (min(tops) - NEXT_GAP) if tops else height
    own = (cx0, max(0.0, box[1] - TOP_PAD), cx1, max(bottom, box[3]))
    out = []
    for lo, hi, sb in shared:
        if lo <= no <= hi and sb[1] < box[1]:
            # 지문의 아래 = 지문 뒤 첫 문항의 위(지문 네모가 짧게 잡혀도)
            after = [b[1] for n, b in qb.items()
                     if _column(b, width) == col and b[1] > sb[1] + 5]
            end = (min(after) - NEXT_GAP) if after else sb[3]
            passage = (cx0, max(0.0, sb[1] - TOP_PAD), cx1, max(end, sb[3]))
            if passage[3] >= own[1] - 2:     # 바로 붙어 있으면 한 장으로
                own = (cx0, passage[1], cx1, own[3])
            else:
                out.append(passage)
            break
    out.append(own)
    return out


def crop_rect(no, boxes, width: float, height: float):
    """crop_rects 의 마지막(문항 자신) — 지문이 붙어 있으면 지문부터."""
    rects = crop_rects(no, boxes, width, height)
    return rects[-1] if rects else None


# ---------------------------------------------------------------------------
# IO
# ---------------------------------------------------------------------------
def _cache_path(pdf) -> Path:
    return Path(pdf).parent / BOX_CACHE


def _load_cache(pdf) -> dict:
    try:
        data = json.loads(_cache_path(pdf).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def pages_with_gaps(pages: dict, nos) -> list:
    """nos 가운데 자리를 못 찾은 번호가 있을 법한 쪽 — 앞뒤 번호가 있는 쪽."""
    found = {n: pg for pg, v in pages.items() for n in v.get("q") or {}}
    out = set()
    for n in nos or []:
        if n in found:
            continue
        after = [m for m in found if m > n]
        before = [m for m in found if m < n]
        if after:
            out.add(found[min(after)])
        if before:
            out.add(found[max(before)])
    return sorted(out)


def question_boxes(client, pdf, on_event=None, nos=None) -> dict:
    """시험지의 {쪽: {"q": {번호: 네모}, "shared": [(lo, hi, 네모)]}} (쪽 좌표).

    AI 가 찾은 것은 시험지 옆 문항자리.json 에 적어 두고 다시 쓴다.
    """
    import exam_figure as ef
    from google.genai import types

    from pdf_render import render_page
    from summarize import MAX_OUTPUT_TOKENS, _resp_text, generate

    pdf = Path(pdf)
    cache = _load_cache(pdf)
    got = cache.get(pdf.name) or {}
    try:
        size = pdf.stat().st_size
    except OSError:
        return {}
    out: dict = {}
    if got.get("size") == size and got.get("pages"):
        out = {int(k): {"q": {int(n): tuple(b) for n, b in v["q"].items()},
                        "shared": [(a, b, tuple(c)) for a, b, c in v["shared"]]}
               for k, v in got["pages"].items()}
    fitz = ef._fitz()
    with fitz.open(pdf) as doc:
        # 처음 보는 쪽과, 지난번에 AI 가 아무것도 못 찾은 쪽만 묻는다 — 빈 쪽을
        # 그대로 두면 그 쪽 문항은 영영 자를 수 없다(자료구조 2018-2 2·3쪽).
        todo = [i for i in range(doc.page_count)
                if not (out.get(i) or {}).get("q")]
        # 있어야 할 번호(nos)를 못 찾은 쪽은 한 번 더 묻고 찾은 것을 보탠다
        todo += [i for i in pages_with_gaps(out, nos) if i not in todo]
        for i in todo:
            w, h = doc[i].rect.width, doc[i].rect.height
            img = render_page(pdf, i, 2.0, fmt="png")
            try:
                resp = generate(client, [types.Part.from_bytes(
                    data=img, mime_type="image/png"), QBOX_PROMPT],
                    on_event=on_event, config=types.GenerateContentConfig(
                        max_output_tokens=MAX_OUTPUT_TOKENS))
                items = ef.parse_boxes(_resp_text(resp))
            except Exception:  # noqa: BLE001 - 한 쪽 실패가 전체를 막지 않게
                items = []
            page = out.get(i) or {"q": {}, "shared": []}
            for it in items:
                box = ef.scale_box(it["box"], w, h)
                if not box:
                    continue
                if len(it["nos"]) == 1:
                    page["q"].setdefault(it["nos"][0], box)
                elif not any(a == it["nos"][0] and b == it["nos"][-1]
                             for a, b, _c in page["shared"]):
                    page["shared"].append((it["nos"][0], it["nos"][-1], box))
            out[i] = page
    if todo:
        cache[pdf.name] = {"size": size, "pages": {
            str(k): {"q": {str(n): list(b) for n, b in v["q"].items()},
                     "shared": [[a, b, list(c)] for a, b, c in v["shared"]]}
            for k, v in out.items()}}
        try:
            _cache_path(pdf).write_text(json.dumps(
                cache, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
    return out


def passage_elsewhere(no, pages: dict, page_no: int, rects) -> tuple | None:
    """그 문항이 쓰는 지문이 **다른 단이나 앞 쪽**에 있으면 (쪽, 네모) — 없으면 None.

    2014-1 C프로그래밍 12·13번: '※ (11~13)' 지문은 앞 쪽 오른쪽 단 맨 아래,
    문항은 다음 쪽에 있었다. 문항 자리만 자르면 프로그램 없는 물음만 남는다.
    """
    for pg, boxes in sorted(pages.items()):
        for lo, hi, sb in boxes.get("shared") or []:
            if not lo <= no <= hi:
                continue
            inside = pg == page_no and any(
                r[1] - 1 <= sb[1] <= r[3] for r in rects)
            if not inside:
                return pg, sb
    return None


def _tops(boxes, width: float, col) -> list:
    """그 쪽 그 단(col=None 이면 두 단 모두)의 문항·지문 네모 위 끝들."""
    every = list((boxes.get("q") or {}).values()) + [
        sb for _lo, _hi, sb in boxes.get("shared") or []]
    return [b[1] for b in every if col is None or _column(b, width) == col]


def body_limits(pages: dict, height: float) -> tuple:
    """시험지 본문의 (위, 아래) — 모든 쪽 문항·지문 네모에서. 쪽 머리줄과 꼬리말
    ('철학의이해, 자료구조 6-4')이 잘라 낸 그림에 끼지 않게 한다."""
    tops, bottoms = [], []
    for boxes in pages.values():
        every = list((boxes.get("q") or {}).values()) + [
            sb for _lo, _hi, sb in boxes.get("shared") or []]
        tops += [b[1] for b in every]
        bottoms += [b[3] for b in every]
    if len(tops) < 3:
        return 0.0, height
    return min(tops), min(height, max(bottoms) + FLOOR_PAD)


def continuation(no, pages: dict, page_no: int, width: float, height: float):
    """그 문항이 단 끝에서 **다음 단·다음 쪽으로 넘어가면** (쪽, 네모) — 아니면 None.

    자료구조 2019-2 40번: 왼쪽 단 맨 아래에서 시작해 보기 그림 ①~④ 가 오른쪽
    단 맨 위(41번 앞)로 넘어갔다. 문항 자리만 자르면 보기 없는 물음만 남는다.
    다음 단의 첫 문항이 본문 위 끝보다 한참 아래에서 시작하면, 그 위의 빈자리가
    넘어온 부분이다. (첫 쪽 왼쪽 단은 과목 안내 상자가 있어 늦게 시작하므로
    본문 위 끝은 모든 쪽을 통틀어 잡는다.)
    """
    boxes = pages.get(page_no) or {}
    box = (boxes.get("q") or {}).get(no)
    col = _column(box, width) if box else None
    if box is None or col is None:
        return None
    if any(t > box[1] + 5 for t in _tops(boxes, width, col)):
        return None                       # 같은 단에 다음 문항이 있다
    pg, ncol = (page_no, 1) if col == 0 else (page_no + 1, 0)
    nxt = pages.get(pg)
    if not nxt:
        return None
    mine = _tops(nxt, width, ncol)
    if not mine:
        return None
    start = body_limits(pages, height)[0]
    # 과목이 시작하는 쪽은 맨 위에 머리글 표(학과·학번·감독관)가 있다 — 그 자리를
    # 넘어온 보기로 보고 붙였다(알고리즘 2019-1 9번). 왼쪽 단 첫 문항이 과목 안내
    # 상자만큼 내려와 있으면 그런 쪽이다.
    left = _tops(nxt, width, 0)
    if ncol == 1 and left and min(left) > SUBJECT_PAGE * height:
        start = max(start, SHEET_HEAD * height)
    first = min(mine)
    if first - start < CONTINUE_GAP:
        return None
    cx0, cx1 = (8.0, width / 2 - 4) if ncol == 0 else (width / 2 + 4,
                                                       width - 8.0)
    return pg, (cx0, max(0.0, start - TOP_PAD), cx1, first - NEXT_GAP)


def _passage_rect(sb, boxes, width: float, height: float):
    """지문 자리 — 지문 위에서 같은 단 다음 문항 위 바로 앞까지(없으면 쪽 끝)."""
    col = _column(sb, width)
    cx0, cx1 = ((8.0, width / 2 - 4) if col == 0 else
                (width / 2 + 4, width - 8.0) if col == 1 else (8.0, width - 8))
    after = [b[1] for _n, b in (boxes.get("q") or {}).items()
             if _column(b, width) == col and b[1] > sb[1] + 5]
    end = (min(after) - NEXT_GAP) if after else min(height, sb[3] + BOTTOM_PAD)
    return (cx0, max(0.0, sb[1] - TOP_PAD), cx1, max(end, sb[3]))


def trim_rules(im, ink: int = 200, thin: int = int(2 * CROP_ZOOM)):
    """그림 맨 위의 가는 가로줄(쪽 머리 밑줄)과 빈 줄을 걷어 낸다."""
    gray = im.convert("L")
    w, h = gray.size
    px = gray.load()
    y = 0
    while y < h:
        if not any(px[x, y] < ink for x in range(0, w, 2)):
            y += 1
            continue
        end = y
        while end < h and any(px[x, end] < ink for x in range(0, w, 2)):
            end += 1
        if end - y > thin:
            break
        y = end                           # 가는 줄 — 건너뛴다
    top = max(0, y - int(TOP_PAD * CROP_ZOOM / 2))
    return im.crop((0, top, w, h)) if top < h else im


def trim_footer_rule(im, ink: int = 200, thin: int = int(2 * CROP_ZOOM)):
    """맨 아래에 **떨어져** 있는 가는 가로줄(꼬리말 위 줄)을 걷어 낸다.

    상자 밑변은 바로 위에 옆선이 이어져 있어 떨어져 있지 않으므로 남는다.
    """
    gray = im.convert("L")
    w, h = gray.size
    px = gray.load()
    inked = lambda y: any(px[x, y] < ink for x in range(0, w, 2))  # noqa: E731
    y = h - 1
    while y >= 0 and not inked(y):
        y -= 1
    end = y
    while y >= 0 and inked(y):
        y -= 1
    if end < 0 or end - y > thin:
        return im
    gap = y
    while gap >= 0 and not inked(gap):
        gap -= 1
    if y - gap < int(2 * CROP_ZOOM):
        return im                         # 붙어 있다 — 상자 밑변
    return im.crop((0, 0, w, min(h, gap + 1 + int(TOP_PAD * CROP_ZOOM / 2))))


def crop_question(pdf, pages: dict, no: int):
    """그 문항을 잘라 낸 PNG bytes 와 (쪽, 네모들) — 못 찾으면 (b'', None).

    지문을 따로 잘랐으면 지문 → 문항 차례로 위아래로 이어 붙인다. 지문이 다른
    단·앞 쪽에 있어도 찾아 붙인다.
    """
    import io

    import exam_figure as ef
    from PIL import Image

    fitz = ef._fitz()

    def render(doc, pg, rect):
        page = doc[pg]
        clip = fitz.Rect(*rect) & page.rect
        pix = page.get_pixmap(matrix=fitz.Matrix(CROP_ZOOM, CROP_ZOOM),
                              clip=clip)
        return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")

    for page_no, boxes in sorted(pages.items()):
        if no not in boxes.get("q", {}):
            continue
        with fitz.open(pdf) as doc:
            page = doc[page_no]
            w, h = page.rect.width, page.rect.height
            floor = body_limits(pages, h)[1]
            rects = crop_rects(no, boxes, w, floor)
            if not rects:
                continue
            parts = []
            far = passage_elsewhere(no, pages, page_no, rects)
            if far is not None:
                fpg, sb = far
                fp = doc[fpg]
                parts.append(render(doc, fpg, _passage_rect(
                    sb, pages.get(fpg) or {}, fp.rect.width,
                    min(fp.rect.height, floor))))
            parts += [trim_footer_rule(render(doc, page_no, r))
                      for r in rects]
            more = continuation(no, pages, page_no, w, h)
            if more is not None:
                parts.append(trim_rules(render(doc, more[0], more[1])))
        width = max(im.width for im in parts)
        sheet = Image.new("RGB", (width, sum(im.height for im in parts)),
                          "white")
        y = 0
        for im in parts:
            sheet.paste(im, (0, y))
            y += im.height
        buf = io.BytesIO()
        sheet.save(buf, "PNG")
        return buf.getvalue(), (page_no, [tuple(r) for r in rects])
    return b"", None


def read_crop(client, png: bytes, course: str, no: int, model=None,
              on_event=None) -> dict:
    """잘라 낸 문항 그림을 한 번 읽는다 → 문항 dict(못 읽으면 {})."""
    from google.genai import types

    from summarize import MAX_OUTPUT_TOKENS, _resp_text, generate

    try:
        resp = generate(client, [types.Part.from_bytes(
            data=png, mime_type="image/png"),
            READ_PROMPT.format(course=course, no=no)], model=model,
            on_event=on_event, config=types.GenerateContentConfig(
                max_output_tokens=MAX_OUTPUT_TOKENS))
        s = _resp_text(resp).strip()
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s).strip()
        got = json.loads(s[s.find("{"):s.rfind("}") + 1])
    except Exception:  # noqa: BLE001 - 못 읽으면 합의가 안 된 것으로
        return {}
    if not isinstance(got, dict) or int(got.get("no") or -1) != int(no):
        return {}
    import exam_verify as ev
    return ev.tidy(got)


def two_readings(client, png: bytes, course: str, no: int, on_event=None):
    """서로 다른 모델로 두 번 읽는다(같은 버릇으로 같이 틀리지 않게)."""
    from summarize import first_model, model_chain

    a_model = first_model()
    b_model = next((m for m in model_chain() if m != a_model
                    and "lite" not in m), a_model)
    a = read_crop(client, png, course, no, a_model, on_event)
    b = read_crop(client, png, course, no, b_model, on_event)
    return a, b


def regrade_bank(client, bank: dict, pdf, quiz_dir, only=None,
                 on_event=None) -> dict:
    """규칙에 어긋난 문항(only 를 주면 그 qid 들)을 다시 읽어 고친다.

    → {"fixed": [...], "image": [...], "skipped": [...]} (bank 는 제자리에서 고친다)
    """
    import quiz_intro as qi

    log = on_event or (lambda _m: None)
    if only is not None:
        flagged = set(only)
    else:
        # 번호가 비거나 겹친 것은 다시 읽어 고칠 일이 아니다(빠진 문항 채우기는
        # verify_exams 의 몫이다)
        flagged = {qid for qid, probs in lint.check_bank(bank).items()
                   if any(kind not in NOT_REGRADE for kind, _w in probs)}
    qs = bank.get("questions") or []
    result = {"fixed": [], "image": [], "skipped": []}
    if not flagged:
        return result
    pages = question_boxes(client, pdf, on_event)
    readings: dict = {}
    for i, q in enumerate(qs):
        qid = str(q.get("qid"))
        if qid not in flagged:
            continue
        no = lint.q_no(q)
        png, where = crop_question(pdf, pages, no) if no else (b"", None)
        if not png:
            result["skipped"].append(qid)
            log(f"   {qid}: 시험지에서 문항 자리를 찾지 못했습니다")
            continue
        name = qi.image_name(bank.get("course"), bank.get("seq"),
                             f"{qid}_원본")
        qi.save_image(quiz_dir, name, png)
        q[SHEET_FIELD] = name
        a, b = two_readings(client, png, str(bank.get("course") or ""), no,
                            on_event)
        readings[i] = (a, b)
    # 합의된 것만 넣어 보고, 규칙 검사(같은 상자끼리 포함)를 통과하는지 본다
    trial = [dict(q) for q in qs]
    for i, (a, b) in readings.items():
        if agree(a, b):
            trial[i] = apply_reading(qs[i], a)
    still = lint.check_bank({**bank, "questions": trial})
    for i, (a, b) in readings.items():
        qid = str(qs[i].get("qid"))
        if qs[i].get("intro_image") and lint.figure_marks(trial[i]):
            # 그림 속 표시를 가리키는 문항 — 두 번 같아도 믿지 않는다(두 모델이
            # 같은 글자로 잘못 읽었다). 원본 그림으로 낸다.
            qs[i][TRUST_FIELD] = "image"
            result["image"].append(qid)
            log(f"   {qid}: 그림 속 표시를 가리키는 문항 — 원본 그림으로 풀게 합니다")
            continue
        if agree(a, b) and qid not in still and not same_but_marks(
                qs[i], trial[i]):
            # 두 번 같게 읽었어도 처음 옮긴 글과 **표시 밖 글자**가 다르면 세 번
            # 읽은 것이 갈린 것이다. 2017-2-59: 두 모델이 모두 'AddQueue(q,v)'
            # 에 원본에 없는 ';' 를 붙였다. 원본 그림으로 낸다.
            qs[i][TRUST_FIELD] = "image"
            result["image"].append(qid)
            log(f"   {qid}: 처음 옮긴 글과 표시 밖 글자가 다릅니다 — 원본 그림으로 "
                "풀게 합니다")
        elif agree(a, b) and qid not in still:
            qs[i] = trial[i]
            qs[i][SHEET_FIELD] = trial[i].get(SHEET_FIELD) or qs[i].get(
                SHEET_FIELD)
            result["fixed"].append(qid)
            log(f"   {qid}: 두 번 읽어 같았고 규칙도 맞습니다 — 고쳤습니다")
        else:
            qs[i][TRUST_FIELD] = "image"
            result["image"].append(qid)
            why = ("두 번 읽은 것이 서로 다릅니다" if not agree(a, b)
                   else "고쳐도 규칙에 어긋납니다")
            log(f"   {qid}: {why} — 원본 그림으로 풀게 합니다")
    bank["questions"] = qs
    return result
