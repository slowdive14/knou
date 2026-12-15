"""모든 테스트에 공통 — 진짜 기록 파일을 건드리지 않게 한다."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _model_limits_in_tmp(tmp_path, monkeypatch):
    """모델 한도 기록(model_limits.json)은 테스트마다 임시 폴더에 둔다.

    가짜 클라이언트가 429·404·503 을 내면 generate 가 그 모델을 쉬게 하거나
    뒤로 돌린다고 적어 두는데, 그게 진짜 기록에 남으면 앱이 멀쩡한 모델을
    하루 동안 건너뛴다.
    """
    import summarize
    monkeypatch.setattr(summarize, "LIMITS_PATH",
                        tmp_path / "model_limits.json")


@pytest.fixture(autouse=True)
def _ui_prefs_in_tmp(tmp_path, monkeypatch):
    """화면 취향(ui_prefs.json — '지금 듣는 과목' 등)도 임시 파일로.

    진짜 파일에 '알고리즘' 만 적혀 있으면 퀴즈·현황 테스트의 과목이 모두 걸러진다.
    """
    import ui_prefs
    monkeypatch.setattr(ui_prefs, "PREFS_PATH", tmp_path / "ui_prefs.json")


@pytest.fixture(autouse=True)
def _no_waiting_for_extra_auth(monkeypatch):
    """가짜 로그인 페이지로 추가 인증 창을 몇 분씩 기다리지 않게."""
    import auth
    monkeypatch.setattr(auth, "EXTRA_AUTH_APPEAR", 0.0)
    monkeypatch.setattr(auth, "EXTRA_AUTH_WAIT", 0.2)
