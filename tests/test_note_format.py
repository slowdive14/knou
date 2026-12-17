"""note_format — 예습노트를 옵시디언에서 잘 보이게(콜아웃·굵게 걷기·표 빈 줄·교재 쪽 링크)."""
from note_format import (drop_emphasis, fields_to_callouts, fix_tables,
                         link_pages, to_obsidian)


def test_fields_become_callouts():
    md = ("**쉬운 정의**: 스택은 쌓는 구조입니다.\n\n"
          "- **왜 필요한가 / 어디에 쓰나**: 되돌리기에 씁니다.\n"
          "- 함수 호출에도 씁니다.\n\n"
          "**헷갈리기 쉬운 점**: 큐와 다릅니다.")
    out = fields_to_callouts(md)
    assert "> [!info] 쉬운 정의\n> 스택은 쌓는 구조입니다." in out
    assert ("> [!question] 왜 필요한가 / 어디에 쓰나\n> 되돌리기에 씁니다.\n"
            "> - 함수 호출에도 씁니다.") in out
    assert "> [!warning] 헷갈리기 쉬운 점\n> 큐와 다릅니다." in out


def test_practice_label_lines_become_callouts():
    md = ("```python\nx = 1\n```\n**실행 결과 및 팁:**\n* 1 이 나옵니다.\n\n"
          "**코드 포인트:**\n* 들여쓰기\n")
    out = fields_to_callouts(md)
    assert "> [!tip] 실행 결과 및 팁\n> * 1 이 나옵니다." in out
    assert "> [!note] 코드 포인트\n> * 들여쓰기" in out


def test_list_items_and_empty_labels_stay():
    # 목록 속 이름 줄·들여 쓴 칸은 목록이 끊기지 않게 그대로, 내용 없는 이름 줄도 그대로
    md = ("*   **네 단계**:\n    1. IF\n    2. ID\n"
          "*   **오즈(Odds)**:\n    *   **쉬운 정의**: 비율입니다.\n\n"
          "**코드:**\n```python\nx = 1\n```")
    assert fields_to_callouts(md) == md


def test_callout_body_is_dedented():
    # 상자 안에서 4칸 들여 쓴 줄은 코드 블록으로 보인다
    out = fields_to_callouts("**직관·비유·예시**:\n    1. 접시\n    2. 쌓기")
    assert out.splitlines()[1:3] == ["> 1. 접시", "> 2. 쌓기"]


def test_code_blocks_untouched():
    md = "```python\n**쉬운 정의**: 코드 안\nprint(2**3)\n```"
    assert to_obsidian(md, "a.pdf") == md


def test_drop_emphasis_keeps_code_and_math():
    md = "**스택(Stack)**이라는 *특별한* 공간, `a**b` 와 $2*3*4$, 2 * 3 * 4"
    assert drop_emphasis(md) == "스택(Stack)이라는 특별한 공간, `a**b` 와 $2*3*4$, 2 * 3 * 4"


def test_drop_emphasis_keeps_list_markers():
    assert drop_emphasis("*   **결측치**: 빈 칸") == "*   결측치: 빈 칸"


def test_fix_tables_adds_blank_lines():
    md = "주요 문법:\n| 문법 | 설명 |\n|---|---|\n| a | b |\n다음 글"
    assert fix_tables(md) == "주요 문법:\n\n| 문법 | 설명 |\n|---|---|\n| a | b |\n\n다음 글"


def test_fix_tables_pulls_list_tables_left():
    # 목록 아래 들여 쓴 표는 옵시디언이 글자로 보여 준다(실측)
    md = "*   2x2 분할표:\n    | | 환자군 |\n    |---|---|\n    | 노출군 | d |\n*   다음"
    assert fix_tables(md) == ("*   2x2 분할표:\n\n| | 환자군 |\n|---|---|\n"
                              "| 노출군 | d |\n\n*   다음")


def test_fix_tables_leaves_callout_tables():
    md = "> [!note] 주요 문법\n> | a | b |\n> |---|---|\n> | 1 | 2 |"
    assert fix_tables(md) == md


def test_fix_tables_pads_tables_inside_callouts():
    md = "> [!info] 쉬운 정의\n> 표로 보면:\n> | a | b |\n> |---|---|\n> | 1 | 2 |\n> 끝"
    assert fix_tables(md) == ("> [!info] 쉬운 정의\n> 표로 보면:\n>\n> | a | b |\n"
                              "> |---|---|\n> | 1 | 2 |\n>\n> 끝")


def test_paragraph_between_fields_goes_into_the_upper_box():
    md = ("**쉬운 정의**: 한 문장.\n\n이어서 풀어 쓴 문단.\n\n"
          "**왜 필요한가 / 어디에 쓰나**: 동기.\n\n그 밖의 글.\n\n### 다음")
    out = fields_to_callouts(md)
    assert "> [!info] 쉬운 정의\n> 한 문장.\n>\n> 이어서 풀어 쓴 문단.\n\n> [!question]" in out
    # 마지막 칸 뒤의 글은 다음 칸이 없으니 상자 밖에 둔다
    assert "> 동기.\n\n그 밖의 글." in out


def test_paragraph_before_image_or_marker_stays_outside():
    md = "**쉬운 정의**: 한 문장.\n\n🎬 [00:01:00]\n**왜 필요한가**: 동기."
    out = fields_to_callouts(md)
    assert "> 한 문장.\n\n🎬 [00:01:00]" in out


def test_link_pages_variants():
    out = link_pages("🎬 [00:05:00] (교재 p.5)\n교재 p.15 그림 (교재 p.34-35) (교재 p. 7 좌측)",
                     "자료구조_3강.pdf")
    assert "([[_강의록/자료구조_3강.pdf#page=5|교재 p.5]])" in out
    assert "[[_강의록/자료구조_3강.pdf#page=15|교재 p.15]] 그림" in out
    assert "[[_강의록/자료구조_3강.pdf#page=34|교재 p.34-35]]" in out
    assert "[[_강의록/자료구조_3강.pdf#page=7|교재 p. 7]] 좌측" in out


def test_link_pages_skips_headings_code_and_existing_links():
    md = ("### 스택 (교재 p.5)\n`교재 p.5`\n"
          "[[_강의록/a.pdf#page=5|교재 p.5]]\n```\n교재 p.5\n```")
    assert link_pages(md, "a.pdf") == md


def test_link_pages_escapes_bar_in_tables():
    out = link_pages("| 스택 | 교재 p.5 |", "a.pdf")
    assert out == "| 스택 | [[_강의록/a.pdf#page=5\\|교재 p.5]] |"


def test_link_pages_without_pdf_is_noop():
    assert link_pages("(교재 p.5)", "") == "(교재 p.5)"


def test_to_obsidian_whole_note():
    md = ("### 스택\n🎬 [00:05:00] (교재 p.5)\n**쉬운 정의**: **스택**은 쌓는 구조.\n"
          "**주요 문법**:\n| 문법 | 설명 |\n|---|---|\n| push | 넣기 |\n")
    out = to_obsidian(md, "자료구조_3강.pdf")
    assert "**" not in out
    assert "> [!info] 쉬운 정의\n> 스택은 쌓는 구조." in out
    assert "> [!note] 주요 문법\n> | 문법 | 설명 |" in out
    assert "#page=5|교재 p.5]]" in out


def test_plain_field_labels_become_callouts_too():
    """알고리즘 2강: 칸 이름을 굵게 없이 '- 쉬운 정의: …' 로 썼다 — 이것도 상자로."""
    out = fields_to_callouts("- 쉬운 정의: 증명이다.\n- 왜 필요한가 / 어디에 쓰나: 쓸모.\n")
    assert "> [!info] 쉬운 정의\n> 증명이다." in out
    assert "> [!question] 왜 필요한가 / 어디에 쓰나\n> 쓸모." in out
    assert fields_to_callouts("- 일반 목록: 그대로") == "- 일반 목록: 그대로"
