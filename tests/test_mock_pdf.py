"""mock_pdf — 모의기출 노트를 인쇄용 HTML 로 옮기는 부분. 인쇄(Chromium)는 수동 검증."""
from __future__ import annotations

import mock_pdf as mp


def test_frontmatter_is_dropped_and_headings_kept():
    html = mp.md_to_html("---\ntags: [x]\n---\n# 제목\n본문")
    assert "tags" not in html
    assert "<h1>제목</h1>" in html and "<p>본문</p>" in html


def test_a_question_callout_becomes_a_box_with_option_lines():
    md = "> [!question] 1. 옳은 것은?\n> ① 가\n> ② 나"
    html = mp.md_to_html(md)
    assert '<div class="callout question">' in html
    assert '<div class="ct">1. 옳은 것은?</div>' in html
    assert '<span class="opt">① 가</span><br><span class="opt">② 나</span>' in html


def test_code_inside_a_callout_is_kept_verbatim():
    md = "> [!question] 2. 결과는?\n> ```python\n> x = a < b\n> ```\n> ① 1"
    html = mp.md_to_html(md)
    assert "<pre><code>x = a &lt; b</code></pre>" in html


def test_a_table_gets_a_header_row():
    html = mp.md_to_html("| 번호 | 정답 |\n|---|---|\n| 1 | ② |")
    assert '<th class="n">번호</th>' in html and '<td class="n">②</td>' in html


def test_parts_and_later_sets_start_on_a_new_page():
    md = ("## Part 1. 핵심\n## Part 2. 모의고사\n### 세트 1 — a\n"
          "### 세트 2 — b\n## Part 3. 정답")
    html = mp.md_to_html(md)
    assert "<h2>Part 1. 핵심</h2>" in html              # 첫 Part 는 이어 쓴다
    assert '<h2 class="part">Part 2. 모의고사</h2>' in html
    assert '<h2 class="part">Part 3. 정답</h2>' in html
    assert "<h3>세트 1 — a</h3>" in html                # 바로 앞이 Part 머리
    assert '<h3 class="set">세트 2 — b</h3>' in html


def test_wiki_links_keep_only_their_text_and_the_nav_line_goes():
    md = "근거: [[8강 노트]] · [[노트|별칭]]\n\n**바로가기** · [[#Part 1]] · [[#Part 2]]"
    html = mp.md_to_html(md)
    assert "근거: 8강 노트 · 별칭" in html
    assert "바로가기" not in html


def test_inline_marks_and_html_are_escaped():
    assert mp.inline("**굵게** `a<b`") == "<b>굵게</b> <code>a&lt;b</code>"


def test_an_embed_uses_the_resolved_picture_or_drops_it():
    md = "![[그림.png|520]]"
    assert 'src="data:x"' in mp.md_to_html(md, lambda n: "data:x")
    assert "<img" not in mp.md_to_html(md, lambda n: "")


def test_the_page_carries_the_print_styles():
    page = mp.build_page("# 제목", "제목")
    assert "@page" in page and "<title>제목</title>" in page


def test_the_vault_root_is_found_by_its_marker(tmp_path):
    (tmp_path / ".obsidian").mkdir()
    note_dir = tmp_path / "a" / "b"
    note_dir.mkdir(parents=True)
    assert mp.vault_roots(note_dir / "n.md") == [note_dir.resolve(),
                                                 tmp_path.resolve()]


def test_short_table_cells_do_not_wrap():
    """해설 표의 '번호'·'정답' 칸이 한 글자씩 꺾여 나왔다."""
    html = mp.md_to_html("| 번호 | 해설 |\n|---|---|\n| 1 | 아주 긴 해설 문장 |")
    assert '<th class="n">번호</th>' in html and "<td>아주 긴 해설 문장</td>" in html


def test_an_escaped_pipe_stays_inside_its_cell():
    """표 안에 OR 연산자를 '\\|' 로 적었다 — 칸 구분으로 읽으면 표가 깨진다."""
    html = mp.md_to_html("| 코드 | 뜻 |\n|---|---|\n| `a \\| b` | OR |")
    assert "<code>a | b</code>" in html and html.count("<td") == 2


def test_a_long_column_under_a_short_header_may_wrap():
    """머리글 '원리' 만 짧고 아래가 긴 설명이면 그 열을 좁히지 않는다."""
    html = mp.md_to_html("| 방법 | 원리 |\n|---|---|\n| IQR | 중심 50% 범위를 벗어나면 이상치 |")
    assert '<th class="n">방법</th>' in html and "<th>원리</th>" in html


def test_a_bold_caption_line_becomes_a_small_heading():
    """'**대치 전략**' 이 쪽 끝에 홀로 남았다 — 아래 표와 붙어 있게."""
    html = mp.md_to_html("**대치 전략**\n\n| a | b |\n|---|---|\n| 1 | 2 |")
    assert '<h4 class="lead"><b>대치 전략</b></h4>' in html
