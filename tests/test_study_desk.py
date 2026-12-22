"""학습 데스크 — 노트 → 개념 카드, 문항 검증·균형, 기록 저장."""
from __future__ import annotations

import json

import pytest

import study_desk as sd
import study_gen as sg
import study_notes as sn
import study_runner as sr

NOTE_FIELDS = """---
과목: 오픈소스기반데이터분석
강번호: 7
---
# 오픈소스기반데이터분석 7강 - 데이터 전처리 2

## 데이터 정제와 결측치 처리

### 결측치(Missing Value) 찾기
🎬 [00:02:53]
![[오픈소스기반데이터분석_7강_00-02-53.jpg|695]]

**쉬운 정의**: 값이 비어 있는 상태입니다.
**왜 필요한가 / 어디에 쓰나**: 계산을 망칩니다.
**직관·비유·예시**: 설문지의 빈 칸.
**헷갈리기 쉬운 점**: `isnull()`과 `isna()`는 같다.

```python
df.isnull().sum()
```

## 실습: 데이터 전처리

### 7-1 데이터 결측치 찾기
결측치를 찾는 방법을 배웁니다.

```python
## 결측치 여부 확인
print(df.isnull())
```
**실행 결과 및 팁:**
* `True`가 빈 칸입니다.

## 한눈에 정리

*   **데이터 정제**: 고치거나 없앤다.
*   **결측치 탐색**: `isnull()`

## 예습 체크리스트

1.  비어 있는 데이터를 부르는 용어는?
2.  IQR 과 Z-Score 의 차이는?
"""

NOTE_BULLETS = """# 오픈소스기반데이터분석 12강 - 정형 데이터 분석

## 정형 데이터의 기초

### 정형 데이터의 특성
- **쉬운 정의**: 행과 열로 정리된 데이터.
- **왜 필요한가 / 어디에 쓰나**: 바로 집계할 수 있다.
- **헷갈리기 쉬운 점**: 텍스트 파일은 정형 데이터가 아니다.
"""

NOTE_PROSE = """# 오픈소스기반데이터분석 5강 - 데이터의 저장

## 데이터 저장의 이해

### 데이터 저장 방식: 파일
🎬 [00:03:39] (교재 p.4)

OS 의 파일 시스템을 활용해 저장하는 방식입니다.

- **장점**: 호환성이 뛰어나다.

# 이해하기 쉽게 설명

## 1. 파일과 데이터베이스

파일은 데이터를 파일 하나에 저장합니다.
"""


def test_note_fields_become_a_concept_card():
    note = sn.parse_note(NOTE_FIELDS)
    assert note["lec"] == 7 and note["title"] == "데이터 전처리 2"
    card = sn.concepts(note)[0]
    assert card["name"] == "결측치(Missing Value) 찾기"
    assert card["ts"] == "00:02:53"
    assert card["img"] == "오픈소스기반데이터분석_7강_00-02-53.jpg"
    assert card["define"] == "값이 비어 있는 상태입니다."
    assert card["why"] == "계산을 망칩니다."
    assert card["analogy"] == "설문지의 빈 칸."
    assert "isna()" in card["confuse"]
    assert card["code"] == ["df.isnull().sum()"]
    practice = [g for g in note["groups"] if g["practice"]][0]["items"][0]
    assert "## 결측치 여부 확인" in practice["code"][0]     # 코드 속 '##' 은 제목이 아니다
    assert note["summary"][1].endswith("`isnull()`")
    assert len(note["checklist"]) == 2
    assert card["id"] == "L07-01"


def test_bullet_fields_and_prose_notes_are_read_too():
    """강마다 쓴 모양이 달랐다 — '- **쉬운 정의**:' 와 칸 없는 줄글(5강)."""
    card = sn.concepts(sn.parse_note(NOTE_BULLETS))[0]
    assert card["define"] == "행과 열로 정리된 데이터." and card["confuse"]
    note = sn.parse_note(NOTE_PROSE)
    prose = sn.concepts(note)[0]
    assert prose["define"].startswith("OS 의 파일 시스템")
    assert "장점" in prose["text"]
    explain = [g for g in note["groups"] if g.get("explain")]
    assert explain and explain[0]["items"][0]["name"] == "1. 파일과 데이터베이스"


def test_callout_notes_read_the_same_as_bold_fields():
    """새 노트는 칸이 옵시디언 콜아웃이다 — 굵은 칸 노트와 같은 카드가 나와야 한다."""
    from note_format import to_obsidian
    before = sn.parse_note(NOTE_FIELDS)
    after = sn.parse_note(to_obsidian(NOTE_FIELDS, "오픈소스기반데이터분석_7강.pdf"))
    keys = ("id", "name", "ts", "img", "define", "why", "analogy", "confuse", "code")
    flat = lambda n: [{k: it[k] for k in keys}                     # noqa: E731
                      for g in n["groups"] for it in g["items"]]
    assert flat(after) == flat(before)
    assert after["summary"] == [s.replace("**", "") for s in before["summary"]]


def test_callout_fields_and_page_links_are_read():
    md = """# 자료구조 3강 - 스택

## 스택

### 스택의 정의
🎬 [00:05:00] ([[_강의록/자료구조_3강.pdf#page=5|교재 p.5]])

> [!info] 쉬운 정의
> 한쪽 끝에서만 넣고 빼는 구조입니다.
>
> 접시 쌓기를 떠올리면 됩니다.

> [!example]- 직관·비유
> 접시 더미.

> [!tip] 실행 결과 및 팁
> * 3 이 나온다
그 밖의 글 [[_강의록/자료구조_3강.pdf#page=6|교재 p.6]] 참고
"""
    card = sn.concepts(sn.parse_note(md))[0]
    assert card["define"] == "한쪽 끝에서만 넣고 빼는 구조입니다.\n\n접시 쌓기를 떠올리면 됩니다."
    assert card["analogy"] == "접시 더미."
    assert "실행 결과 및 팁:\n* 3 이 나온다" in card["text"]
    assert "그 밖의 글" in card["text"]
    assert "그 밖의 글 교재 p.6 참고" in card["text"] and "[[" not in card["text"]


def _q(**kw):
    q = {"kind": "concept", "ctype": "", "stem": "결측치를 세는 코드는?",
         "code": "", "options": ["a", "b", "c", "d"], "answer": 2,
         "notes": ["n1", "n2", "n3", "n4"]}
    q.update(kw)
    return q


def test_malformed_questions_are_dropped():
    assert sg.well_formed(_q()) == ""
    assert sg.well_formed(_q(options=["a", "b", "c"])) == "보기가 4개가 아닙니다"
    assert sg.well_formed(_q(options=["a", "a", "c", "d"])) == "같은 보기가 두 번 있습니다"
    assert sg.well_formed(_q(answer=5)) == "정답 번호가 1~4 가 아닙니다"
    assert sg.well_formed(_q(stem="위 문제의 df 에서 결측치 개수는?")) == "다른 문항을 가리킵니다"
    assert sg.well_formed(_q(kind="code")) == "코드 문항인데 코드가 없습니다"
    assert sg.clean_option("③ df.isnull()") == "df.isnull()"
    assert sg.clean_option("(2) 2") == "2"


def _runner(out, ok=True):
    return lambda code: {"ok": ok, "out": out, "err": "" if ok else "Error"}


def test_output_questions_must_match_the_run():
    """실행 결과 문항은 돌린 출력이 정답 보기와 같아야 남는다."""
    q = _q(kind="code", ctype="실행 결과", code="print([1, 2, 0])",
           options=["[1, 2, 0]", "[1, 1, 1]", "[3, 3, 3]", "[0, 2, 1]"], answer=1)
    assert sg.verify(q, run=_runner("[1, 2, 0]\r\n")) == ("실행 확인", "")
    level, why = sg.verify(q, run=_runner("[1, 1, 1]\n"))
    assert level == "" and "2]번 보기" in why or "[2]" in why
    assert sg.verify(dict(q, answer=2), run=_runner("[1, 2, 0]"))[0] == ""
    assert sg.verify(q, run=_runner("", ok=False))[0] == ""
    blank = _q(kind="code", ctype="빈칸 채우기", code="df.㉠()", filled="print(1)", expect="1")
    assert sg.verify(blank, run=_runner("1\n"))[0] == "실행 확인"
    assert sg.verify(blank, run=_runner("2\n"))[0] == ""
    assert sg.verify(dict(blank, filled=""), run=_runner("1"))[0] == ""
    assert sg.verify(_q(), run=_runner(""))[0] == "AI"


def test_answers_are_balanced_without_changing_the_right_option():
    qs = [_q(options=[f"o{i}a", f"o{i}b", f"o{i}c", f"o{i}d"], answer=1,
             notes=[f"정답{i}", "x", "y", "z"]) for i in range(8)]
    out = sg.balance(qs, seed=3)
    assert sorted(q["answer"] for q in out) == [1, 1, 2, 2, 3, 3, 4, 4]
    for i, q in enumerate(out):
        assert q["options"][q["answer"] - 1] == f"o{i}a"       # 정답 보기는 그대로
        assert q["notes"][q["answer"] - 1] == f"정답{i}"        # 해설도 함께 옮긴다


def test_pick_keeps_the_code_share():
    qs = [_q(kind="code", id=f"k{i}") for i in range(6)] + [_q(id=f"c{i}") for i in range(10)]
    got = sg.pick(qs, 9, 1 / 3)
    assert len(got) == 9 and sum(q["kind"] == "code" for q in got) == 3
    few = sg.pick([_q(kind="code")] * 1 + [_q()] * 3, 6, 0.5)
    assert len(few) == 4


def test_questions_link_to_their_concept():
    cards = [{"id": "L07-01", "name": "결측치(Missing Value) 찾기", "define": "값이 비어 있다 isnull()"},
             {"id": "L07-02", "name": "IQR(Interquartile Range)을 이용한 탐색", "define": "사분위"}]
    assert sg.find_concept("결측치(Missing Value) 찾기", cards) == "L07-01"
    assert sg.find_concept("IQR(Interquartile Range)을 이용한 탐색 ", cards) == "L07-02"
    assert sg.find_concept("없는 개념", cards) == ""
    assert sd.link_concept("df.isnull().sum() 으로 결측치 개수를 센다", cards) == "L07-01"
    assert sd.link_concept("전혀 관계없는 문장", cards) == ""


def test_formative_questions_lose_their_q_number():
    q = {"qid": "118004", "source": "형성평가", "question": "Q1 1. 다음 중 추론통계 기법은?",
         "options": [{"no": i, "text": t} for i, t in enumerate(["a", "b", "c", "d"], 1)],
         "answer_no": 2, "answer_by": "AI"}
    got = sd.from_bank(q, 9, "형성평가", [], 1)
    assert got["stem"] == "다음 중 추론통계 기법은?"
    assert got["id"] == "F09-01" and got["answer"] == 2
    assert got["verified"].startswith("AI 풀이 답")
    assert sd.from_bank(dict(q, answer_by=""), 9, "형성평가", [], 1)["verified"] == "학교 정답"


def test_unsafe_code_is_not_run():
    for code in ("import os\nos.remove('x')", "import subprocess", "open('x', 'w')",
                 "().__class__.__bases__", "from socket import socket"):
        with pytest.raises(sr.UnsafeCode):
            sr.check_safe(code)
    sr.check_safe("import pandas as pd\nimport numpy as np\nprint(pd.Series([1]).sum())")
    assert sr.norm_out("[1, 2]\r\n") == sr.norm_out("[1,2]")


def test_events_are_appended_and_read_back(tmp_path):
    p = tmp_path / "풀이기록.jsonl"
    assert sd.append_events(p, [{"t": "attempt", "qid": "G07-01", "correct": False},
                                {"no_type": 1}, "junk"]) == 1
    sd.append_events(p, [{"t": "mark", "card": "L07-01", "level": 2}])
    p.write_text(p.read_text(encoding="utf-8") + "깨진 줄\n", encoding="utf-8")
    got = sd.read_events(p)
    assert [e["t"] for e in got] == ["attempt", "mark"]


def test_the_server_only_takes_json_posts(tmp_path):
    """다른 사이트가 보내는 단순 요청(form)으로는 기록을 쓸 수 없다."""
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer

    (tmp_path / "index.html").write_text("<p>ok</p>", encoding="utf-8")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), sd.make_handler(tmp_path))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        body = json.dumps([{"t": "attempt", "qid": "x"}]).encode()
        req = urllib.request.Request(base + "/api/events", data=body,
                                     headers={"Content-Type": "application/json"})
        assert json.loads(urllib.request.urlopen(req).read())["saved"] == 1
        form = urllib.request.Request(base + "/api/events", data=b"t=attempt",
                                      headers={"Content-Type": "application/x-www-form-urlencoded"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(form)
        assert e.value.code == 415
        got = json.loads(urllib.request.urlopen(base + "/api/events").read())
        assert got == [{"t": "attempt", "qid": "x"}]
        assert b"ok" in urllib.request.urlopen(base + "/index.html").read()
    finally:
        srv.shutdown()
        srv.server_close()


def test_broken_json_from_the_model_is_repaired():
    """8강 응답이 세 번 깨졌다 — 코드 속 '\\d' 와 문자열 안 줄바꿈."""
    bad = '{"questions": [{"code": "re.sub(r\'\\d+\', \'\', s)", "stem": "a\nb"}]}'
    got = sg.parse_json(bad)
    assert got["questions"][0]["code"] == "re.sub(r'\\d+', '', s)"
    assert got["questions"][0]["stem"] == "a\nb"
    assert sg.parse_json('```json\n{"pairs": []}\n```') == {"pairs": []}
    assert sg.parse_json("응답 없음") == {}


def test_leftover_answer_slots_rotate_between_lectures():
    """10문항이면 두 번호가 3번씩 — 강마다 그 두 번호가 달라야 전체가 고르다."""
    from collections import Counter
    total = Counter()
    for lec in range(1, 9):
        qs = [_q(options=[f"a{i}", f"b{i}", f"c{i}", f"d{i}"], answer=1) for i in range(10)]
        total.update(q["answer"] for q in sg.balance(qs, seed=lec))
    assert max(total.values()) - min(total.values()) <= 2


def test_note_fragments_run_like_a_notebook(tmp_path, monkeypatch):
    """노트 코드는 앞 칸의 df 를 쓰는 조각이다 — 혼자 안 되면 앞 칸을 먼저 돌린다."""
    calls = []

    def fake_run(code, timeout=30, prefix="", figs=False, **kw):
        calls.append((code, prefix))
        if "missing.csv" in code:
            return {"ok": False, "out": "", "err": "FileNotFoundError: missing.csv", "figs": []}
        if "print(df" in code and "df =" not in prefix + code:
            return {"ok": False, "out": "", "err": "NameError: name 'df' is not defined", "figs": []}
        return {"ok": True, "out": "(2, 1)\n" if "print" in code else "", "err": "",
                "figs": [b"png"] if figs else []}

    monkeypatch.setattr(sr, "run_code", fake_run)
    lec = {"groups": [{"items": [
        {"code": ["df = pd.DataFrame({'a': [1, 2]})"]},
        {"code": ["print(df.shape)", "pd.read_csv('missing.csv')"]},
        {"code": ["!pip install x\nimport matplotlib.pyplot as plt\nplt.plot([1])\nplt.show()"]},
    ]}]}
    cache = {}
    assert sd.run_lecture(lec, cache, tmp_path) == 3
    b = [blk for g in lec["groups"] for it in g["items"] for blk in it["code"]]
    assert b[0]["ok"] and b[1]["ok"] and b[1]["out"] == "(2, 1)\n"
    assert not b[2]["ok"] and b[2]["why"] == "강의 데이터 파일이 있어야 돌아갑니다"
    assert b[3]["ok"] and b[3]["figs"] and (tmp_path / b[3]["figs"][0]).exists()
    assert "!pip" not in calls[-1][0]                     # 코랩 전용 줄은 뺀다
    assert b[1]["src"] == "print(df.shape)"               # 화면에는 원래 코드
    n = len(calls)
    sd.run_lecture(lec, cache, tmp_path)                  # 두 번째는 캐시에서
    assert len(calls) == n


def test_reasons_for_code_that_does_not_run():
    assert sd.why_not_run("허용하지 않은 import: os").startswith("파일·인터넷")
    assert sd.why_not_run("ModuleNotFoundError: No module named 'missingno'").startswith("missingno")
    assert sd.why_not_run("NameError: name 'df'").startswith("앞 실습")
    assert sr.exec_source("!pip install a\n%matplotlib inline\nplt.rc('font', family='NanumBarunGothic')") \
        == "plt.rc('font', family='Malgun Gothic')"
    assert sr.uses_plot("sns.heatmap(df)") and not sr.uses_plot("print(1)")


def test_attempts_are_also_written_as_an_obsidian_note(tmp_path):
    """옵시디언은 .jsonl 을 보여 주지 않는다 — 풀 때마다 풀이기록.md 도 고쳐 쓴다."""
    data = {"course": "오픈소스기반데이터분석",
            "lectures": [{"lec": 12, "title": "정형 데이터 분석", "groups": [
                {"items": [{"id": "L12-05", "name": "merge 메소드"}]}]}],
            "questions": [{"id": "G12-07", "src": "AI 문제", "stem": "merge 설명으로 **않은** 것은?",
                           "options": ["a", "b", "c", "d"], "notes": ["n1", "n2", "n3", "n4"],
                           "why": "left 는 왼쪽 기준", "code": ""}]}
    (tmp_path / "data.js").write_text("window.DESK = " + json.dumps(data, ensure_ascii=False) + ";\n",
                                      encoding="utf-8")
    sd.append_events(tmp_path / sd.LOG_FILE, [
        {"t": "attempt", "qid": "G12-07", "lec": 12, "kind": "concept", "concept": "L12-05",
         "chosen": 1, "answer": 2, "correct": False, "unsure": True, "date": "2026-12-12", "at": 1}])
    sd.write_log_note(tmp_path)
    note = (tmp_path / sd.LOG_NOTE).read_text(encoding="utf-8")
    assert "유형: 풀이기록" in note and "| 12강 정형 데이터 분석 | 1 | 0%" in note
    assert "- 고른 답: ① a" in note and "- 정답: ② b" in note
    assert "- 고른 보기는: n1" in note and "- 개념: 12강 merge 메소드" in note
    assert "**모름** (1): 12강 merge 메소드" in note


def test_line_explanations_keep_only_real_code_lines(tmp_path):
    """한 줄씩 풀이 — 원래 코드에 없는 줄(지어낸 줄)과 주석은 버린다."""
    import study_explain as se
    src = "## 요약 통계\nprint(df.describe(include=['object']).to_markdown())"
    got = se.clean_lines(src, [
        ["print(df.describe(include=['object']).to_markdown())", "문자열 열의 개수·종류 수·최빈값·빈도"],
        ["df.info()", "지어낸 줄"],
        ["## 요약 통계", "주석"],
        ["print(df.describe( include=['object'] ).to_markdown())", "공백만 달라도 같은 줄"],
        "깨진 줄"])
    assert [g[0][:12] for g in got] == ["print(df.des", "print(df.des"]
    data = {"lectures": [{"lec": 12, "groups": [{"items": [{"name": "12-1", "code": [{"src": src, "ok": False}]}]}]}]}
    (tmp_path / "생성").mkdir()
    se.cache_path(tmp_path, 12).write_text(json.dumps(
        {se.block_key(src): {"lines": got, "result": "표가 나온다"}}, ensure_ascii=False), encoding="utf-8")
    assert se.attach(data, tmp_path) == 1
    assert data["lectures"][0]["groups"][0]["items"][0]["code"][0]["explain"]["result"] == "표가 나온다"


def test_data_files_are_copied_into_the_run_folder(tmp_path):
    (tmp_path / "data" / "ch3").mkdir(parents=True)
    (tmp_path / "data" / "ch3" / "students.csv").write_text("a\n1\n", encoding="utf-8")
    (tmp_path / "data" / "ch7").mkdir()
    (tmp_path / "data" / "ch7" / "students.csv").write_text("a\n1\n", encoding="utf-8")   # 같은 이름은 하나만
    files = sd.data_files(tmp_path)
    assert [f.name for f in files] == ["students.csv"]
    if sr.data_python():
        r = sr.run_code("print(pd.read_csv('students.csv').shape)", data_files=files)
        assert r["ok"] and r["out"].strip() == "(1, 1)"
    with pytest.raises(sr.UnsafeCode):
        sr.check_safe("open('x.txt', 'w')")
    sr.check_safe("open('x.txt', 'w')", allow_open=True)    # 노트의 파일 실습만 허용


def test_korean_output_is_not_garbled():
    """격리 모드(-I)가 PYTHONIOENCODING 을 무시해 한글 출력이 깨졌다."""
    if not sr.data_python():
        pytest.skip("pandas 가 있는 파이썬이 없다")
    r = sr.run_code("print('김철수', 90)")
    assert r["ok"] and r["out"].strip() == "김철수 90"


def test_two_notes_of_one_lecture_become_one(tmp_path):
    """자료구조는 한 강에 영상이 둘이라 노트도 둘이다 — 한 강으로 합치고 id 를 다시 매긴다."""
    a = NOTE_FIELDS.replace("강번호: 7", "강번호: 1").replace("7강 - 데이터 전처리 2", "1강 - 자료구조란")
    (tmp_path / "자료구조 1강 - 자료구조란.md").write_text(a.replace("오픈소스기반데이터분석", "자료구조"), encoding="utf-8")
    (tmp_path / "자료구조 1강 - 자료구조란_ (2).md").write_text(
        "# 자료구조 1강 - 자료구조란 (2)\n\n## 둘째 영상\n\n### 정보\n**쉬운 정의**: 가공한 자료\n", encoding="utf-8")
    notes = sn.load_course_notes(tmp_path, "자료구조")
    assert len(notes) == 1
    items = [it for g in notes[0]["groups"] for it in g["items"]]
    assert [it["id"] for it in items] == [f"L01-{i:02d}" for i in range(1, len(items) + 1)]
    assert items[-1]["name"] == "정보" and items[-1]["path"].endswith("_ (2).md")


def test_q_prefixes_are_removed_and_titles_fall_back_to_the_file_name(tmp_path):
    assert sd.clean_stem("Q1 지문 [가]에 알맞은 것은?") == "지문 [가]에 알맞은 것은?"
    assert sd.clean_stem("Q2 2. 다음 중") == "다음 중"
    (tmp_path / "자료구조 2강 - 배열.md").write_text("## 배열\n\n### 정의\n**쉬운 정의**: 같은 자료형\n",
                                                    encoding="utf-8")
    assert sn.load_course_notes(tmp_path, "자료구조")[0]["title"] == "배열"


def test_exam_notes_are_attached_without_touching_the_answer(tmp_path):
    (tmp_path / sd.EXAM_NOTES).write_text(json.dumps({"items": {
        "2017-2-42": {"why": "후위는 B D C A", "notes": ["a", "b", "c", "d"],
                      "concept": "L07-12", "flag": "정답표 확인 필요"},
        "2016-2-36": {"why": "진입 차수", "notes": ["x"], "concept": "없는카드"}}},
        ensure_ascii=False), encoding="utf-8")
    notes = sd.load_exam_notes(tmp_path)
    item = {"answer": 1, "concept_id": "", "why": "", "notes": []}
    sd.add_exam_note(item, notes["2017-2-42"], {"L07-12"})
    assert item["answer"] == 1 and item["why"].startswith("후위")
    assert item["concept_id"] == "L07-12" and item["flag"] == "정답표 확인 필요"
    other = {"answer": 2, "concept_id": "L07-01"}
    sd.add_exam_note(other, notes["2016-2-36"], {"L07-12"})
    assert other["concept_id"] == "L07-01"                  # 없는 카드면 원래 연결 유지
    assert other["notes"] == ["x", "", "", ""]


def test_formative_ox_and_picture_options_on_the_desk(tmp_path, monkeypatch):
    """O/X 는 O·X 보기로, 그림을 못 받은 그림 보기 문항은 빼되 번호는 그대로."""
    import quiz_page as qp
    from quizbank import bank_path, make_bank, save_bank

    class _Cfg:
        summary_dir = str(tmp_path)
    (tmp_path / "자료구조 7강 - 트리.md").write_text(
        "# 자료구조 7강 - 트리\n\n## 트리\n\n### 트리\n**쉬운 정의**: 나무 모양.\n", encoding="utf-8")
    monkeypatch.setattr(qp, "default_quiz_paths", lambda c: (tmp_path / "퀴즈", tmp_path / "q.html"))
    blank = lambda n: [{"no": i, "text": ""} for i in range(1, n + 1)]          # noqa: E731
    save_bank(bank_path(_Cfg, "자료구조", 7), make_bank("자료구조", 7, "트리", [
        {"qid": "1", "source": "형성평가", "question": "Q1 맞나?", "options": blank(2), "answer_text": "O"},
        {"qid": "2", "source": "형성평가", "question": "Q2 완전 이진 트리는?", "options": blank(4)},
        {"qid": "3", "source": "형성평가", "question": "Q3 그림 보기", "answer_no": 3,
         "options": [{"no": i, "text": "", "image": f"p{i}.png"} for i in range(1, 5)]}]))
    data = sd.collect(_Cfg, "자료구조")
    qs = {q["id"]: q for q in data["questions"] if q["src"] == "형성평가"}
    assert qs["F07-01"]["options"] == ["O", "X"] and qs["F07-01"]["answer"] == 1
    assert "F07-02" not in qs and data["left_out"] == ["7강 완전 이진 트리는?"]
    assert qs["F07-03"]["opt_imgs"] == ["p1.png", "p2.png", "p3.png", "p4.png"]
    assert "opt_imgs" not in qs["F07-01"]


# ---- 정답 고치기 (AI 가 정한 답이 틀렸을 때) -------------------------------
def _desk_with_bank(tmp_path, answer_by="AI"):
    quiz = tmp_path / "퀴즈"
    quiz.mkdir()
    bank = {"course": "자료구조", "seq": 7, "name": "트리", "questions": [
        {"qid": "129265", "source": "형성평가", "question": "Q3 완전 이진 트리는?",
         "options": [{"no": i, "text": f"보기{i}"} for i in range(1, 5)],
         "answer_no": 1, "answer_text": "", "explanation": "", "answer_by": answer_by}]}
    (quiz / "자료구조_7강.json").write_text(json.dumps(bank, ensure_ascii=False), encoding="utf-8")
    q = sd.from_bank(bank["questions"][0], 7, "형성평가", [], 3, "자료구조_7강.json")
    data = {"course": "자료구조", "lectures": [], "questions": [q]}
    (tmp_path / "data.js").write_text("window.DESK = " + json.dumps(data, ensure_ascii=False) + ";\n",
                                      encoding="utf-8")
    return quiz, data


def test_fixed_answers_regrade_the_records(tmp_path):
    _quiz, data = _desk_with_bank(tmp_path)
    q = data["questions"][0]
    assert q["bank"] == "자료구조_7강.json" and q["bank_qid"] == "129265" and sd.fixable(q)
    events = [{"t": "attempt", "qid": "F07-03", "chosen": 3, "answer": 1, "correct": False},
              {"t": "fix", "qid": "F07-03", "answer": 3, "prev": 1},
              {"t": "fix", "qid": "F07-03", "answer": "x"}]              # 깨진 기록은 무시
    got = sd.apply_fixes(data, events)
    assert got[0]["correct"] is True and got[0]["answer"] == 3
    assert events[0]["correct"] is False                                 # 원본은 그대로
    assert "지금 틀린 상태인 문제 (0)" in sd.log_note(data, events)


def test_school_answers_cannot_be_fixed(tmp_path):
    quiz, data = _desk_with_bank(tmp_path, answer_by="")
    q = data["questions"][0]
    assert q["verified"] == "학교 정답" and not sd.fixable(q)
    events = [{"t": "attempt", "qid": "F07-03", "chosen": 3, "answer": 1, "correct": False},
              {"t": "fix", "qid": "F07-03", "answer": 3}]
    assert sd.apply_fixes(data, events)[0]["correct"] is False
    assert not sd.fix_bank(quiz, "자료구조_7강.json", "129265", 3)
    assert not sd.fix_bank(quiz, "../자료구조_7강.json", "129265", 3)   # 경로가 섞인 이름


def test_the_server_writes_a_fix_into_the_quiz_bank(tmp_path):
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer

    quiz, _data = _desk_with_bank(tmp_path)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), sd.make_handler(tmp_path, quiz))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        body = json.dumps([{"t": "fix", "qid": "F07-03", "answer": 4, "prev": 1}]).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/events",
                                     data=body, headers={"Content-Type": "application/json"})
        assert json.loads(urllib.request.urlopen(req).read())["saved"] == 1
    finally:
        srv.shutdown()
        srv.server_close()
    q = json.loads((quiz / "자료구조_7강.json").read_text(encoding="utf-8"))["questions"][0]
    assert q["answer_no"] == 4 and q["answer_by"] == "직접"
    # 다시 만들면 데스크에 '직접 고친 답' 으로 나오고, 또 고칠 수 있다
    again = sd.from_bank(q, 7, "형성평가", [], 3, "자료구조_7강.json")
    assert again["verified"] == "직접 고친 답" and again["answer"] == 4 and sd.fixable(again)


# ---- 노트가 아직 없는 강 (알고리즘처럼 막 시작한 과목) -----------------------
def test_lectures_without_notes_are_on_the_desk(tmp_path, monkeypatch):
    import quiz_page as qp
    from quizbank import bank_path, make_bank, save_bank

    class _Cfg:
        summary_dir = str(tmp_path)
        base_dir = tmp_path
        downloads_dir = tmp_path / "dl"
    (tmp_path / "알고리즘 1강 - 소개.md").write_text(
        "# 알고리즘 1강 - 소개\n\n## 소개\n\n### 알고리즘\n**쉬운 정의**: 절차.\n", encoding="utf-8")
    (tmp_path / "lectures.json").write_text(json.dumps({"courses": [{"name": "알고리즘", "lectures": [
        {"seq": 1, "name": "소개"}, {"seq": 2, "name": "정렬 (1)"}]}]}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(qp, "default_quiz_paths", lambda c: (tmp_path / "퀴즈", tmp_path / "q.html"))
    save_bank(bank_path(_Cfg, "알고리즘", 2), make_bank("알고리즘", 2, "정렬 (1)", [
        {"qid": "9", "source": "형성평가", "question": "Q1 정렬은?", "answer_no": 1,
         "options": [{"no": i, "text": f"보기{i}"} for i in range(1, 5)]}]))
    data = sd.collect(_Cfg, "알고리즘")
    lecs = {l["lec"]: l for l in data["lectures"]}
    assert not lecs[1].get("no_note") and lecs[2]["no_note"] and lecs[2]["title"] == "정렬 (1)"
    q = [q for q in data["questions"] if q["lec"] == 2][0]
    assert q["id"] == "F02-01" and q["concept_id"] == ""      # 노트가 없어도 풀 수 있다


def test_note_jobs_run_one_at_a_time(tmp_path):
    class _P:
        def __init__(self):
            self.code = None
        def poll(self):
            return self.code
        @property
        def returncode(self):
            return self.code
    made = []
    jobs = sd.NoteJobs("알고리즘", tmp_path, launcher=lambda lec, log: made.append(lec) or _P())
    assert jobs.start(3)[0] and jobs.status()["running"] == 3
    ok, msg = jobs.start(4)
    assert not ok and "3강" in msg and made == [3]
    jobs.proc.code = 0
    assert jobs.status() == {"running": None, "last": {"lec": 3, "ok": True}}


def test_the_server_starts_notes_only_for_lectures_without_one(tmp_path):
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer

    data = {"course": "알고리즘", "questions": [], "lectures": [
        {"lec": 1, "title": "소개", "groups": []}, sd.empty_lecture(2, "정렬")]}
    (tmp_path / "data.js").write_text("window.DESK = " + json.dumps(data, ensure_ascii=False) + ";\n",
                                      encoding="utf-8")
    started = []
    jobs = sd.NoteJobs("알고리즘", tmp_path, launcher=lambda lec, log: started.append(lec) or object())
    srv = ThreadingHTTPServer(("127.0.0.1", 0), sd.make_handler(tmp_path, None, jobs))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/api/note"

    def post(body):
        req = urllib.request.Request(base, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert post({"lec": 1}) == 400 and post({"lec": "x"}) == 400
        assert post({"lec": 2}) == 200 and started == [2]
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_server_opens_only_obsidian_links(tmp_path, monkeypatch):
    """'Obsidian 을 여시겠습니까?' 를 두 번 묻지 않게 서버가 직접 연다 — obsidian:// 만."""
    import os
    import threading
    import urllib.request
    from http.server import ThreadingHTTPServer

    opened = []
    monkeypatch.setattr(os, "startfile", lambda u: opened.append(u), raising=False)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), sd.make_handler(tmp_path))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/api/open"

    def post(uri):
        req = urllib.request.Request(base, data=json.dumps({"uri": uri}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert post("obsidian://open?path=x.md") == 200
        assert post("C:/Windows/notepad.exe") == 400 and post("https://example.com") == 400
    finally:
        srv.shutdown()
        srv.server_close()
    assert opened and set(opened) == {"obsidian://open?path=x.md"}   # 1.5초 뒤 한 번 더 올 수 있다


def test_exam_questions_keep_double_answers_and_scope():
    q = {"qid": "2010-1-44", "question": "몇 개인가?", "answer_no": 3, "answer_nos": [3, 4], "off_scope": "유전 알고리즘",
         "options": [{"no": i, "text": str(i)} for i in range(1, 5)]}
    out = sd.from_bank(q, 3, "기출", [], 0)
    assert out["answers"] == [3, 4] and out["off"] == "유전 알고리즘"
    plain = sd.from_bank({**q, "answer_nos": None, "off_scope": ""}, 3, "기출", [], 0)
    assert "answers" not in plain and "off" not in plain


def test_exam_note_can_unlink_a_wrong_concept():
    item = {"concept_id": "L01-03", "why": ""}
    sd.add_exam_note(item, {"why": "큐입니다.", "notes": ["a", "b", "c", "d"], "concept": ""}, {"L01-03"})
    assert item["concept_id"] == "" and item["why"] == "큐입니다."
