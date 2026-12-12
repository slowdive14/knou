"""summarize 모듈 순수 로직 단위 테스트 (Phase 5).

타임스탬프 변환 / 노트 파일명 / 요약 필요판정 / 타임스탬프 추출 / 프롬프트 빌더만 검증.
실제 Gemini 호출(업로드·생성)은 수동 검증(summarize_one.py).
"""
from __future__ import annotations

import datetime as _dt
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import summarize  # noqa: E402
from summarize import (  # noqa: E402
    _block_reason,
    _finish_reason,
    _resp_text,
    _strip_code_fence,
    build_prompt,
    extract_timestamps,
    needs_summary,
    normalize_markdown_timestamps,
    normalize_ts_seconds,
    note_filename,
    save_summary,
    seconds_to_timestamp,
    timestamp_to_seconds,
)
from types import SimpleNamespace  # noqa: E402


# ---- Gemini 응답 파싱 헬퍼(빈 응답 견고화) --------------------------------
def test_strip_code_fence():
    assert _strip_code_fence("```markdown\n# 제목\n```") == "# 제목"
    assert _strip_code_fence("# 제목") == "# 제목"
    assert _strip_code_fence("") == ""


def test_resp_text_prefers_text_attr():
    resp = SimpleNamespace(text="```\n본문\n```")
    assert _resp_text(resp) == "본문"


def test_resp_text_falls_back_to_parts():
    # resp.text 가 비어도 candidates parts 에서 본문을 모은다
    part = SimpleNamespace(text="조각본문")
    content = SimpleNamespace(parts=[part])
    cand = SimpleNamespace(content=content)
    resp = SimpleNamespace(text="", candidates=[cand])
    assert _resp_text(resp) == "조각본문"


def test_resp_text_empty_when_nothing():
    resp = SimpleNamespace(text=None, candidates=[])
    assert _resp_text(resp) == ""


def test_finish_reason_and_block_reason():
    cand = SimpleNamespace(finish_reason="MAX_TOKENS")
    resp = SimpleNamespace(candidates=[cand],
                           prompt_feedback=SimpleNamespace(block_reason=None))
    assert _finish_reason(resp) == "MAX_TOKENS"
    assert _block_reason(resp) is None
    assert _finish_reason(SimpleNamespace()) == "?"


# ---- timestamp 변환 -------------------------------------------------------
def test_timestamp_to_seconds_hms():
    assert timestamp_to_seconds("01:23:45") == 5025
    assert timestamp_to_seconds("00:01:30") == 90


def test_timestamp_to_seconds_ms():
    assert timestamp_to_seconds("12:05") == 725
    assert timestamp_to_seconds("1:02:03") == 3723


def test_timestamp_to_seconds_invalid():
    assert timestamp_to_seconds("") == 0
    assert timestamp_to_seconds("abc") == 0


def test_seconds_to_timestamp():
    assert seconds_to_timestamp(5025) == "01:23:45"
    assert seconds_to_timestamp(90) == "00:01:30"
    assert seconds_to_timestamp(0) == "00:00:00"


# ---- note_filename --------------------------------------------------------
def test_note_filename():
    assert note_filename("이산수학", 1, "이산수학의 개요") == "이산수학 1강 - 이산수학의 개요.md"


def test_note_filename_sanitizes():
    # 제목에 금지문자가 있어도 안전한 파일명
    out = note_filename("이산수학", 7, "함수/관계: 정리")
    assert "/" not in out and ":" not in out
    assert out.startswith("이산수학 7강 - ")
    assert out.endswith(".md")


# ---- needs_summary --------------------------------------------------------
def test_needs_summary_missing(tmp_path):
    assert needs_summary(tmp_path / "x.md") is True


def test_needs_summary_empty(tmp_path):
    p = tmp_path / "e.md"
    p.write_text("", encoding="utf-8")
    assert needs_summary(p) is True


def test_needs_summary_existing(tmp_path):
    p = tmp_path / "ok.md"
    p.write_text("# 요약\n내용", encoding="utf-8")
    assert needs_summary(p) is False


# ---- extract_timestamps ---------------------------------------------------
MD = """# 이산수학 1강 - 이산수학의 개요

## 개요
### 이산수학의 정의 🎬 [00:01:30] (교재 p.3)
이산적인 구조를 다루는 수학.

### 집합의 개념 🎬 [12:05]
원소의 모임.

- 명제와 논리 🎬 [1:02:03] 설명
- 타임스탬프 없는 항목
"""


def test_extract_timestamps_finds_all():
    ts = extract_timestamps(MD)
    secs = [t["seconds"] for t in ts]
    assert secs == [90, 725, 3723]


def test_extract_timestamps_has_label_and_ts():
    ts = extract_timestamps(MD)
    first = ts[0]
    assert first["timestamp"] == "00:01:30"
    assert "이산수학의 정의" in first["label"]
    # 마크다운 마커(#, 🎬, [ ])는 라벨에서 제거
    assert "🎬" not in first["label"]
    assert "[" not in first["label"]


def test_extract_timestamps_dedups_by_seconds():
    md = "a 🎬 [00:10]\nb 🎬 [00:10]\n"
    ts = extract_timestamps(md)
    assert len(ts) == 1


def test_extract_timestamps_empty():
    assert extract_timestamps("타임스탬프 없음") == []


# ---- build_prompt ---------------------------------------------------------
def test_build_prompt_mentions_key_requirements():
    p = build_prompt("이산수학", 1, "이산수학의 개요")
    assert "이산수학" in p and "1강" in p
    # 핵심 요구: 타임스탬프(HH:MM:SS), 음성 기준 근사치, 마크다운
    assert "[HH:MM:SS]" in p or "HH:MM:SS" in p
    assert "근사" in p or "근사치" in p


# ---- normalize_ts_seconds (Gemini 'MM:SS:00' 오형식 교정) ------------------
def test_normalize_ts_seconds_misformatted():
    assert normalize_ts_seconds(33660, 7209) == 561      # 09:21:00 → 9분21초
    assert normalize_ts_seconds(208740, 7209) == 3479    # 57:59:00 → 57분59초


def test_normalize_ts_seconds_valid_unchanged():
    assert normalize_ts_seconds(3600, 7209) == 3600      # 진짜 1시간
    assert normalize_ts_seconds(7260, 7209) == 7260      # 60s 이내 초과 → 보존


def test_normalize_ts_seconds_no_duration_unchanged():
    assert normalize_ts_seconds(33660, 0) == 33660
    assert normalize_ts_seconds(33660, None) == 33660


# ---- normalize_markdown_timestamps ----------------------------------------
def test_normalize_markdown_timestamps_fixes_misformatted():
    md = "### 나눗셈 정리 🎬 [09:21:00] (교재 p.3)\n본문\n"
    out = normalize_markdown_timestamps(md, 7209)
    assert "[00:09:21]" in out          # 9h21m → 9m21s 로 교정
    assert "[09:21:00]" not in out
    assert "나눗셈 정리" in out and "(교재 p.3)" in out


def test_normalize_markdown_timestamps_keeps_valid():
    md = "### 소수정리 🎬 [01:05:00]\n본문\n"
    out = normalize_markdown_timestamps(md, 7209)
    assert out == md                     # 1시간5분 = 정상 → 멱등


def test_normalize_markdown_timestamps_no_duration_noop():
    md = "### x 🎬 [09:21:00]\n"
    assert normalize_markdown_timestamps(md, None) == md


def test_normalize_markdown_timestamps_mixed():
    md = ("### A 🎬 [09:21:00]\n"
          "### B 🎬 [01:05:00]\n")
    out = normalize_markdown_timestamps(md, 7209)
    assert "[00:09:21]" in out           # 오형식만 교정
    assert "[01:05:00]" in out           # 정상은 유지


# ---- save_summary (저장 전 마커 교정 + json 동기화) -----------------------
def test_save_summary_normalizes_md_and_json(tmp_path):
    md = "# 이산수학 13강 - 정수론\n### 나눗셈 🎬 [09:21:00]\n본문\n"
    res = save_summary(md, tmp_path, "이산수학", 13, "정수론", duration=7209)
    note = Path(res["md"])
    saved = note.read_text(encoding="utf-8")
    assert "[00:09:21]" in saved and "[09:21:00]" not in saved
    # 사이드카 json 도 교정된 초로 저장
    ts = json.loads(Path(res["timestamps"]).read_text(encoding="utf-8"))
    secs = [t["seconds"] for t in ts["timestamps"]]
    assert secs == [561]


def test_save_summary_without_duration_unchanged(tmp_path):
    md = "# t\n### x 🎬 [09:21:00]\n"
    res = save_summary(md, tmp_path, "이산수학", 13, "정수론")
    saved = Path(res["md"]).read_text(encoding="utf-8")
    assert "[09:21:00]" in saved          # duration 없으면 교정 안 함


def test_save_summary_formats_for_obsidian_and_links_pdf_pages(tmp_path):
    """칸은 콜아웃, 굵게는 걷고, 강의록은 _강의록/ 에 복사해 교재 쪽을 링크로."""
    pdf = tmp_path / "src" / "자료구조_3강.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(b"%PDF-1.4 test")
    md = ("# 자료구조 3강 - 스택\n### 스택\n🎬 [00:05:00] (교재 p.5)\n"
          "**쉬운 정의**: **스택**은 쌓는 구조.\n")
    out_dir = tmp_path / "vault"
    res = save_summary(md, out_dir, "자료구조", 3, "스택", pdf_path=pdf)
    saved = Path(res["md"]).read_text(encoding="utf-8")
    assert "> [!info] 쉬운 정의\n> 스택은 쌓는 구조." in saved
    assert "[[_강의록/자료구조_3강.pdf#page=5|교재 p.5]]" in saved
    assert (out_dir / "_강의록" / "자료구조_3강.pdf").read_bytes() == pdf.read_bytes()
    ts = json.loads(Path(res["timestamps"]).read_text(encoding="utf-8"))
    assert ts["timestamps"][0]["label"] == "(교재 p.5)"


def test_save_summary_without_pdf_keeps_page_text(tmp_path):
    res = save_summary("# t\n### x\n🎬 [00:01:00] (교재 p.5)\n", tmp_path,
                       "자료구조", 3, "스택", pdf_path=tmp_path / "없음.pdf")
    saved = Path(res["md"]).read_text(encoding="utf-8")
    assert "(교재 p.5)" in saved and "[[" not in saved
    assert not (tmp_path / "_강의록").exists()


# ---- 강의 음성이 없는 과목(강의록만) --------------------------------------
# 실측: 'AI네이티브가되기위한기초소양' 은 LMS 에 MP3 링크(strVidoAudoUrl)가 비어
# 있어 download 단계가 실패하고 노트가 아예 안 만들어졌다. 음성 없이 요약할 때
# 모델이 없는 음성을 지어내지 않도록 지시문을 갈아끼운다.
def test_no_audio_prompt_does_not_ask_for_audio():
    p = build_prompt("AI네이티브", 1, "AI 기술 발전 동향", has_audio=False)
    assert "강의 음성(MP3)" not in p
    assert "강의록(PDF)" in p


def test_no_audio_prompt_forbids_timestamp_markers():
    # 🎬 마커는 덱 매칭이 실제 영상 위치로 쓰는 값이라, 근거 없이 생기면
    # 이미지가 엉뚱한 곳에 붙는다
    p = build_prompt("AI네이티브", 1, "AI 기술 발전 동향", has_audio=False)
    assert "절대 넣지 마라" in p
    assert "[HH:MM:SS]" in p          # '넣지 말라'는 문맥으로만 등장


def test_no_audio_prompt_forbids_making_things_up():
    p = build_prompt("AI네이티브", 1, "AI 기술 발전 동향", has_audio=False)
    assert "지어내지" in p


def test_audio_prompt_is_unchanged_by_default():
    # 기본값은 예전 그대로여야 한다(다른 과목의 노트 품질이 바뀌면 안 됨)
    assert build_prompt("이산수학", 1, "개요") == build_prompt(
        "이산수학", 1, "개요", has_audio=True)


def test_audio_prompt_still_requires_timestamps():
    p = build_prompt("이산수학", 1, "개요", has_audio=True)
    assert "🎬 [HH:MM:SS]" in p and "강의 음성(MP3)" in p


def test_both_prompts_keep_the_same_title_line():
    for has in (True, False):
        p = build_prompt("자료구조", 3, "연결 리스트", has_audio=has)
        assert "# 자료구조 3강 - 연결 리스트" in p


# ---- 저장 관문: 이미지 임베드 폭 -------------------------------------------
# 노트를 만드는 길은 여럿이라(요약 저장·캡처 반영·덱 매칭·마커 교정) 임베드를
# 만드는 곳마다 폭을 챙기면 새 경로가 생길 때 빠진다. 저장이라는 한 길목에서
# 보장한다 — Gemini 응답에 임베드가 섞여 들어와도 마찬가지다.
def test_save_summary_gives_every_embed_a_width(tmp_path):
    from note_embed import EMBED_WIDTH
    md = "### 개념 🎬 [00:04:50]\n![[그림.jpg]]\n본문\n"
    res = save_summary(md, tmp_path, "이산수학", 1, "집합")
    saved = Path(res["md"]).read_text(encoding="utf-8")
    assert f"![[그림.jpg|{EMBED_WIDTH}]]" in saved
    assert "본문" in saved


def test_save_summary_leaves_a_correct_width_alone(tmp_path):
    md = "![[그림.jpg|695]]\n본문\n"
    res = save_summary(md, tmp_path, "이산수학", 1, "집합")
    assert Path(res["md"]).read_text(encoding="utf-8") == md


# --- 모델이 붐빌 때 ---------------------------------------------------------
# 모델은 예고 없이 막힌다. gemini-2.5-flash 는 어느 날 신규 사용자에게 404 로
# 닫혔고, API 키를 새로 만든 순간 앱 전체가 멈췄다. 무료 등급은 503 도 잦다.
class _Models:
    """genai 클라이언트 흉내 — 모델마다 정해진 반응을 돌려준다."""

    def __init__(self, plan):
        self.plan, self.tried = plan, []
        self.models = self

    def generate_content(self, model=None, contents=None, config=None):
        self.tried.append(model)
        got = self.plan.get(model, "ok")
        if isinstance(got, Exception):
            raise got
        return type("R", (), {"text": got})()


def test_a_busy_or_closed_model_is_told_apart():
    assert summarize.busy_error(RuntimeError("503 UNAVAILABLE ..."))
    assert summarize.busy_error(RuntimeError("429 RESOURCE_EXHAUSTED"))
    assert summarize.busy_error(RuntimeError("404 NOT_FOUND. no longer ..."))
    assert not summarize.busy_error(RuntimeError("400 INVALID_ARGUMENT"))
    assert not summarize.busy_error(None)


def test_the_chosen_model_comes_first_and_the_rest_follow():
    got = summarize.model_chain("내모델")
    assert got[0] == "내모델"
    assert summarize.MODEL_CHAIN[0] in got
    assert len(got) == len(set(got))          # 같은 모델을 두 번 부르지 않는다


def test_the_default_model_is_not_repeated():
    got = summarize.model_chain(summarize.MODEL_CHAIN[0])
    assert got.count(summarize.MODEL_CHAIN[0]) == 1


def test_a_busy_model_hands_over_to_the_next_one():
    """503 하나로 '설명을 만들지 못했습니다' 를 보여 주면 쓸 수가 없다."""
    chain = summarize.model_chain()
    c = _Models({chain[0]: RuntimeError("503 UNAVAILABLE")})
    resp = summarize.generate(c, ["묻는다"], wait=0)
    assert resp.text == "ok"
    assert c.tried == [chain[0], chain[1]]


def test_a_closed_model_hands_over_too():
    chain = summarize.model_chain()
    c = _Models({chain[0]: RuntimeError("404 NOT_FOUND no longer available")})
    assert summarize.generate(c, ["묻는다"], wait=0).text == "ok"


def test_an_ordinary_error_is_raised_at_once():
    """잘못 만든 요청까지 모델을 바꿔 가며 되풀이할 일은 아니다."""
    chain = summarize.model_chain()
    c = _Models({chain[0]: RuntimeError("400 INVALID_ARGUMENT")})
    with pytest.raises(RuntimeError, match="400"):
        summarize.generate(c, ["묻는다"], wait=0)
    assert c.tried == [chain[0]]


def test_when_every_model_is_busy_the_last_error_comes_out():
    c = _Models({m: RuntimeError("503 UNAVAILABLE")
                 for m in summarize.model_chain()})
    with pytest.raises(RuntimeError, match="503"):
        summarize.generate(c, ["묻는다"], wait=0)


def test_the_handover_is_told_to_the_screen():
    chain = summarize.model_chain()
    said = []
    c = _Models({chain[0]: RuntimeError("503 UNAVAILABLE")})
    summarize.generate(c, ["묻는다"], on_event=said.append, wait=0)
    assert any(chain[1] in m for m in said)


def test_the_model_can_be_set_by_the_environment(monkeypatch):
    """모델이 또 막히면 .env 의 GEMINI_MODEL 로 곧바로 바꿀 수 있어야 한다."""
    monkeypatch.setenv("GEMINI_MODEL", "고른모델")
    assert summarize._env_model() == "고른모델"


def test_the_chain_is_walked_more_than_once():
    """다 같이 붐비는 순간에 포기하면 안 된다 — 503 은 몇 초 뒤면 풀린다."""
    chain = summarize.model_chain()
    busy = RuntimeError("503 UNAVAILABLE")
    c = _Models({m: busy for m in chain})

    calls = {"n": 0}
    real = c.generate_content

    def flaky(model=None, contents=None, config=None):
        calls["n"] += 1
        if calls["n"] <= len(chain):      # 첫 바퀴는 모두 붐빈다
            return real(model=model, contents=contents, config=config)
        return type("R", (), {"text": "ok"})()

    c.generate_content = flaky
    assert summarize.generate(c, ["묻는다"], wait=0).text == "ok"
    assert calls["n"] == len(chain) + 1


def test_one_round_can_be_asked_for():
    chain = summarize.model_chain()
    c = _Models({m: RuntimeError("503 UNAVAILABLE") for m in chain})
    with pytest.raises(RuntimeError, match="503"):
        summarize.generate(c, ["묻는다"], wait=0, rounds=1)
    assert len(c.tried) == len(chain)


# --- 무료 한도 --------------------------------------------------------------
# 무료 한도는 모델마다 따로다. 하나를 다 쓰면 기다리지 않고 다음 모델로 넘어가고,
# 그 모델은 한도가 풀릴 때(하루 한도는 태평양 자정)까지 부르지 않는다.
DAY_SPENT = RuntimeError(
    "429 RESOURCE_EXHAUSTED. Quota exceeded for metric: generate_content_"
    "free_tier_requests, limit: 20, model: m, description: Generate content "
    "requests per day limit exceeded on Free Tier. Please retry in "
    "4h12m43.4s. 'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-"
    "FreeTier' 'retryDelay': '15163s'")
NOT_FREE = RuntimeError(
    "429 RESOURCE_EXHAUSTED. Quota exceeded for metric: generate_content_"
    "free_tier_requests, limit: 0, model: gemini-4-argon, description: "
    "Generate content requests per minute limit exceeded on Free Tier.")
MINUTE_SPENT = RuntimeError(
    "429 RESOURCE_EXHAUSTED. Quota exceeded for metric: generate_content_"
    "free_tier_requests, limit: 5, description: Generate content requests "
    "per minute limit exceeded on Free Tier. Please retry in 30.5s. "
    "'quotaId': 'GenerateRequestsPerMinutePerProjectPerModel-FreeTier'")


def _utc(*a) -> float:
    return _dt.datetime(*a, tzinfo=_dt.timezone.utc).timestamp()


def test_the_chain_holds_only_free_models_newest_first():
    """Pro·4-argon 은 무료 등급에 없고(limit: 0), 2.5 계열은 404 로 닫혔다."""
    chain = summarize.MODEL_CHAIN
    assert chain[0] == "gemini-3.8-flash"
    assert not [m for m in chain if "pro" in m or "argon" in m or "2.5" in m]
    first_lite = min(i for i, m in enumerate(chain) if "lite" in m)
    assert "gemini-3.6-flash" in chain[:first_lite]
    assert len(chain) == len(set(chain))


def test_a_timeout_hands_over_too():
    """실측: gemini-flash-latest 가 504 DEADLINE_EXCEEDED 를 냈다."""
    assert summarize.busy_error(RuntimeError("504 DEADLINE_EXCEEDED"))


def test_a_daily_limit_is_told_apart_from_a_minute_limit():
    assert summarize.daily_quota(DAY_SPENT)
    assert summarize.daily_quota(NOT_FREE)          # 무료 등급에 없는 모델
    assert not summarize.daily_quota(MINUTE_SPENT)
    assert not summarize.daily_quota(RuntimeError("503 UNAVAILABLE"))


def test_the_retry_delay_is_read_in_every_form():
    assert summarize.retry_after(MINUTE_SPENT) == 30.5
    assert summarize.retry_after(DAY_SPENT) == pytest.approx(15163.4)
    assert summarize.retry_after(RuntimeError("'retryDelay': '41s'")) == 41
    assert summarize.retry_after(RuntimeError("503 UNAVAILABLE")) is None


@pytest.mark.parametrize("now, reset", [
    (_utc(2026, 10, 27, 2, 47), _utc(2026, 10, 27, 7)),    # PDT 오후
    (_utc(2026, 10, 27, 7, 30), _utc(2026, 10, 28, 7)),    # 자정 막 지나서
    (_utc(2026, 10, 31, 20), _utc(2026, 11, 1, 7)),        # 서머타임 끝나는 날 자정
    (_utc(2026, 11, 1, 12), _utc(2026, 11, 2, 8)),         # PST 로 바뀐 뒤
    (_utc(2026, 12, 1, 10), _utc(2026, 12, 2, 8)),         # 겨울
    (_utc(2026, 3, 8, 12), _utc(2026, 3, 9, 7)),           # 서머타임 시작한 날
])
def test_the_daily_limit_resets_at_pacific_midnight(now, reset):
    assert summarize.next_reset(now) == reset


def test_a_spent_model_is_skipped_until_it_resets():
    chain = summarize.model_chain()
    c = _Models({chain[0]: DAY_SPENT})
    assert summarize.generate(c, ["묻는다"], wait=0).text == "ok"
    assert c.tried == [chain[0], chain[1]]

    again = _Models({})
    summarize.generate(again, ["묻는다"], wait=0)
    assert again.tried == [chain[1]]             # 다 쓴 모델을 또 부르지 않는다
    left = summarize.rest_until(chain[0]) - time.time()
    assert 4 * 3600 < left < 4.3 * 3600          # 서버가 알려 준 남은 시간만큼


def test_a_spent_model_hands_over_without_waiting(monkeypatch):
    """하루 한도는 몇 초 기다린다고 풀리지 않는다."""
    slept = []
    monkeypatch.setattr(summarize.time, "sleep", slept.append)
    chain = summarize.model_chain()
    said = []
    summarize.generate(_Models({chain[0]: DAY_SPENT}), ["묻는다"],
                       on_event=said.append, wait=5)
    assert slept == []
    assert any("한도" in m and chain[1] in m for m in said)


def test_a_minute_limit_rests_only_as_long_as_told():
    m = summarize.model_chain()[0]
    assert summarize.note_failure(m, MINUTE_SPENT) == "minute"
    left = summarize.rest_until(m) - time.time()
    assert 25 < left <= 31


def test_a_closed_model_is_checked_again_the_next_day():
    m = summarize.model_chain()[0]
    now = time.time()
    assert summarize.note_failure(m, RuntimeError("404 NOT_FOUND"), now) \
        == "closed"
    assert summarize.rest_until(m) == summarize.next_reset(now)


def test_when_every_model_is_spent_the_reset_time_is_told():
    chain = summarize.model_chain()
    c = _Models({m: DAY_SPENT for m in chain})
    with pytest.raises(summarize.QuotaSpent, match="429") as got:
        summarize.generate(c, ["묻는다"], wait=0)
    assert "한국 시각" in str(got.value)
    assert len(c.tried) == len(chain)            # 다 쓴 모델을 되풀이하지 않는다

    again = _Models({})
    with pytest.raises(summarize.QuotaSpent):
        summarize.generate(again, ["묻는다"], wait=0)
    assert again.tried == []                     # 부르지도 않는다


def test_a_rest_ends_on_time():
    m = summarize.model_chain()[0]
    summarize.rest_model(m, time.time() - 1)
    assert summarize.rest_until(m) == 0


def test_a_busy_model_goes_to_the_back_for_a_while():
    """3.8·3.7 이 차례로 503 을 내기까지 107초가 걸렸다 — 매번 기다릴 수 없다."""
    chain = summarize.model_chain()
    summarize.generate(_Models({chain[0]: RuntimeError("503 UNAVAILABLE")}),
                       ["묻는다"], wait=0)
    again = _Models({})
    summarize.generate(again, ["묻는다"], wait=0)
    assert again.tried == [chain[1]]
    later = time.time() + summarize.BUSY_DEMOTE + 1
    assert summarize.by_freshness(chain, now=later)[0] == chain[0]
    assert summarize.by_freshness(chain)[-1] == chain[0]


def test_the_record_holds_only_model_names_and_times(tmp_path):
    chain = summarize.model_chain()
    summarize.note_failure(chain[0], DAY_SPENT)
    summarize.note_failure(chain[1], RuntimeError("503 UNAVAILABLE"))
    data = json.loads(Path(summarize.LIMITS_PATH).read_text(encoding="utf-8"))
    assert set(data) == {"rest", "busy"}
    assert set(data["rest"]) == {chain[0]} and set(data["busy"]) == {chain[1]}
    assert all(isinstance(v, float) for part in data.values()
               for v in part.values())


def test_a_broken_record_is_ignored():
    Path(summarize.LIMITS_PATH).write_text("{깨짐", encoding="utf-8")
    assert summarize.rest_until(summarize.model_chain()[0]) == 0
    assert summarize.by_freshness(["a", "b"]) == ["a", "b"]


def test_the_spent_note_is_empty_while_a_model_is_left():
    assert summarize.spent_note() == ""
    for m in summarize.model_chain():
        summarize.rest_model(m, time.time() + 3600)
    assert "한국 시각" in summarize.spent_note()


def test_the_first_model_skips_the_busy_and_the_spent():
    """진행 화면에 '어느 모델이 쓰는지' 를 바로 보여 준다."""
    chain = summarize.model_chain()
    assert summarize.first_model() == chain[0]
    summarize.note_failure(chain[0], RuntimeError("503 UNAVAILABLE"))
    summarize.note_failure(chain[1], DAY_SPENT)
    assert summarize.first_model() == chain[2]
    assert summarize.first_model(exclude=chain[2:3]) == chain[3]


def test_config_for_turns_thinking_off_the_way_each_model_accepts():
    # thinking_budget=0 은 2.x 만 받는다 — 3.5 Flash-Lite 는 400 으로 거절한다
    from google.genai import types
    off = types.GenerateContentConfig(
        max_output_tokens=100, thinking_config=types.ThinkingConfig(thinking_budget=0))
    lite = summarize.config_for("gemini-3.5-flash-lite", off)
    assert lite.thinking_config.thinking_budget is None
    assert str(lite.thinking_config.thinking_level).lower().endswith("minimal")
    assert lite.max_output_tokens == 100
    assert off.thinking_config.thinking_budget == 0  # 부른 쪽 설정은 그대로
    assert summarize.config_for("gemini-2.5-flash-lite", off) is off
    capped = types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_budget=8192))
    assert summarize.config_for("gemini-3.5-flash-lite", capped) is capped
    assert summarize.config_for("gemini-3.8-flash", None) is None
