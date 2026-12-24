// Pagatica product page: live previews of the app (made-up book), and download links from the latest release.
"use strict";

const REPO = "TariqMK/Pagatica";
const ASSET = { windows: /windows-x64\.exe$/i, macos: /macos-arm64\.zip$/i, linux: /linux-x64\.tar\.gz$/i };
const OS_NAME = { windows: "Windows", macos: "macOS", linux: "Linux" };
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const $ = (id) => document.getElementById(id);

// ---- Downloads ----------------------------------------------------------------------------------

function detectOS() {
  const platform = (navigator.userAgentData?.platform || navigator.platform || "").toLowerCase();
  const ua = navigator.userAgent.toLowerCase();
  if (/android|iphone|ipad|ipod/.test(ua)) return null; // Phones and tablets get no direct download.
  if (platform.includes("win")) return "windows";
  if (platform.includes("mac")) return "macos";
  if (platform.includes("linux")) return "linux";
  return null;
}

async function wireDownloads() {
  const os = detectOS();
  const hero = $("hero-download");
  if (os) {
    hero.textContent = `Download for ${OS_NAME[os]}`;
    document.querySelector(`.platform[data-os="${os}"]`)?.classList.add("detected");
  }
  try {
    const res = await fetch(`https://api.github.com/repos/${REPO}/releases/latest`,
      { headers: { Accept: "application/vnd.github+json" } });
    if (!res.ok) return;
    const rel = await res.json();
    for (const [key, pattern] of Object.entries(ASSET)) {
      const asset = rel.assets?.find((a) => pattern.test(a.name));
      if (!asset) continue;
      const card = document.querySelector(`.platform[data-os="${key}"]`);
      card.href = asset.browser_download_url;
      card.querySelector(".size").textContent = `${(asset.size / 1048576).toFixed(0)} MB`;
      if (key === os) hero.href = asset.browser_download_url;
    }
    const date = new Date(rel.published_at).toLocaleDateString("en-GB",
      { day: "numeric", month: "short", year: "numeric" });
    $("dl-version").textContent = `${rel.tag_name} · released ${date}`;
    $("hero-meta").textContent = `${rel.tag_name} · Free · Windows, macOS, Linux · Offline · No tracking`;
    $("side-version").textContent = rel.tag_name;
  } catch {
    // Offline, rate-limited (60 requests an hour) or no release yet: change nothing.
  }
}

// ---- Shared ------------------------------------------------------------------------------------

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const words = (s) => (s.trim() ? s.trim().split(/\s+/).length : 0);

/** Runs fn every ms, skipping ticks while the tab is hidden. */
function every(ms, fn) {
  setInterval(() => { if (!document.hidden) fn(); }, ms);
}

// ---- Hero: typing in the editor, the page follows ----------------------------------------------

const LINE = "She trimmed the wick. She wound the clockwork. She lit the lamp at **17:42**, exactly, and wrote it down.";
const CHAPTER_WORDS = 123; // "The lamp room" with LINE in full
const BOOK_WORDS = 331;

function editorHTML(text) {
  // Markdown symbols stay visible but quiet, as in the app's editor.
  return esc(text).replace(/\*\*/g, '<span class="mk">**</span>');
}

function pageHTML(text) {
  // A half-typed "**" is markup in progress, not text: leave it off the page.
  const parts = esc(text.replace(/(^|[^*])\*$/, "$1")).split("**");
  return parts.map((p, i) => (i % 2 ? `<b>${p}</b>` : p)).join("");
}

function showTyped(n) {
  const text = LINE.slice(0, n);
  $("ed-typed").innerHTML = editorHTML(text);
  $("pv-typed").innerHTML = pageHTML(text);
  const count = CHAPTER_WORDS - words(LINE.replace(/\*/g, "")) + words(text.replace(/\*/g, ""));
  $("hero-count").textContent = `${count} words`;
  $("hero-count-side").textContent = count;
  $("hero-total").textContent = `${BOOK_WORDS - CHAPTER_WORDS + count} words`;
}

function startHero() {
  if (REDUCED) { showTyped(LINE.length); return; }
  let n = 0;
  let hold = 0;
  showTyped(0);
  every(60, () => {
    if (n < LINE.length) {
      n += 1;
      showTyped(n);
    } else if (++hold > 60) { // about 3.5 seconds on the finished paragraph
      n = 0;
      hold = 0;
      showTyped(0);
    }
  });
}

// ---- Markdown to page --------------------------------------------------------------------------

function startMarkdown() {
  const panel = document.querySelector(".md-demo");
  let k = 0;
  const show = () => {
    panel.querySelectorAll("[data-k]").forEach((el) => el.classList.toggle("hl", Number(el.dataset.k) === k));
  };
  show();
  if (REDUCED) return;
  every(2400, () => { k = (k + 1) % 5; show(); });
}

// ---- Reading styles (values from pagatica/styles.py) -------------------------------------------

const STYLES = [
  { key: "classic", summary: "Serif, indented paragraphs", em: 1.0 },
  { key: "modern", summary: "Sans serif, spaced paragraphs", em: 1.0 },
  { key: "large", summary: "Serif, larger type", em: 1.25 },
  { key: "compact", summary: "Serif, tighter lines", em: 0.95 },
];

function startStyles() {
  const page = $("style-page");
  const tabs = document.querySelectorAll(".seg [data-s]");
  let i = 0;
  const show = () => {
    const s = STYLES[i];
    page.className = `page page-${s.key}`;
    page.style.fontSize = `${14 * s.em}px`;
    tabs.forEach((t) => t.classList.toggle("on", t.dataset.s === s.key));
    $("style-caption").textContent = s.summary;
  };
  show();
  if (REDUCED) return;
  every(3000, () => { i = (i + 1) % STYLES.length; show(); });
}

// ---- Pictures: side and size ---------------------------------------------------------------------

const PLACES = [["left", 25], ["left", 36], ["center", 36], ["right", 36], ["right", 25], ["center", 25]];

function startPictures() {
  let i = 0;
  const show = () => {
    const [side, width] = PLACES[i];
    $("pic-page").dataset.side = side;
    $("pic").style.setProperty("--w", width);
    $("pic-track").style.width = `${width}%`;
    $("pic-pct").textContent = `${width}%`;
    document.querySelectorAll(".pic-seg span").forEach((s) => s.classList.toggle("on", s.dataset.p === side));
  };
  show();
  if (REDUCED) return;
  every(2400, () => { i = (i + 1) % PLACES.length; show(); });
}

// ---- Spell check: underlined, menu, chosen, corrected -------------------------------------------

function startSpelling() {
  const demo = $("spell");
  let step = 0;
  const show = () => { demo.dataset.step = step; };
  if (REDUCED) { step = 1; show(); return; }
  show();
  every(1500, () => { step = (step + 1) % 5; show(); });
}

// ---- Check Book --------------------------------------------------------------------------------
// Two runs on a loop: the first finds a broken link, the second (after the fix) finds nothing.

function startCheck() {
  const h = $("check-h");
  const sub = $("check-sub");
  const bar = $("check-bar");
  const row = $("check-row");
  const barBox = bar.parentElement;
  const checking = (step) => {
    barBox.classList.remove("is-hidden");
    h.textContent = "Checking the book";
    sub.textContent = step <= 5 ? `Chapter ${step} of 5` : "Running the official EPUB checker";
    bar.style.transform = `scaleX(${Math.min(step, 6) / 6})`;
  };
  const warning = () => {
    barBox.classList.add("is-hidden");
    h.textContent = "1 warning";
    sub.textContent = "The book can be exported. One button takes you to the chapter.";
    row.classList.remove("is-hidden");
  };
  const clean = () => {
    barBox.classList.add("is-hidden");
    h.textContent = "No problems found";
    sub.textContent = "The book and the EPUB file it makes pass every check.";
    row.classList.add("is-hidden");
  };
  if (REDUCED) { warning(); return; }
  let t = 0;
  const tick = () => {
    if (t === 0 || t === 13) row.classList.add("is-hidden");
    if (t < 6) checking(t + 1);
    else if (t < 13) warning();
    else if (t < 19) checking(t - 12);
    else clean();
    t = (t + 1) % 25;
  };
  tick();
  every(1000, tick);
}

// ---- Import and order --------------------------------------------------------------------------

const CHAPTERS = [
  ["Arrival", 139], ["The lamp room", 123], ["Low tide", 38], ["Letters", 20], ["The north wind", 11],
];
const ROW = 32;

function startImport() {
  const list = $("chapters");
  const files = [...document.querySelectorAll("#files li")];
  let rows = [];
  let order = [];

  const place = () => {
    order.forEach((ci, pos) => {
      const li = rows[ci];
      li.style.setProperty("--y", `${pos * ROW}px`);
      li.style.transform = `translateY(${pos * ROW}px)`;
      li.querySelector(".n").textContent = pos + 1;
    });
    const total = order.reduce((sum, ci) => sum + CHAPTERS[ci][1], 0);
    $("imp-total").textContent = `${total} words`;
  };
  const add = (ci) => {
    const li = document.createElement("li");
    li.innerHTML = `<span class="n"></span><span class="t">${CHAPTERS[ci][0]}</span><span class="c">${CHAPTERS[ci][1]}</span>`;
    li.classList.add("enter");
    li.style.setProperty("--y", `${order.length * ROW}px`);
    list.appendChild(li);
    rows[ci] = li;
    order.push(ci);
    place();
    li.style.transform = "";
    requestAnimationFrame(() => requestAnimationFrame(() => {
      li.classList.remove("enter");
      li.style.transform = `translateY(${(order.indexOf(ci)) * ROW}px)`;
    }));
  };
  const reset = () => {
    list.innerHTML = "";
    rows = [];
    order = [];
    files.forEach((f) => f.classList.remove("taking"));
    $("imp-total").textContent = "0 words";
  };

  if (REDUCED) { CHAPTERS.forEach((_, ci) => add(ci)); rows.forEach((r) => r.classList.remove("enter")); place(); return; }

  let t = 0;
  const tick = () => {
    files.forEach((f, i) => f.classList.toggle("taking", t >= 1 && t <= 5 && i === t - 1));
    if (t === 0) reset();
    else if (t <= 5) add(t - 1);
    else if (t === 7) { rows[3].classList.add("drag"); }
    else if (t === 8) { order = [0, 1, 3, 2, 4]; place(); }
    else if (t === 9) { rows[3].classList.remove("drag"); }
    else if (t === 12) { order = [0, 1, 2, 3, 4]; place(); } // Edit › Undo puts it back
    t = (t + 1) % 16;
  };
  tick();
  every(1000, tick);
}

// ---- Start -------------------------------------------------------------------------------------

wireDownloads();
startHero();
startMarkdown();
startStyles();
startPictures();
startSpelling();
startCheck();
startImport();
