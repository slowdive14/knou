"""deck_match 순수 로직 — 빈 표지 슬라이드 판별/제외.

본문 잉크 비율로 '제목만 있고 본문이 텅 빈' 표지/구분 슬라이드를 골라
덱에서 빼는 로직만 검증한다(영상 추출·Gemini 매칭은 수동 검증).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

pytest.importorskip("PIL")
pytest.importorskip("google.genai")  # deck_match 가 상단에서 import

from PIL import Image, ImageDraw  # noqa: E402

from deck_match import (  # noqa: E402
    body_ink_ratio,
    drop_empty_slides,
    is_empty_slide,
    scrub_empty_embeds,
)


def _img(tmp_path, name, black_box=None):
    """흰 슬라이드(920x660). black_box=(l,t,r,b) 면 그 영역을 검게 칠한다."""
    im = Image.new("RGB", (920, 660), (255, 255, 255))
    if black_box:
        ImageDraw.Draw(im).rectangle(black_box, fill=(10, 10, 30))
    p = tmp_path / name
    im.save(p)
    return p


# --- body_ink_ratio --------------------------------------------------------
def test_body_ink_ratio_white_is_near_zero(tmp_path):
    assert body_ink_ratio(_img(tmp_path, "white.png")) < 0.001


def test_body_ink_ratio_with_content_is_high(tmp_path):
    p = _img(tmp_path, "content.png", black_box=(120, 220, 700, 520))
    assert body_ink_ratio(p) > 0.1


def test_body_ink_ratio_unreadable_returns_one(tmp_path):
    # 못 읽는 경로 → 1.0(보수적으로 '내용 있음')
    assert body_ink_ratio(tmp_path / "nope.png") == 1.0


# --- is_empty_slide --------------------------------------------------------
def test_is_empty_slide_true_for_blank(tmp_path):
    assert is_empty_slide(_img(tmp_path, "blank.png")) is True


def test_is_empty_slide_false_for_content(tmp_path):
    p = _img(tmp_path, "c.png", black_box=(120, 220, 700, 520))
    assert is_empty_slide(p) is False


def test_is_empty_slide_unreadable_kept(tmp_path):
    # 못 읽으면 빈 슬라이드로 보지 않는다(=유지)
    assert is_empty_slide(tmp_path / "missing.png") is False


# --- drop_empty_slides -----------------------------------------------------
def test_drop_empty_slides_filters_and_renumbers(tmp_path):
    blank = _img(tmp_path, "b.png")
    full = _img(tmp_path, "f.png", black_box=(120, 220, 700, 520))
    deck = [
        {"n": 1, "sec": 0, "path": blank},
        {"n": 2, "sec": 10, "path": full},
        {"n": 3, "sec": 20, "path": blank},
    ]
    kept = drop_empty_slides(deck)
    assert len(kept) == 1
    assert kept[0]["sec"] == 10
    assert kept[0]["n"] == 1          # 남은 슬라이드 번호 재정렬


def test_drop_empty_slides_disabled_with_zero_thresh(tmp_path):
    blank = _img(tmp_path, "b.png")
    deck = [{"n": 1, "sec": 0, "path": blank}]
    assert len(drop_empty_slides(deck, thresh=0)) == 1


# --- scrub_empty_embeds (잔존 빈 임베드 청소) ------------------------------
def test_scrub_empty_embeds_removes_blank_keeps_content(tmp_path):
    blank = _img(tmp_path, "blank.png")
    full = _img(tmp_path, "full.png", black_box=(120, 220, 700, 520))
    md = (
        "## 개념A\n- 내용 🎬 [00:10]\n"
        f"![[{full.name}]]\n"
        "## 개념B\n- 내용 🎬 [00:54]\n"
        f"![[{blank.name}]]\n"
    )
    new_md, removed = scrub_empty_embeds(md, tmp_path)
    assert blank.name in removed
    assert f"![[{blank.name}]]" not in new_md
    assert f"![[{full.name}]]" in new_md     # 내용 임베드는 유지
    assert "🎬 [00:54]" in new_md            # 마커(타임스탬프)는 유지


def test_scrub_empty_embeds_keeps_missing_file(tmp_path):
    # 파일이 없으면 함부로 지우지 않는다(보수적)
    md = "글 🎬 [00:01]\n![[gone.png]]\n"
    new_md, removed = scrub_empty_embeds(md, tmp_path)
    assert removed == set()
    assert "![[gone.png]]" in new_md


# --- 모델이 번호 대신 설명을 보내도 무너지지 않는다 --------------------------
# 실측 사고(logs/run_20260904_103640.log · C프로그래밍 7강):
#   ✗ capture 예외: invalid literal for int() with base 10:
#     '개념 1 [1.1 함수의 호출과 자료 전달]'
# 번호만 달라고 요청해도 모델이 설명을 덧붙여 보내는 경우가 있는데, int() 가
# 그대로 예외를 일으켜 capture 단계가 통째로 무너졌다(노트는 만들어졌는데
# 슬라이드 이미지만 빠짐).
from deck_match import as_index, index_map, matched_plan  # noqa: E402


def test_as_index_reads_plain_numbers():
    assert as_index(3) == 3
    assert as_index("3") == 3
    assert as_index(" 7 ") == 7


def test_as_index_reads_number_inside_a_sentence():
    assert as_index("개념 1 [1.1 함수의 호출과 자료 전달]") == 1
    assert as_index("슬라이드 12번") == 12


def test_as_index_gives_up_gracefully():
    assert as_index("없음") is None
    assert as_index(None) is None
    assert as_index("") is None
    assert as_index(True) is None          # bool 은 번호가 아니다


def test_index_map_drops_unreadable_entries():
    got = index_map([{"c": "개념 2 [제목]", "slide": 5},
                     {"c": "알 수 없음", "slide": 1},
                     {"c": 3, "slide": 7},
                     "문자열", None])
    assert sorted(got) == [2, 3]


def test_matched_plan_survives_verbose_model_output():
    deck = [{"n": 5, "sec": 100}, {"n": 7, "sec": 200}]
    concepts = [{"heading": "가"}, {"heading": "나"}, {"heading": "다"}]
    result = [{"c": "개념 1 [1.1 함수의 호출]", "slide": "슬라이드 5"},
              {"c": 2, "slide": 7},
              {"c": "설명만 있음", "slide": "없음"}]
    plan = matched_plan(deck, concepts, result)
    assert plan == {0: 100, 1: 200}        # 예외 없이 읽을 수 있는 것만 반영


def test_matched_plan_ignores_unknown_slide_numbers():
    deck = [{"n": 5, "sec": 100}]
    concepts = [{"heading": "가"}]
    assert matched_plan(deck, concepts, [{"c": 1, "slide": 99}]) == {}


# --- 실습 단계 그림 — 단계가 끝날 무렵 화면, 위치는 그대로 -------------------
# 실측: 4강 4-1·4-2 가 모두 36:50 '빈 실습지' 화면을 받았고, 4-2 의 위치도
# 43:15 에서 36:50 으로 끌려갔다. Colab 화면은 몇 분이 슬라이드 한 장으로 묶인다.
from deck_match import (  # noqa: E402
    apply_to_note, parse_concepts, practice_concepts, practice_shots)

PRACTICE_MD = """# 4강
## 데이터 수집
### 정형 데이터
🎬 [00:09:00]
본문
## 실습
### 4-1 CSV 파일 읽기
🎬 [00:37:00]
코드
### 4-2 JSON 파일 읽기
🎬 [00:43:15]
코드
## 한눈에 정리
"""


def test_only_steps_under_the_practice_heading_count():
    concepts = parse_concepts(PRACTICE_MD)
    assert practice_concepts(PRACTICE_MD, concepts) == {1, 2}


def test_a_step_gets_the_screen_just_before_the_next_step():
    concepts = parse_concepts(PRACTICE_MD)
    shots = practice_shots(PRACTICE_MD, concepts, n_frames=5000)
    assert shots[1] == 43 * 60 + 15 - 10            # 4-2 시작 10초 전
    assert shots[2] == 43 * 60 + 15 + 60            # 마지막 단계는 시작+60초


def test_a_shot_never_runs_past_the_video():
    concepts = parse_concepts(PRACTICE_MD)
    shots = practice_shots(PRACTICE_MD, concepts, n_frames=2600)
    assert max(shots.values()) <= 2599


def test_a_step_keeps_its_marker_and_gets_the_new_picture():
    concepts = parse_concepts(PRACTICE_MD)
    out = apply_to_note(PRACTICE_MD, concepts, {0: 540, 2: 2655},
                        "오픈소스기반데이터분석", 4, keep_marker={2})
    assert "🎬 [00:43:15]" in out                     # 위치는 그대로
    assert "오픈소스기반데이터분석_4강_00-44-15.jpg" in out
    assert "🎬 [00:09:00]" in out


# --- 코드 속 '## 주석' 은 제목이 아니다 · 멀리 떨어진 슬라이드는 거절 --------
# 실측: 5강 5-2 부터 '## CSV 형식 저장' 같은 코드 주석을 제목으로 읽어 실습으로
# 보지 않았고, 0분 개념이 54분 '정리하기' 슬라이드에 붙어 위치가 끌려갔다.
from deck_match import fenced_lines, matched_plan  # noqa: E402

FENCED_MD = """# 5강
## 실습
### 5-1 CSV 형식 저장
🎬 [00:28:00]
```python
## DataFrame 생성
df = pd.DataFrame(data)
```
### 5-2 JSON 형식 저장
🎬 [00:30:30]
```python
## json.dump를 이용한 저장
```
## 한눈에 정리
"""


def test_lines_inside_code_blocks_are_known():
    lines = FENCED_MD.splitlines()
    got = fenced_lines(lines)
    assert lines.index("## DataFrame 생성") in got
    assert lines.index("## 실습") not in got


def test_a_code_comment_is_not_taken_for_a_heading():
    concepts = parse_concepts(FENCED_MD)
    assert [c["heading"] for c in concepts] == ["5-1 CSV 형식 저장",
                                                "5-2 JSON 형식 저장"]
    assert practice_concepts(FENCED_MD, concepts) == {0, 1}


def test_a_slide_far_from_the_note_time_is_refused():
    deck = [{"n": 1, "sec": 30}, {"n": 2, "sec": 54 * 60 + 48}]
    concepts = [{"cur_sec": 60}, {"cur_sec": 5 * 60}]
    result = [{"c": 1, "slide": 2}, {"c": 2, "slide": 1}]
    assert matched_plan(deck, concepts, result) == {1: 30}


def test_a_concept_without_a_time_is_not_judged_by_distance():
    deck = [{"n": 1, "sec": 3000}]
    assert matched_plan(deck, [{"cur_sec": 0}], [{"c": 1, "slide": 1}]) == \
        {0: 3000}


# --- 실습 화면 후보 — 다음 칸으로 넘어가기 직전 ------------------------------
# 실측: 4강 4-2 는 47:33(완성 코드 + 실행 결과) 직후 47:36 에 4-3 으로 스크롤했다.
from deck_match import (  # noqa: E402
    first_jump, pre_jump_secs, with_practice_frames)


def _hashes(jumps, n=400):
    """jumps 초마다 화면이 확 바뀌는 해시 열."""
    out, cur = [], 0
    for s in range(n):
        if s in jumps:
            cur = (1 << 40) - 1 if cur == 0 else 0
        out.append(cur)
    return lambda s: out[max(0, min(s, n - 1))]


def test_the_screen_just_before_a_scroll_is_found():
    h = _hashes({100})
    assert first_jump(h, 10, 200) == 97          # 3초 떨어진 화면끼리 비교


def test_no_scroll_gives_nothing():
    assert first_jump(_hashes(set()), 10, 200) is None


def test_candidates_are_spaced_and_include_the_end():
    h = _hashes({50, 55, 150})
    got = pre_jump_secs(h, 0, 300)
    assert got == [47, 147, 300]                 # 50·55 는 20초 안이라 하나


def test_a_step_falls_back_to_the_screen_before_the_scroll():
    md = PRACTICE_MD
    concepts = parse_concepts(md)
    h = _hashes({37 * 60 + 300}, n=5000)         # 4-1 구간 안의 스크롤
    shots = practice_shots(md, concepts, 5000, hash_at=h)
    assert shots[1] == 37 * 60 + 297


def test_candidates_are_merged_into_the_deck_by_time(tmp_path):
    deck = [{"n": 1, "sec": 10, "ts": "00:00:10", "path": tmp_path / "a.jpg"},
            {"n": 2, "sec": 3000, "ts": "00:50:00", "path": tmp_path / "b.jpg"}]
    concepts = parse_concepts(PRACTICE_MD)
    h = _hashes({37 * 60 + 100}, n=3100)
    got = with_practice_frames(deck, PRACTICE_MD, concepts, tmp_path, h, 3100)
    assert [s["n"] for s in got] == list(range(1, len(got) + 1))
    assert [s["sec"] for s in got] == sorted(s["sec"] for s in got)
    assert any(s.get("practice") for s in got)


def test_a_step_carries_its_code_for_matching():
    """실습 단계는 설명이 비어 있다 — 코드로 비슷한 칸을 가린다."""
    from deck_match import step_code
    concepts = parse_concepts(FENCED_MD)
    code = step_code(FENCED_MD, concepts[0]["marker_idx"])
    assert code == "## DataFrame 생성 df = pd.DataFrame(data)"


def test_regular_candidates_fill_a_practice_with_few_scrolls(tmp_path):
    """스크롤해도 화면 변화가 작은 강의(3강)는 후보가 6장뿐이었다."""
    deck = [{"n": 1, "sec": 10, "ts": "00:00:10", "path": tmp_path / "a.jpg"}]
    concepts = parse_concepts(PRACTICE_MD)
    got = with_practice_frames(deck, PRACTICE_MD, concepts, tmp_path,
                               _hashes(set(), n=3000), 3000)
    practice = [s for s in got if s.get("practice")]
    assert len(practice) >= 10


def test_crop_follows_the_video_size():
    """1280x720 이 아닌 영상(알고리즘 2강)도 자르게 — 고정 값이면 ffmpeg 가 -22 로 멈췄다."""
    import deck_match as d
    assert d.relative_crop("920:660:40:40") == \
        "trunc(iw*920/1280/2)*2:trunc(ih*660/720/2)*2:iw*40/1280:ih*40/720"
    assert d.relative_crop("이상한값") == "이상한값"
