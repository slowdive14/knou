"""harvest_quiz 순수 로직 — 로그인·페이지 받기는 수동 검증."""
from __future__ import annotations

import harvest_quiz as hq
from quizbank import answer_text, merge_questions, normalize_question


def _q(qid, answer=None, opts=4, **kw):
    q = {"qid": qid, "question": "물음?", "answer_no": answer,
         "options": [{"no": i, "text": f"보기{i}"} for i in range(1, opts + 1)]}
    q.update(kw)
    return q


def test_only_questions_without_any_answer_are_solved():
    qs = [_q("a"), _q("b", 2), _q("c", answer_text="참"), _q("d", opts=0)]
    assert [q["qid"] for q in hq.unanswered(qs)] == ["a"]


def test_ai_answers_are_marked_and_bad_numbers_dropped():
    qs = [_q("a"), _q("b"), _q("c")]
    assert hq.apply_ai_answers(qs, {1: 3, 2: 9}) == 1
    assert qs[0]["answer_no"] == 3 and qs[0]["answer_by"] == "AI"
    assert qs[1]["answer_no"] is None and "answer_by" not in qs[1]


def test_an_ai_answer_says_so_on_screen():
    q = _q("a", 3, answer_by="AI")
    assert answer_text(q).startswith("AI 풀이 답(공식 정답 아님)")
    assert answer_text(_q("a", 3)).startswith("정답:")


def test_the_ai_mark_survives_a_merge_without_a_new_answer():
    old = normalize_question(_q("a", 3, answer_by="AI"))
    got = merge_questions([old], [normalize_question(_q("a"))])[0]
    assert got["answer_no"] == 3 and got["answer_by"] == "AI"


def test_the_school_answer_replaces_the_ai_one():
    """나중에 이수로 풀면 학교 정답이 들어온다 — AI 표시는 떼야 한다."""
    old = normalize_question(_q("a", 3, answer_by="AI"))
    got = merge_questions([old], [normalize_question(_q("a", 2))])[0]
    assert got["answer_no"] == 2 and "answer_by" not in got


def test_solving_renumbers_so_answers_land_on_the_right_question(monkeypatch):
    seen = []

    def fake_solve(client, qs, course, on_event=None, chunk=12):
        seen.append([q["qid"] for q in qs])
        return {1: 2, 2: 4}
    import exam_verify as ev
    monkeypatch.setattr(ev, "solve", fake_solve)
    qs = [_q("74151"), _q("75151", 1), _q("74152")]
    assert hq.solve_with_ai(object(), qs, "자료구조") == 2
    assert seen == [["x-1", "x-2"]]
    assert qs[0]["answer_no"] == 2 and qs[2]["answer_no"] == 4
    assert qs[1]["answer_no"] == 1 and "answer_by" not in qs[1]


class _Lec:
    def __init__(self, seq, name="강의"):
        self.seq, self.name = seq, name


class _Cfg:
    def __init__(self, root):
        self.summary_dir = str(root)


def _bank(cfg, course, seq, source):
    from quizbank import bank_path, make_bank, save_bank
    save_bank(bank_path(cfg, course, seq), make_bank(course, seq, "강의", [
        normalize_question({"qid": f"{seq}01", "source": source,
                            "question": "물음", "options": [
                                {"no": 1, "text": "a"}, {"no": 2, "text": "b"}]})]))


def test_only_lectures_without_formative_are_harvested(tmp_path):
    """오픈소스기반데이터분석: 1~4강만 퀴즈에 있고 5강부터는 형성평가가 없었다."""
    cfg = _Cfg(tmp_path)
    for seq in (1, 2):
        _bank(cfg, "오픈소스기반데이터분석", seq, "형성평가")
    _bank(cfg, "오픈소스기반데이터분석", 3, "돌발퀴즈")     # 돌발퀴즈만 있다
    pairs = [("오픈소스기반데이터분석", _Lec(s)) for s in (1, 2, 3, 4, 5)]
    pairs.append(("바이오통계학", _Lec(1)))             # 다른 학습 사이트
    now = 1_000_000.0
    got = hq.missing_lectures(cfg, pairs, {}, now)
    assert [l.seq for _c, l in got] == [3, 4, 5]
    # 형성평가가 없던 강의는 RECHECK_DAYS 동안 다시 보지 않는다
    none = {hq.lecture_tag("오픈소스기반데이터분석", 4): now - 86400}
    assert [l.seq for _c, l in hq.missing_lectures(cfg, pairs, none, now)] == [3, 5]
    old = {hq.lecture_tag("오픈소스기반데이터분석", 4):
           now - (hq.RECHECK_DAYS + 1) * 86400}
    assert [l.seq for _c, l in hq.missing_lectures(cfg, pairs, old, now)] == [3, 4, 5]


def test_harvest_lectures_stores_found_and_remembers_empty(tmp_path, monkeypatch):
    import capture
    import quiz_capture as qc
    import quiz_intro as qi
    import quiz_page as qp

    cfg = _Cfg(tmp_path)
    monkeypatch.setattr(qp, "default_quiz_paths",
                        lambda c: (tmp_path / "퀴즈", tmp_path / "q.html"))
    pages = {5: "<html>quiz5</html>", 6: "<html>none</html>", 7: ""}
    monkeypatch.setattr(capture, "fetch_study_html",
                        lambda page, lec: pages[lec.seq])
    monkeypatch.setattr(qc, "scan_quiz_html", lambda page, html, src: (
        [{"qid": "501", "source": src, "question": "물음",
          "options": [{"no": 1, "text": "a"}, {"no": 2, "text": "b"}]}]
        if "quiz5" in html else []))
    monkeypatch.setattr(qi, "download_intros", lambda *a, **k: None)

    class _Page:
        request = None
    pairs = [("오픈소스기반데이터분석", _Lec(s)) for s in (5, 6, 7)]
    got = hq.harvest_lectures(_Page(), cfg, pairs, on_event=lambda m: None,
                              now=1_000_000.0)
    assert got["added"] == 1 and got["courses"] == {"오픈소스기반데이터분석"}
    assert hq.has_formative(cfg, "오픈소스기반데이터분석", 5)
    none = hq.load_none(tmp_path / "퀴즈")
    assert hq.lecture_tag("오픈소스기반데이터분석", 6) in none   # 없음 — 기억
    assert hq.lecture_tag("오픈소스기반데이터분석", 7) not in none  # 못 받음 — 다음에 다시
    # 다시 돌리면 담은 5강·없던 6강은 보지 않는다
    seen = []
    monkeypatch.setattr(capture, "fetch_study_html",
                        lambda page, lec: seen.append(lec.seq) or "")
    hq.harvest_lectures(_Page(), cfg, pairs, on_event=lambda m: None,
                        now=1_000_000.0)
    assert seen == [7]
