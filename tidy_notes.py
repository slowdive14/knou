"""이미 만든 예습노트를 옵시디언 서식으로 바꾼다 — 새 노트는 저장할 때 바뀐다.

    python tidy_notes.py --course 자료구조          # 바꾸기(먼저 백업)
    python tidy_notes.py --course 자료구조 --dry    # 바뀔 노트만 보기

바꾸는 것(note_format.to_obsidian): 칸 이름 → 콜아웃 상자, 굵게·기울임 걷기,
표 앞뒤 빈 줄, '교재 p.N' → 강의록 PDF 그 쪽을 여는 링크. 강의록은
downloads/ 에서 노트 폴더의 _강의록/ 으로 복사한다(그 과목 것만).

바꾸기 전에 원본을 backups/노트서식-날짜/ 에 둔다(볼트 밖 — 볼트 안에 두면
옵시디언 검색에 같은 노트가 둘씩 걸린다). 두 번 돌려도 그대로다.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

from download import build_filename
from note_format import to_obsidian
from study_notes import note_files
from summarize import copy_lecture_pdf

BACKUP_PREFIX = "노트서식-"


def tidy_text(raw: str, pdf_name: str = "") -> str:
    """노트 글 → 옵시디언 서식. 줄바꿈 모양(CRLF/LF)은 원래대로."""
    crlf = "\r\n" in raw
    out = to_obsidian(raw.replace("\r\n", "\n"), pdf_name)
    return out.replace("\n", "\r\n") if crlf else out


def tidy_course(notes_dir, downloads_dir, course: str, backup_root,
                dry: bool = False, on_event=print) -> dict:
    """그 과목 노트를 바꾼다 → {"changed": [경로], "pdfs": [파일명], "backup": 경로|None}."""
    notes_dir = Path(notes_dir)
    plans = []
    for lec, path in note_files(notes_dir, course):
        raw = path.read_bytes().decode("utf-8")
        pdf = Path(downloads_dir) / build_filename(course, lec, "pdf")
        pdf_name = pdf.name if pdf.is_file() else ""
        new = tidy_text(raw, pdf_name)
        if new != raw:
            plans.append((lec, path, raw, pdf))
    res = {"changed": [p for _l, p, _r, _f in plans], "pdfs": [], "backup": None}
    if dry or not plans:
        for _lec, path, _raw, pdf in plans:
            on_event(f"  바뀔 노트: {path.name}"
                     + ("" if pdf.is_file() else "  (강의록 PDF 없음 — 쪽 링크 없이)"))
        on_event(f"■ {course}: 바뀔 노트 {len(plans)}편" + (" (미리 보기)" if dry else ""))
        return res
    backup = Path(backup_root) / f"{BACKUP_PREFIX}{datetime.now():%Y%m%d-%H%M%S}"
    backup.mkdir(parents=True, exist_ok=True)
    for _lec, path, _raw, _pdf in plans:
        shutil.copy2(path, backup / path.name)
    res["backup"] = backup
    for _lec, path, raw, pdf in plans:
        pdf_name = copy_lecture_pdf(pdf, notes_dir)
        if pdf_name and pdf_name not in res["pdfs"]:
            res["pdfs"].append(pdf_name)
        path.write_bytes(tidy_text(raw, pdf_name).encode("utf-8"))
        on_event(f"  바꿈: {path.name}")
    on_event(f"■ {course}: 노트 {len(plans)}편을 바꿨습니다 · 강의록 {len(res['pdfs'])}개 복사 · "
             f"원본 백업 {backup}")
    return res


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="예습노트를 옵시디언 서식으로 바꾸기")
    ap.add_argument("--course", required=True)
    ap.add_argument("--dry", action="store_true", help="바뀔 노트만 보여 준다")
    a = ap.parse_args(argv)
    from config import load_config
    cfg = load_config()
    tidy_course(cfg.summary_dir, cfg.downloads_dir, a.course,
                cfg.base_dir / "backups", dry=a.dry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
