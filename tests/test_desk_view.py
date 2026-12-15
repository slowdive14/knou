"""사이드바 '데스크' 화면 — 과목 목록과 열기·닫기."""
from __future__ import annotations

from app.views import desk_view as dv


def test_courses_come_from_note_names(tmp_path):
    for name in ("오픈소스기반데이터분석 1강 - 데이터 분석과 오픈소스.md",
                 "오픈소스기반데이터분석 2강 - 파이썬 1.md",
                 "자료구조 5강 - 연결 리스트.md", "메모.md"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    assert dv.note_courses(tmp_path) == {"오픈소스기반데이터분석": 2, "자료구조": 1}


def test_summary_line():
    s = {"notes": 15, "exam": 0, "formative": 45, "ai": 15, "logs": 12}
    assert dv.summary_text(s) == "노트 15강 · 형성평가 45문항 · AI 문항 15강 · 풀이 기록 12건"
    s = dict(s, exam=220, ai=0, logs=0)
    assert dv.summary_text(s) == "노트 15강 · 기출 220문항 · 형성평가 45문항 · AI 문항 없음"


class _Proc:
    def __init__(self):
        self.alive = True

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.alive = False


def test_open_twice_reuses_the_running_server(monkeypatch):
    started, opened = [], []
    monkeypatch.setattr("proc_util.popen_hidden", lambda cmd, **k: started.append(cmd) or _Proc())
    monkeypatch.setattr(dv.webbrowser, "open", lambda url: opened.append(url))
    monkeypatch.setattr(dv, "free_port", lambda used=(): 8775)
    dv.RUNNING.clear()
    url = dv.open_desk("오픈소스기반데이터분석")
    assert url == "http://127.0.0.1:8775/" and len(started) == 1
    assert started[0][-4:] == ["--course", "오픈소스기반데이터분석", "--port", "8775"]
    assert dv.open_desk("오픈소스기반데이터분석") == url
    assert len(started) == 1 and opened == [url]          # 다시 띄우지 않고 브라우저만
    proc = dv.RUNNING["오픈소스기반데이터분석"]["proc"]
    dv.close_desk("오픈소스기반데이터분석")
    assert not proc.alive and not dv.is_running("오픈소스기반데이터분석")


def test_the_view_builds_without_a_page():
    assert dv.build_desk_view(None) is not None


def test_summary_line_shows_how_many_lectures_have_notes():
    s = {"notes": 1, "total": 15, "exam": 0, "formative": 0, "ai": 0, "logs": 0}
    assert dv.summary_text(s).startswith("노트 1/15강 · ")


def test_courses_without_notes_appear_when_they_have_material(tmp_path, monkeypatch):
    import json

    import quiz_page as qp

    class _Cfg:
        summary_dir = tmp_path / "notes"
        base_dir = tmp_path
        downloads_dir = tmp_path / "dl"
    _Cfg.summary_dir.mkdir()
    _Cfg.downloads_dir.mkdir()
    monkeypatch.setattr(qp, "default_quiz_paths", lambda c: (tmp_path / "퀴즈", tmp_path / "q.html"))
    (tmp_path / "퀴즈").mkdir()
    (tmp_path / "lectures.json").write_text(json.dumps({"courses": [
        {"name": "알고리즘", "lectures": [{"seq": i, "name": f"강{i}"} for i in range(1, 16)]},
        {"name": "예방교육", "lectures": [{"seq": 1, "name": "교육"}]}]}, ensure_ascii=False),
        encoding="utf-8")
    (_Cfg.downloads_dir / "알고리즘_2강.pdf").write_bytes(b"%PDF")
    got = dv.desk_courses(_Cfg)
    assert got == {"알고리즘": (0, 15)}            # 자료가 없는 예방교육은 뺀다


def test_last_progress_line_is_shown(tmp_path):
    log = tmp_path / "g.log"
    assert dv.last_progress(log) == ""
    log.write_text("■ 1강 알고리즘 소개 — 만드는 중…\n   1강: 문항 10개(코드 3)\n\n", encoding="utf-8")
    assert dv.last_progress(log) == "1강: 문항 10개(코드 3)"
