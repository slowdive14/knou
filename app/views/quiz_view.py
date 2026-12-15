"""[quiz_view] 강의 퀴즈 — 앱 안에서 푸는 복습 화면.

생성 HTML(quiz_html)과 같은 내용을 Flet 컨트롤로 직접 그린다 → 브라우저를 따로
띄우지 않고 앱 창에서 바로 푼다. 보기를 고르면 정답/오답 색이 붙고, [정답 보기]를
눌러야 정답·해설이 열린다(다시 풀어보기 가치 보존).

  - 강의 고르기(드롭다운) · 진행률 · 현재 강/전체 초기화
  - 출제 모드 — 전체 · 오답만 · 안 푼 것만 · 복습할 것
  - 해설을 읽고도 막히면 그 자리에서 되묻는다(quiz_chat) — 나눈 대화는 남는다
  - [기출 더 가져오기] — 자료실에서 아직 안 담은 회차를 찾아 담는다
  - [새로고침] — 밖에서 담은 기출도 앱을 끄지 않고 집어 온다
  - 'N강 모아보기' — 회차가 달라도 그 강의 문항을 한 자리에 모은다
  - '기출 원본' — 이 과목의 회차마다 시험지·정답표 파일을 눌러 연다(exam_files)
  - 풀이 기록은 앱이 켜져 있는 동안 유지(HTML 페이지는 브라우저에 저장)

데이터는 quiz_page.collect_banks(볼트/퀴즈) 를 그대로 쓴다(로그인·네트워크 없음).
"""
from __future__ import annotations

import re
import threading
from pathlib import Path

import flet as ft

import exam_files as xf
import quiz_chat as qc
import quiz_explain as qe
import quiz_intro as qi
import quiz_lecture as ql
import quiz_pdf as qpdf
import quiz_progress as qp
from quiz_page import collect_banks, default_quiz_paths
from quizbank import answer_text, correct_nos, is_correct
from ui_async import make_updater

MINT = "#00a37a"
MINT_BG = "#e3f6ef"
ROSE = "#c8452f"
ROSE_BG = "#fbe9e5"
MUTE = "#8b9198"

# 해설이 길면 문제·코드가 화면 밖으로 밀려 스크롤을 오르내리게 된다. 그래서
# 긴 해설은 **자기 상자 안에서만** 굴리고, 문제와 코드는 제자리에 남긴다.
EXPLAIN_SCROLL_CHARS = 350     # 이보다 길면 상자에 가둔다
EXPLAIN_BOX_HEIGHT = 320       # 상자 높이(px)

# 지문 그림 폭(px) — 예습 노트에 넣는 그림과 같은 폭으로 맞춘다.
INTRO_IMAGE_WIDTH = 695

# 되묻기를 오른쪽에 붙박아 두는 판. 대화가 문항 아래로 쌓이면 문제를 보려고
# 위아래로 오르내리게 된다 — 옆에 두면 문제를 보면서 물을 수 있다.
CHAT_WIDTH = 380        # 판의 폭(px)
CHAT_MIN_WIDTH = 1080   # 창이 이보다 좁으면 판을 접고 카드 안으로 되돌린다

EXAM_DIR_NAME = "_기출"  # 받아 둔 시험지·정답표가 있는 곳(내려받기 폴더 아래)

# 창이 작으면 위쪽 메뉴(드롭다운·모드·도구·기출 원본)가 줄줄이 꺾여 화면의
# 절반을 차지하고 정작 문제는 두어 줄만 보인다. 이보다 작으면 메뉴를 접고
# 한 줄짜리 막대만 남긴다(막대의 단추로 언제든 펼친다).
FOLD_WIDTH = CHAT_MIN_WIDTH     # 폭이 이보다 좁으면
FOLD_HEIGHT = 800               # 또는 높이가 이보다 낮으면


def fold_head(width, height=None) -> bool:
    """위쪽 메뉴를 접을 만큼 창이 작은가 — 모르는 값은 넉넉한 것으로 본다."""
    def _small(v, limit):
        try:
            return float(v) < limit
        except (TypeError, ValueError):
            return False
    return _small(width, FOLD_WIDTH) or _small(height, FOLD_HEIGHT)


def bank_term(bank):
    """이 은행이 어느 회차의 것인가 — 기출·변형이면 (연도, 학기), 아니면 None."""
    ex = (bank or {}).get("exam") or {}
    try:
        return (int(ex["year"]), int(ex["term"]))
    except (KeyError, TypeError, ValueError):
        return None


def sheet_tip(term) -> str:
    """시험지 단추의 풍선 도움말 — 어느 파일이 열리는지."""
    ps = (term or {}).get("sheets") or []
    if not ps:
        return ("이 회차 시험지를 찾지 못했습니다. 받아 둔 시험지라면 "
                "index_exam_files.py 로 회차를 읽어 두세요")
    more = f" (같은 회차 파일 {len(ps) - 1}개 더)" if len(ps) > 1 else ""
    return f"{Path(ps[0]).name}{more}"


def answer_tip(term, course) -> str:
    """정답표 단추의 풍선 도움말 — 어느 파일의 어디가 열리는지."""
    spot = (term or {}).get("answer")
    if not spot:
        return "이 회차 정답표에서 이 과목을 찾지 못했습니다"
    name = Path(spot["file"]).name
    if spot.get("pages"):
        return f"{name} — {course} 줄이 있는 쪽만 잘라 엽니다"
    many = " · 여러 회차가 든 파일" if spot.get("many") else ""
    return f"{name}{many} — 통째로 열립니다('{course}' 줄을 찾으세요)"


def side_chat(width) -> bool:
    """되묻기를 오른쪽 판에 둘 만큼 창이 넓은가.

    폭을 모르면(테스트·앱 밖) 넓은 것으로 본다 — 좁은 창은 예외 쪽이다.
    """
    try:
        return float(width) >= CHAT_MIN_WIDTH
    except (TypeError, ValueError):
        return True


def chat_head(q, num=None) -> str:
    """판 머리에 적는 문항 표시 — 'Q07'.

    ⚠️ 물음을 여기 되풀이하지 않는다. 문제는 왼쪽에 그대로 있는데 같은 글을
       또 적으면 판의 절반을 차지해 정작 대화가 밀려난다. 어느 문항인지만
       알면 되고, 그건 번호로 맞춰 보면 된다.
    """
    if num:
        return f"Q{int(num):02d}"
    return str((q or {}).get("qid") or "")


def chat_link_text(q) -> str:
    """카드에 남는 되묻기 손잡이 문구 — 오간 말이 있으면 몇 마디인지 적는다."""
    n = len(qc.chat_turns(q))
    return f"물어본 것 {n}마디 — 옆에서 이어가기" if n else "이해가 안 되면 물어보기"


def gemini_client():
    """Gemini 클라이언트 — 해설과 되묻기가 함께 쓴다(못 만들면 None).

    ⚠️ API 키는 여기서만 읽고 어디에도 적지 않는다(로그·화면·저장 파일).
    """
    try:
        from google import genai

        from config import load_config
        return genai.Client(api_key=load_config().gemini_api_key)
    except Exception:  # noqa: BLE001 - 키가 없어도 퀴즈는 풀 수 있다
        return None


def retry_hint(again: str) -> str:
    """AI 답을 못 받았을 때 덧붙일 말 — 무료 한도를 모두 썼다면 언제 풀리는지.

    한도를 다 쓴 날에 '잠시 뒤 다시' 라고 하면 몇 번이고 눌러 보게 된다.
    """
    try:
        from summarize import spent_note
        return spent_note() or again
    except Exception:  # noqa: BLE001 - 문구 하나 때문에 화면을 막지 않는다
        return again


def card_label(num: int, q) -> str:
    """카드 머리 번호 — 기출은 **시험지 번호**('12번'), 나머지는 목록 순서.

    목록 순서(Q07)를 기출에 붙이면 시험지 12번이 7번째 칸에 와 있을 때 번호가
    어긋나 보인다.
    """
    from quiz_page import sheet_no
    n = sheet_no(q)
    return f"{n}번" if n is not None else f"Q{num:02d}"


# 그림을 앱 글자 크기에 맞추는 배율 — 시험지 1pt 를 화면 몇 px 로 보일지.
# 원본 시험지 그림은 3배(exam_regrade.CROP_ZOOM), 기출 그림은 2.2배
# (exam_figure.ZOOM)로 키워 잘라 두었다. 그만큼 되돌리고 이 배율을 곱한다.
SHEET_SCALE = 1.4
_ZOOM_BY_NAME = (("_원본.png", 3.0), )     # 이름으로 배율을 알 수 있는 그림
EXAM_FIGURE_ZOOM = 2.2
_size_cache: dict = {}


def _png_width(path) -> int:
    """그림 파일의 가로 픽셀(못 읽으면 0) — 같은 파일은 한 번만 연다."""
    key = str(path)
    if key not in _size_cache:
        try:
            from PIL import Image
            with Image.open(key) as im:
                _size_cache[key] = int(im.width)
        except Exception:  # noqa: BLE001 - 크기를 몰라도 그림은 보인다
            _size_cache[key] = 0
    return _size_cache[key]


def picture_width(path, big: bool = False) -> int:
    """그림을 보여 줄 폭(px). big 이면 카드 폭에 맞춘다.

    원본 시험지 그림(…_원본.png)과 기출 그림(이름에 학년도-학기-번호)은
    잘라 둘 때 키운 배율을 되돌려 시험지 글자가 앱 글자와 비슷하게 보이게
    한다. 형성평가 지문 그림 등은 원래 픽셀 크기 그대로(카드보다 크면 줄인다).
    """
    if big:
        return INTRO_IMAGE_WIDTH
    px = _png_width(path)
    if px <= 0:
        return INTRO_IMAGE_WIDTH
    name = Path(str(path)).name
    zoom = next((z for tail, z in _ZOOM_BY_NAME if name.endswith(tail)), None)
    if zoom is None and re.search(r"_(?:19|20)\d{2}-[12]-\d{1,3}\.png$", name):
        zoom = EXAM_FIGURE_ZOOM
    width = px / zoom * SHEET_SCALE if zoom else px
    return int(min(INTRO_IMAGE_WIDTH, max(120, width)))


def answer_line(q, numbers_only: bool = False) -> str:
    """정답 줄 — 원본 그림으로 내는 문항은 번호만(옮긴 보기 글은 믿을 수 없다)."""
    if not numbers_only:
        return answer_text(q)
    nos = correct_nos(q)
    return ("정답: " + ", ".join(f"{n}번" for n in nos)) if nos else "정답 정보 없음"


def sheet_file(q, quiz_dir):
    """이 문항의 원본 시험지 그림(잘라 둔 것) 경로 — 없으면 None."""
    import exam_regrade as rg
    name = str((q or {}).get(rg.SHEET_FIELD) or "").strip()
    p = qi.image_path(quiz_dir, name) if (name and quiz_dir) else None
    return p if (p is not None and p.exists()) else None


def image_only(q, quiz_dir) -> bool:
    """글을 믿지 않고 원본 그림으로만 내는 문항인가(그림이 있어야 한다)."""
    import exam_regrade as rg
    return (str((q or {}).get(rg.TRUST_FIELD) or "") == "image"
            and sheet_file(q, quiz_dir) is not None)


def doubt_text(q) -> str:
    """기출 문항이 규칙 검사에 걸리면 경고 문구('' 면 문제없음).

    은행을 바로잡기 전에도 화면에서 알 수 있게, 그릴 때마다 가볍게 다시 본다.
    """
    if str((q or {}).get("source") or "") != "기출":
        return ""
    import exam_lint as lint
    probs = lint.check_question(q)
    if not probs:
        return ""
    return ("⚠️ 원본과 다르게 옮겨졌을 수 있는 문항입니다 — "
            + probs[0][1] + ". 위 '기출 원본' 줄의 [시험지]로 확인하세요.")


def explanation_scrolls(text) -> bool:
    """이 해설은 자기 상자 안에서 굴려야 하는가.

    짧은 해설(형성평가는 중앙값이 136자다)까지 상자에 가두면 빈 여백만
    생긴다 — 긴 것만 가둔다.
    """
    return len(str(text or "").strip()) > EXPLAIN_SCROLL_CHARS


# ---------------------------------------------------------------------------
# 순수 조각 (오프라인 테스트 가능)
# ---------------------------------------------------------------------------
def bank_title(bank: dict) -> str:
    """드롭다운 표시문구.

    강의 퀴즈: 'C프로그래밍 · 1강 · C 언어의 개요'
    기출:      'C프로그래밍 · 📄 기출 · 2019학년도 1학기 기말시험'
    모아보기:  'C프로그래밍 · 🎯 3강 모아보기 · 입.출력 함수와 연산자(1)'

    기출은 차시가 없으므로 'N강' 을 붙이면 엉뚱한 번호가 나온다(seq 는 정렬용
    으로 20191 같은 값을 쓴다) — `exam` 이 있으면 그쪽 표기를 따른다.
    """
    course = bank.get("course") or ""
    if bank.get("lecture_pick"):
        n = ql.lecture_label(bank.get("lecture_pick"))
        head = " · ".join(p for p in (f"🎯 {n} 모아보기", bank.get("name") or "")
                          if p)
    elif bank.get("exam"):
        head = " · ".join(p for p in ("📄 기출", bank.get("name") or "") if p)
    else:
        parts = [str(bank.get("seq", "")) + "강", bank.get("name") or ""]
        head = " · ".join(p for p in parts if p)
    return f"{course} · {head}" if course else head


def bank_index(banks, course: str | None, seq=None) -> int:
    """과목·차시로 은행 위치 찾기(못 찾으면 0)."""
    if course is None and seq is None:
        return 0
    for i, b in enumerate(banks or []):
        if (course is None or b.get("course") == course) and \
                (seq is None or int(b.get("seq") or 0) == int(seq)):
            return i
    return 0


def lecture_chip(q) -> list:
    """문항 머리에 붙는 '3강' 표지 — 아직 안 가린 문항에는 붙이지 않는다."""
    lab = ql.lecture_label(ql.lecture_no(q))
    if not lab:
        return []
    return [ft.Container(
        content=ft.Text(lab, size=11, weight=ft.FontWeight.BOLD, color=MINT),
        bgcolor=MINT_BG, padding=ft.Padding(9, 2, 9, 2), border_radius=99)]


def tries_chip(q, rec) -> list:
    """문항 머리에 붙는 풀이 표지 — 안 푼 문제가 한눈에 드러난다.

    ⚠️ 정답을 모르는 문항은 채점하지 않으므로 기록이 쌓이지 않는다. 그런
       문항에 '안 푼 문제' 라고 적으면, 풀고 나서도 그대로라 거짓말이 된다.
    """
    if not correct_nos(q):
        text, fg, tip = ("채점 없음", MUTE,
                         "정답표가 없어 채점하지 않는 문항입니다")
    else:
        text = qp.tries_text(rec)
        fg = {"ok": MINT, "bad": ROSE}.get(qp.tries_tone(rec), MUTE)
        tip = qp.tries_tooltip(rec)
    bg = {MINT: MINT_BG, ROSE: ROSE_BG}.get(
        fg, ft.Colors.with_opacity(.06, ft.Colors.ON_SURFACE))
    return [ft.Container(
        content=ft.Text(text, size=11, weight=ft.FontWeight.BOLD, color=fg),
        bgcolor=bg, padding=ft.Padding(9, 2, 9, 2), border_radius=99,
        tooltip=tip)]


IMPORT_BODY = """'{course}' 자료실을 훑어 **아직 안 담은 회차만** 가져옵니다.

  · 로그인해서 기출 PDF 를 받고, 문항은 AI 가 읽어 만듭니다(몇 분 걸립니다)
  · 이미 담은 회차는 건너뜁니다
  · 자료를 읽기만 합니다 — 서버에 아무것도 제출하지 않습니다

정답표가 없는 회차는 정답 없이 담깁니다. 문제는 읽을 수 있지만 채점도 해설도
되지 않습니다."""


def import_body(course) -> str:
    """가져오기 안내문 — 어느 과목을 가져오는지 밝힌다.

    과목마다 자료실 사정이 다르다. '기출을 가져온다' 고만 하면 어느 과목이
    담기는지 알 수 없다.
    """
    return IMPORT_BODY.format(course=str(course or "").strip() or "이 과목")


def import_done_text(res) -> str:
    """가져오기 결과 한 줄 — 무엇을 담았고 무엇을 건너뛰었는지."""
    res = res or {}
    made = int(res.get("made") or 0)
    done = res.get("done") or []
    n = sum(int(d.get("n") or 0) for d in done if d.get("ok"))
    if made:
        return f"기출 {made}회차 · 문항 {n}개를 새로 담았습니다."
    if res.get("skip"):
        return "새로 가져올 회차가 없습니다(이미 다 담았거나 읽을 수 없는 자료입니다)."
    return "새로 가져올 회차가 없습니다."


def progress_text(answered: int, total: int) -> str:
    return f"{int(answered)} / {int(total)}"


def option_tone(sel, no, answer_no, answer_nos=None) -> str:
    """보기 하나의 색: correct|wrong|selected|plain.

    ⚠️ 정답을 **모르는** 문항(정답표에 대조표에도 없는 표기가 있던 자리)은
       무엇을 골라도 오답이 아니다 — 빨간색으로 칠하면 틀렸다고 오해한다.
    ⚠️ 중복정답이면 그중 아무거나 골라도 맞다.
    """
    if sel is None or str(sel) != str(no):
        return "plain"
    nos = correct_nos({"answer_no": answer_no, "answer_nos": answer_nos})
    if not nos:
        return "selected"           # 정답을 모른다 — 채점하지 않는다
    try:
        return "correct" if int(sel) in nos else "wrong"
    except (TypeError, ValueError):
        return "selected"


# ---------------------------------------------------------------------------
# 화면 (Flet — 수동 스모크)
# ---------------------------------------------------------------------------
def _active_banks(banks) -> list:
    """지금 듣는 과목의 은행만(설정 화면에서 고른다 — 비어 있으면 모두)."""
    from ui_prefs import keep_course, load_active_courses
    active = load_active_courses()
    return [b for b in banks if keep_course(b.get("course"), active)]


def build_quiz_view(page=None, quiz_dir=None, initial=None,
                    exam_dir=None) -> ft.Control:
    """퀴즈 화면. initial=(과목, 차시) 를 주면 그 강의부터 연다.

    exam_dir 는 받아 둔 시험지·정답표 폴더다. 퀴즈 폴더를 직접 넘기면(테스트)
    따로 주지 않는 한 원본 줄을 그리지 않는다.
    """
    if quiz_dir is None:
        try:
            from config import load_config
            cfg = load_config()
            quiz_dir = default_quiz_paths(cfg)[0]
            if exam_dir is None:
                exam_dir = Path(cfg.downloads_dir) / EXAM_DIR_NAME
        except Exception:  # noqa: BLE001 - 설정 전이면 빈 화면으로
            quiz_dir = None

    banks = _active_banks(collect_banks(quiz_dir)) if quiz_dir else []
    # 풀이 기록은 **파일에 남긴다** — 예전에는 화면 메모리에만 있어서 앱을 끄면
    # 무엇을 틀렸는지 사라졌고, 그래서 '틀린 것부터 다시' 가 불가능했다.
    prog_path = qp.progress_path(quiz_dir) if quiz_dir else None
    st = {"idx": bank_index(banks, *(initial or (None, None))),
          "answers": {}, "revealed": set(),
          "prog": qp.load(prog_path) if prog_path else {},
          "mode": "all", "order": [], "busy": None,
          "lec": 0, "virtual": {}, "importing": False,
          # 되묻기 — 열어 둔 문항 · 치다 만 물음 · 답을 기다리는 문항 ·
          # 오른쪽 판에 올려 둔 문항.
          # 카드를 다시 그릴 때마다 입력창이 새로 만들어지므로 치던 글은
          # 여기 담아 둬야 날아가지 않는다.
          "chat_open": set(), "draft": {}, "asking": None, "panel": None,
          "wide": side_chat(getattr(page, "width", None)),
          # 위쪽 메뉴를 접었는가 — 창 크기로 정하고, 막대 단추로 뒤집는다
          "fold": fold_head(getattr(page, "width", None),
                            getattr(page, "height", None)),
          # 기출 원본 — 과목마다 한 번만 훑는다(정답표 HWP 를 열어 읽는다)
          "terms": {},
          # 원본 시험지 그림을 펼쳐 둔 문항 · 크게 보고 있는 그림
          "sheets": set(), "zoomed": set()}

    title = ft.Text("강의 퀴즈", size=26, weight=ft.FontWeight.BOLD)
    sub = ft.Text("", size=13, color=MUTE)
    prog = ft.Text("0 / 0", size=22, weight=ft.FontWeight.BOLD,
                   font_family="Consolas")
    bar = ft.ProgressBar(value=0, height=4, color=MINT,
                         bgcolor=ft.Colors.with_opacity(.08, ft.Colors.ON_SURFACE))
    # 메뉴를 접었을 때 남는 한 줄 — 어느 은행을 얼마나 풀었는지만.
    slim_title = ft.Text("", size=12, color=MUTE, max_lines=1,
                         overflow=ft.TextOverflow.ELLIPSIS, expand=True)
    slim_prog = ft.Text("0 / 0", size=13, weight=ft.FontWeight.BOLD,
                        font_family="Consolas")
    fold_btn = ft.TextButton("메뉴 펼치기", icon=ft.Icons.EXPAND_MORE,
                             style=ft.ButtonStyle(color=MINT))
    cards = ft.Column(spacing=12, expand=True, scroll=ft.ScrollMode.AUTO)
    # 기출을 가져오는 동안에는 문제 대신 진행 기록을 보여준다(몇 분 걸린다).
    import_log = ft.ListView(expand=True, spacing=1, auto_scroll=True,
                             padding=10, visible=False)
    # 되묻기를 담는 오른쪽 붙박이 판 — 문제를 보면서 물을 수 있게.
    # ⚠️ chat_title 에 expand 를 주면 안 된다. Column 안에서 세로로 늘어나
    #    판 한가운데가 텅 비고 대화가 아래로 밀려난다.
    chat_title = ft.Text("", size=12, color=MUTE)
    chat_body = ft.Column(spacing=10, expand=True,
                          scroll=ft.ScrollMode.AUTO)
    chat_foot = ft.Column(spacing=6, tight=True)   # 입력 한 줄(맨 아래 고정)
    picker = ft.Dropdown(label="강의", width=400, options=[])
    # 회차를 가로질러 '3강 문제만' 모아 보는 손잡이. 방금 들은 강의의 기출을
    # 곧바로 풀어보려면 회차별 은행을 25문항씩 훑어야 했다.
    lec_pick = ft.Dropdown(label="강 모아보기", width=150, options=[],
                           tooltip="기출·변형·강의 퀴즈에서 그 강의 문항만 모읍니다")
    # 이 과목의 기출 원본 — 회차마다 [시험지] [정답표]. 문항이 이상해 보이면
    # 원래 지면과 정답표를 곧바로 대 볼 수 있어야 한다.
    src_row = ft.Row(spacing=8, wrap=True, visible=False,
                     vertical_alignment=ft.CrossAxisAlignment.CENTER)

    chat_panel = ft.Container(
        content=ft.Column(
            [ft.Row([ft.Text("물어보기", size=14,
                             weight=ft.FontWeight.BOLD, color=MINT),
                     chat_title,
                     ft.Container(expand=True),
                     ft.IconButton(icon=ft.Icons.CLOSE, icon_size=17,
                                   tooltip="판 닫기",
                                   on_click=lambda e: _close_panel())],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
             ft.Divider(height=9, thickness=1,
                        color=ft.Colors.with_opacity(.10,
                                                     ft.Colors.ON_SURFACE)),
             chat_body, chat_foot],
            spacing=6, expand=True),
        width=CHAT_WIDTH, visible=False, padding=14, border_radius=12,
        bgcolor=MINT_BG,
        border=ft.Border.all(1, ft.Colors.with_opacity(.10,
                                                       ft.Colors.ON_SURFACE)))

    # 해설 생성은 워커 스레드에서 돈다. 거기서 page.update() 를 직접 부르면
    # 패치가 큐에만 쌓여 화면이 안 바뀐다(ui_async 설명 참고).
    _upd = make_updater(page)

    def _safe_update():
        _upd()

    def _q_course(q) -> str:
        """이 문항이 속한 과목 — 모아보기 중이면 문항에 적힌 쪽이 맞다."""
        return str(q.get("course") or _cur_bank().get("course") or "")

    def _explain(q):
        """[설명 보기] — 처음 한 번만 만들고, 만든 것은 은행에 저장한다.

        API 호출이 몇 초 걸리므로 **워커 스레드**에서 돌린다. 화면 갱신은
        루프를 깨우는 통로로 보낸다(ui_async 설명 참고).
        """
        qid = q.get("qid")
        if st["busy"] or qe.has_explanation(q):
            return
        st["busy"] = qid
        _render_cards()

        def work():
            text = ""
            try:
                client = gemini_client()
                text = (qe.make_explanation(client, q, _q_course(q))
                        if client else "")
            except Exception:  # noqa: BLE001 - 설명이 없다고 퀴즈를 막지 않는다
                text = ""
            if text:
                q["explanation"] = text          # 지금 화면에 곧바로
                if quiz_dir:
                    # 모아보기 중이면 지금 은행은 가상이다 — 해설은 **문항이
                    # 원래 있던 은행 파일**에 써야 다음에도 남아 있다.
                    qe.store_explanation(quiz_dir, ql.origin_bank(q, _cur_bank()),
                                         qid, text)
            else:
                q["explanation"] = ("설명을 만들지 못했습니다. "
                                    + retry_hint("잠시 뒤 다시 눌러 주세요."))
            st["busy"] = None
            _render_cards()

        threading.Thread(target=work, daemon=True).start()

    # --- 되묻기 -----------------------------------------------------------
    # 해설은 한 번에 한 편만 쓰인다. 읽는 사람이 어디서 막히는지는 글을 쓸 때
    # 알 수 없다 — 그래서 정답 상자 안에서 바로 물을 수 있게 한다.
    def _open_chat(qid):
        """[물어보기] — 입력창을 연다(대화가 이미 있으면 처음부터 열려 있다)."""
        st["chat_open"].add(qid)
        _render_cards()

    def _draft(qid, text):
        """치는 동안에는 담아만 둔다 — 여기서 다시 그리면 글자마다 깜빡인다."""
        st["draft"][qid] = text

    def _send(q):
        """물음 한 마디를 보낸다 — 답은 워커 스레드에서 받아 온다."""
        qid = q.get("qid")
        text = str(st["draft"].get(qid) or "").strip()
        if not text or st["asking"]:
            return
        # 물음을 먼저 화면에 올린다 — 보낸 게 맞는지 기다리며 헷갈리지 않게.
        asked = qc.add_turn(qc.chat_turns(q), qc.ROLE_USER, text)
        q[qc.CHAT_FIELD] = asked
        st["draft"][qid] = ""
        st["asking"] = qid
        _render_cards()

        def work():
            answer = ""
            try:
                client = gemini_client()
                # 지난 대화에서 방금 물음은 뺀다 — 지시문에 따로 들어간다.
                answer = (qc.ask(client, q, _q_course(q), asked[:-1], text)
                          if client else "")
            except Exception:  # noqa: BLE001 - 답이 없다고 퀴즈를 막지 않는다
                answer = ""
            got = qc.add_turn(asked, qc.ROLE_BOT, answer or (
                "답을 만들지 못했습니다. "
                + retry_hint("잠시 뒤 다시 물어봐 주세요.")))
            q[qc.CHAT_FIELD] = got
            if quiz_dir and answer:
                # 모아보기 중이면 지금 은행은 가상이다 — 대화는 **문항이 원래
                # 있던 은행 파일**에 써야 다음에도 남아 있다.
                qc.store_chat(quiz_dir, ql.origin_bank(q, _cur_bank()),
                              qid, got)
            st["asking"] = None
            _render_cards()

        threading.Thread(target=work, daemon=True).start()

    def _wide() -> bool:
        """되묻기를 오른쪽 판에 둘 만큼 창이 넓은가."""
        return side_chat(getattr(page, "width", None))

    def _open_panel(qid):
        """오른쪽 판에 이 문항을 올린다."""
        st["panel"] = qid
        st["chat_open"].add(qid)
        _render_cards()

    def _close_panel(_e=None):
        st["panel"] = None
        _render_cards()

    def _chat_link(q) -> ft.Control:
        """카드에 남는 손잡이 — 누르면 오른쪽 판이 열린다."""
        qid = q.get("qid")
        on = st["panel"] == qid
        press = _close_panel if on else (lambda _e, i=qid: _open_panel(i))
        return ft.TextButton(
            "옆에서 묻는 중 — 판 닫기" if on else chat_link_text(q),
            icon=(ft.Icons.CHEVRON_RIGHT if on
                  else ft.Icons.CHAT_BUBBLE_OUTLINE),
            on_click=press,
            style=ft.ButtonStyle(color=MUTE if on else MINT))

    def _chat_bubbles(q) -> list:
        """오간 말들 — 말풍선 목록."""
        out = []
        for t in qc.chat_turns(q):
            if t["role"] == qc.ROLE_USER:
                # 내가 한 물음은 오른쪽에 상자로 — 답과 한눈에 갈린다.
                bubble = ft.Container(
                    content=ft.Text(t["text"], size=13, selectable=True),
                    bgcolor="#ffffff", padding=ft.Padding(12, 9, 12, 9),
                    border_radius=10,
                    border=ft.Border.all(1, ft.Colors.with_opacity(
                        .12, ft.Colors.ON_SURFACE)))
                out.append(ft.Row([bubble],
                                  alignment=ft.MainAxisAlignment.END))
            else:
                out.append(ft.Text(t["text"], size=13, selectable=True))
        return out

    def _chat_input(q) -> list:
        """물음을 적는 한 줄 — 답을 기다리는 중이면 그 표시.

        ⚠️ 오른쪽 판에서는 이것을 **말풍선 밖 맨 아래**에 둔다. 대화가 길어지면
           스크롤 밖으로 밀려나 물을 자리가 사라진다.
        """
        qid = q.get("qid")
        if st["asking"] == qid:
            return [ft.Row([ft.ProgressRing(width=15, height=15,
                                            stroke_width=2),
                            ft.Text("답을 만드는 중…", size=12, color=MUTE)],
                           spacing=8)]
        # ⚠️ 카드는 통째로 다시 그려진다 — 치던 글은 st["draft"] 에서 되살린다.
        box = ft.TextField(
            value=st["draft"].get(qid, ""), expand=True, text_size=13,
            height=42, content_padding=ft.Padding(12, 8, 12, 8),
            hint_text="어디가 막히는지 물어보세요",
            border_color=ft.Colors.with_opacity(.18, ft.Colors.ON_SURFACE),
            on_change=lambda e, i=qid: _draft(i, e.control.value),
            on_submit=lambda _e, qq=q: _send(qq))
        return [ft.Row(
            [box, ft.IconButton(icon=ft.Icons.SEND, icon_color=MINT,
                                tooltip="묻기(Enter)",
                                on_click=lambda _e, qq=q: _send(qq))],
            spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)]

    def _chat_box(q) -> list:
        """카드 안에서 쓰는 되묻기 — 손잡이 하나, 또는 대화와 입력."""
        qid = q.get("qid")
        if not qc.chat_turns(q) and qid not in st["chat_open"]:
            return [ft.TextButton(
                "이해가 안 되면 물어보기", icon=ft.Icons.CHAT_BUBBLE_OUTLINE,
                on_click=lambda _e, i=qid: _open_chat(i),
                style=ft.ButtonStyle(color=MINT))]
        return _chat_bubbles(q) + _chat_input(q)

    def _reload_banks(keep: bool = True) -> int:
        """퀴즈 폴더를 다시 읽어 목록을 새로 만든다 → 은행 수.

        밖에서(명령줄로) 담은 기출도 앱을 끄지 않고 바로 보이게 한다.
        """
        before = {bank_title(b) for b in banks}
        banks[:] = _active_banks(collect_banks(quiz_dir)) if quiz_dir else []
        picker.options = [ft.DropdownOption(key=str(i), text=bank_title(b))
                          for i, b in enumerate(banks)]
        st["idx"] = min(st["idx"], max(0, len(banks) - 1)) if keep else 0
        st["lec"] = 0
        lec_pick.options = _lec_options()
        st["terms"].clear()             # 새로 담은 회차의 시험지도 보이게
        _render_sources()
        _apply()
        return len({bank_title(b) for b in banks} - before)

    def on_refresh(_):
        """[새로고침] — 폴더에 새로 생긴 은행을 집어 온다."""
        n = _reload_banks()
        sub.value = (f"{sub.value} · 새 은행 {n}개" if n else
                     f"{sub.value} · 새로 생긴 은행이 없습니다")
        _safe_update()

    def _course_name() -> str:
        """지금 보고 있는 과목 — 가져오기도 이 과목으로 한다."""
        return str(_real_bank().get("course") or "").strip()

    def _import_exams(want_all: bool):
        """자료실에서 아직 안 담은 기출을 가져온다 — 워커 스레드에서 돈다."""
        if st.get("importing"):
            return
        st["importing"] = True
        import_log.controls.clear()
        import_log.visible = True
        cards.visible = False
        sub.value = "기출 가져오는 중… 창을 닫지 마세요."
        _safe_update()

        def log(m):
            import_log.controls.append(
                ft.Text(str(m), size=12, font_family="Consolas",
                        selectable=True))
            if len(import_log.controls) > 400:
                del import_log.controls[:len(import_log.controls) - 400]
            _safe_update()

        def work():
            note = ""
            try:
                from build_exam_bank import DEFAULT_COURSE, import_exams
                res = import_exams(on_event=log, want_all=want_all,
                                   quiz_dir=quiz_dir,
                                   course=_course_name() or DEFAULT_COURSE)
                for title, why in res.get("skip") or []:
                    log(f"   건너뜀: {title[:40]} — {why}")
                note = import_done_text(res)
                if res.get("made"):
                    _reload_banks()     # 앱을 다시 켜지 않아도 되게
            except Exception as ex:  # noqa: BLE001 - 실패해도 퀴즈는 계속 푼다
                note = f"가져오지 못했습니다: {str(ex)[:120]}"
                log(note)
            st["importing"] = False
            import_log.visible = False
            cards.visible = True
            _load_bank(st["idx"])
            sub.value = f"{sub.value} · {note}" if note else sub.value
            _safe_update()

        threading.Thread(target=work, daemon=True).start()

    # --- 기출 원본 --------------------------------------------------------
    def _terms(course) -> list:
        """이 과목의 회차들 — 과목마다 한 번만 훑는다(AI 는 부르지 않는다)."""
        if not exam_dir or not course:
            return []
        if course not in st["terms"]:
            try:
                st["terms"][course] = xf.course_terms(exam_dir, course)
            except Exception:  # noqa: BLE001 - 원본을 못 찾아도 퀴즈는 푼다
                st["terms"][course] = []
        return st["terms"][course]

    def _open_file(path, note):
        """원본을 윈도우 기본 프로그램으로 연다 — 무엇이 열렸는지 머리말에 남긴다."""
        from open_target import open_path
        res = open_path(path)
        sub.value = note if res.get("ok") else \
            f"열지 못했습니다: {res.get('error') or Path(path).name}"
        _safe_update()

    def _open_sheet(term):
        ps = term.get("sheets") or []
        if ps:
            _open_file(ps[0], f"{term['label']} 시험지를 열었습니다: "
                              f"{Path(ps[0]).name}")

    def _open_answer(term):
        """정답표를 연다 — PDF 면 이 과목 줄이 있는 쪽만, HWP 면 통째로."""
        spot = term.get("answer")
        if not spot:
            return
        course = _course_name()
        try:
            target = xf.answer_target(spot, course)
        except Exception:  # noqa: BLE001 - 자르지 못하면 원본을 통째로
            target = Path(spot["file"])
        if Path(target) == Path(spot["file"]):
            spot = dict(spot, pages=[])     # 통째로 열었다 — 안내도 그에 맞게
        _open_file(target, xf.answer_hint(spot, course))

    def _src_button(text, icon, tip, on_click) -> ft.Control:
        on = on_click is not None
        return ft.Container(
            content=ft.Row(
                [ft.Icon(icon, size=14, color=MINT if on else MUTE),
                 ft.Text(text, size=12, color=None if on else MUTE)],
                spacing=4, tight=True),
            padding=ft.Padding(8, 4, 8, 4), border_radius=6, tooltip=tip,
            ink=on, on_click=on_click, opacity=1 if on else .55)

    def _render_sources():
        """'기출 원본' 줄 — 지금 과목의 회차마다 [시험지] [정답표]."""
        course = _course_name()
        terms = _terms(course)
        src_row.controls.clear()
        src_row.visible = bool(terms)
        if not terms:
            return
        now = bank_term(_real_bank())
        src_row.controls.append(ft.Text("기출 원본", size=12, color=MUTE,
                                        weight=ft.FontWeight.BOLD))
        for t in terms:
            sheet = _src_button(
                "시험지", ft.Icons.DESCRIPTION_OUTLINED, sheet_tip(t),
                (lambda _e, tt=t: _open_sheet(tt)) if t["sheets"] else None)
            answer = _src_button(
                "정답표", ft.Icons.FACT_CHECK_OUTLINED, answer_tip(t, course),
                (lambda _e, tt=t: _open_answer(tt)) if t["answer"] else None)
            # 지금 풀고 있는 회차는 칠해 둔다 — 그 회차 원본을 찾기 쉽게.
            src_row.controls.append(ft.Container(
                content=ft.Row(
                    [ft.Text(t["label"], size=12, weight=ft.FontWeight.BOLD,
                             font_family="Consolas"), sheet, answer],
                    spacing=2, tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding(10, 2, 4, 2), border_radius=8,
                bgcolor=MINT_BG if t["key"] == now else None,
                border=ft.Border.all(1, MINT if t["key"] == now else
                                     ft.Colors.with_opacity(
                                         .12, ft.Colors.ON_SURFACE))))

    def _close_dialog():
        if page is not None:
            try:
                page.pop_dialog()
            except Exception:  # noqa: BLE001 - 창이 이미 닫혔을 수 있다
                pass

    def on_import(_):
        """무엇을 가져올지 고르게 한다 — 정답 없는 회차는 값이 반쪽이다."""
        def pick(want_all):
            def _h(_e=None):
                _close_dialog()
                _import_exams(want_all)
            return _h

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"📄 기출 더 가져오기 — {_course_name() or '과목'}"),
            content=ft.Column([ft.Text(import_body(_course_name()), size=13)],
                              tight=True, spacing=10),
            actions=[
                ft.TextButton("취소", on_click=lambda _e: _close_dialog()),
                ft.TextButton("정답 없는 회차도", on_click=pick(True)),
                ft.FilledButton("정답표 있는 것만", icon=ft.Icons.DOWNLOAD,
                                on_click=pick(False)),
            ],
            actions_alignment=ft.MainAxisAlignment.END)
        if page is not None:
            try:
                page.show_dialog(dlg)
            except Exception:  # noqa: BLE001
                pass

    def _save_progress():
        """기록을 파일에 남긴다 — 실패해도 풀이를 막지 않는다."""
        if prog_path is None:
            return
        try:
            qp.save(prog_path, st["prog"])
        except Exception:  # noqa: BLE001 - 볼트가 잠깐 안 보일 수 있다
            pass

    def _real_bank() -> dict:
        """드롭다운에서 고른 진짜 은행(모아보기 중에도 과목은 여기서 읽는다)."""
        return banks[st["idx"]] if 0 <= st["idx"] < len(banks) else {}

    def _cur_bank() -> dict:
        """지금 화면에 올라온 은행 — 모아보기 중이면 그 가상 은행."""
        return st["virtual"] if st["lec"] else _real_bank()

    def _all_questions() -> list:
        return _cur_bank().get("questions") or []

    def _questions() -> list:
        """지금 화면에 낼 문항 — 모드로 거르고 **틀린 것부터** 정렬한다."""
        return st["order"]

    def _reorder():
        st["order"] = qp.pick(_all_questions(), st["prog"], _cur_bank(),
                              st["mode"])

    def _answered(q) -> bool:
        """이 문항을 풀었는가 — 방금 고른 것이든, 예전에 남긴 기록이든.

        ⚠️ 화면 메모리(st["answers"])만 세면 안 된다. 그 값은 모드를 바꾸거나
           화면을 다시 그릴 때마다 비워지므로, 24문항을 다 풀고도 '푼 문제
           0 / 24' 가 뜬다(머리말은 기록을 읽어 '맞힘 22 · 오답 2' 라고
           말하는데 숫자만 0이라 앞뒤가 안 맞았다).
        """
        if st["answers"].get(q.get("qid")) is not None:
            return True
        rec = st["prog"].get(qp.key_for(_cur_bank(), q)) or {}
        return int(rec.get("tries") or 0) > 0

    def _head_text() -> str:
        """머리말 — 어느 은행을 보고 있고 얼마나 풀었는지."""
        b = _cur_bank()
        if not b:
            return "저장된 문제가 없습니다"
        s = qp.stats_text(qp.bank_stats(_all_questions(), st["prog"], b))
        return f"{bank_title(b)} · {s}" if s else bank_title(b)

    def _refresh_progress():
        qs = _questions()
        done = sum(1 for q in qs if _answered(q))
        prog.value = progress_text(done, len(qs))
        bar.value = (done / len(qs)) if qs else 0
        # 머리말의 '맞힘 4 · 오답 1 · 아직 12' 도 함께 고친다 — 한 문항 풀 때
        # 마다 숫자가 움직여야 어디까지 왔는지 보인다.
        sub.value = _head_text()
        # 접힌 막대에도 같은 숫자를 — 메뉴를 접어도 어디까지 왔는지는 보인다
        slim_title.value = sub.value
        slim_prog.value = prog.value
        _safe_update()

    def _option_button(q: dict, o: dict) -> ft.Control:
        qid = q.get("qid")
        no = o.get("no")
        tone = option_tone(st["answers"].get(qid), no, q.get("answer_no"),
                           q.get("answer_nos"))
        border, bg = {
            "correct": (MINT, MINT_BG),
            "wrong": (ROSE, ROSE_BG),
            "selected": (MINT, MINT_BG),
        }.get(tone, (ft.Colors.with_opacity(.14, ft.Colors.ON_SURFACE), None))
        badge_bg = {"correct": MINT, "wrong": ROSE}.get(tone)

        def choose(_):
            if st["answers"].get(qid) is not None:
                return                      # 이미 고른 문항은 기록을 덮지 않는다
            st["answers"][qid] = no
            if correct_nos(q):              # 정답을 모르는 문항은 채점하지 않는다
                key = qp.key_for(_cur_bank(), q)
                st["prog"][key] = qp.mark(st["prog"].get(key),
                                          is_correct(q, no))
                _save_progress()
            _render_cards()
            _refresh_progress()

        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        content=ft.Text(str(no), size=11,
                                        weight=ft.FontWeight.BOLD,
                                        color="#ffffff" if badge_bg else None),
                        width=24, height=24, border_radius=99,
                        alignment=ft.Alignment.CENTER,
                        bgcolor=badge_bg or ft.Colors.with_opacity(
                            .08, ft.Colors.ON_SURFACE)),
                    ft.Text("" if image_only(q, quiz_dir)
                            else str(o.get("text") or ""), size=14,
                            expand=True),
                ],
                spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            on_click=choose, ink=True,
            padding=ft.Padding(13, 11, 13, 11), border_radius=10, bgcolor=bg,
            border=ft.Border.all(1.4, border),
        )

    def _card(num: int, q: dict) -> ft.Control:
        qid = q.get("qid")
        opened = qid in st["revealed"]

        def toggle(_):
            if opened:
                st["revealed"].discard(qid)
            else:
                st["revealed"].add(qid)
            _render_cards()

        # 모아보기 중에는 이 문항이 어느 회차에서 왔는지도 알려준다
        # ('2019 기출' 인지 '형성평가' 인지에 따라 무게가 다르다).
        head = [ft.Text(card_label(num, q), size=13,
                        weight=ft.FontWeight.BOLD, color=MINT,
                        font_family="Consolas", expand=True)]
        head += lecture_chip(q)
        # 이 문항을 전에 몇 번 풀었는지 — 안 푼 것과 여러 번 본 것이 갈린다.
        head += tries_chip(q, st["prog"].get(qp.key_for(_cur_bank(), q)))
        if st["lec"] and q.get("bank_name"):
            head.append(ft.Text(str(q.get("bank_name")), size=11, color=MUTE))
        head.append(ft.Text(str(q.get("source") or ""), size=11, color=MUTE))
        items = [ft.Row(head, spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER)]
        # ⚠️ 여러 문항이 함께 쓰는 지문과 코드를 **반드시** 보여준다. 이게 없으면
        # '다음 프로그램의 실행결과는?' 같은 문항을 아예 풀 수 없다.
        # 형성평가 지문은 코드가 **그림**인 경우가 있다 — 글자로 옮기면 한 글자만
        # 어긋나도 정답이 달라지므로 화면에 있던 그림 그대로 건다.
        sheet = sheet_file(q, quiz_dir)
        if image_only(q, quiz_dir):
            # 글로 옮긴 것을 믿을 수 없는 문항 — 원본 시험지 그림이 곧 문제다
            items.append(ft.Text("원본 시험지 그대로 냅니다(글로 옮긴 내용이 "
                                 "원본과 달라 쓰지 않습니다).", size=11,
                                 color=MUTE))
            items.append(_picture(sheet, f"{qid}:sheet"))
            items += [_option_button(q, o) for o in (q.get("options") or [])]
            return _finish_card(q, items, opened, toggle)
        img = qi.intro_file(q, quiz_dir)
        if img is not None:
            items.append(_picture(img, f"{qid}:intro"))
        intro = str(q.get("intro") or "").strip()
        if intro:
            items.append(ft.Container(
                content=ft.Text(intro, size=13, color=MUTE, selectable=True),
                bgcolor=ft.Colors.with_opacity(.04, ft.Colors.ON_SURFACE),
                padding=12, border_radius=8))
        items.append(ft.Text(str(q.get("question") or ""), size=15,
                             weight=ft.FontWeight.BOLD))
        code = str(q.get("code") or "").strip()
        if code:
            items.append(ft.Container(
                content=ft.Text(code, size=13, font_family="Consolas",
                                selectable=True),
                bgcolor=ft.Colors.with_opacity(.06, ft.Colors.ON_SURFACE),
                padding=12, border_radius=8,
                border=ft.Border.all(1, ft.Colors.with_opacity(
                    .10, ft.Colors.ON_SURFACE))))
        # 코드가 있는데 실행으로 확인하지 못한 변형은 그 사실을 알린다
        if code and q.get("source") == "기출변형" and not q.get("verified"):
            items.append(ft.Text("⚠️ 실행으로 확인하지 못한 문제입니다", size=11,
                                 color=ROSE))
        doubt = doubt_text(q)
        if doubt:
            items.append(ft.Text(doubt, size=11, color=ROSE))
        if sheet is not None:
            # 바로잡은 문항도 원본을 곧바로 대 볼 수 있게
            shown = qid in st["sheets"]

            def flip(_e, k=qid):
                if k in st["sheets"]:
                    st["sheets"].discard(k)
                else:
                    st["sheets"].add(k)
                _render_cards()

            items.append(ft.TextButton(
                "원본 시험지 닫기" if shown else "원본 시험지 보기",
                icon=ft.Icons.IMAGE_OUTLINED, on_click=flip,
                style=ft.ButtonStyle(color=MUTE)))
            if shown:
                items.append(_picture(sheet, f"{qid}:sheet"))
        items += [_option_button(q, o) for o in (q.get("options") or [])]
        return _finish_card(q, items, opened, toggle)

    def _picture(path, key) -> ft.Control:
        """지문·원본 그림 — 시험지 글자가 앱 글자와 비슷한 크기로. 누르면 크게.

        예전에는 모든 그림을 695px 폭에 꽉 채워 늘려서, 3배로 키워 잘라 둔
        원본 시험지 그림의 글자가 앱 글자보다 훨씬 크게 보였다.
        """
        big = key in st["zoomed"]

        def flip(_e, k=key):
            if k in st["zoomed"]:
                st["zoomed"].discard(k)
            else:
                st["zoomed"].add(k)
            _render_cards()

        return ft.Container(
            # ⚠️ Flet 0.85 에는 ImageFit 이 없다 — BoxFit 이다.
            content=ft.Image(src=str(path), width=picture_width(path, big),
                             fit=ft.BoxFit.CONTAIN),
            bgcolor="#ffffff", padding=8, border_radius=8,
            on_click=flip, ink=True,
            tooltip="눌러서 작게 보기" if big else "눌러서 크게 보기",
            border=ft.Border.all(1, ft.Colors.with_opacity(
                .10, ft.Colors.ON_SURFACE)))

    def _finish_card(q, items, opened, toggle) -> ft.Control:
        qid = q.get("qid")
        items.append(ft.TextButton(
            "정답 숨기기" if opened else "정답 보기",
            icon=ft.Icons.VISIBILITY_OFF if opened else ft.Icons.VISIBILITY,
            on_click=toggle, style=ft.ButtonStyle(color=MINT)))
        if opened:
            box = [ft.Text(answer_line(q, image_only(q, quiz_dir)), size=13,
                           weight=ft.FontWeight.BOLD, color=MINT)]
            expl = str(q.get("explanation") or "").strip()
            if expl and explanation_scrolls(expl):
                # 긴 해설은 상자 안에서만 굴린다 — 위의 문제·코드가 밀려나지
                # 않아 읽으면서 바로 대조할 수 있다.
                box.append(ft.Container(
                    content=ft.Column(
                        [ft.Text(expl, size=13, selectable=True)],
                        scroll=ft.ScrollMode.AUTO, tight=True, spacing=0),
                    height=EXPLAIN_BOX_HEIGHT))
            elif expl:
                box.append(ft.Text(expl, size=13, selectable=True))
            elif st["busy"] == qid:
                box.append(ft.Row([ft.ProgressRing(width=15, height=15,
                                                   stroke_width=2),
                                   ft.Text("설명을 만드는 중…", size=12,
                                           color=MUTE)], spacing=8))
            elif not correct_nos(q):
                box.append(ft.Text("정답을 몰라 설명을 만들 수 없습니다.",
                                   size=12, color=MUTE))
            else:
                # 해설은 **한 번만** 만든다 — 만들고 나면 은행에 남아 다음부터는
                # 곧바로 뜬다(같은 문항마다 API 를 부르면 느리고 돈이 든다).
                box.append(ft.TextButton(
                    "왜 이게 정답인지 설명 보기", icon=ft.Icons.AUTO_AWESOME,
                    on_click=lambda _e, qq=q: _explain(qq),
                    style=ft.ButtonStyle(color=MINT)))
            # 해설을 읽고도 막히면 되묻는다. 아직 해설을 만들기 전이라면
            # 입구를 내밀지 않는다 — 읽지도 않은 글을 두고 물을 수는 없다.
            # 다만 정답을 몰라 해설을 못 만드는 문항은 물어볼 데가 여기뿐이다.
            if st["busy"] != qid and (expl or qc.chat_turns(q)
                                      or not correct_nos(q)):
                box.append(ft.Divider(height=9, thickness=1,
                                      color=ft.Colors.with_opacity(
                                          .10, ft.Colors.ON_SURFACE)))
                # 창이 넓으면 대화는 오른쪽 판으로 보낸다 — 문항 아래로 쌓이면
                # 문제를 보려고 위아래로 오르내리게 된다.
                if _wide():
                    box.append(_chat_link(q))
                else:
                    box += _chat_box(q)
            items.append(ft.Container(
                content=ft.Column(box, spacing=8, tight=True),
                bgcolor=MINT_BG, padding=14, border_radius=10,
                border=ft.Border(left=ft.BorderSide(3, MINT))))

        return ft.Container(
            content=ft.Column(items, spacing=9, tight=True),
            padding=18, border_radius=12,
            bgcolor=ft.Colors.with_opacity(.03, ft.Colors.ON_SURFACE),
            border=ft.Border.all(1, ft.Colors.with_opacity(.08,
                                                           ft.Colors.ON_SURFACE)))

    def _render_panel():
        """오른쪽 판 — 올려 둔 문항의 물음과 대화만 담는다.

        해설은 카드에 그대로 둔다. 여기까지 옮기면 판이 꽉 차서 정작 대화가
        보이지 않는다.
        """
        qs = _questions()
        pos = {str(q.get("qid")): i for i, q in enumerate(qs, start=1)}
        qid = st["panel"]
        q = next((x for x in qs if str(x.get("qid")) == str(qid)), None)
        # 모드나 모아보기를 바꾸면 그 문항이 목록에서 사라진다 — 판도 닫는다.
        if q is None or not _wide():
            st["panel"] = None
            chat_panel.visible = False
            chat_body.controls.clear()
            chat_foot.controls.clear()
            return
        chat_panel.visible = True
        chat_title.value = chat_head(q, pos.get(str(qid)))
        chat_body.controls.clear()
        chat_body.controls.extend(_chat_bubbles(q))
        chat_foot.controls.clear()
        chat_foot.controls.extend(_chat_input(q))

    def _render_cards():
        cards.controls.clear()
        qs = _questions()
        if not banks:
            cards.controls.append(ft.Text(
                "저장된 문제가 없습니다. 이수를 실행하면 돌발퀴즈·형성평가 문항이 모입니다.",
                color=MUTE))
        elif not qs:
            msg = {
                "wrong": "틀린 문항이 없습니다. 잘하고 계십니다.",
                "due": "지금 복습할 문항이 없습니다. 나중에 다시 오세요.",
                "new": "여기 있는 문항은 모두 한 번씩 풀어 보셨습니다.",
            }.get(st["mode"], "이 강의에 저장된 문제가 없습니다.")
            cards.controls.append(ft.Text(msg, color=MUTE))
        for i, q in enumerate(qs, start=1):
            cards.controls.append(_card(i, q))
        _render_panel()
        _safe_update()

    def _lec_options() -> list:
        """이 과목에서 **문항이 실제로 있는** 강만 드롭다운에 올린다."""
        nums = ql.lecture_numbers(banks, _real_bank().get("course"))
        return ([ft.DropdownOption(key="0", text="전체")] +
                [ft.DropdownOption(key=str(n), text=ql.lecture_label(n))
                 for n in nums])

    def _apply():
        """고른 은행(또는 N강 모아보기)을 화면에 올린다."""
        st["answers"].clear()
        st["revealed"].clear()
        if st["lec"]:
            st["virtual"] = ql.gather(banks, _real_bank().get("course"),
                                      st["lec"])
        _reorder()
        picker.value = str(st["idx"])
        lec_pick.value = str(st["lec"])
        _render_cards()
        _refresh_progress()

    def _load_bank(idx: int):
        st["idx"] = max(0, min(int(idx), max(0, len(banks) - 1)))
        # 은행을 직접 고르면 모아보기는 풀린다 — 고른 은행이 안 보이면 이상하다.
        st["lec"] = 0
        lec_pick.options = _lec_options()
        _render_sources()
        _apply()

    def on_pick(_=None):
        # 드롭다운이 고른 값은 옵션의 key(문자열 인덱스). 이벤트 인자에 기대지 않고
        # 컨트롤에서 직접 읽는다.
        try:
            _load_bank(int(picker.value))
        except (TypeError, ValueError):
            pass

    def on_lecture(_=None):
        """'3강' 을 고르면 회차를 가리지 않고 그 강의 문항을 모두 모은다."""
        try:
            st["lec"] = int(lec_pick.value or 0)
        except (TypeError, ValueError):
            st["lec"] = 0
        _apply()

    def on_reset_lec(_):
        """이 회차를 처음부터 — 화면뿐 아니라 **쌓인 기록도** 지운다."""
        b = _cur_bank()
        for q in _all_questions():
            qid = q.get("qid")
            st["answers"].pop(qid, None)
            st["revealed"].discard(qid)
            st["prog"].pop(qp.key_for(b, q), None)
        _save_progress()
        _apply()

    def on_reset_all(_):
        """전부 처음부터 — 모든 회차의 기록을 지운다."""
        st["answers"].clear()
        st["revealed"].clear()
        st["prog"].clear()
        _save_progress()
        _apply()

    def on_save_html(_):
        try:
            from config import load_config
            from quiz_page import write_quiz_page
            cfg = load_config()
            qd, out = default_quiz_paths(cfg)
            p = write_quiz_page(qd, out)
            sub.value = f"HTML 저장: {p.name} ({p.parent})"
        except Exception as ex:  # noqa: BLE001
            sub.value = f"HTML 저장 실패: {str(ex)[:120]}"
        _safe_update()

    def _make_pdf(nos, answers: bool):
        """고른 강의 문항을 PDF 로 — 몇 초 걸리므로 워커 스레드에서 만든다."""
        course = _real_bank().get("course")
        sub.value = f"PDF 만드는 중… ({qpdf.lectures_label(nos)})"
        _safe_update()

        def work():
            try:
                p = qpdf.make_quiz_pdf(banks, course, nos, quiz_dir,
                                       answers=answers)
            except Exception as ex:  # noqa: BLE001 - 화면에 이유를 남긴다
                sub.value = f"PDF 저장 실패: {str(ex)[:120]}"
                _safe_update()
                return
            _open_file(p, f"PDF 저장: {p.name} ({p.parent})")

        threading.Thread(target=work, daemon=True).start()

    def on_pdf(_):
        """어느 강을 PDF 로 뽑을지 고르게 한다 — 지금 모아 보던 강은 미리 체크."""
        course = _real_bank().get("course")
        nums = ql.lecture_numbers(banks, course)
        if not nums:
            sub.value = "강이 매겨진 문항이 없어 PDF 로 뽑을 수 없습니다."
            _safe_update()
            return
        names = ql.catalog(banks, course)
        boxes = [ft.Checkbox(
            label=ql.lecture_label(n) + (f" · {ql.lecture_name(names, n)}"
                                         if ql.lecture_name(names, n) else ""),
            value=(n == st["lec"]), data=n) for n in nums]
        with_ans = ft.Checkbox(label="정답과 해설을 맨 뒤에 붙이기", value=True)
        note = ft.Text("", size=12, color=ROSE)

        def _all(on):
            def _h(_e=None):
                for b in boxes:
                    b.value = on
                _safe_update()
            return _h

        def _go(_e=None):
            nos = [b.data for b in boxes if b.value]
            if not nos:
                note.value = "강을 하나 이상 골라 주세요."
                _safe_update()
                return
            _close_dialog()
            _make_pdf(nos, bool(with_ans.value))

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"🖨 PDF로 출력 — {course or '과목'}"),
            content=ft.Column(
                [ft.Row([ft.TextButton("모두 고르기", on_click=_all(True)),
                         ft.TextButton("모두 풀기", on_click=_all(False))]),
                 ft.Column(boxes, spacing=0, scroll=ft.ScrollMode.AUTO,
                           height=min(360, 40 * len(boxes))),
                 ft.Divider(height=9),
                 with_ans, note],
                tight=True, spacing=6, width=420),
            actions=[ft.TextButton("취소", on_click=lambda _e: _close_dialog()),
                     ft.FilledButton("PDF 만들기", icon=ft.Icons.PICTURE_AS_PDF,
                                     on_click=_go)],
            actions_alignment=ft.MainAxisAlignment.END)
        if page is not None:
            try:
                page.show_dialog(dlg)
            except Exception:  # noqa: BLE001
                pass

    picker.options = [ft.DropdownOption(key=str(i), text=bank_title(b))
                      for i, b in enumerate(banks)]
    # ⚠️ Flet 0.85 의 Dropdown 은 on_change 가 아니라 **on_select** 다.
    # (없는 속성에 붙이면 조용히 무시되어 강의를 바꿔도 문제가 안 바뀐다)
    picker.on_select = on_pick
    lec_pick.on_select = on_lecture

    def on_mode(mode: str):
        def _h(_=None):
            st["mode"] = mode
            st["answers"].clear()
            st["revealed"].clear()
            _reorder()
            for m, b in mode_btns.items():      # 고른 것만 채운 버튼으로
                b.style = ft.ButtonStyle(
                    bgcolor=MINT if m == mode else None,
                    color="#ffffff" if m == mode else None)
            _render_cards()
            _refresh_progress()
        return _h

    # 반복 학습의 핵심 — '오답만' 을 눌러 틀린 것만 다시 푼다.
    mode_btns = {
        "all": ft.OutlinedButton("전체", tooltip="시험지(원래) 순서대로"),
        "wrong": ft.OutlinedButton("오답만", tooltip="아직 못 맞힌 문항만"),
        "new": ft.OutlinedButton("안 푼 것만",
                                 tooltip="아직 한 번도 풀지 않은 문항만"),
        "due": ft.OutlinedButton("복습할 것",
                                 tooltip="안 푼 것 · 틀린 것 · 다시 볼 때가 된 것"),
    }
    for m, b in mode_btns.items():
        b.on_click = on_mode(m)
    mode_btns["all"].style = ft.ButtonStyle(bgcolor=MINT, color="#ffffff")

    tools = ft.Row(
        [
            *mode_btns.values(),
            ft.Container(width=8),
            ft.OutlinedButton("현재 강 초기화", icon=ft.Icons.RESTART_ALT,
                              on_click=on_reset_lec),
            ft.OutlinedButton("전체 초기화", icon=ft.Icons.REFRESH,
                              on_click=on_reset_all),
            ft.TextButton("새로고침", icon=ft.Icons.REFRESH,
                          tooltip="퀴즈 폴더를 다시 읽습니다"
                                  "(명령줄로 담은 기출도 바로 보입니다)",
                          on_click=on_refresh),
            ft.TextButton("HTML로 저장", icon=ft.Icons.SAVE_ALT,
                          on_click=on_save_html),
            ft.TextButton("PDF로 출력", icon=ft.Icons.PICTURE_AS_PDF,
                          tooltip="고른 강의 문항을 인쇄용 PDF 로 만듭니다"
                                  "(정답·해설은 맨 뒤에)",
                          on_click=on_pdf),
            ft.TextButton("기출 더 가져오기", icon=ft.Icons.CLOUD_DOWNLOAD,
                          tooltip="지금 고른 과목의 자료실에서 아직 안 담은 "
                                  "회차를 찾아 담습니다",
                          on_click=on_import),
        ],
        spacing=10, wrap=True,
    )

    unfold_btn = ft.TextButton("메뉴 접기", icon=ft.Icons.EXPAND_LESS,
                               tooltip="위쪽 메뉴를 접고 문제만 크게 봅니다",
                               style=ft.ButtonStyle(color=MUTE))
    head = ft.Column(
        [ft.Row([title, ft.Container(expand=True), unfold_btn],
                vertical_alignment=ft.CrossAxisAlignment.CENTER),
         sub,
         ft.Row([picker, lec_pick,
                 ft.Column([ft.Text("푼 문제", size=11, color=MUTE), prog],
                           spacing=0)],
                vertical_alignment=ft.CrossAxisAlignment.END, spacing=14,
                wrap=True),
         tools, src_row],
        spacing=10, tight=True)
    slim = ft.Row([ft.Text("강의 퀴즈", size=14, weight=ft.FontWeight.BOLD),
                   slim_title, slim_prog, fold_btn],
                  spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def _show_fold():
        head.visible = not st["fold"]
        slim.visible = st["fold"]

    def _toggle_fold(_e=None):
        """막대·머리의 단추 — 메뉴를 접거나 펼친다."""
        st["fold"] = not st["fold"]
        _show_fold()
        _safe_update()

    fold_btn.on_click = _toggle_fold
    unfold_btn.on_click = _toggle_fold
    st["fold_auto"] = st["fold"]
    _show_fold()

    _load_bank(st["idx"])
    def _on_resize(e=None):
        """창 크기가 기준을 넘나들 때만 다시 그린다(리사이즈마다 통째로 X).

        창을 줄이면 오른쪽 판이 문제를 밀어내므로 카드 안으로 되돌려야 하고,
        위쪽 메뉴는 접어 문제 자리를 내준다. 사람이 단추로 펼쳐 둔 것은 창이
        기준을 넘나들 때까지 그대로 둔다.
        """
        w = getattr(e, "width", None) or getattr(page, "width", None)
        h = getattr(e, "height", None) or getattr(page, "height", None)
        now = side_chat(w)
        if now != st["wide"]:
            st["wide"] = now
            _render_cards()
        fold = fold_head(w, h)
        if fold != st["fold_auto"]:
            st["fold_auto"] = st["fold"] = fold
            _show_fold()
            _safe_update()

    if page is not None:
        try:
            page.on_resize = _on_resize
        except Exception:  # noqa: BLE001 - 창 크기를 못 봐도 화면은 돈다
            pass

    return ft.Column(
        [
            head, slim, bar, ft.Divider(height=1),
            ft.Row([ft.Stack([cards, import_log], expand=True), chat_panel],
                   spacing=14, expand=True,
                   vertical_alignment=ft.CrossAxisAlignment.STRETCH),
        ],
        spacing=10, expand=True,
    )
