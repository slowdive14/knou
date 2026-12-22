"use strict";
/* 학습 데스크 — 개념 · 연습 · 세트 · 복습 · 기록
   데이터: window.DESK (data.js), 기록: /api/events (서버) 또는 localStorage */

const D = window.DESK || { course: "", lectures: [], questions: [] };
const CIRCLED = ["①", "②", "③", "④"];
const LEVEL_NAME = ["모름", "헷갈림", "앎"];
const DAY = 86400000;
const INTERVALS = [0, 1, 3, 7, 14, 30];      // 연속으로 '앎' 이 된 횟수 → 다음 복습까지 일수
const STORE_KEY = "desk-events:" + D.course;
const UI_KEY = "desk-ui:" + D.course;

const $ = (sel, root = document) => root.querySelector(sel);
function el(tag, attrs, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "html") n.innerHTML = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    n.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return n;
}
/* 빈 칸(null·undefined·false)은 건너뛰고 붙인다 — Node.append(null) 은
   'null' 이라는 글자를 붙인다(실습 카드에 'nullnullnullnull' 이 떴다) */
function put(parent, ...kids) {
  for (const k of kids.flat()) if (k != null && k !== false) parent.append(k);
  return parent;
}
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
/* 노트의 굵게·코드·목록·표·수식을 살린다.
   수식은 KaTeX(katex/ — 데스크와 함께 복사, 인터넷 없이)로 그린다. $$…$$ 는 가운데 줄로,
   $…$ 는 글 사이에. KaTeX 를 못 불러오면 기호만 바꿔 글로 보인다. */
const HOLD = [];
const hold = h => `\u0000${HOLD.push(h) - 1}\u0000`;
const unhold = s => s.replace(/\u0000(\d+)\u0000/g, (_m, i) => HOLD[+i]);
const unesc = s => s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");
const TEX = { "\\to": "→", "\\rightarrow": "→", "\\leftarrow": "←", "\\le": "≤", "\\leq": "≤", "\\ge": "≥", "\\geq": "≥",
  "\\neq": "≠", "\\ne": "≠", "\\times": "×", "\\cdot": "·", "\\lceil": "⌈", "\\rceil": "⌉", "\\log": "log", "\\infty": "∞",
  "\\Theta": "Θ", "\\Omega": "Ω", "\\mu": "μ", "\\dots": "…", "\\quad": " " };
function texPlain(body) {
  return body.replace(/\\text\{([^}]*)\}/g, "$1").replace(/\\[a-zA-Z]+/g, w => TEX[w] ?? w.slice(1)).replace(/[{}]/g, "").trim();
}
/* body 는 esc 된 글 — KaTeX 에는 원래 글자로 넘긴다 */
function mathHTML(body, display) {
  const src = unesc(body).trim();
  if (window.katex) {
    try { return katex.renderToString(src, { displayMode: display, throwOnError: false, strict: "ignore", output: "htmlAndMathml" }); }
    catch (e) { /* 아래로 */ }
  }
  return esc(texPlain(src));
}
function tex(s) {
  return s.replace(/(?<![\\$])\$([^$\n]+?)\$(?!\$)/g, (_m, body) => hold(mathHTML(body, false)));
}
function inline(s) {
  // 코드 안의 $ 는 수식이 아니다 — 코드를 먼저 떼어 둔다
  s = String(s ?? "").replace(/`([^`]+)`/g, (_m, c) => hold("<code>" + c + "</code>"));
  return unhold(tex(s).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/==([^=]+)==/g, "<mark>$1</mark>"));
}
const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_SEP = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/;
const cells = row => row.trim().replace(/^\|/, "").replace(/\|$/, "").split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, "|"));
function md(text) {
  // 여러 줄에 걸친 $$…$$ 를 먼저 떼어 둔다
  let src = esc(text).replace(/\$\$([\s\S]+?)\$\$/g, (_m, body) => "\n" + hold(`<div class="math-d">${mathHTML(body, true)}</div>`) + "\n");
  const lines = src.split("\n");
  let html = "", inList = false;
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    if (TABLE_ROW.test(raw) && i + 1 < lines.length && TABLE_SEP.test(lines[i + 1])) {
      if (inList) { html += "</ul>"; inList = false; }
      const head = cells(raw);
      let t = "<table class=\"md\"><thead><tr>" + head.map(c => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>";
      i += 2;
      while (i < lines.length && TABLE_ROW.test(lines[i])) {
        t += "<tr>" + cells(lines[i]).map(c => `<td>${inline(c)}</td>`).join("") + "</tr>";
        i++;
      }
      i--;
      html += t + "</tbody></table>";
      continue;
    }
    const m = raw.match(/^\s*(?:[*\-+]|\d+[.)])\s+(.*)$/);
    if (m) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += "<li>" + inline(m[1]) + "</li>";
      continue;
    }
    if (inList) { html += "</ul>"; inList = false; }
    if (/^\s*\u0000\d+\u0000\s*$/.test(raw)) { html += raw.trim(); continue; }   // 가운데 수식 줄
    html += raw.trim() ? inline(raw) + "<br>" : "<br>";
  }
  if (inList) html += "</ul>";
  return unhold(html.replace(/(<br>)+$/, "").replace(/(<br>){2,}/g, "<br><br>"));
}
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("on");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.remove("on"), 2200);
}
function today() { return new Date().toISOString().slice(0, 10); }
function pct(a, b) { return b ? Math.round(a * 100 / b) + "%" : "–"; }
function shuffle(arr, rnd = Math.random) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

/* ───────── 데이터 색인 ───────── */
const LECS = D.lectures;
const LEC = Object.fromEntries(LECS.map(l => [l.lec, l]));
const CARDS = {};
for (const l of LECS) for (const g of l.groups) for (const c of g.items) CARDS[c.id] = Object.assign(c, { lec: l.lec, practice: g.practice || g.explain, explain: !!g.explain });
const QS = D.questions;
/* off: 지금 강의록에 없는 주제(옛 시험 범위) — 강별 연습·세트에서는 빼고 회차 실전에만 표시를 달아 낸다 */
const ON = QS.filter(q => !q.off);
const Q = Object.fromEntries(QS.map(q => [q.id, q]));
const QS_BY_CARD = {};
for (const q of QS) if (q.concept_id) (QS_BY_CARD[q.concept_id] ||= []).push(q.id);
const isConceptCard = c => !c.practice && c.define;

/* ───────── 기록 ───────── */
const store = { mode: "local", events: [] };
async function loadEvents() {
  try {
    if (location.protocol.startsWith("http")) {
      const r = await fetch("api/events", { cache: "no-store" });
      if (r.ok) { store.mode = "server"; store.events = await r.json(); return; }
    }
  } catch (e) { /* 파일로 연 경우 */ }
  store.mode = "local";
  try { store.events = JSON.parse(localStorage.getItem(STORE_KEY) || "[]"); } catch (e) { store.events = []; }
}
function saveLocal() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(store.events)); } catch (e) { /* 저장 불가 */ }
}
async function addEvents(evs) {
  store.events.push(...evs);
  if (store.mode === "server") {
    try {
      const r = await fetch("api/events", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(evs) });
      if (!r.ok) throw new Error(r.status);
      return;
    } catch (e) {
      store.mode = "local";
      toast("서버에 저장하지 못해 이 브라우저에 저장합니다");
      paintSaveMode();
    }
  }
  saveLocal();
}
function paintSaveMode() {
  const s = $("#save-mode");
  if (store.mode === "server") { s.textContent = "기록: 볼트에 저장 (풀이기록.md)"; s.className = "save"; s.title = "볼트의 학습데스크/" + D.course + "/풀이기록.md — 풀 때마다 고쳐 씁니다"; }
  else { s.textContent = "기록: 이 브라우저에만 저장"; s.className = "save local"; s.title = "study_desk.py open 으로 열면 볼트에 저장됩니다"; }
}
function attempts() { return store.events.filter(e => e.t === "attempt"); }
function lastAttempt(qid) {
  let last = null;
  for (const e of store.events) if (e.t === "attempt" && e.qid === qid) last = e;
  return last;
}
function attemptCount(qid) { return store.events.filter(e => e.t === "attempt" && e.qid === qid).length; }
/* 복수 정답(정답표에 ③④ 처럼 둘)은 어느 것을 골라도 맞다 */
const isRight = (q, n) => (q.answers || [q.answer]).includes(n);
const answerMark = q => (q.answers || [q.answer]).map(n => CIRCLED[n - 1]).join("·");
async function recordAttempt(q, chosen, unsure, extra = {}) {
  const ev = {
    t: "attempt", qid: q.id, lec: q.lec, src: q.src, kind: q.kind, concept: q.concept_id || "",
    chosen, answer: q.answer, correct: isRight(q, chosen), unsure: !!unsure,
    round: extra.round || "연습", num: extra.num || 0, date: today(), at: Date.now(),
  };
  await addEvents([ev]);
  return ev;
}

/* ───────── 정답 고치기 ───────── */
/* AI 가 정한 답(AI 풀이 답·AI 문제)은 틀릴 수 있다. 직접 고친 답은 'fix' 기록으로 남기고
   데스크를 열 때마다 그 답으로 풀이 기록을 다시 채점한다. 퀴즈 은행 문항이면 서버가 은행
   파일도 고친다(앱 퀴즈 화면·PDF 도 같은 답). 학교 정답은 고칠 수 없다 — 나중에 학교
   정답이 들어온 문항은 예전에 고친 기록이 있어도 학교 정답을 따른다. */
const canFix = q => !!q && (q.src === "AI 문제" || /^(AI 풀이|직접 고친)/.test(q.verified || ""));
function applyFixes() {
  const fixes = {};
  for (const e of store.events) {
    const q = Q[e.qid];
    if (e.t === "fix" && canFix(q) && e.answer >= 1 && e.answer <= q.options.length) fixes[e.qid] = e.answer;
  }
  for (const [qid, ans] of Object.entries(fixes)) { Q[qid].answer = ans; Q[qid].verified = "직접 고친 답"; }
  for (const e of store.events) {
    if (e.t === "attempt" && fixes[e.qid] != null) { e.answer = fixes[e.qid]; e.correct = e.chosen === e.answer; }
  }
  // 이미 채점한 세트 결과도 새 정답으로
  for (const part of (currentSet && currentSet.parts) || []) {
    part.items.forEach((it, i) => {
      const q = Q[it.qid];
      if (fixes[it.qid] == null) return;
      it.answer = it.perm.indexOf(q.answer - 1) + 1;
      if (part.result) part.result[i].correct = part.result[i].chosen === it.answer;
    });
  }
}
async function fixAnswer(q, n) {
  if (!canFix(q) || n === q.answer) return false;
  const from = CIRCLED[q.answer - 1] || "없음";
  if (!confirm(`정답을 ${from} → ${CIRCLED[n - 1]} 로 고칠까요?\n이 문항을 푼 기록도 새 정답으로 다시 채점합니다.`)) return false;
  await addEvents([{ t: "fix", qid: q.id, answer: n, prev: q.answer, date: today(), at: Date.now() }]);
  applyFixes();
  toast(`정답을 ${CIRCLED[n - 1]} 로 고쳤습니다`);
  return true;
}
function fixBox(q) {
  if (!canFix(q)) return null;
  const mine = q.verified === "직접 고친 답";
  const row = el("div", { class: "row" });
  q.options.forEach((_, i) => row.append(el("button", {
    class: i + 1 === q.answer ? "current" : "", disabled: i + 1 === q.answer,
    title: i + 1 === q.answer ? "지금 정답" : `${CIRCLED[i]} 을 정답으로`,
    onclick: async () => { if (await fixAnswer(q, i + 1)) render(); },
  }, CIRCLED[i])));
  return el("div", { class: "fix-box no-print" },
    el("b", {}, mine ? "직접 고친 답입니다" : "정답 고치기"),
    el("p", { class: "muted" }, mine ? "다시 고치려면 맞는 번호를 누르세요." : "AI 가 정한 답이 틀렸다면 맞는 번호를 누르세요."),
    row);
}

/* ───────── 개념 숙달 ───────── */
function cardHistory(id) {
  const out = [];
  for (const e of store.events) {
    if (e.t === "mark" && e.card === id) out.push({ at: e.at, level: e.level });
    else if (e.t === "attempt" && e.concept === id) out.push({ at: e.at, level: !e.correct ? 0 : e.unsure ? 1 : 2 });
  }
  return out.sort((a, b) => a.at - b.at);
}
function cardState(id) {
  const h = cardHistory(id);
  if (!h.length) return { level: null, due: null };
  const last = h[h.length - 1];
  let streak = 0;
  for (let i = h.length - 1; i >= 0 && h[i].level === 2; i--) streak++;
  const days = last.level === 0 ? 0 : last.level === 1 ? 1 : INTERVALS[Math.min(streak, INTERVALS.length - 1)];
  return { level: last.level, due: last.at + days * DAY };
}
async function markCard(id, level) {
  await addEvents([{ t: "mark", card: id, level, at: Date.now(), date: today() }]);
}
function lectureMeter(lec) {
  const ids = Object.values(CARDS).filter(c => c.lec === lec && isConceptCard(c)).map(c => c.id);
  const n = { 0: 0, 1: 0, 2: 0, none: 0 };
  for (const id of ids) { const s = cardState(id).level; n[s == null ? "none" : s]++; }
  const total = ids.length || 1;
  return el("div", { class: "meter", title: `앎 ${n[2]} · 헷갈림 ${n[1]} · 모름 ${n[0]} · 안 봄 ${n.none}` },
    el("i", { class: "k2", style: `width:${n[2] * 100 / total}%` }),
    el("i", { class: "k1", style: `width:${n[1] * 100 / total}%` }),
    el("i", { class: "k0", style: `width:${n[0] * 100 / total}%` }));
}

/* ───────── 코드와 실행 결과 ─────────
   데스크를 만들 때 코드를 실제로 돌려(같은 강 앞 칸을 이어서) 결과와 그림을 담아 둔다. */
function codeBlock(block, { label = "실행 결과 보기" } = {}) {
  const b = typeof block === "string" ? { src: block } : (block || {});
  const wrap = el("div", { class: "runbox" }, el("pre", {}, el("code", {}, b.src || "")));
  const row = el("div", { class: "row no-print run-btns" });
  const panes = [];
  const toggle = (btn, pane, openLabel, closeLabel) => {
    btn.addEventListener("click", () => {
      pane.hidden = !pane.hidden;
      btn.textContent = pane.hidden ? openLabel : closeLabel;
    });
  };
  if (b.ok) {
    const out = el("div", { class: "run-out", hidden: true });
    if ((b.out || "").trim()) out.append(el("pre", { class: "out" }, b.out.replace(/\s+$/, "")));
    for (const f of b.figs || []) out.append(el("img", { class: "run-fig", src: "img/" + f, alt: "실행 결과 그림", loading: "lazy" }));
    if (!out.childNodes.length) out.append(el("p", { class: "muted" }, "(출력 없음 — 변수만 만드는 코드입니다)"));
    const btn = el("button", {}, label);
    toggle(btn, out, label, "결과 접기");
    row.append(btn);
    panes.push(out);
  }
  if (b.explain && (b.explain.lines || []).length) {
    const ex = el("div", { class: "explain", hidden: true },
      el("table", {}, el("tbody", {}, b.explain.lines.map(([code, what]) =>
        el("tr", {}, el("th", {}, el("code", {}, code)), el("td", { html: inline(esc(what)) }))))),
      b.explain.result ? el("p", { class: "explain-result", html: "<b>실행하면</b> " + inline(esc(b.explain.result)) }) : null);
    const btn = el("button", {}, "한 줄씩 풀이");
    toggle(btn, ex, "한 줄씩 풀이", "풀이 접기");
    row.append(btn);
    panes.push(ex);
  }
  if (row.childNodes.length) wrap.append(row, ...panes);
  return wrap;
}

/* ───────── 화면 상태 ───────── */
const ui = Object.assign({
  view: "concept", lec: LECS.length ? LECS[0].lec : 0, openCards: {},
  pf: { lec: "all", src: "all", kind: "all", state: "all" }, pIndex: 0,
}, (() => { try { return JSON.parse(localStorage.getItem(UI_KEY) || "{}"); } catch (e) { return {}; } })());
let practiceList = null;      // 복습에서 넘겨 준 문항 목록(없으면 필터로)
let practiceShown = {};       // 이번에 고른 답 {qid: {chosen, unsure}}
let currentSet = null;
function saveUI() {
  try { localStorage.setItem(UI_KEY, JSON.stringify({ view: ui.view, lec: ui.lec, pf: ui.pf, pIndex: ui.pIndex })); } catch (e) { /* 무시 */ }
}
function go(view, opts = {}) {
  ui.view = view;
  Object.assign(ui, opts);
  saveUI();
  render();
}
/* 세트·연습 화면은 떠날 때 통째로 보관했다가 돌아오면 그대로 붙인다 — '개념:' 으로
   갔다가 탭을 다시 누르면 새로 그려져 맨 위(세트는 첫 문제)로 돌아갔다(사용자 불편).
   보던 자리(스크롤)·입력하던 답·펼친 해설이 그대로 남는다. 그 사이 상황이 바뀌었으면
   (다른 세트, 다른 문항·목록, 새로 푼 기록) 버리고 새로 그린다. */
const kept = {};             // view → { nodes, scrolls, state }
let shownView = null;
let practiceGen = 0;         // startPractice 마다 늘린다 — 같은 자리라도 새로 시작한 것
function keepState(view) {
  if (view === "set") return currentSet ? [currentSet] : null;
  if (view === "practice") return [practiceList, ui.pIndex, JSON.stringify(ui.pf), practiceGen, attempts().length];
  return null;
}
const sameState = (a, b) => !!a && !!b && a.length === b.length && a.every((x, i) => x === b[i]);
function render() {
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", String(b.dataset.view === ui.view));
  const app = $("#app");
  const leaving = shownView !== ui.view;
  if (leaving && shownView && app.firstChild) {
    const state = keepState(shownView);
    if (state) kept[shownView] = { nodes: [...app.childNodes], state,
      scrolls: [...app.querySelectorAll(".scroll")].map(n => n.scrollTop) };
  }
  app.replaceChildren();
  shownView = ui.view;
  const k = kept[ui.view];
  delete kept[ui.view];
  if (leaving && k && sameState(k.state, keepState(ui.view))) {
    app.append(...k.nodes);
    // 문서에서 떼었다 붙이면 스크롤이 0 이 되므로 기억해 둔 자리로 되돌린다
    const panes = app.querySelectorAll(".scroll");
    k.scrolls.forEach((top, i) => { if (panes[i]) panes[i].scrollTop = top; });
    return;
  }
  ({ concept: viewConcept, practice: viewPractice, set: viewSet, review: viewReview, stats: viewStats })[ui.view](app);
}

/* ───────── 개념 ───────── */
function lecLabel(l) { return el("span", { class: "lt" }, el("b", {}, l.lec + "강"), l.title); }
function viewConcept(app) {
  const rail = el("ul", { class: "lec-list" });
  for (const l of LECS) {
    rail.append(el("li", { class: l.no_note ? "no-note" : null }, el("button", {
      "aria-current": String(l.lec === ui.lec), onclick: () => go("concept", { lec: l.lec }),
    }, lecLabel(l), l.no_note ? el("span", { class: "muted small" }, "노트 아직 없음") : lectureMeter(l.lec))));
  }
  const l = LEC[ui.lec] || LECS[0];
  const body = el("div", { class: "scroll" });
  if (l) fillLecture(body, l);
  app.append(el("div", { class: "desk rail" },
    el("section", { class: "pane" }, el("div", { class: "pane-head" }, "강의"), el("div", { class: "scroll", style: "padding:4px" }, rail)),
    el("section", { class: "pane" }, body)));
}
/* 노트가 아직 없는 강 — 형성평가는 풀 수 있고, 여기서 노트를 만들 수 있다 */
let noteJob = { running: null, last: null };
async function noteStatus() {
  try { const r = await fetch("api/note", { cache: "no-store" }); if (r.ok) noteJob = await r.json(); } catch (e) { /* 파일로 연 경우 */ }
  return noteJob;
}
let notePoll = null;
function watchNote() {
  if (notePoll) return;
  notePoll = setInterval(async () => {
    const before = noteJob.running;
    await noteStatus();
    if (noteJob.running == null) {
      clearInterval(notePoll); notePoll = null;
      if (before != null) {
        toast(noteJob.last && noteJob.last.ok ? `${before}강 노트를 만들었습니다 — 새로고침하면 보입니다` : `${before}강 노트를 만들지 못했습니다(앱 기록을 확인하세요)`);
        if (ui.view === "concept") render();
      }
    }
  }, 20000);
}
async function makeNote(lec) {
  if (!confirm(`${lec}강 예습 노트를 만들까요?\n강의록·음성을 받아 노트를 쓰고 화면을 캡처합니다(보통 10~20분, 그동안 앱에서 다른 실행은 하지 마세요). 끝나면 데스크가 다시 만들어집니다.`)) return;
  try {
    const r = await fetch("api/note", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ lec }) });
    const got = await r.json();
    toast(got.started ? `${lec}강 노트를 만들기 시작했습니다` : (got.message || got.error || "시작하지 못했습니다"));
  } catch (e) { toast("데스크 서버에 연결하지 못했습니다(앱의 데스크 메뉴에서 열어 주세요)"); }
  await noteStatus();
  if (noteJob.running != null) watchNote();
  render();
}
function fillEmptyLecture(body, l) {
  const nq = ON.filter(q => q.lec === l.lec).length;
  const busy = noteJob.running;
  body.append(el("div", { class: "lec-head" },
      el("h1", {}, `${l.lec}강 ${l.title}`),
      el("p", {}, `예습 노트가 아직 없습니다 · 문항 ${nq}개`)),
    el("div", { class: "row no-print", style: "margin-top:8px" },
      nq ? el("button", { onclick: () => startPractice({ lec: l.lec }) }, `이 강 문제 풀기 (${nq})`) : null,
      el("button", { class: "primary", disabled: busy != null, onclick: () => makeNote(l.lec) },
        busy === l.lec ? "노트 만드는 중…" : busy != null ? `${busy}강 노트 만드는 중…` : "이 강 노트 만들기")),
    el("p", { class: "muted", style: "margin-top:14px" },
      "노트가 생기면 개념 카드·헷갈리는 짝·한눈에 정리가 이 자리에 나오고, 형성평가 문항도 개념에 이어집니다. ",
      "AI 문제는 노트를 만든 뒤 앱 데스크 메뉴의 [AI 문항 만들기] 로 만듭니다."));
}
function fillLecture(body, l) {
  if (l.no_note) return fillEmptyLecture(body, l);
  const concepts = [], practice = [], explain = [];
  for (const g of l.groups) for (const c of g.items) (g.practice ? practice : g.explain ? explain : concepts).push(c);
  const nq = ON.filter(q => q.lec === l.lec).length;
  body.append(el("div", { class: "lec-head" },
    el("h1", {}, `${l.lec}강 ${l.title}`),
    el("p", {}, `개념 ${concepts.filter(isConceptCard).length}개 · 실습 ${practice.length}개 · 문항 ${nq}개`
      + (ON.some(q => q.lec === l.lec && q.src === "기출") ? ` (기출 ${ON.filter(q => q.lec === l.lec && q.src === "기출").length})` : ""))),
    el("div", { class: "row no-print", style: "margin-top:8px" },
      el("button", { class: "primary", onclick: () => startPractice({ lec: l.lec }) }, `이 강 문제 풀기 (${nq})`),
      el("button", { onclick: () => go("set", { setLecs: [l.lec] }) }, "이 강으로 세트 만들기"),
      noteLink(l.lec, "옵시디언에서 노트 열기")));
  if (l.summary.length) {
    body.append(el("section", { class: "block" }, el("h2", {}, "한눈에 정리"),
      el("ul", { class: "summary" }, l.summary.map(s => el("li", { html: inline(esc(s)) })))));
  }
  if (l.pairs.length) {
    body.append(el("section", { class: "block" },
      el("h2", {}, "헷갈리는 짝", el("span", { class: "count" }, "비슷한 것끼리 한 표에")),
      l.pairs.map(pairTable)));
  }
  if (concepts.length) {
    body.append(el("section", { class: "block" }, el("h2", {}, "개념", el("span", { class: "count" }, concepts.length + "개")),
      concepts.map(c => cardView(c))));
  }
  if (practice.length) {
    body.append(el("section", { class: "block" }, el("h2", {}, "실습", el("span", { class: "count" }, practice.length + "개")),
      practice.map(c => cardView(c, { practice: true }))));
  }
  if (explain.length) {
    body.append(el("section", { class: "block" }, el("h2", {}, "이해하기 쉽게 설명"), explain.map(c => cardView(c, { practice: true }))));
  }
  if (l.checklist.length) {
    body.append(el("section", { class: "block" }, el("h2", {}, "떠올려 보기", el("span", { class: "count" }, "보지 말고 소리 내어 답해 보세요")),
      el("ol", { class: "checklist" }, l.checklist.map(s => el("li", { html: inline(esc(s)) })))));
  }
}
/* 옵시디언 노트 링크 — 카드는 노트의 그 소제목으로 바로 간다(path 뒤 %23소제목) */
function noteLink(lec, label, heading) {
  const l = LEC[lec];
  if (!l || !l.note_uri) return null;
  const card = heading ? Object.values(CARDS).find(c => c.lec === lec && c.name === heading) : null;
  const href = card && card.uri ? card.uri : l.note_uri;
  return el("a", { class: "note-link no-print", href, onclick: e => jumpTwice(e, href),
    title: card ? `옵시디언에서 ${l.lec}강 노트의 '${heading}' 소제목을 엽니다` : `옵시디언에서 ${l.lec}강 노트를 엽니다` }, label);
}
/* 그림이 많은 긴 노트를 처음 열면 옵시디언이 아직 그리지 않은 부분의 높이를 어림해
   소제목보다 조금 위·아래에 멈춘다(5강 '2. CSV와 JSON' 에서 확인). 노트가 그려진 뒤
   같은 링크를 한 번 더 보내면 정확히 그 소제목에 선다. */
/* 브라우저로 obsidian:// 링크를 보내면 보낼 때마다 'Obsidian 을 여시겠습니까?' 를 묻는다
   — 두 번 보내니 두 번 물었다(사용자 불편). 데스크 서버가 있으면 서버가 옵시디언을 직접
   연다(묻지 않음, 두 번 보내기도 서버가). 서버가 없으면(파일로 연 경우) 한 번만 보낸다. */
async function jumpTwice(e, href) {
  e.preventDefault();
  if (store.mode === "server") {
    try {
      const r = await fetch("api/open", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ uri: href }) });
      if (r.ok) return;
    } catch (err) { /* 아래로 */ }
  }
  window.location.href = href;
}
function pairTable(p) {
  const cols = p.cols || [];
  return el("div", { class: "pair" },
    el("h3", {}, p.title || ""),
    el("table", {},
      el("thead", {}, el("tr", {}, cols.map(c => el("th", {}, c)))),
      el("tbody", {}, (p.rows || []).map(r => el("tr", {}, r.map((v, i) => el(i ? "td" : "th", { html: inline(esc(v)) })))))),
    p.trap ? el("div", { class: "trap", html: "<b>함정</b> " + inline(esc(p.trap)) }) : null);
}
function cardView(c, { practice = false, open = false, marks = !practice } = {}) {
  const st = cardState(c.id);
  const d = el("details", { class: "card", id: "card-" + c.id });
  if (open || ui.openCards[c.id]) d.open = true;
  d.addEventListener("toggle", () => { ui.openCards[c.id] = d.open; });
  const nx = (QS_BY_CARD[c.id] || []).filter(id => Q[id].src === "기출").length;
  d.append(el("summary", {}, marks ? el("span", { class: "dot " + (st.level == null ? "" : "k" + st.level) }) : null,
    practice ? el("span", { class: "chip gray" }, "실습") : null, c.name,
    nx ? el("span", { class: "chip warn", title: `이 개념으로 출제된 기출 ${nx}문항` }, `기출 ${nx}`) : null));
  const body = el("div", { class: "card-body" });
  const field = (label, text, cls) => text ? el("div", { class: "field " + (cls || "") }, el("b", {}, label), el("div", { html: md(text) })) : null;
  put(body,
    field(practice ? "설명" : "쉬운 정의", c.define),
    field("왜 필요한가", c.why),
    field("비유·예시", c.analogy),
    field("헷갈리기 쉬운 점", c.confuse, "confuse"));
  if (c.text) body.append(el("div", { class: "field", html: md(c.text) }));
  for (const code of c.code || []) body.append(codeBlock(code));
  if (c.img) {
    const box = el("div", { class: "slide", hidden: true });
    const tbtn = el("button", {
      onclick: () => {
        if (!box.firstChild) box.append(el("img", { src: "img/" + c.img, alt: c.name + " 강의 화면", loading: "lazy" }));
        box.hidden = !box.hidden;
        tbtn.textContent = box.hidden ? "강의 화면 보기" : "강의 화면 접기";
      },
    }, "강의 화면 보기");
    body.append(el("div", { class: "row" }, tbtn, c.ts ? el("span", { class: "muted" }, "🎬 " + c.ts) : null), box);
  }
  if (marks) {
    const seg = el("div", { class: "seg", role: "group", "aria-label": "이 개념을 얼마나 아나요" });
    LEVEL_NAME.forEach((name, lv) => seg.append(el("button", {
      class: "k" + lv, "aria-pressed": String(st.level === lv),
      onclick: async () => { await markCard(c.id, lv); refreshCard(c); },
    }, name)));
    const qn = (QS_BY_CARD[c.id] || []).length;
    body.append(el("div", { class: "card-foot no-print" }, seg,
      qn ? el("button", { onclick: () => startPractice({ ids: QS_BY_CARD[c.id] }) }, `이 개념 문제 풀기 (${qn})`) : null,
      noteLink(c.lec, "옵시디언 노트 열기", c.name)));
  } else {
    const qn = (QS_BY_CARD[c.id] || []).length;
    body.append(el("div", { class: "card-foot no-print" },
      qn ? el("button", { onclick: () => startPractice({ ids: QS_BY_CARD[c.id] }) }, `관련 문제 풀기 (${qn})`) : null,
      noteLink(c.lec, "옵시디언 노트 열기", c.name)));
  }
  d.append(body);
  return d;
}
function refreshCard(c) {
  const old = document.getElementById("card-" + c.id);
  if (old) { ui.openCards[c.id] = true; old.replaceWith(cardView(c, { practice: c.practice, marks: true })); }
  const cur = document.querySelector(`.lec-list button[aria-current=true] .meter`);
  if (cur) cur.replaceWith(lectureMeter(c.lec));
}

/* ───────── 연습 ───────── */
function startPractice({ lec, ids } = {}) {
  practiceShown = {};
  practiceGen++;
  if (ids) { practiceList = ids.slice(); ui.pIndex = 0; }
  else { practiceList = null; ui.pf = { lec: lec != null ? String(lec) : "all", src: "all", kind: "all", state: "all" }; ui.pIndex = 0; }
  go("practice");
}
function filtered() {
  if (practiceList) return practiceList.map(id => Q[id]).filter(Boolean);
  const f = ui.pf;
  return ON.filter(q => {
    if (f.lec !== "all" && String(q.lec) !== f.lec) return false;
    if (f.src !== "all" && q.src !== f.src) return false;
    if (f.kind !== "all" && q.kind !== f.kind) return false;
    if (f.state !== "all") {
      const a = lastAttempt(q.id);
      if (f.state === "new" && a) return false;
      if (f.state === "wrong" && !(a && !a.correct)) return false;
      if (f.state === "unsure" && !(a && a.unsure)) return false;
    }
    return true;
  });
}
function viewPractice(app) {
  const list = filtered();
  ui.pIndex = Math.max(0, Math.min(ui.pIndex, list.length - 1));
  const sel = (key, opts) => {
    const s = el("select", { onchange: () => { ui.pf[key] = s.value; ui.pIndex = 0; practiceShown = {}; saveUI(); render(); } },
      opts.map(([v, t]) => el("option", { value: v, selected: ui.pf[key] === v }, t)));
    return s;
  };
  const srcs = [...new Set(QS.map(q => q.src))];
  const bar = el("div", { class: "bar" });
  if (practiceList) {
    bar.append(el("span", { class: "chip" }, `골라 둔 문항 ${practiceList.length}개`),
      el("button", { onclick: () => { practiceList = null; ui.pIndex = 0; render(); } }, "전체 문항으로"));
  } else {
    bar.append(
      el("label", {}, "강", sel("lec", [["all", "전체"], ...LECS.map(l => [String(l.lec), `${l.lec}강 ${l.title}`])])),
      el("label", {}, "출처", sel("src", [["all", "전체"], ...srcs.map(s => [s, s])])),
      el("label", {}, "유형", sel("kind", [["all", "전체"], ["concept", "개념"], ["code", "코드"]])),
      el("label", {}, "상태", sel("state", [["all", "전체"], ["new", "안 푼 것"], ["wrong", "틀린 것"], ["unsure", "헷갈린 것"]])));
  }
  bar.append(el("span", { class: "grow" }),
    el("span", { class: "muted" }, list.length ? `${ui.pIndex + 1} / ${list.length}` : "0"),
    el("button", { onclick: () => step(-1), disabled: ui.pIndex <= 0 }, "이전"),
    el("button", { onclick: () => step(1), disabled: ui.pIndex >= list.length - 1 }, "다음"));
  app.append(bar);
  const q = list[ui.pIndex];
  if (!q) {
    app.append(el("div", { class: "desk" }, el("div", { class: "pane" }, el("div", { class: "scroll placeholder" }, "조건에 맞는 문항이 없습니다."))));
    return;
  }
  const left = el("div", { class: "scroll" }), right = el("div", { class: "scroll" });
  app.append(el("div", { class: "desk two" },
    el("section", { class: "pane" }, el("div", { class: "pane-head" }, "문제", el("span", { class: "kbd" }, el("kbd", {}, "1"), "~", el("kbd", {}, "4"), " 답 · ", el("kbd", {}, "?"), " 헷갈림 · ", el("kbd", {}, "←"), el("kbd", {}, "→"), " 이동")), left),
    el("section", { class: "pane" }, el("div", { class: "pane-head" }, "해설과 개념"), right)));
  drawQuestion(left, right, q);
}
function step(d) {
  const list = filtered();
  ui.pIndex = Math.max(0, Math.min(list.length - 1, ui.pIndex + d));
  saveUI();
  render();
}
function qMeta(q) {
  const kind = q.kind === "code" ? "코드" + (q.ctype ? " · " + q.ctype : "") : "개념";
  const n = attemptCount(q.id), last = lastAttempt(q.id);
  return el("div", { class: "q-meta" },
    el("span", { class: "chip" }, q.lec + "강"),
    el("span", { class: "chip gray" }, q.src + (q.exam ? " · " + q.exam : "")),
    el("span", { class: "chip gray" }, kind),
    q.verified && q.verified.startsWith("AI 풀이") ? el("span", { class: "chip warn" }, q.verified) : null,
    q.verified === "직접 고친 답" ? el("span", { class: "chip gray", title: "AI 가 정한 답을 직접 고쳤습니다" }, "직접 고친 답") : null,
    q.flag ? el("span", { class: "chip warn", title: q.flag }, "정답표 확인 필요") : null,
    q.off ? el("span", { class: "chip warn", title: `지금 강의록에 나오지 않는 주제입니다(${q.off})` }, "지금 강의에 없는 내용") : null,
    n ? el("span", { class: "chip " + (last.correct ? "" : "warn") }, `${n}번 풂 · 지난번 ${last.correct ? "맞음" : "틀림"}`) : el("span", { class: "chip gray" }, "처음"));
}
/* 기출은 원본 시험지 조각으로만 낸다 — 옮겨 적은 글은 틀릴 수 있다(㉠→⑦, 빠진 보기) */
function qTitle(q) {
  return q.src === "기출" && q.no ? `${q.exam} ${q.no}번${q.off ? " · 지금 강의에 없는 내용" : ""}` : q.stem;
}
function sheetImg(q) {
  return el("img", { class: "q-img sheet", src: "img/" + q.sheet_img, alt: "원본 시험지 " + qTitle(q),
    title: "누르면 크게 · 다시 누르면 원래대로", onclick: e => e.currentTarget.classList.toggle("big") });
}
/* 보기가 그림인 형성평가(자료구조 7강 '완전 이진 트리는?') — 보기마다 그림 */
function optImg(q, i) {
  const name = (q.opt_imgs || [])[i];
  return name ? el("img", { class: "opt-img", src: "img/" + name, alt: `${i + 1}번 보기 그림` }) : null;
}
function questionBody(q) {
  const box = el("div", {});
  if (q.sheet_img) {
    box.append(el("p", { class: "stem" }, qTitle(q)),
      sheetImg(q));
    return box;
  }
  box.append(el("p", { class: "stem", html: inline(esc(q.stem)) }));
  if (q.intro) box.append(el("div", { class: "field", html: md(q.intro) }));
  if (q.intro_img) box.append(el("img", { class: "q-img", src: "img/" + q.intro_img, alt: "지문 그림" }));
  if (q.code) box.append(el("pre", {}, el("code", {}, q.code)));
  return box;
}
function drawQuestion(left, right, q) {
  const shown = practiceShown[q.id];
  left.append(qMeta(q), questionBody(q));
  const unsureBox = el("input", { type: "checkbox", id: "unsure" });
  if (shown) unsureBox.checked = shown.unsure;
  const nums = !!q.sheet_img;          // 보기는 그림 안에 있다 — 번호만 고른다
  const pics = !nums && (q.opt_imgs || []).some(Boolean);   // 그림 보기는 2×2 로
  const opts = el("div", { class: "options" + (nums ? " nums" : "") + (pics ? " pics" : "") });
  q.options.forEach((text, i) => {
    const n = i + 1;
    const cls = ["opt"];
    if (shown) { cls.push("locked"); if (isRight(q, n)) cls.push("correct"); else if (n === shown.chosen) cls.push("wrong"); }
    opts.append(el("button", { class: cls.join(" "), onclick: () => choose(q, n), "aria-label": `${n}번` },
      el("span", { class: "no" }, CIRCLED[i]), nums ? null : el("span", { class: "tx", html: inline(esc(text)) }),
      nums ? null : optImg(q, i)));
  });
  left.append(opts, el("label", { class: "unsure", for: "unsure" }, unsureBox, "헷갈려요(?) — 답을 고르기 전에 표시"));
  if (shown) left.append(el("div", { class: "row", style: "margin-top:12px" },
    el("button", { onclick: () => { delete practiceShown[q.id]; render(); } }, "다시 풀기"),
    el("button", { class: "primary", onclick: () => step(1) }, "다음 문제")));
  if (!shown) {
    right.append(el("p", { class: "placeholder" }, "답을 고르면 해설과 관련 개념이 여기에 나옵니다."));
    return;
  }
  right.append(feedback(q, shown.chosen));
}
async function choose(q, n) {
  if (practiceShown[q.id]) return;
  const unsure = $("#unsure") && $("#unsure").checked;
  practiceShown[q.id] = { chosen: n, unsure };
  await recordAttempt(q, n, unsure);
  render();
}
function feedback(q, chosen) {
  const box = el("div", {});
  const ok = isRight(q, chosen);
  box.append(el("div", { class: "result " + (ok ? "ok" : "no") },
    ok ? "맞았어요" : "틀렸어요",
    el("small", {}, `정답 ${answerMark(q)}` + (ok ? "" : ` · 고른 답 ${CIRCLED[chosen - 1]}`))));
  if (q.flag) box.append(el("div", { class: "field confuse" }, el("b", {}, "정답표 확인 필요"), el("div", { html: md(q.flag) })));
  if (!ok && q.notes && q.notes[chosen - 1]) box.append(el("div", { class: "field confuse" }, el("b", {}, "고른 보기는"), el("div", { html: md(q.notes[chosen - 1]) })));
  if (q.why) box.append(el("h3", { class: "sub" }, "해설"), el("div", { html: md(q.why) }));
  else if (q.verified) box.append(el("p", { class: "muted" }, "정답 출처: " + q.verified));
  if (q.notes && q.notes.some(Boolean)) {
    box.append(el("h3", { class: "sub" }, "보기별 판단"),
      el("ul", { class: "notes" }, q.notes.map((t, i) => el("li", { class: i + 1 === q.answer ? "ans" : i + 1 === chosen ? "pick" : "" },
        el("span", { class: "no" }, CIRCLED[i]), el("span", { html: md(t) })))));
  }
  if (q.code && q.run) {
    box.append(el("h3", { class: "sub" }, "실제로 돌려 본 결과"), codeBlock(Object.assign({ src: q.code }, q.run), { label: "결과 보기" }));
  }
  const c = CARDS[q.concept_id];
  if (c) {
    box.append(el("div", { class: "mini" },
      el("h4", {}, "관련 개념 · ", c.lec + "강 ", c.name),
      c.define ? el("div", { html: md(c.define) }) : null,
      c.confuse ? el("div", { class: "field confuse" }, el("b", {}, "헷갈리기 쉬운 점"), el("div", { html: md(c.confuse) })) : null,
      el("div", { class: "row", style: "margin-top:8px" },
        el("button", { onclick: () => openCard(c) }, "개념 화면에서 보기"),
        noteLink(c.lec, "옵시디언 노트 열기", c.name))));
  }
  if (q.verified && !q.verified.startsWith("AI 풀이")) box.append(el("p", { class: "muted", style: "font-size:.82rem;margin-top:14px" }, "검증: " + q.verified));
  put(box, fixBox(q));
  return box;
}
function openCard(c) {
  ui.openCards[c.id] = true;
  go("concept", { lec: c.lec });
  setTimeout(() => { const n = document.getElementById("card-" + c.id); if (n) n.scrollIntoView({ block: "start", behavior: "smooth" }); }, 30);
}

/* ───────── 세트 ───────── */
function parseAnswers(text, n) {
  const raw = String(text || "");
  const bad = [...new Set(raw.replace(/[\s1-4?？]/g, "").split(""))].filter(Boolean);
  if (bad.length) return { error: `1~4 와 ? 만 쓸 수 있어요(읽지 못한 글자: ${bad.join(" ")})` };
  const out = [];
  for (const ch of raw.replace(/\s/g, "")) {
    if (ch === "?" || ch === "？") {
      if (!out.length) return { error: "? 는 숫자 바로 뒤에 붙여 주세요" };
      out[out.length - 1].unsure = true;
    } else out.push({ chosen: Number(ch), unsure: false });
  }
  if (out.length !== n) return { error: `${n}문항인데 ${out.length}개가 입력됐어요. 다시 입력해 주세요`, partial: out };
  return { answers: out };
}
function canShuffle(q) {
  // O/X 는 O 가 먼저 오게 둔다
  return !q.options.some(t => /[①-④]|모두|위의/.test(t)) && !q.sheet_img && !q.answers && q.options.join() !== "O,X";
}
function buildSet({ lecs, count, srcs, freshFirst }) {
  const pool = ON.filter(q => lecs.includes(q.lec) && srcs.includes(q.src) && q.answer >= 1);
  const fresh = q => !lastAttempt(q.id);
  const order = arr => freshFirst ? [...shuffle(arr.filter(fresh)), ...shuffle(arr.filter(q => !fresh(q)))] : shuffle(arr);
  const code = order(pool.filter(q => q.kind === "code")), con = order(pool.filter(q => q.kind !== "code"));
  const wantCode = Math.min(code.length, Math.round(count / 3));
  let picked = [...code.slice(0, wantCode), ...con.slice(0, count - wantCode)];
  if (picked.length < count) picked.push(...[...code, ...con].filter(q => !picked.includes(q)).slice(0, count - picked.length));
  picked = shuffle(picked).sort((a, b) => a.lec - b.lec);
  // 정답 번호가 ①~④ 에 고르게 가도록 보기 차례를 바꾼다(정답 보기와 해설은 그대로)
  const targets = shuffle(picked.map((_, i) => (i % 4) + 1));
  const items = picked.map((q, i) => {
    let perm = [0, 1, 2, 3];
    if (canShuffle(q)) {
      const a = q.answer - 1, rest = shuffle([0, 1, 2, 3].filter(x => x !== a));
      rest.splice(targets[i] - 1, 0, a);
      perm = rest;
    }
    return { qid: q.id, perm, answer: perm.indexOf(q.answer - 1) + 1 };
  });
  const parts = count === 25 ? [items.slice(0, 12), items.slice(12)] : [items];
  const stamp = new Date();
  const round = `S${stamp.toISOString().slice(2, 10).replace(/-/g, "")}-${String(stamp.getHours()).padStart(2, "0")}${String(stamp.getMinutes()).padStart(2, "0")}`;
  return { round, parts: parts.map((p, i) => ({ name: parts.length > 1 ? (i ? "2부" : "1부") : "", items: p, result: null })) };
}
/* 기출 회차 실전 — 시험지 순서·번호 그대로, 보기 차례도 그대로 */
function buildExamSet(name) {
  const qs = QS.filter(q => q.src === "기출" && q.exam === name && q.answer >= 1).sort((a, b) => (a.no || 0) - (b.no || 0));
  const items = qs.map(q => ({ qid: q.id, perm: [0, 1, 2, 3], answer: q.answer, num: q.no }));
  const stamp = new Date();
  const round = `E${stamp.toISOString().slice(2, 10).replace(/-/g, "")}-${name}`;
  return { round, exam: name, parts: [{ name: "", items, result: null }] };
}
function viewSet(app) {
  const page = el("div", { class: "scroll page", style: "margin:0 auto;width:100%" });
  app.append(el("div", { class: "desk", style: "grid-template-columns:minmax(0,1fr)" }, el("section", { class: "pane" }, page)));
  if (!currentSet) return setSetup(page);
  const bar = el("div", { class: "row no-print", style: "margin-bottom:8px" },
    el("strong", {}, currentSet.exam ? `기출 실전 · ${currentSet.exam}` : `세트 ${currentSet.round}`),
    el("span", { class: "grow" }),
    el("button", { onclick: () => window.print() }, "인쇄"),
    el("button", { onclick: () => { currentSet = null; render(); } }, "새 세트"));
  page.append(bar);
  let num = 0;
  currentSet.parts.forEach(part => {
    const sheet = el("div", { class: "sheet" });
    if (part.name) sheet.append(el("h2", { class: "part" }, `${part.name} (${part.items.length}문항)`));
    const start = num;
    part.items.forEach(it => {
      num++;
      const q = Q[it.qid];
      if (q.sheet_img) {
        sheet.append(el("div", { class: "sq" },
          el("p", { class: "stem" }, `${it.num || num}. `, el("span", { class: "muted" }, qTitle(q))),
          sheetImg(q)));
        return;
      }
      sheet.append(el("div", { class: "sq" },
        el("p", { class: "stem", html: `${it.num || num}. ` + inline(esc(q.stem)) }),
        q.intro ? el("div", { class: "field", html: md(q.intro) }) : null,
        q.intro_img ? el("img", { class: "q-img", src: "img/" + q.intro_img, alt: "지문 그림" }) : null,
        q.code ? el("pre", {}, el("code", {}, q.code)) : null,
        el("ol", {}, it.perm.map((oi, k) => {
          const li = el("li", { html: `${CIRCLED[k]} ` + inline(esc(q.options[oi])) });
          const img = optImg(q, oi);
          if (img) li.append(img);
          return li;
        }))));
    });
    page.append(sheet);
    page.append(part.result ? setResult(part, start) : answerBox(part, start));
  });
}
function setSetup(page) {
  const chosen = new Set(ui.setLecs || []);
  const grid = el("div", { class: "lec-grid" });
  for (const l of LECS) {
    const n = ON.filter(q => q.lec === l.lec).length;
    const cb = el("input", { type: "checkbox", value: l.lec, checked: chosen.has(l.lec), "aria-label": `${l.lec}강 ${l.title}` });
    grid.append(el("label", {}, cb, `${l.lec}강 ${l.title}`, el("span", { class: "muted" }, ` (${n})`)));
  }
  const count = el("select", {}, [10, 15, 20, 25].map(n => el("option", { value: n, selected: n === 20 }, n === 25 ? "25 (12 + 13)" : String(n))));
  const srcs = [...new Set(QS.map(q => q.src))];
  const srcBoxes = srcs.map(s => el("label", { class: "unsure" }, el("input", { type: "checkbox", value: s, checked: true, "aria-label": s }), s));
  const fresh = el("input", { type: "checkbox", checked: true, "aria-label": "안 푼 문제 먼저" });
  const exams = [...new Set(QS.filter(q => q.src === "기출" && q.exam).map(q => q.exam))].sort().reverse();
  if (exams.length) {
    const pick = el("select", { "aria-label": "기출 회차" }, exams.map(e => {
      const n = QS.filter(q => q.src === "기출" && q.exam === e).length;
      const done = new Set(attempts().filter(a => Q[a.qid] && Q[a.qid].exam === e).map(a => a.qid)).size;
      return el("option", { value: e }, `${e} (${n}문항${done ? ` · ${done}개 풂` : ""})`);
    }));
    page.append(el("div", { class: "set-setup", style: "margin-bottom:26px" },
      el("h2", { style: "margin:0" }, "기출 회차로 실전"),
      el("p", { class: "muted", style: "margin:0" }, "시험지 순서와 번호 그대로 원본 그림으로 풉니다. 다 풀고 답을 한 줄로 입력하면 채점합니다."),
      el("div", { class: "row" }, pick, el("button", { class: "primary", onclick: () => { currentSet = buildExamSet(pick.value); render(); } }, "이 회차 풀기"))));
  }
  page.append(el("div", { class: "set-setup" },
    el("h2", { style: "margin:0" }, "세트 만들기"),
    el("p", { class: "muted", style: "margin:0" }, "코드 문항은 1/3, 정답 번호는 ①~④ 가 고르게 나오도록 섞습니다. 풀고 나서 답을 한 줄로 입력하면 채점합니다."),
    el("div", { class: "row" }, el("button", { onclick: () => grid.querySelectorAll("input").forEach(i => { i.checked = true; }) }, "모두"),
      el("button", { onclick: () => grid.querySelectorAll("input").forEach(i => { i.checked = false; }) }, "비우기")),
    grid,
    el("div", { class: "row" }, el("label", { class: "unsure" }, "문항 수 ", count), ...srcBoxes,
      el("label", { class: "unsure" }, fresh, "안 푼 문제 먼저")),
    el("div", {}, el("button", {
      class: "primary", onclick: () => {
        const lecs = [...grid.querySelectorAll("input:checked")].map(i => Number(i.value));
        const ss = srcBoxes.map(l => l.querySelector("input")).filter(i => i.checked).map(i => i.value);
        if (!lecs.length) return toast("강을 하나 이상 고르세요");
        if (!ss.length) return toast("출처를 하나 이상 고르세요");
        currentSet = buildSet({ lecs, count: Number(count.value), srcs: ss, freshFirst: fresh.checked });
        const n = currentSet.parts.reduce((a, p) => a + p.items.length, 0);
        if (!n) { currentSet = null; return toast("고른 강에 문항이 없습니다"); }
        if (n < Number(count.value)) toast(`문항이 모자라 ${n}문항으로 만들었습니다`);
        ui.setLecs = lecs;
        render();
      },
    }, "세트 만들기"))));
}
function answerBox(part, start) {
  const ta = el("textarea", { placeholder: "예: 3 2 41324112  (헷갈린 문항은 숫자 뒤에 ?)", "aria-label": "답 입력" });
  const no = i => part.items[i].num || start + i + 1;
  const info = el("div", { class: "parsed" }, `${no(0)}~${no(part.items.length - 1)}번 답을 차례로 입력하세요`);
  ta.addEventListener("input", () => {
    const r = parseAnswers(ta.value, part.items.length);
    const list = r.answers || r.partial || [];
    info.textContent = r.error && !r.partial ? r.error
      : list.map((a, i) => `${i < part.items.length ? no(i) : "?"}:${a.chosen}${a.unsure ? "?" : ""}`).join("  ") + (r.error ? `   — ${r.error}` : "");
  });
  return el("div", { class: "answer-box no-print" }, ta, info,
    el("button", {
      class: "primary", onclick: async () => {
        const r = parseAnswers(ta.value, part.items.length);
        if (r.error) { info.textContent = r.error; return toast(r.error); }
        const evs = [];
        part.result = part.items.map((it, i) => {
          const a = r.answers[i], q = Q[it.qid];
          const chosenOrig = it.perm[a.chosen - 1] + 1;   // 섞기 전 보기 번호
          const correct = q.answers ? isRight(q, chosenOrig) : a.chosen === it.answer;
          evs.push({
            t: "attempt", qid: q.id, lec: q.lec, src: q.src, kind: q.kind, concept: q.concept_id || "",
            chosen: chosenOrig, answer: q.answer, correct, unsure: a.unsure,
            round: currentSet.round + (part.name ? "-" + part.name : ""), num: no(i),
            date: today(), at: Date.now(),
          });
          return { chosen: a.chosen, unsure: a.unsure, correct };
        });
        await addEvents(evs);
        render();
      },
    }, "채점"));
}
function setResult(part, start) {
  const res = part.result;
  const tally = kind => {
    const idx = part.items.map((it, i) => i).filter(i => (Q[part.items[i].qid].kind === "code") === (kind === "code"));
    return [idx.filter(i => res[i].correct).length, idx.length];
  };
  const right = res.filter(r => r.correct).length;
  const [cc, cn] = tally("concept"), [kc, kn] = tally("code");
  const box = el("div", { class: "answer-box", style: "position:static" });
  box.append(el("p", { class: "score-line" }, `점수 ${right}/${res.length} (${pct(right, res.length)}) · 개념 ${cc}/${cn} · 코드 ${kc}/${kn}`));
  const no = i => part.items[i].num || start + i + 1;
  const lucky = res.map((r, i) => r.correct && r.unsure ? no(i) : 0).filter(Boolean);
  if (lucky.length) box.append(el("p", { class: "muted" }, `?를 붙였지만 맞은 문항: ${lucky.join(", ")}번 — 다시 흔들릴 수 있으니 해설을 한 번 더 보세요`));
  const wrong = res.map((r, i) => r.correct ? -1 : i).filter(i => i >= 0);
  if (!wrong.length) box.append(el("p", {}, "모두 맞았어요."));
  for (const i of wrong) {
    const it = part.items[i], q = Q[it.qid], r = res[i];
    const orig = it.perm[r.chosen - 1];
    const c = CARDS[q.concept_id];
    box.append(el("div", { class: "wrong-item" },
      el("h4", {}, `${no(i)}번 · 정답 ${q.answers ? answerMark(q) : CIRCLED[it.answer - 1]} · 고른 답 ${CIRCLED[r.chosen - 1]}${r.unsure ? " (?)" : ""}`),
      q.sheet_img ? sheetImg(q) : null,
      q.flag ? el("div", { class: "field confuse" }, el("b", {}, "정답표 확인 필요"), el("div", { html: md(q.flag) })) : null,
      q.notes && q.notes[orig] ? el("div", { class: "field confuse" }, el("b", {}, "고른 보기는"), el("div", { html: md(q.notes[orig]) })) : null,
      q.why ? el("div", { html: md(q.why) }) : el("p", { class: "muted" }, "정답 출처: " + (q.verified || "")),
      el("div", { class: "row", style: "margin-top:6px" },
        c ? el("button", { onclick: () => openCard(c) }, `개념: ${c.lec}강 ${c.name}`) : null,
        canFix(q) ? el("button", { class: "no-print", title: "AI 가 정한 답이 틀렸을 때",
          onclick: async () => { if (await fixAnswer(q, orig + 1)) render(); } },
          `내 답(${CIRCLED[r.chosen - 1]})이 맞아요 — 정답 고치기`) : null)));
  }
  return box;
}

/* 기록 탭 '반복해서 틀린 개념' 을 펼쳤을 때 문제 한 줄 */
const statsOpen = new Set();          // 펼쳐 둔 개념(다시 그려도 펼친 채로)
function wrongRow(qid, all) {
  const q = Q[qid];
  const mine = all.filter(a => a.qid === qid);
  const wrong = mine.filter(a => !a.correct);
  const last = mine[mine.length - 1];
  const opt = n => !n ? "?" : q.sheet_img ? CIRCLED[n - 1] : `${CIRCLED[n - 1]} ${q.options[n - 1] ?? ""}`;
  const title = qTitle(q);
  // 기출은 번호만으로는 무슨 문제인지 모른다 — 원본 시험지 조각을 작게(누르면 크게)
  const thumb = q.sheet_img ? sheetImg(q) : null;
  if (thumb) thumb.classList.add("thumb");
  return el("div", { class: "wrong-row" },
    el("div", { class: "wr-head" },
      el("span", { class: "chip gray" }, q.src),
      el("span", { class: "wr-title", title }, title.length > 110 ? title.slice(0, 110) + "…" : title)),
    thumb,
    el("div", { class: "muted" },
      `틀림 ${wrong.length}번 · 마지막에 고른 답 ${opt(wrong.length ? wrong[wrong.length - 1].chosen : 0)} · 정답 ${opt(q.answer)}`
      + (last && last.correct ? " · 그 뒤에 맞힘" : "")),
    el("button", { onclick: () => startPractice({ ids: [qid] }) }, "풀어 보기"));
}

/* ───────── 복습 ───────── */
function viewReview(app) {
  const now = Date.now();
  // 코드 문항은 실습 카드에 이어지므로 실습 카드도 복습에 넣는다(덧붙인 풀이 카드는 뺀다)
  const due = Object.values(CARDS).filter(c => !c.explain).map(c => ({ c, s: cardState(c.id) }))
    .filter(x => x.s.level != null && x.s.due <= now).sort((a, b) => a.s.level - b.s.level || a.s.due - b.s.due);
  const retry = QS.filter(q => { const a = lastAttempt(q.id); return a && (!a.correct || a.unsure); });
  const left = el("div", { class: "scroll" }), right = el("div", { class: "scroll" });
  if (!due.length) left.append(el("p", { class: "placeholder" }, "오늘 다시 볼 개념이 없습니다. 개념 카드에서 '모름·헷갈림·앎' 을 눌러 두거나 문제를 풀면, 잊을 때쯤 여기에 다시 나옵니다."));
  for (const { c } of due) left.append(cardView(c, { practice: c.practice, marks: true }));
  if (!retry.length) right.append(el("p", { class: "placeholder" }, "다시 풀 문제가 없습니다."));
  else {
    right.append(el("div", { class: "row", style: "margin-bottom:10px" }, el("button", { class: "primary", onclick: () => startPractice({ ids: retry.map(q => q.id) }) }, `이 문제들 풀기 (${retry.length})`)));
    for (const q of retry) {
      const a = lastAttempt(q.id);
      right.append(el("div", { class: "wrong-item" },
        el("div", { class: "q-meta" }, el("span", { class: "chip" }, q.lec + "강"), el("span", { class: "chip " + (a.correct ? "warn" : "") }, a.correct ? "맞았지만 헷갈림" : "틀림"), el("span", { class: "chip gray" }, q.kind === "code" ? "코드" : "개념")),
        el("div", { html: q.sheet_img ? esc(qTitle(q)) : inline(esc(q.stem)) })));
    }
  }
  app.append(el("div", { class: "desk two" },
    el("section", { class: "pane" }, el("div", { class: "pane-head" }, `오늘 볼 개념 (${due.length})`), left),
    el("section", { class: "pane" }, el("div", { class: "pane-head" }, `다시 풀 문제 (${retry.length})`), right)));
}

/* ───────── 기록 ───────── */
function viewStats(app) {
  const all = attempts();
  const page = el("div", { class: "scroll page", style: "margin:0 auto;width:100%" });
  app.append(el("div", { class: "desk", style: "grid-template-columns:minmax(0,1fr)" }, el("section", { class: "pane" }, page)));
  const ok = all.filter(a => a.correct).length;
  const solved = new Set(all.map(a => a.qid)).size;
  const marked = all.filter(a => a.unsure);
  const known = Object.values(CARDS).filter(isConceptCard).filter(c => cardState(c.id).level === 2).length;
  const totalCards = Object.values(CARDS).filter(isConceptCard).length;
  page.append(el("div", { class: "big" },
    el("div", {}, el("b", {}, all.length), el("span", {}, "푼 횟수")),
    el("div", {}, el("b", {}, `${solved}/${QS.length}`), el("span", {}, "한 번이라도 푼 문항")),
    el("div", {}, el("b", {}, pct(ok, all.length)), el("span", {}, "정답률")),
    el("div", {}, el("b", {}, pct(marked.filter(a => a.correct).length, marked.length)), el("span", {}, `? 표시 문항 정답률 (${marked.length})`)),
    el("div", {}, el("b", {}, `${known}/${totalCards}`), el("span", {}, "'앎' 개념"))));
  const rows = LECS.map(l => {
    const a = all.filter(x => x.lec === l.lec);
    const k = a.filter(x => x.kind === "code"), c = a.filter(x => x.kind !== "code");
    const n = ON.filter(q => q.lec === l.lec).length;
    return el("tr", {}, el("td", {}, `${l.lec}강 ${l.title}`), el("td", {}, `${new Set(a.map(x => x.qid)).size}/${n}`),
      el("td", {}, pct(a.filter(x => x.correct).length, a.length)),
      el("td", {}, pct(c.filter(x => x.correct).length, c.length)),
      el("td", {}, pct(k.filter(x => x.correct).length, k.length)));
  });
  // 평균 — 강별 정답률을 강마다 같은 무게로 평균(푼 기록이 있는 강만)
  const rate = (arr, f) => { const a = arr.filter(f); return a.length ? a.filter(x => x.correct).length / a.length : null; };
  const meanOf = f => {
    const v = LECS.map(l => rate(all, x => x.lec === l.lec && f(x))).filter(x => x != null);
    return v.length ? Math.round(v.reduce((s, x) => s + x, 0) * 100 / v.length) + "%" : "–";
  };
  const solvedAll = new Set(all.map(x => x.qid)).size;
  const avg = el("tr", { class: "avg", title: "강별 정답률의 평균(푼 기록이 있는 강만, 강마다 같은 무게)" },
    el("td", {}, "평균"), el("td", {}, `${solvedAll}/${QS.length}`),
    el("td", {}, meanOf(() => true)), el("td", {}, meanOf(x => x.kind !== "code")), el("td", {}, meanOf(x => x.kind === "code")));
  page.append(el("h2", {}, "강별"), el("table", { class: "stats" },
    el("thead", {}, el("tr", {}, ["강", "푼 문항", "정답률", "개념", "코드"].map(h => el("th", {}, h)))), el("tbody", {}, rows),
    el("tfoot", {}, avg)));
  const wrongBy = {};
  for (const a of all) if (!a.correct && a.concept) wrongBy[a.concept] = (wrongBy[a.concept] || 0) + 1;
  const repeat = Object.entries(wrongBy).filter(([, n]) => n >= 2).sort((a, b) => b[1] - a[1]);
  // 개념 이해도 — 개념 카드의 '앎·헷갈림·모름'(데스크·대화 스킬에서 남긴 표시와 풀이 결과)
  const LV = ["모름", "헷갈림", "앎"];
  const lecCards = l => Object.values(CARDS).filter(c => c.lec === l.lec && isConceptCard(c));
  const crow = LECS.filter(l => lecCards(l).length).map(l => {
    const n = { 0: 0, 1: 0, 2: 0, none: 0 };
    for (const c of lecCards(l)) { const lv = cardState(c.id).level; n[lv == null ? "none" : lv]++; }
    return el("tr", {}, el("td", {}, `${l.lec}강 ${l.title}`), el("td", {}, String(n[2])),
      el("td", {}, String(n[1])), el("td", {}, String(n[0])), el("td", {}, String(n.none)));
  });
  if (crow.length) {
    page.append(el("h2", {}, "개념 이해도"), el("table", { class: "stats" },
      el("thead", {}, el("tr", {}, ["강", "앎", "헷갈림", "모름", "안 봄"].map(h => el("th", {}, h)))),
      el("tbody", {}, crow)));
  }
  // 다시 볼 개념 — 헷갈림·모름(모름 먼저), 누르면 그 카드로
  const weak = Object.values(CARDS).filter(isConceptCard)
    .map(c => ({ c, lv: cardState(c.id).level })).filter(x => x.lv === 0 || x.lv === 1)
    .sort((a, b) => a.lv - b.lv || a.c.lec - b.c.lec);
  page.append(el("h2", {}, "다시 볼 개념", el("span", { class: "count" }, `${weak.length}개 · 모름 먼저`)));
  if (!weak.length) page.append(el("p", { class: "muted" }, "헷갈림·모름으로 남은 개념이 없습니다."));
  else page.append(el("ul", { class: "weak" }, weak.map(({ c, lv }) => el("li", {},
    el("span", { class: "chip " + (lv === 0 ? "warn" : "gray") }, LV[lv]), " ",
    el("button", { onclick: () => openCard(c) }, `${c.lec}강 ${c.name}`)))));
  page.append(el("h2", {}, "반복해서 틀린 개념"));
  if (!repeat.length) page.append(el("p", { class: "muted" }, "아직 없습니다."));
  else page.append(el("ul", { class: "repeat" }, repeat.map(([id, n]) => {
    const c = CARDS[id];
    // 그 개념에서 틀린 문제 — 펼치면 바로 보이고, 그 자리에서 다시 풀 수 있다
    const qids = [...new Set(all.filter(a => a.concept === id && !a.correct).map(a => a.qid))].filter(qid => Q[qid]);
    const list = el("div", { class: "wrong-list", hidden: !statsOpen.has(id) },
      qids.map(qid => wrongRow(qid, all)),
      qids.length > 1 ? el("button", { class: "primary", onclick: () => startPractice({ ids: qids }) }, `이 문제들 다시 풀기 (${qids.length})`) : null);
    const label = () => `틀린 문제 ${qids.length}개 ${list.hidden ? "▾" : "▴"}`;
    const tg = el("button", { class: "toggle", "aria-expanded": String(!list.hidden), onclick: () => {
      list.hidden = !list.hidden;
      if (list.hidden) statsOpen.delete(id); else statsOpen.add(id);
      tg.textContent = label();
      tg.setAttribute("aria-expanded", String(!list.hidden));
    } }, "");
    tg.textContent = label();
    return el("li", {}, el("button", { onclick: () => openCard(c) }, `${c.lec}강 ${c.name}`), ` — ${n}번 틀림 `,
      qids.length ? tg : null, list);
  })));
  const rounds = {};
  for (const a of all) if (a.round && a.round !== "연습" && a.round !== "대화") (rounds[a.round] ||= []).push(a);
  const rlist = Object.entries(rounds).sort((a, b) => (b[1][0].at || 0) - (a[1][0].at || 0)).slice(0, 15);
  page.append(el("h2", {}, "최근 세트"));
  if (!rlist.length) page.append(el("p", { class: "muted" }, "아직 없습니다."));
  else page.append(el("table", { class: "stats" }, el("thead", {}, el("tr", {}, ["세트", "날짜", "점수"].map(h => el("th", {}, h)))),
    el("tbody", {}, rlist.map(([r, a]) => el("tr", {}, el("td", {}, r), el("td", {}, a[0].date || ""), el("td", {}, `${a.filter(x => x.correct).length}/${a.length}`))))));
  page.append(el("div", { class: "row", style: "margin-top:18px" },
    el("button", {
      onclick: () => {
        const blob = new Blob([store.events.map(e => JSON.stringify(e)).join("\n")], { type: "application/json" });
        const a = el("a", { href: URL.createObjectURL(blob), download: `풀이기록-${D.course}.jsonl` });
        document.body.append(a); a.click(); a.remove();
      },
    }, "기록 내보내기")));
}

/* ───────── 시작 ───────── */
document.addEventListener("keydown", e => {
  if (ui.view !== "practice" || e.target.matches("input, textarea, select")) return;
  if (["1", "2", "3", "4"].includes(e.key)) {
    const q = filtered()[ui.pIndex];
    if (q) { e.preventDefault(); choose(q, Number(e.key)); }
  } else if (e.key === "?" || e.key === "/") {
    const u = $("#unsure"); if (u && !u.disabled) { u.checked = !u.checked; e.preventDefault(); }
  } else if (e.key === "ArrowRight" || e.key === "Enter") { step(1); }
  else if (e.key === "ArrowLeft") { step(-1); }
});
for (const b of document.querySelectorAll(".tabs button")) b.addEventListener("click", () => { if (b.dataset.view === "practice" && !kept.practice) practiceList = null; go(b.dataset.view); });
(async function start() {
  $("#course-name").textContent = D.course ? D.course + " · 학습 데스크" : "학습 데스크";
  document.title = (D.course || "학습") + " 데스크";
  $("#built").textContent = D.built ? "만든 시각 " + D.built : "";
  await loadEvents();
  applyFixes();
  if (store.mode === "server" && LECS.some(l => l.no_note)) { await noteStatus(); if (noteJob.running != null) watchNote(); }
  paintSaveMode();
  render();
})();
