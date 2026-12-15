"""[ui_prefs] 앱 화면 설정(화면 밝기) 저장 — 창을 닫아도 고른 값이 남는다.

생성 HTML(ui_theme)은 브라우저에 저장하지만, 앱(Flet)은 저장할 곳이 없어
프로젝트 폴더의 작은 JSON(`ui_prefs.json`)에 담는다. 비밀값은 넣지 않는다
(.env 와 별개 — 여기에는 화면 취향만 들어간다).

  - THEMES              : ("system", "light", "dark") 순환 순서
  - next_theme(cur)     : 다음 값(시스템 → 밝게 → 어둡게 → 시스템)
  - theme_label(v)      : 화면에 보일 문구
  - load_theme(path)    : 저장된 값(없거나 이상하면 "system")
  - save_theme(v, path) : 저장(실패해도 앱이 죽지 않게 조용히 무시)
"""
from __future__ import annotations

import json
from pathlib import Path

PREFS_PATH = Path(__file__).resolve().parent / "ui_prefs.json"

THEMES = ("system", "light", "dark")
DEFAULT_THEME = "system"

_LABELS = {"system": "시스템", "light": "밝게", "dark": "어둡게"}


def next_theme(current: str) -> str:
    """시스템 → 밝게 → 어둡게 → 시스템 순환(모르는 값이면 밝게부터)."""
    try:
        i = THEMES.index(current)
    except ValueError:
        return THEMES[1]
    return THEMES[(i + 1) % len(THEMES)]


def theme_label(value: str) -> str:
    """버튼에 보일 문구."""
    return _LABELS.get(value, _LABELS[DEFAULT_THEME])


def load_prefs(path=PREFS_PATH) -> dict:
    """설정 파일 읽기(없거나 깨졌으면 빈 dict)."""
    p = Path(path)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_prefs(prefs: dict, path=PREFS_PATH) -> bool:
    """설정 저장. 실패해도 예외를 올리지 않는다(화면 취향일 뿐)."""
    try:
        Path(path).write_text(
            json.dumps(prefs or {}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        return True
    except OSError:
        return False


def load_theme(path=PREFS_PATH) -> str:
    """저장된 화면 밝기(system|light|dark). 없으면 system."""
    v = load_prefs(path).get("theme")
    return v if v in THEMES else DEFAULT_THEME


def save_theme(value: str, path=PREFS_PATH) -> bool:
    """화면 밝기 저장(다른 설정은 보존)."""
    if value not in THEMES:
        value = DEFAULT_THEME
    prefs = load_prefs(path)
    prefs["theme"] = value
    return save_prefs(prefs, path)


# ---- 지금 듣는 과목 — 현황·진도·퀴즈 화면에 이 과목만 보인다 ----------------
ACTIVE_KEY = "active_courses"


def load_active_courses(path=None) -> list:
    """지금 듣는 과목 목록(비어 있으면 모든 과목을 보인다)."""
    got = load_prefs(path or PREFS_PATH).get(ACTIVE_KEY)
    return [str(x).strip() for x in got if str(x).strip()] if isinstance(got, list) else []


def save_active_courses(names, path=None) -> bool:
    path = path or PREFS_PATH
    prefs = load_prefs(path)
    prefs[ACTIVE_KEY] = [str(x).strip() for x in (names or []) if str(x).strip()]
    return save_prefs(prefs, path)


def parse_courses(text: str) -> list:
    """'알고리즘, 운영체제' → ['알고리즘', '운영체제'] (쉼표·줄바꿈으로 나눔)."""
    import re
    return [t.strip() for t in re.split(r"[,\n]", str(text or "")) if t.strip()]


def keep_course(name: str, active=None) -> bool:
    """이 과목을 화면에 보일까 — 목록이 비었으면 모두, 아니면 목록에 있는 것만."""
    active = load_active_courses() if active is None else active
    return not active or str(name or "").strip() in active


# ---- 브라우저 창 보이기 — 끄면 받기·모으기는 창 없이, 이수·캡처는 화면 밖 창으로 ----
BROWSER_KEY = "browser_visible"


def load_browser_visible(path=None) -> bool:
    """브라우저 창을 화면에 띄울까(기본: 띄우지 않는다)."""
    return bool(load_prefs(path or PREFS_PATH).get(BROWSER_KEY, False))


def save_browser_visible(on: bool, path=None) -> bool:
    path = path or PREFS_PATH
    prefs = load_prefs(path)
    prefs[BROWSER_KEY] = bool(on)
    return save_prefs(prefs, path)
