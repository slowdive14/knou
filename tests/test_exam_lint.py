"""exam_lint · exam_regrade — 기출 옮겨 적기 오류를 규칙으로 잡고 바로잡는 로직.

2019-1 C프로그래밍 12~14번: 한 코드 상자를 함께 쓰는데 줄 끝 ㉠~㉥ 표시가
문항마다 달랐고(12번은 ㉤·㉥ 두 개뿐), 보기 '㉡ ㉢ ㉣ ㉤' 이 '㉠ ㉡ ㉢ ㉣' 로
바뀌어 정답 번호가 엉뚱한 줄을 가리켰다. 바로잡기(verify)는 90% 같으면
같다고 보아 이것을 놓쳤다.
"""
from __future__ import annotations

import exam_lint as lint
import exam_regrade as rg
import exam_verify as ev

GOOD_BOX = ("#include <stdio.h> ㉠\nvoid display_line(void); ㉡\n"
            "void main() {\n    display_line(); ㉢\n}\n"
            "/* print asterisk line */ ㉣\nvoid display_line(void) { ㉤\n"
            "    int counter; ㉥\n}")
BAD_BOX = ("#include <stdio.h>\nvoid display_line(void);\n"
           "void main() {\n    display_line();\n}\n"
           "/* print asterisk line */ ㉤\nvoid display_line(void) { ㉥\n"
           "    int counter;\n}")
INTRO = "※ (12~14) 다음과 같은 프로그램이 있을 때 물음에 답하시오."


def _q(no, code, opts, intro=INTRO, **kw):
    q = {"qid": f"2019-1-{no:02d}", "source": "기출", "question": "위에서 …",
         "code": code, "intro": intro,
         "options": [{"no": i + 1, "text": t} for i, t in enumerate(opts)]}
    q.update(kw)
    return q


def test_markers_are_read_with_their_kind():
    assert lint.marks("a ㉠ b (가) c [나] d ( 다 )") == ["㉠", "(가)", "[나]",
                                                       "(다)"]
    assert lint.marks("(은) 과 [는] 은 표시가 아니다") == []


def test_options_that_pick_markers_are_told_apart_from_content_options():
    assert lint.option_marks(_q(12, "", ["㉡", "㉢", "㉣", "㉤"])) == [
        "㉡", "㉢", "㉣", "㉤"]
    assert lint.option_marks(_q(12, "", ["(가) 자료형, (나) 프로그램",
                                         "b", "c", "d"])) == []


def test_the_2019_1_question_12_is_caught():
    probs = dict(lint.check_question(_q(12, BAD_BOX, ["㉠", "㉡", "㉢", "㉣"])))
    assert "marker_missing" in probs and "marker_order" in probs


def test_a_faithful_question_passes():
    assert lint.check_question(_q(12, GOOD_BOX, ["㉡", "㉢", "㉣", "㉤"])) == []


def test_questions_sharing_a_box_must_carry_the_same_markers():
    bank = {"questions": [_q(12, GOOD_BOX, ["㉡", "㉢", "㉣", "㉤"]),
                          _q(13, BAD_BOX.replace("㉤", "㉣").replace("㉥", "㉤"),
                             ["㉠", "㉡", "㉤", "㉥"])]}
    got = lint.check_bank(bank)
    assert any(k == "shared_box" for k, _w in got["2019-1-12"])
    assert any(k == "shared_box" for k, _w in got["2019-1-13"])


def test_an_intro_range_must_hold_the_question_number():
    """자료구조 2012-2: (31~35) 지문이 30번에 붙어 있었다."""
    probs = dict(lint.check_question(_q(30, "", ["a", "b", "c", "d"],
                                        intro="※ (31~35) 다음 …")))
    assert "intro_range" in probs


def test_repeated_or_missing_options_are_caught():
    """C프로그래밍 2015-1-06: 보기가 '36, 40, 45, 45' 였다."""
    probs = [k for k, _w in lint.check_question(
        _q(6, "", ["36", "40", "45", "45"], intro=""))]
    assert "options" in probs
    probs = [k for k, _w in lint.check_question(_q(6, "", ["a", "b", "c"],
                                                   intro=""))]
    assert "options" in probs


def test_gaps_in_numbering_are_reported():
    bank = {"questions": [_q(n, "", ["a", "b", "c", "d"], intro="")
                          for n in (1, 2, 4)]}
    assert any("3" in w for _k, w in lint.check_bank(bank)["2019-1-01"])


def test_variant_banks_are_not_linted():
    assert lint.is_variant({"name": "2019학년도 1학기 변형문제", "questions": []})
    assert lint.is_variant({"questions": [{"qid": "2019-1-12-v1"}]})


def test_verify_no_longer_calls_a_marker_difference_the_same():
    """바로잡기가 '90% 같다' 로 놓쳤던 차이 — 이제는 다르다고 본다."""
    a = _q(12, GOOD_BOX, ["㉡", "㉢", "㉣", "㉤"])
    b = _q(12, GOOD_BOX, ["㉠", "㉡", "㉢", "㉣"])
    c = _q(12, BAD_BOX, ["㉡", "㉢", "㉣", "㉤"])
    assert ev.similar(a, b) == 0.0
    assert ev.similar(a, c) == 0.0
    assert ev.similar(a, dict(a)) >= ev.SAME


# --- exam_regrade ---------------------------------------------------------
def test_two_readings_must_agree_to_the_letter():
    a = _q(12, GOOD_BOX, ["㉡", "㉢", "㉣", "㉤"])
    spaced = dict(a, code=GOOD_BOX.replace("㉠", " ㉠ "))
    assert rg.agree(a, spaced)                    # 띄어쓰기는 따지지 않는다
    assert not rg.agree(a, _q(12, GOOD_BOX, ["㉠", "㉡", "㉢", "㉣"]))
    moved = GOOD_BOX.replace("int counter; ㉥", "int counter;").replace(
        "line */ ㉣", "line */ ㉣ ㉥")
    assert not rg.agree(a, _q(12, moved, ["㉡", "㉢", "㉣", "㉤"]))
    assert not rg.agree(a, {})


def test_applying_a_reading_keeps_the_answer_and_drops_stale_notes():
    old = _q(12, BAD_BOX, ["㉠", "㉡", "㉢", "㉣"], answer_no=3, lecture=6,
             explanation="틀린 보기로 쓴 해설", trust="image")
    got = _q(12, GOOD_BOX, ["㉡", "㉢", "㉣", "㉤"])
    new = rg.apply_reading(old, got)
    assert new["answer_no"] == 3 and new["lecture"] == 6
    assert new["code"] == GOOD_BOX
    assert [o["text"] for o in new["options"]] == ["㉡", "㉢", "㉣", "㉤"]
    assert "explanation" not in new and "trust" not in new


def test_a_question_crop_runs_to_the_next_question_in_its_column():
    boxes = {"q": {12: (40, 300, 340, 360), 13: (40, 380, 340, 440),
                   20: (400, 100, 700, 160)},
             "shared": [(12, 14, (40, 100, 340, 290))]}
    rects = rg.crop_rects(12, boxes, 728, 1031)
    assert len(rects) == 1                        # 지문과 바로 붙어 있어 한 장
    x0, y0, x1, y1 = rects[0]
    assert y0 < 100 and abs(y1 - (380 - rg.NEXT_GAP)) < 1e-6
    assert x1 <= 728 / 2                          # 옆 단은 넣지 않는다


def test_a_later_question_gets_the_passage_and_itself_but_not_the_one_between():
    """13번 그림에 12번까지 끼어들었다 — 지문과 13번만 이어 붙인다."""
    boxes = {"q": {12: (40, 300, 340, 360), 13: (40, 380, 340, 440)},
             "shared": [(12, 14, (40, 100, 340, 290))]}
    rects = rg.crop_rects(13, boxes, 728, 1031)
    assert len(rects) == 2
    passage, own = rects
    assert passage[3] < 300 and own[1] > 360


# --- 퀴즈 화면 --------------------------------------------------------------
def test_the_quiz_card_warns_about_a_doubtful_exam_question():
    from app.views import quiz_view as qv
    assert "원본과 다르게" in qv.doubt_text(_q(12, BAD_BOX, ["㉠", "㉡", "㉢", "㉣"]))
    assert qv.doubt_text(_q(12, GOOD_BOX, ["㉡", "㉢", "㉣", "㉤"])) == ""
    assert qv.doubt_text(dict(_q(12, BAD_BOX, ["㉠"]), source="형성평가")) == ""


def test_an_image_question_needs_its_picture(tmp_path):
    from app.views import quiz_view as qv
    q = _q(12, BAD_BOX, ["㉠", "㉡", "㉢", "㉣"], trust="image",
           sheet_image="원본.png", answer_no=3)
    assert not qv.image_only(q, tmp_path)          # 그림 파일이 없으면 글로
    (tmp_path / "지문").mkdir()
    (tmp_path / "지문" / "원본.png").write_bytes(b"x")
    assert qv.image_only(q, tmp_path)
    assert qv.answer_line(q, True) == "정답: 3번"   # 옮긴 보기 글은 쓰지 않는다


def test_circled_syllables_are_markers_too():
    """컴퓨터구조 블록도는 ㉮·㉯ 를 쓴다."""
    assert lint.marks("㉮와 ㉰") == ["㉮", "㉰"]
    q = _q(13, "", ["㉮", "㉯", "㉰", "㉱"], intro="")
    assert "marker_missing" in dict(lint.check_question(q))


def test_exam_cards_carry_the_sheet_number():
    """카드 머리가 목록 순서(Q07)였다 — 기출은 시험지 번호를 단다."""
    from app.views import quiz_view as qv
    assert qv.card_label(7, {"qid": "2019-1-12"}) == "12번"
    assert qv.card_label(7, {"qid": "74151"}) == "Q07"
    assert qv.card_label(2, {"qid": "2019-1-12-v1"}) == "Q02"   # 변형은 순서


def test_exam_banks_are_shown_in_sheet_order(tmp_path):
    import json

    from quiz_page import collect_banks
    bank = {"course": "C", "seq": 20191, "name": "2019-1", "exam": {"year": 2019},
            "questions": [{"qid": f"2019-1-{n:02d}", "question": "q",
                           "options": [{"no": 1, "text": "a"}]}
                          for n in (3, 1, 2)]}
    (tmp_path / "C_기출2019-1.json").write_text(json.dumps(bank),
                                                encoding="utf-8")
    got = collect_banks(tmp_path)[0]["questions"]
    assert [q["qid"] for q in got] == ["2019-1-01", "2019-1-02", "2019-1-03"]


def test_a_passage_on_the_previous_page_is_found():
    """2014-1 C 12·13번: 지문 (11~13) 은 앞 쪽 오른쪽 단 맨 아래에 있었다."""
    pages = {0: {"q": {11: (40, 100, 340, 160)},
                 "shared": [(11, 13, (374, 718, 688, 930))]},
             1: {"q": {12: (40, 60, 340, 120), 13: (40, 130, 340, 190)},
                 "shared": []}}
    rects = rg.crop_rects(12, pages[1], 728, 1031)
    assert rg.passage_elsewhere(12, pages, 1, rects) == (0, (374, 718, 688, 930))
    assert rg.passage_elsewhere(20, pages, 1, rects) is None
    same = {0: {"q": {12: (40, 300, 340, 360)},
                "shared": [(12, 14, (40, 100, 340, 290))]}}
    rects = rg.crop_rects(12, same[0], 728, 1031)
    assert rg.passage_elsewhere(12, same, 0, rects) is None   # 이미 붙어 있다


def test_a_marker_inside_a_figure_is_only_trusted_as_the_original_picture():
    """컴퓨터구조 2019-2 18·19번: 블록도의 ㉰·㉮ 가 ㉠ 으로 옮겨졌다. 2014-2-18 은
    두 모델이 똑같이 ㉲ 를 ㉢ 으로 읽었다 — 그림 속 표시는 원본 그림으로만 낸다."""
    q = _q(19, "", ["64 × 26", "128 × 27", "256 × 27", "256 × 28"],
           intro="※ (18~21) 다음 그림은 마이크로 프로그램 제어기이다.",
           question="MUX1에서 ㉠로 입력되는 데이터가 6비트이면 ㉡는?",
           intro_image="블록도.png")
    assert "marker_in_image" in dict(lint.check_question(q))
    assert "marker_in_image" in dict(lint.check_question(
        dict(q, double_read="Y")))          # 두 번 읽은 것도 믿지 않는다
    assert "marker_in_image" not in dict(lint.check_question(
        dict(q, trust="image", sheet_image="원본.png")))
    assert "marker_in_image" not in dict(lint.check_question(
        dict(q, intro_image="")))          # 그림이 없으면 다른 규칙이 본다


def test_a_double_reading_is_marked_on_the_question():
    new = rg.apply_reading(_q(19, "", ["a", "b", "c", "d"]),
                           _q(19, "", ["a", "b", "c", "d"]))
    assert new["double_read"] == "Y"


def test_pictures_are_shown_at_the_sheet_scale(tmp_path):
    """원본 그림을 695px 에 꽉 채워 늘려 글자가 지나치게 컸다."""
    from PIL import Image

    from app.views import quiz_view as qv
    sheet = tmp_path / "C_20191강_2019-1-12_원본.png"
    Image.new("RGB", (1056, 600), "white").save(sheet)
    fig = tmp_path / "자료구조_20122강_2012-2-19.png"
    Image.new("RGB", (440, 300), "white").save(fig)
    lms = tmp_path / "형성평가_지문.png"
    Image.new("RGB", (300, 100), "white").save(lms)
    assert qv.picture_width(sheet) == int(1056 / 3.0 * qv.SHEET_SCALE)
    assert qv.picture_width(fig) == int(440 / 2.2 * qv.SHEET_SCALE)
    assert qv.picture_width(lms) == 300
    assert qv.picture_width(sheet, big=True) == qv.INTRO_IMAGE_WIDTH


def test_picture_options_must_be_shown_as_the_original():
    """자료구조 2019-2-50: 보기 ①~④ 가 큐 그림이라 모두 빈 칸, 연산 목록은 한 줄로 붙었다."""
    q = {"qid": "2019-2-50", "question": "⑥ 연산을 수행한 후의 큐의 모습은?",
         "code": "① Create_q(4); ② Add_q(queue, 'A'); ③ Add_q(queue, 'B');",
         "options": [{"no": i, "text": ""} for i in range(1, 5)]}
    kinds = dict(lint.check_question(q))
    assert "options_blank" in kinds and "box_flattened" in kinds
    # 2019-2-40: '그림 참조' 로 채운 보기도 빈 보기와 같다
    q40 = dict(q, code="", options=[{"no": i, "text": "그림 참조"}
                                    for i in range(1, 5)])
    assert "options_blank" in dict(lint.check_question(q40))
    ok = dict(q, trust="image", sheet_image="원본.png")
    assert lint.check_question(ok) == []
    lined = dict(q, code="① Create_q(4);\n② Add_q(queue, 'A');\n⑥ Delete_q(queue);",
                 options=[{"no": i, "text": t} for i, t in
                          enumerate(["A", "B", "C", "D"], 1)])
    assert lint.check_question(lined) == []


# 자료구조 2019-2 시험지 첫 두 쪽의 문항 자리(문항자리.json 그대로)
PAGES_2019_2 = {
    0: {"q": {36: (32, 140, 356, 258), 39: (32, 614, 356, 718),
              40: (32, 724, 359, 983), 41: (370, 193, 696, 466),
              44: (370, 883, 696, 985)}, "shared": []},
    1: {"q": {45: (31, 43, 358, 170), 49: (31, 748, 358, 983),
              50: (370, 52, 696, 374)}, "shared": []},
}


def test_options_that_run_into_the_next_column_are_attached():
    """2019-2-40: 왼쪽 단 맨 아래 문항의 보기 그림이 오른쪽 단 맨 위로 넘어갔다."""
    more = rg.continuation(40, PAGES_2019_2, 0, 729, 1032)
    assert more is not None
    pg, rect = more
    assert pg == 0 and rect[0] > 729 / 2          # 오른쪽 단
    assert rect[1] < 50 and rect[3] < 193         # 쪽 머리 아래 ~ 41번 위
    # 다음 단이 곧바로 새 문항으로 시작하면 이어진 것이 없다
    assert rg.continuation(44, PAGES_2019_2, 0, 729, 1032) is None
    assert rg.continuation(49, PAGES_2019_2, 1, 729, 1032) is None
    assert rg.continuation(39, PAGES_2019_2, 0, 729, 1032) is None


def test_the_page_footer_is_kept_out_of_crops():
    top, bottom = rg.body_limits(PAGES_2019_2, 1032)
    assert top == 43 and bottom < 995             # 꼬리말 '… 6-4' 앞에서 멈춘다


def test_thin_rules_are_trimmed_but_box_edges_stay():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (300, 200), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((20, 20, 280, 120), outline="black", width=2)   # 상자
    d.line((0, 180, 300, 180), fill="black", width=2)           # 꼬리말 위 줄
    cut = rg.trim_footer_rule(im)
    assert 122 <= cut.height < 150
    boxed = Image.new("RGB", (300, 130), "white")
    ImageDraw.Draw(boxed).rectangle((20, 20, 280, 120), outline="black", width=2)
    assert rg.trim_footer_rule(boxed).height == 130             # 상자 밑변은 남는다
    head = Image.new("RGB", (300, 200), "white")
    hd = ImageDraw.Draw(head)
    hd.line((0, 5, 300, 5), fill="black", width=2)              # 쪽 머리 밑줄
    hd.rectangle((20, 40, 280, 120), fill="black")
    assert rg.trim_rules(head).height < 200 - 30


def test_dropped_and_misread_markers_are_caught():
    """2019-2-54 '② ㉡에는' 이 '[ ]에는' 으로, 2017-2-59 '㉠, ㉡' 이 '⑦, ㉠' 으로."""
    q54 = {"qid": "2019-2-54", "question": "연결리스트 그림에 대한 설명으로 틀린 것은?",
           "intro_image": "54.png",
           "options": [{"no": 1, "text": "C언어로 구현한다면 포인터 변수로 구현된다."},
                       {"no": 2, "text": "[ ]에는 데이터 필드에 해당한다."},
                       {"no": 3, "text": "head는 링크 필드만을 갖는다."},
                       {"no": 4, "text": "마지막 노드의 포인터는 head에 대한 주소값을 갖는다."}]}
    assert "marker_dropped" in dict(lint.check_question(q54))
    q59 = {"qid": "2017-2-59", "question": "빈 칸 ⑦, ㉠에 들어갈 알맞은 코드는?",
           "code": "⑦    while(  ⑦  ){\n⑨        while(  ㉠  ){",
           "options": [{"no": 1, "text": "⑦ : v에 인접한 모든 노드 w\n㉠ : !q_empty()"},
                       {"no": 2, "text": "⑦ : !q_empty()\n㉠ : v에 인접한 모든 노드 w"},
                       {"no": 3, "text": "⑦ : q_empty()\n㉠ : v"},
                       {"no": 4, "text": "⑦ : !VISITED[w]\n㉠ : w"}]}
    assert "mixed_marks" in dict(lint.check_question(q59))
    # 함수 호출의 () 와 바른 ㉠·㉡ 은 걸지 않는다
    fine = {"qid": "x", "question": "빈 칸 ㉠, ㉡ 에 들어갈 것은?",
            "code": "while( ㉠ ){\n while( ㉡ ){",
            "options": [{"no": i, "text": t} for i, t in enumerate(
                ["㉠ : main()\n㉡ : puts( )", "㉠ : a\n㉡ : b",
                 "㉠ : c\n㉡ : d", "㉠ : e\n㉡ : f"], 1)]}
    kinds = dict(lint.check_question(fine))
    assert "marker_dropped" not in kinds and "mixed_marks" not in kinds


def test_a_circled_number_that_is_not_a_line_label_is_caught():
    """2018-2-56 '빈칸 ㉠' 이 '빈칸 ⑦' 로. 2017-2-58 의 '⑦ 코드' 는 줄 번호라 맞다."""
    q56 = {"qid": "2018-2-56", "question": "다음 빈칸 ⑦에 들어갈 알맞은 코드는?",
           "code": "NewNode->Llink = prevNode;\n[\n\t⑦\n]\n}",
           "options": [{"no": i, "text": t} for i, t in enumerate("abcd", 1)]}
    assert "circled_ref" in dict(lint.check_question(q56))
    q58 = dict(q56, question="몇 번의 ⑦ 코드가 실행되는가?",
               code="⑥    if(!VISITED[w])\n⑦        DFS(w);\n⑧ }")
    assert "circled_ref" not in dict(lint.check_question(q58))


def test_a_reading_that_changes_more_than_markers_is_not_trusted():
    """2017-2-59: 두 모델이 모두 'AddQueue(q,v)' 에 없는 ';' 를 붙였다."""
    old = {"question": "빈 칸 ⑦, ㉠에 들어갈 코드는? (2점)",
           "code": "⑥ AddQueue(q,v)\n⑦ while( ⑦ ){", "options": [
               {"no": 1, "text": "⑦ : a\n㉠ : b"}]}
    marks_only = {"question": "빈 칸 ㉠, ㉡에 들어갈 코드는?",
                  "code": "⑥ AddQueue(q,v)\n⑦ while( ㉠ ){", "options": [
                      {"no": 1, "text": "㉠ : a\n㉡ : b"}]}
    assert rg.same_but_marks(old, marks_only)
    semicolon = dict(marks_only, code="⑥ AddQueue(q,v);\n⑦ while( ㉠ ){")
    assert not rg.same_but_marks(old, semicolon)
