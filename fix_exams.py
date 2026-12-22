"""기출 규칙 검사 → 의심 문항 다시 읽기 → 안 되면 원본 그림으로.

exam_lint 로 규칙에 어긋난 문항을 찾고, exam_regrade 로 그 문항만 잘라 두 번
읽어 바로잡는다. 두 번이 다르면 글을 믿지 않고 원본 시험지 그림으로 풀게 한다.
고치기 전에 은행과 풀이 기록을 백업한다(퀴즈/_백업/규칙검사-날짜/).

기출을 새로 담을 때(build_exam_bank)와 바로잡을 때(verify_exams --fix)도 이
과정을 거친다 — 의심 문항이 그대로 퀴즈에 나가지 않게.

실행:
    .venv/Scripts/python.exe fix_exams.py --dry            # 검사만
    .venv/Scripts/python.exe fix_exams.py                  # 모든 기출
    .venv/Scripts/python.exe fix_exams.py --course C프로그래밍 --year 2019
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

import exam_lint as lint
import exam_regrade as rg
import fetch_exam_figures as fx
import quiz_progress as qp

BACKUP_DIR = "_백업"


def _log(m):
    print(m, flush=True)


def targets(bank, retry: bool = False) -> dict:
    """다시 읽을 문항 {qid: 문제들} — 번호 문제만 있는 것은 뺀다.

    이미 원본 그림으로 내기로 한 문항은 retry 가 아니면 다시 읽지 않는다
    (두 번 읽어도 갈렸던 문항이다 — 돌릴 때마다 AI 를 부르지 않게).
    """
    image = {str(q.get("qid")) for q in bank.get("questions") or []
             if str(q.get(rg.TRUST_FIELD) or "") == "image"
             and q.get(rg.SHEET_FIELD)}
    return {qid: probs for qid, probs in lint.check_bank(bank).items()
            if any(kind not in rg.NOT_REGRADE for kind, _w in probs)
            and (retry or qid not in image)}


def drop_records(prog: dict, bank, before: dict, after_qs) -> int:
    """내용이 바뀐 문항의 풀이 기록을 지운다 → 지운 개수(다른 문제를 푼 기록이다)."""
    n = 0
    for q in after_qs:
        old = before.get(str(q.get("qid")))
        if old is not None and rg.signature(old) != rg.signature(q):
            if prog.pop(qp.record_key(bank, q.get("qid")), None) is not None:
                n += 1
    return n


def repair_bank(client, path: Path, bank: dict, pdf, quiz_dir: Path,
                prog: dict, backup_dir=None, on_event=None,
                retry: bool = False) -> dict:
    """은행 하나를 검사하고 의심 문항을 바로잡아 저장한다 → regrade 결과.

    backup_dir 를 주면 고치기 전에 은행 파일을 그곳에 떠 둔다.
    """
    log = on_event or _log
    found = targets(bank, retry)
    if not found:
        return {"fixed": [], "image": [], "skipped": []}
    if backup_dir is not None:
        Path(backup_dir).mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, Path(backup_dir) / Path(path).name)
    before = {str(q.get("qid")): dict(q) for q in bank.get("questions") or []}
    res = rg.regrade_bank(client, bank, pdf, quiz_dir, only=set(found),
                          on_event=log)
    dropped = drop_records(prog, bank, before, bank.get("questions") or [])
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_text(json.dumps(bank, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(path)
    res["dropped"] = dropped
    return res


def crop_missing(course=None, year=None, redo=False) -> int:
    """원본 그림이 없는 기출 문항을 모두 시험지에서 잘라 붙인다.

    학습 데스크는 기출을 원본 시험지 조각으로 낸다(옮겨 적은 글은 검색·해설용).
    글과 정답은 건드리지 않고 sheet_image 만 채운다. 문항 자리는 문항자리.json
    캐시를 쓰고, 처음 보는 쪽만 AI 에게 묻는다.
    """
    import quiz_intro as qi
    from config import load_config
    from quiz_page import default_quiz_paths
    cfg = load_config()
    quiz_dir = Path(default_quiz_paths(cfg)[0])
    work = Path(cfg.downloads_dir) / "_기출"
    client = fx.gemini_client()
    if client is None:
        _log("■ Gemini 키를 읽지 못했습니다.")
        return 1
    backup = quiz_dir / BACKUP_DIR / datetime.now().strftime(
        "원본붙이기-%Y%m%d-%H%M%S")
    backup.mkdir(parents=True, exist_ok=True)
    pdfs: dict = {}
    total = {"cut": 0, "miss": 0}
    for p, d in fx.exam_banks(quiz_dir, course):
        if lint.is_variant(d) or (year and fx.bank_key(d)[0] != year):
            continue
        todo = [q for q in d.get("questions") or []
                if redo or not q.get(rg.SHEET_FIELD)]
        if not todo:
            continue
        c = str(d.get("course") or "")
        if c not in pdfs:
            pdfs[c] = fx.usable_pdfs(work, c, client, _log)
        got = pdfs[c].get(fx.bank_key(d))
        if got is None:
            _log(f"■ {c} {d.get('name')} — 시험지 PDF 가 없어 건너뜁니다")
            total["miss"] += len(todo)
            continue
        _log(f"■ {c} {d.get('name')} — 원본 그림이 없는 {len(todo)}문항")
        shutil.copy2(p, backup / p.name)
        pages = rg.question_boxes(client, got[0], _log,
                                  nos=[lint.q_no(q) for q in d.get("questions") or []])
        cut = 0
        for q in todo:
            png, _where = rg.crop_question(got[0], pages, lint.q_no(q))
            if not png:
                total["miss"] += 1
                continue
            name = qi.image_name(d.get("course"), d.get("seq"),
                                 f"{q.get('qid')}_원본")
            qi.save_image(quiz_dir, name, png)
            q[rg.SHEET_FIELD] = name
            cut += 1
        total["cut"] += cut
        _log(f"   {cut}문항에 원본 그림을 붙였습니다")
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(p)
    _log(f"\n■ 원본 그림을 붙인 문항 {total['cut']}개 · 자리를 못 찾은 문항 {total['miss']}개")
    _log(f"   되돌리려면: {backup}")
    return 0


def recrop_all(course=None, year=None) -> int:
    """잘라 둔 원본 그림을 새 자르기 규칙으로 다시 만들고, 원본 그림으로 내던
    문항은 다시 두 번 읽어 본다(지문이 빠진 채 읽어 갈렸을 수 있다)."""
    import quiz_intro as qi
    from config import load_config
    from quiz_page import default_quiz_paths
    cfg = load_config()
    quiz_dir = Path(default_quiz_paths(cfg)[0])
    work = Path(cfg.downloads_dir) / "_기출"
    client = fx.gemini_client()
    if client is None:
        _log("■ Gemini 키를 읽지 못했습니다.")
        return 1
    prog_path = qp.progress_path(quiz_dir)
    prog = qp.load(prog_path)
    backup = quiz_dir / BACKUP_DIR / datetime.now().strftime(
        "다시자르기-%Y%m%d-%H%M%S")
    backup.mkdir(parents=True, exist_ok=True)
    pdfs: dict = {}
    done = {"recut": 0, "fixed": 0, "image": 0}
    for p, d in fx.exam_banks(quiz_dir, course):
        if lint.is_variant(d) or (year and fx.bank_key(d)[0] != year):
            continue
        have = [q for q in d.get("questions") or [] if q.get(rg.SHEET_FIELD)]
        if not have:
            continue
        c = str(d.get("course") or "")
        if c not in pdfs:
            pdfs[c] = fx.usable_pdfs(work, c, client, _log)
        got = pdfs[c].get(fx.bank_key(d))
        if got is None:
            continue
        _log(f"■ {c} {d.get('name')}")
        shutil.copy2(p, backup / p.name)
        pages = rg.question_boxes(client, got[0], _log)
        for q in have:
            png, _where = rg.crop_question(got[0], pages, lint.q_no(q))
            if png:
                qi.save_image(quiz_dir, q[rg.SHEET_FIELD], png)
                done["recut"] += 1
        image = {str(q.get("qid")) for q in have
                 if str(q.get(rg.TRUST_FIELD) or "") == "image"}
        if image:
            before = {str(q.get("qid")): dict(q) for q in d["questions"]}
            res = rg.regrade_bank(client, d, got[0], quiz_dir, only=image,
                                  on_event=_log)
            drop_records(prog, d, before, d["questions"])
            done["fixed"] += len(res["fixed"])
            done["image"] += len(res["image"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(p)
    qp.save(prog_path, prog)
    _log(f"\n■ 다시 자른 그림 {done['recut']} · 다시 읽어 고침 {done['fixed']}"
         f" · 그대로 원본 그림 {done['image']}")
    _log(f"   되돌리려면: {backup}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="기출 규칙 검사와 의심 문항 바로잡기")
    ap.add_argument("--course", help="이 과목만")
    ap.add_argument("--year", type=int, help="이 학년도만")
    ap.add_argument("--dry", action="store_true", help="검사만 하고 고치지 않는다")
    ap.add_argument("--retry", action="store_true",
                    help="원본 그림으로 내기로 한 문항도 다시 읽어 본다")
    ap.add_argument("--crop-all", action="store_true",
                    help="원본 그림이 없는 기출 문항을 모두 잘라 붙인다(학습 데스크용)")
    ap.add_argument("--redo", action="store_true",
                    help="--crop-all 과 함께: 이미 있는 원본 그림도 다시 자른다(AI 다시 읽기 없음)")
    ap.add_argument("--recrop", action="store_true",
                    help="잘라 둔 원본 그림을 모두 다시 자르고, 원본 그림으로 "
                         "내던 문항은 다시 두 번 읽어 본다")
    a = ap.parse_args(argv)
    if a.crop_all:
        return crop_missing(a.course, a.year, redo=a.redo)
    if a.recrop:
        return recrop_all(a.course, a.year)

    from config import load_config
    from quiz_page import default_quiz_paths
    cfg = load_config()
    quiz_dir = Path(default_quiz_paths(cfg)[0])
    work = Path(cfg.downloads_dir) / "_기출"

    banks = [(p, d) for p, d in fx.exam_banks(quiz_dir, a.course)
             if not lint.is_variant(d)
             and (not a.year or fx.bank_key(d)[0] == a.year)]
    plan = [(p, d, targets(d, a.retry)) for p, d in banks]
    plan = [x for x in plan if x[2]]
    if not plan:
        _log("■ 규칙에 어긋난 기출 문항이 없습니다.")
        return 0
    for p, d, found in plan:
        _log(f"■ {d.get('course')} {d.get('name')} — 의심 문항 {len(found)}개")
        for qid, probs in found.items():
            _log(f"   {qid}: " + " / ".join(w for _k, w in probs))
    if a.dry:
        _log("\n(검사만 했습니다 — 바로잡으려면 --dry 를 빼세요)")
        return 0

    client = fx.gemini_client()
    if client is None:
        _log("■ Gemini 키를 읽지 못했습니다 — 설정을 확인해 주세요.")
        return 1
    prog_path = qp.progress_path(quiz_dir)
    prog = qp.load(prog_path)
    backup = quiz_dir / BACKUP_DIR / datetime.now().strftime(
        "규칙검사-%Y%m%d-%H%M%S")
    backup.mkdir(parents=True, exist_ok=True)
    if prog_path.exists():
        shutil.copy2(prog_path, backup / prog_path.name)
    pdfs: dict = {}
    total = {"fixed": 0, "image": 0, "skipped": 0, "dropped": 0}
    for p, d, _found in plan:
        course = str(d.get("course") or "")
        if course not in pdfs:
            pdfs[course] = fx.usable_pdfs(work, course, client, _log)
        got = pdfs[course].get(fx.bank_key(d))
        if got is None:
            _log(f"\n■ {course} {d.get('name')} — 맞는 시험지가 없어 건너뜁니다")
            continue
        _log(f"\n■ {course} {d.get('name')} — {got[0].name}")
        res = repair_bank(client, p, d, got[0], quiz_dir, prog, backup, _log,
                          a.retry)
        for k in total:
            total[k] += len(res.get(k) or []) if k != "dropped" else \
                res.get("dropped", 0)
    qp.save(prog_path, prog)
    _log(f"\n■ 바로잡음 {total['fixed']} · 원본 그림으로 {total['image']}"
         f" · 자리를 못 찾음 {total['skipped']}"
         f" · 지운 풀이 기록 {total['dropped']}")
    _log(f"   되돌리려면: {backup}")
    left = sum(len(targets(json.loads(Path(p).read_text(encoding='utf-8'))))
               for p, _d, _f in plan)
    _log(f"   남은 의심 문항(원본 그림으로 내는 것 포함): {left}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
