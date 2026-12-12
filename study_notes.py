"""강의 노트(예습노트 md) → 개념 카드 — 학습 데스크의 '개념' 화면 재료.

예습노트는 개념마다 같은 틀로 쓰여 있다:

    ### 결측치(Missing Value) 찾기
    🎬 [00:02:53]
    ![[오픈소스기반데이터분석_7강_00-02-53.jpg|695]]
    **쉬운 정의**: …
    **왜 필요한가 / 어디에 쓰나**: …
    **직관·비유·예시**: …
    **헷갈리기 쉬운 점**: …

새로 만드는 노트는 칸이 옵시디언 콜아웃이다(note_format.to_obsidian):

    > [!info] 쉬운 정의
    > …

두 모양을 모두 읽는다. 칸이 아닌 콜아웃(실행 결과·코드 설명…)은 '이름:' 줄과
내용을 그 밖의 글로 담는다. '[[_강의록/…pdf#page=5|교재 p.5]]' 링크는 글자만 남긴다.

그래서 개념 카드는 AI 없이 노트에서 바로 뽑는다. '## 실습…' 아래는 실습
(코드와 실행 팁), '## 한눈에 정리' 는 요약, '## 예습 체크리스트' 는 떠올려
보기 질문이다.

순수 함수만 있다(파일을 읽는 일은 load_course_notes).
"""
from __future__ import annotations

import re
from pathlib import Path

FIELDS = (
    ("쉬운 정의", "define"),
    ("왜 필요한가", "why"),
    ("직관·비유", "analogy"),        # '직관·비유·예시' 도 이것으로 시작한다
    ("헷갈리기 쉬운 점", "confuse"),
)
# '**쉬운 정의**: …' 또는 '- **쉬운 정의**: …'(강마다 쓴 모양이 다르다)
_FIELD_RE = re.compile(r"^(?:[-*]\s+)?\*\*("
                       + "|".join(re.escape(k) for k, _ in FIELDS)
                       + r")[^*]*\*\*\s*[:：]?\s*(.*)$")
# 굵게를 걷어 낸 노트의 목록 속 칸: '    *   쉬운 정의: …'
_PLAIN_FIELD_RE = re.compile(r"^(?:[-*+]\s+)?("
                             + "|".join(re.escape(k) for k, _ in FIELDS)
                             + r")[^:：\n*]{0,20}[:：]\s*(.*)$")
# '> [!info] 쉬운 정의' (접기 표시 +/- 도 받는다)
_CALLOUT_RE = re.compile(r"^>\s*\[!([\w-]+)\][+-]?\s*(.*)$")
_QUOTE_RE = re.compile(r"^>\s?(.*)$")
_LINK_RE = re.compile(r"(?<!!)\[\[[^\]|]*\|([^\]]+)\]\]")
_TS_RE = re.compile(r"🎬\s*\[(\d{1,2}:\d{2}:\d{2})\]")
_IMG_RE = re.compile(r"!\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]")
_TITLE_RE = re.compile(r"^#\s+(.+?)\s+(\d{1,2})강\s*[-–—:]\s*(.+?)\s*$")
_LIST_RE = re.compile(r"^\s*(?:[*\-+]|\d+[.)])\s+(.*)$")

SUMMARY_HEADS = ("한눈에 정리", "핵심 정리", "요약")
EXPLAIN_GROUP = "이해하기 쉽게"   # '# 이해하기 쉽게 설명' 처럼 뒤에 덧붙인 풀이
CHECK_HEADS = ("예습 체크리스트", "체크리스트", "확인 질문")
PRACTICE_HEAD = "실습"


def _frontmatter(lines) -> tuple[dict, int]:
    """맨 앞 --- … --- 속성과 그 다음 줄 번호."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    meta = {}
    for i in range(1, len(lines)):
        s = lines[i].strip()
        if s == "---":
            return meta, i + 1
        if ":" in s:
            k, v = s.split(":", 1)
            meta[k.strip()] = v.strip()
    return {}, 0


def _field_key(label: str) -> str | None:
    for k, key in FIELDS:
        if label.startswith(k):
            return key
    return None


def _new_item(name: str) -> dict:
    return {"name": name, "ts": "", "img": "", "define": "", "why": "",
            "analogy": "", "confuse": "", "code": [], "text": []}


def _clean(text: str) -> str:
    # 줄 끝 공백만 지운다 — 빈 줄(문단 경계)은 남겨야 첫 문단을 가를 수 있다
    text = _LINK_RE.sub(r"\1", str(text or ""))
    return re.sub(r"[ \t]+\n", "\n", text).strip()


def parse_note(md: str) -> dict:
    """노트 한 편 → {lec, course, title, groups, summary, checklist}.

    groups = [{"name", "practice", "items": [개념 카드]}]
    개념 카드 = {"id", "name", "ts", "img", "define", "why", "analogy",
                 "confuse", "code": [코드], "text": "그 밖의 글"}
    """
    lines = str(md or "").replace("\r\n", "\n").split("\n")
    meta, start = _frontmatter(lines)
    out = {"lec": 0, "course": meta.get("과목", ""), "title": "",
           "groups": [], "summary": [], "checklist": []}
    try:
        out["lec"] = int(meta.get("강번호") or 0)
    except ValueError:
        out["lec"] = 0
    group = None
    item = None
    field = None            # 이어지는 줄을 붙일 칸
    section = None          # None | "summary" | "checklist"
    in_code = False
    code_buf: list = []
    quote = False           # 콜아웃 안('> …' 줄)

    def close_item():
        nonlocal item, field
        if item is not None and group is not None:
            item["text"] = _clean("\n".join(item["text"]))
            for _k, key in FIELDS:
                item[key] = _clean(item[key])
            if not item["define"] and item["text"] and not group["practice"]:
                # 칸 없이 줄글로 쓴 강(5강) — 첫 문단을 정의로 본다
                first, _sep, rest = item["text"].partition("\n\n")
                item["define"], item["text"] = first.strip(), rest.strip()
            group["items"].append(item)
        item = None
        field = None

    for raw in lines[start:]:
        line = raw.rstrip()
        if in_code:
            if line.strip().startswith("```"):
                in_code = False
                code = "\n".join(code_buf).strip("\n")
                if item is not None and code.strip():
                    item["code"].append(code)
                code_buf = []
            else:
                code_buf.append(raw)
            continue
        if line.strip().startswith("```"):
            in_code = True
            code_buf = []
            field = None
            continue
        if line.startswith("# ") and out["title"]:
            # 제목 뒤의 '# …' — 덧붙인 풀이. 그 아래 '## ' 하나하나가 카드다.
            close_item()
            section = "explain"
            group = {"name": line[2:].strip(), "practice": False,
                     "explain": True, "items": []}
            out["groups"].append(group)
            continue
        m = _TITLE_RE.match(line)
        if m and not out["title"]:
            out["title"] = m.group(3)
            out["course"] = out["course"] or m.group(1)
            if not out["lec"]:
                out["lec"] = int(m.group(2))
            continue
        if line.startswith("## ") and section == "explain":
            close_item()
            item = _new_item(line[3:].strip())
            continue
        if line.startswith("## "):
            close_item()
            head = line[3:].strip()
            if any(head.startswith(h) for h in SUMMARY_HEADS):
                section, group = "summary", None
            elif any(head.startswith(h) for h in CHECK_HEADS):
                section, group = "checklist", None
            else:
                section = None
                group = {"name": head,
                         "practice": head.startswith(PRACTICE_HEAD),
                         "items": []}
                out["groups"].append(group)
            continue
        if section in ("summary", "checklist"):
            lm = _LIST_RE.match(line)
            if lm and lm.group(1).strip():
                out[section].append(lm.group(1).strip())
            continue
        if line.startswith("### "):
            close_item()
            if group is None:
                group = {"name": "", "practice": False, "items": []}
                out["groups"].append(group)
            item = _new_item(line[4:].strip())
            continue
        if item is None:
            continue
        if line.strip() in ("---", "***"):
            field = None
            continue
        co = _CALLOUT_RE.match(line.strip())
        if co:
            label = co.group(2).strip().rstrip(":：").strip()
            field = _field_key(label)
            quote = True
            if field:
                item[field] = ""
            elif label:
                item["text"].append(label + ":")
            continue
        if quote and line.strip().startswith(">"):
            # 콜아웃 안 — '> ' 를 떼고 아래의 보통 줄처럼 읽는다(빈 줄은 칸 안의 문단 경계)
            line = _QUOTE_RE.match(line.strip()).group(1).rstrip()
            if not line.strip():
                if field:
                    item[field] += "\n"
                else:
                    item["text"].append("")
                continue
        elif quote:
            quote = False
            field = None
        ts = _TS_RE.search(line)
        if ts and not item["ts"]:
            item["ts"] = ts.group(1)
            continue
        img = _IMG_RE.search(line)
        if img and line.strip().startswith("!["):
            if not item["img"]:
                item["img"] = img.group(1).strip()
            continue
        fm = _FIELD_RE.match(line.strip()) or _PLAIN_FIELD_RE.match(line.strip())
        if fm:
            field = _field_key(fm.group(1))
            if field:
                item[field] = fm.group(2).strip()
            continue
        if not line.strip():
            field = None
            item["text"].append("")
            continue
        if field:
            item[field] += "\n" + line.strip()
        else:
            item["text"].append(line)
    close_item()
    lec = out["lec"]
    n = 0
    for g in out["groups"]:
        g["items"] = [it for it in g["items"]
                      if it["define"] or it["code"] or it["text"]]
        for it in g["items"]:
            n += 1
            it["id"] = f"L{lec:02d}-{n:02d}"
    out["groups"] = [g for g in out["groups"] if g["items"]]
    return out


def concepts(note: dict) -> list:
    """실습이 아닌 개념 카드만(쉬운 정의가 있는 것)."""
    return [it for g in note.get("groups") or []
            if not g.get("practice") and not g.get("explain")
            for it in g["items"] if it.get("define")]


def note_files(notes_dir, course: str) -> list:
    """그 과목의 예습노트 [(강 번호, 경로)] — 강 번호 순."""
    out = []
    pat = re.compile(re.escape(course) + r"\s+(\d{1,2})강\b")
    for p in Path(notes_dir).glob(f"{course} *강*.md"):
        m = pat.match(p.stem)
        if m:
            out.append((int(m.group(1)), p))
    return sorted(out)


def load_course_notes(notes_dir, course: str) -> list:
    """그 과목 노트를 모두 읽어 parse_note 결과 목록으로(강 번호 순).

    한 강에 영상이 둘이면 노트도 둘이다(자료구조 '1강 - …' 과 '1강 - …_ (2)').
    같은 강의 노트는 한 강으로 합치고, 카드마다 자기 노트 파일(path)을 단다 —
    옵시디언 링크가 그 카드가 들어 있는 노트로 가야 한다.
    """
    by_lec: dict = {}
    for lec, p in note_files(notes_dir, course):
        try:
            note = parse_note(p.read_text(encoding="utf-8"))
        except OSError:
            continue
        note["lec"] = note.get("lec") or lec
        note["file"] = p.name
        note["path"] = str(p)
        if not note.get("title"):
            # 제목 줄 모양이 다른 노트 — 파일 이름 '과목 2강 - 배열' 에서 가져온다
            m = re.match(re.escape(course) + r"\s+\d{1,2}강\s*[-–—:]\s*(.+)", p.stem)
            note["title"] = re.sub(r"[_\s]*\(\d+\)$", "", m.group(1)).strip() if m else ""
        for g in note["groups"]:
            for it in g["items"]:
                it["path"] = str(p)
        if lec not in by_lec:
            by_lec[lec] = note
            continue
        first = by_lec[lec]
        first["groups"] += note["groups"]
        first["summary"] += [s for s in note["summary"] if s not in first["summary"]]
        first["checklist"] += note["checklist"]
    out = []
    for lec in sorted(by_lec):
        note = by_lec[lec]
        n = 0
        for g in note["groups"]:                # 합친 뒤 id 를 다시 매긴다
            for it in g["items"]:
                n += 1
                it["id"] = f"L{note['lec']:02d}-{n:02d}"
        out.append(note)
    return out
