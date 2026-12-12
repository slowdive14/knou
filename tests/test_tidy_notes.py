"""tidy_notes — 이미 만든 노트를 옵시디언 서식으로(백업·PDF 복사·두 번 돌려도 그대로)."""
from tidy_notes import tidy_course, tidy_text

NOTE = ("---\n과목: 자료구조\n---\n# 자료구조 3강 - 스택\n\n## 스택\n\n### 스택의 정의\n"
        "🎬 [00:05:00] (교재 p.5)\n**쉬운 정의**: **스택**은 쌓는 구조.\n")


def _setup(tmp_path, with_pdf=True):
    notes, dl, bk = tmp_path / "notes", tmp_path / "dl", tmp_path / "bk"
    notes.mkdir()
    dl.mkdir()
    (notes / "자료구조 3강 - 스택.md").write_bytes(NOTE.encode("utf-8"))
    (notes / "오픈소스기반데이터분석 3강 - 파이썬.md").write_bytes(NOTE.encode("utf-8"))
    if with_pdf:
        (dl / "자료구조_3강.pdf").write_bytes(b"%PDF-1.4")
    return notes, dl, bk


def test_tidy_course_backs_up_copies_pdf_and_converts(tmp_path):
    notes, dl, bk = _setup(tmp_path)
    res = tidy_course(notes, dl, "자료구조", bk, on_event=lambda m: None)
    note = (notes / "자료구조 3강 - 스택.md").read_text(encoding="utf-8")
    assert "> [!info] 쉬운 정의\n> 스택은 쌓는 구조." in note
    assert "[[_강의록/자료구조_3강.pdf#page=5|교재 p.5]]" in note
    assert (notes / "_강의록" / "자료구조_3강.pdf").is_file()
    assert res["pdfs"] == ["자료구조_3강.pdf"]
    # 원본은 백업에 그대로, 다른 과목 노트는 손대지 않는다
    assert (res["backup"] / "자료구조 3강 - 스택.md").read_text(encoding="utf-8") == NOTE
    assert (notes / "오픈소스기반데이터분석 3강 - 파이썬.md").read_text(encoding="utf-8") == NOTE
    # 두 번 돌려도 그대로
    again = tidy_course(notes, dl, "자료구조", bk, on_event=lambda m: None)
    assert again["changed"] == [] and again["backup"] is None


def test_dry_run_writes_nothing(tmp_path):
    notes, dl, bk = _setup(tmp_path)
    res = tidy_course(notes, dl, "자료구조", bk, dry=True, on_event=lambda m: None)
    assert len(res["changed"]) == 1
    assert (notes / "자료구조 3강 - 스택.md").read_text(encoding="utf-8") == NOTE
    assert not bk.exists() and not (notes / "_강의록").exists()


def test_without_pdf_page_text_stays(tmp_path):
    notes, dl, bk = _setup(tmp_path, with_pdf=False)
    tidy_course(notes, dl, "자료구조", bk, on_event=lambda m: None)
    note = (notes / "자료구조 3강 - 스택.md").read_text(encoding="utf-8")
    assert "(교재 p.5)" in note and "#page=" not in note
    assert "> [!info] 쉬운 정의" in note


def test_crlf_is_kept():
    out = tidy_text(NOTE.replace("\n", "\r\n"), "자료구조_3강.pdf")
    assert "\r\n> [!info] 쉬운 정의\r\n" in out
    assert "\n" not in out.replace("\r\n", "")
