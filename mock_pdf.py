"""모의기출 노트(옵시디언 마크다운) → 인쇄용 PDF.

모의기출 노트는 옵시디언에서 읽기 좋게 콜아웃·표·코드 블록으로 썼다. 종이로
풀 수 있게 같은 노트를 A4 PDF 로 뽑는다. 마크다운 라이브러리가 없어서, 노트에
쓰는 문법만 직접 옮긴다.

  - 머리말(---로 감싼 속성)은 뺀다
  - '## Part …' 와 두 번째부터의 '### 세트 …' 는 새 쪽에서 시작한다 — 문제를
    풀다 정답이 눈에 들어오지 않게
  - 콜아웃(> [!question] 제목)은 상자로, 문항 상자는 쪽 사이에서 끊지 않는다
  - ![[그림.png|폭]] 은 볼트에서 찾아 PDF 안에 싣는다
  - [[노트|별칭]] 은 글자만 남기고, '바로가기' 줄(쪽 안 링크)은 뺀다

순수 로직(단위테스트 대상): inline · md_to_html · build_page
IO: find_image · make_mock_pdf (인쇄는 quiz_pdf.write_pdf — Chromium)

실행:
    .venv/Scripts/python.exe mock_pdf.py "…/모의기출/오픈소스기반데이터분석 8강 모의기출.md"
"""
from __future__ import annotations

import argparse
import base64
import re
import sys
from html import escape
from pathlib import Path

_CIRCLED = "①②③④⑤"
_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".gif": "image/gif", ".webp": "image/webp"}
_EMBED_RE = re.compile(r"^!\[\[([^\]|]+)(?:\|(\d+))?\]\]\s*$")
_CALLOUT_RE = re.compile(r"^>\s*\[!(\w+)\][+-]?\s*(.*)$")
_HEAD_RE = re.compile(r"^(#{1,4})\s+(.*)$")
_OL_RE = re.compile(r"^(\d+)\.\s+(.*)$")
NAV_MARK = "바로가기"       # 쪽 안 링크만 늘어놓은 줄 — 종이에서는 쓸모가 없다
SHORT_CELL = 4             # 이 글자 수 이하의 표 칸은 줄을 바꾸지 않는다


def inline(text) -> str:
    """한 줄 안의 꾸밈 — 코드·굵게·위키 링크. HTML 은 먼저 막는다."""
    s = escape(str(text or ""), quote=False)
    codes = []

    def keep(m):
        codes.append(f"<code>{m.group(1)}</code>")
        return f"\x00{len(codes) - 1}\x00"

    s = re.sub(r"`([^`]+)`", keep, s)
    s = re.sub(r"\[\[#([^\]|]+)(?:\|([^\]]+))?\]\]",
               lambda m: m.group(2) or m.group(1), s)
    s = re.sub(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]",
               lambda m: m.group(2) or m.group(1), s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], s)
    return s


def _strip_frontmatter(lines: list) -> list:
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return lines[i + 1:]
    return lines


def _table(rows: list) -> str:
    # 칸 안의 '\|'(예: OR 연산자 `\|`)는 칸 구분이 아니다
    cells = [[c.strip().replace("\\|", "|")
              for c in re.split(r"(?<!\\)\|", r.strip().strip("|"))]
             for r in rows]
    if len(cells) >= 2 and all(re.fullmatch(r":?-{3,}:?", c or "---")
                               for c in cells[1]):
        head, body = cells[0], cells[2:]
    else:
        head, body = None, cells
    # 열 전체가 짧은 칸('번호'·'정답'·'②')이면 그 열은 줄을 바꾸지 않는다 —
    # 긴 해설 칸에 밀려 '번/호' 처럼 한 글자씩 꺾여 나왔다. 머리글만 짧은 열
    # ('원리' 아래 긴 설명)까지 좁히면 오히려 설명이 한 글자씩 꺾인다.
    width = max((len(r) for r in cells), default=0)
    short = {j for j in range(width)
             if all(len(r[j]) <= SHORT_CELL for r in cells if j < len(r)
                    and not re.fullmatch(r":?-{3,}:?", r[j] or "x"))}

    def cell(tag, j, c):
        n = ' class="n"' if j in short else ""
        return f"<{tag}{n}>{inline(c)}</{tag}>"

    out = ['<table>']
    if head:
        out.append("<thead><tr>" + "".join(cell("th", j, c)
                                           for j, c in enumerate(head))
                   + "</tr></thead>")
    out.append("<tbody>")
    for r in body:
        out.append("<tr>" + "".join(cell("td", j, c) for j, c in enumerate(r))
                   + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _paragraph(lines: list) -> str:
    """옵시디언처럼 줄바꿈을 살린다. 보기(①②…) 줄은 따로 꾸민다.

    '**대치 전략**' 처럼 굵은 글 한 줄로 시작하는 문단은 아래 표의 소제목이다 —
    쪽 끝에 홀로 남지 않게 소제목으로 낸다.
    """
    if len(lines) == 1 and re.match(r"^\*\*[^*]+\*\*", lines[0].strip()):
        return f'<h4 class="lead">{inline(lines[0].strip())}</h4>'
    parts = []
    for ln in lines:
        t = ln.strip()
        if t and t[0] in _CIRCLED:
            parts.append(f'<span class="opt">{inline(t)}</span>')
        else:
            parts.append(inline(t))
    return "<p>" + "<br>".join(parts) + "</p>"


def md_to_html(md, resolve_image=None) -> str:
    """노트 본문 → HTML 조각. resolve_image(이름) 는 data: 주소나 '' 를 준다."""
    lines = _strip_frontmatter(str(md or "").replace("\r\n", "\n").split("\n"))
    out: list[str] = []
    para: list[str] = []
    i = 0
    first_set = True        # '## Part' 바로 뒤의 첫 세트는 쪽을 넘기지 않는다
    first_part = True       # 첫 Part(핵심 정리)는 머리말 바로 뒤에 이어 쓴다

    def flush():
        if para:
            out.append(_paragraph(para))
            para.clear()

    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append("<pre><code>" + escape("\n".join(lines[i + 1:j]))
                       + "</code></pre>")
            i = j + 1
            continue
        m = _CALLOUT_RE.match(s)
        if m:
            flush()
            kind, title = m.group(1).lower(), m.group(2)
            body = []
            j = i + 1
            while j < len(lines) and lines[j].lstrip().startswith(">"):
                body.append(re.sub(r"^\s*>\s?", "", lines[j]))
                j += 1
            out.append(f'<div class="callout {escape(kind)}">'
                       + (f'<div class="ct">{inline(title)}</div>'
                          if title else "")
                       + md_to_html("\n".join(body), resolve_image) + "</div>")
            i = j
            continue
        if s.startswith(">"):
            flush()
            body = []
            j = i
            while j < len(lines) and lines[j].lstrip().startswith(">"):
                body.append(re.sub(r"^\s*>\s?", "", lines[j]))
                j += 1
            out.append("<blockquote>" + md_to_html("\n".join(body),
                                                   resolve_image)
                       + "</blockquote>")
            i = j
            continue
        m = _HEAD_RE.match(s)
        if m:
            flush()
            level, text = len(m.group(1)), m.group(2)
            cls = ""
            if level == 2 and text.startswith("Part"):
                cls = "" if first_part else ' class="part"'
                first_part, first_set = False, True
            elif level == 3 and text.startswith("세트"):
                cls = '' if first_set else ' class="set"'
                first_set = False
            out.append(f"<h{level}{cls}>{inline(text)}</h{level}>")
            i += 1
            continue
        if s.startswith("|"):
            flush()
            j = i
            while j < len(lines) and lines[j].strip().startswith("|"):
                j += 1
            out.append(_table(lines[i:j]))
            i = j
            continue
        m = _EMBED_RE.match(s)
        if m:
            flush()
            src = resolve_image(m.group(1).strip()) if resolve_image else ""
            if src:
                w = min(int(m.group(2) or 600), 600)
                out.append(f'<img class="embed" src="{src}" '
                           f'style="width:{w * 0.75:.0f}px">')
            i += 1
            continue
        if s.startswith("- ") or _OL_RE.match(s):
            flush()
            ordered = bool(_OL_RE.match(s))
            items = []
            j = i
            while j < len(lines):
                t = lines[j].strip()
                mm = _OL_RE.match(t) if ordered else None
                if ordered and mm:
                    items.append(mm.group(2))
                elif not ordered and t.startswith("- "):
                    items.append(t[2:])
                else:
                    break
                j += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>"
                                            for x in items) + f"</{tag}>")
            i = j
            continue
        if s == "---":
            flush()
            out.append("<hr>")
            i += 1
            continue
        if not s:
            flush()
            i += 1
            continue
        if NAV_MARK in s and "[[#" in s:
            i += 1          # 쪽 안 바로가기 — 종이에서는 뺀다
            continue
        para.append(ln)
        i += 1
    flush()
    return "".join(out)


_CSS = """
@page { size: A4; margin: 15mm 15mm 17mm; }
* { box-sizing: border-box; }
body { font-family: "Malgun Gothic", "Noto Sans KR", sans-serif;
       font-size: 10.5pt; line-height: 1.6; color: #111; margin: 0; }
h1 { font-size: 18pt; margin: 0 0 4mm; padding-bottom: 2mm;
     border-bottom: 2px solid #222; }
h2 { font-size: 14pt; margin: 6mm 0 3mm; break-after: avoid; }
h2.part { break-before: page; }
h3 { font-size: 12pt; margin: 5mm 0 2.5mm; padding: 1.5mm 3mm;
     background: #eef3f7; border-left: 4px solid #2b6c8f; break-after: avoid; }
h3.set { break-before: page; }
h4 { font-size: 11pt; margin: 4mm 0 2mm; break-after: avoid; }
h4.lead { font-size: 10.5pt; font-weight: normal; margin: 4mm 0 1.5mm; }
p { margin: 1.5mm 0; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 4mm;
        font-size: 9.5pt; break-inside: avoid; }
th, td { border: 1px solid #bbb; padding: 1.2mm 2mm; vertical-align: top;
         text-align: left; }
th { background: #f1f1f1; }
th.n, td.n { white-space: nowrap; width: 1%; }
code { font-family: Consolas, "D2Coding", monospace; font-size: 9pt;
       background: #f3f3f3; padding: 0 1mm; border-radius: 1mm; }
pre { background: #f7f7f7; border: 1px solid #ddd; padding: 2mm 3mm;
      white-space: pre-wrap; margin: 2mm 0; break-inside: avoid; }
pre code { background: none; padding: 0; }
blockquote { margin: 2mm 0; padding: 1mm 4mm; border-left: 3px solid #999;
             color: #333; }
ul, ol { margin: 1.5mm 0 1.5mm 6mm; padding-left: 4mm; }
hr { border: none; border-top: 1px solid #ccc; margin: 4mm 0; }
img.embed { display: block; max-width: 100%; margin: 2mm 0 3mm; }
.callout { border: 1px solid #ccc; border-left: 4px solid #888;
           border-radius: 1.5mm; padding: 2mm 4mm; margin: 0 0 4mm;
           break-inside: avoid; }
.callout .ct { font-weight: bold; margin-bottom: 1.5mm; }
.callout.question { border-left-color: #2b6c8f; }
.callout.question .ct { font-size: 11pt; }
.callout.tip { border-left-color: #2e8b57; background: #f4faf6; }
.callout.warning { border-left-color: #d08700; background: #fff8ec; }
.callout.success { border-left-color: #2e8b57; background: #f4faf6; }
.opt { display: inline-block; padding-left: 1mm; }
"""

_FOOTER = ('<div style="font-size:8px;width:100%;text-align:center;'
           'color:#888"><span class="pageNumber"></span> / '
           '<span class="totalPages"></span></div>')


def build_page(md, title: str = "", resolve_image=None) -> str:
    """노트 한 편 → 인쇄용 HTML 한 장."""
    body = md_to_html(md, resolve_image)
    return ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            f"<title>{escape(title)}</title><style>{_CSS}</style></head>"
            f"<body>{body}</body></html>")


def find_image(name, roots) -> str:
    """볼트에서 그림 파일을 찾아 data: 주소로(못 찾으면 '')."""
    for root in roots or []:
        try:
            hit = next(Path(root).rglob(name), None)
        except OSError:
            hit = None
        if hit and hit.is_file():
            mime = _MIME.get(hit.suffix.lower(), "image/png")
            return (f"data:{mime};base64,"
                    + base64.b64encode(hit.read_bytes()).decode("ascii"))
    return ""


def vault_roots(md_path) -> list:
    """그림을 찾을 곳 — [노트 폴더, 볼트 맨 위(.obsidian 이 있는 곳)].

    볼트를 못 찾으면 노트 폴더만 본다 — 드라이브 전체를 뒤지지 않게.
    """
    p = Path(md_path).resolve().parent
    for up in [p, *p.parents]:
        if (up / ".obsidian").exists():
            return [p, up]
    return [p]


def make_mock_pdf(md_path, out_path=None) -> Path:
    """모의기출 노트 한 편 → PDF(기본: 노트 옆 같은 이름) → 저장한 경로."""
    from quiz_pdf import write_pdf

    src = Path(md_path)
    md = src.read_text(encoding="utf-8")
    roots = vault_roots(src)
    cache: dict = {}

    def resolve(name):
        if name not in cache:
            # 노트 폴더 → 볼트 맨 위 차례로 — 맨 위는 마지막에(오래 걸린다)
            cache[name] = find_image(name, [roots[0], roots[-1]])
        return cache[name]

    html = build_page(md, src.stem, resolve)
    out = Path(out_path) if out_path else src.with_suffix(".pdf")
    return write_pdf(html, out)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="모의기출 노트를 인쇄용 PDF 로")
    ap.add_argument("notes", nargs="+", help="모의기출 노트(.md)")
    a = ap.parse_args(argv)
    for n in a.notes:
        p = make_mock_pdf(n)
        print(f"PDF: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
