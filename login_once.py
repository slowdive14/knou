"""학교 로그인을 브라우저 창에서 한 번 직접 하기 — 새 로그인 방식의 추가 인증용.

    python login_once.py

새 로그인(학생 → 아이디)은 처음 한 번 추가 인증(인증번호 등)을 묻는다. 앱은
그 단계를 대신할 수 없으니, 이 창에서 사람이 끝내고 '이 브라우저 기억'을 고르면
그 표시(쿠키)가 앱의 브라우저 프로필에 남아 다음부터 자동 로그인이 그대로 된다.

아이디·비밀번호는 설정 값으로 미리 넣어 둔다(로그 어디에도 남기지 않는다). 그다음은
창에서 직접 한다. '나의 학습' 이 열리면 성공으로 보고 창을 닫는다(최대 10분).
"""
from __future__ import annotations

import sys
import time

WAIT_SEC = 600


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    from playwright.sync_api import sync_playwright

    import auth
    from config import load_config
    from recon import launch_context

    cfg = load_config()
    with sync_playwright() as p:
        try:
            ctx = launch_context(p, mode="visible")
        except Exception:  # noqa: BLE001 - 앱이 같은 프로필을 쓰는 중
            print("■ 브라우저를 열지 못했습니다 — 앱에서 다른 실행이 돌고 있으면 끝난 뒤 다시 해 주세요.")
            return 1
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            auth.drop_session_cookies(ctx)
            page.goto(auth.LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
            try:
                way = auth.submit_login(page, cfg)
                print(f"아이디·비밀번호를 넣었습니다({way.name}).")
            except Exception as e:  # noqa: BLE001 - 칸을 못 찾으면 사람이 직접
                print(f"아이디·비밀번호 칸을 찾지 못했습니다 — 창에서 직접 입력해 주세요. ({e})")
            print("창에서 추가 인증을 마치고, '이 브라우저 기억'(브라우저 등록)이 나오면 골라 주세요.")
            print(f"'나의 학습' 이 열리면 끝납니다(최대 {WAIT_SEC // 60}분 기다립니다).")
            end = time.time() + WAIT_SEC
            while time.time() < end:
                time.sleep(2)
                try:
                    if auth.on_my_study(page.url) and auth.is_logged_in(page.content(), page.url):
                        print("✅ 로그인했습니다. 다음부터는 자동 로그인이 추가 인증 없이 됩니다.")
                        time.sleep(2)
                        return 0
                except Exception:  # noqa: BLE001 - 페이지가 바뀌는 중
                    continue
            print("■ 시간이 지나도 '나의 학습' 이 열리지 않았습니다. 다시 실행해 주세요.")
            return 1
        finally:
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    raise SystemExit(main())
