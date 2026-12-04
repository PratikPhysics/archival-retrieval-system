/* Archival Retrieval System — front end */
(() => {
  "use strict";

  const ICONS = {
    all: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
    pdf: '<svg viewBox="0 0 24 24"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/></svg>',
    image: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg>',
    video: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="13" height="14" rx="2"/><path d="m16 10 5-3v10l-5-3"/></svg>',
    document: '<svg viewBox="0 0 24 24"><path d="M6 3h9l4 4v14H6z"/><path d="M9 9h6M9 13h7M9 17h7"/></svg>',
    graph: '<svg viewBox="0 0 24 24"><circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="7" r="2.5"/><circle cx="12" cy="17" r="2.5"/><circle cx="4" cy="16" r="1.6"/><path d="M8.3 7.2 15.6 7M7.2 8.2l3.6 6.6M16.8 9.2l-3.6 5.7M5.4 14.6l.4-6"/></svg>',
    search: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    ask: '<svg viewBox="0 0 24 24"><path d="M4 5h16v11H9l-5 4z"/><path d="M9.5 9.2a2.5 2.5 0 1 1 3.3 2.4c-.5.2-.8.6-.8 1.1v.3M12 14.6v.1"/></svg>',
    timeline: '<svg viewBox="0 0 24 24"><path d="M3 12h18"/><circle cx="7" cy="12" r="2"/><circle cx="14" cy="12" r="2"/><path d="M7 10V5M14 14v5M19 12v0"/><circle cx="20" cy="12" r="1"/></svg>',
    dupes: '<svg viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>',
    camera: '<svg viewBox="0 0 24 24"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>',
    person: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4.5-6 8-6s7 2 8 6"/></svg>',
    org: '<svg viewBox="0 0 24 24"><path d="M3 21h18M5 21V10l7-5 7 5v11M9 21v-6h6v6"/></svg>',
    place: '<svg viewBox="0 0 24 24"><path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>',
  };
  const ETYPE = { person: "People", org: "Organisations", place: "Places" };
  const KIND = {
    pdf: { label: "PDF", plural: "PDFs" }, image: { label: "Photo", plural: "Photographs" },
    video: { label: "Video", plural: "Videos" }, document: { label: "Document", plural: "Documents" },
  };
  const BROWSER_VIDEO = new Set(["mp4", "m4v", "webm", "mov", "ogg"]);

  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const api = async (url, opts) => { const r = await fetch(url, opts); if (!r.ok) throw new Error(r.status); return r.json(); };

  const state = {
    view: "all", q: "", mode: "smart", min: 0.25, sort: "name", kindFilter: null,
    results: [], lastBuilt: null, counts: {}, searchIds: new Set(), selected: null,
    example: null,   // {title, sub, results} when showing "similar to…", image search or a person's items
  };
  const LIST_VIEWS = new Set(["all", "pdf", "image", "video", "document", "duplicates"]);

  $$("[data-icon]").forEach((el) => (el.innerHTML = ICONS[el.dataset.icon] || ""));

  // ------------------------------------------------------------------ formatting
  const fmtSize = (b) => b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB` : b < 1073741824 ? `${(b / 1048576).toFixed(1)} MB` : `${(b / 1073741824).toFixed(2)} GB`;
  const fmtDur = (s) => { s = Math.round(s || 0); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60; return (h ? `${h}:${String(m).padStart(2, "0")}` : `${m}`) + `:${String(x).padStart(2, "0")}`; };
  function metaLine(d) {
    const m = d.meta || {}, p = [];
    if (d.kind === "pdf" && m.pages) p.push(`${m.pages} page${m.pages > 1 ? "s" : ""}`);
    if (d.kind === "video" && m.duration) p.push(fmtDur(m.duration));
    if ((d.kind === "image" || d.kind === "video") && m.width) p.push(`${m.width}×${m.height}`);
    if (d.kind === "document" && m.words) p.push(`${m.words.toLocaleString()} words`);
    p.push(fmtSize(d.size));
    p.push(d.ext.toUpperCase());
    return p.join(" · ");
  }
  function highlight(text, q) {
    let out = esc(text);
    const terms = [...new Set(q.toLowerCase().split(/[^a-z0-9\-']+/).filter((t) => t.length > 2))]
      .map((t) => (t.length > 4 && t.endsWith("s") ? t.slice(0, -1) : t));
    if (!terms.length) return out;
    const re = new RegExp(`\\b(${terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})[a-z]*`, "gi");
    return out.replace(re, "<mark>$&</mark>");
  }
  function thumbHtml(d, cls = "") {
    const inner = d.thumb
      ? `<img loading="lazy" src="/thumb/${d.id}" alt="">`
      : `<div class="ph"><span class="ico">${ICONS[d.kind] || ICONS.document}</span>${esc(d.ext)}</div>`;
    const extra = d.kind === "video" ? `<div class="play"></div>${d.meta?.duration ? `<span class="dur">${fmtDur(d.meta.duration)}</span>` : ""}` : "";
    return `<div class="thumb ${d.kind} ${cls}">${inner}${extra}<span class="badge ${d.kind}">${KIND[d.kind]?.label || d.kind}</span></div>`;
  }
  const tagsHtml = (d, n = 4) => {
    const t = [...(d.tags || []), ...(d.keywords || [])].filter((v, i, a) => a.indexOf(v) === i).slice(0, n);
    return t.length ? `<div class="tags">${t.map((x) => `<span class="tag" data-q="${esc(x)}">${esc(x)}</span>`).join("")}</div>` : "";
  };

  // ------------------------------------------------------------------ status polling
  async function pollStatus() {
    let s;
    try { s = await api("/api/status"); } catch { setTimeout(pollStatus, 3000); return; }
    state.counts = s.counts || {};
    for (const [k, v] of Object.entries(state.counts)) { const el = $(`[data-count="${k}"]`); if (el) el.textContent = v; }
    const eng = $("#engine");
    eng.className = `engine ${s.mode}`;
    $("#engineText").textContent = s.mode === "ai" ? (s.clip ? "AI search · text + vision" : "AI search · text only") : s.state === "loading" ? "Lite search · AI models loading…" : "Lite search (offline)";
    eng.title = s.mode === "ai" ? "Contextual search with sentence embeddings" + (s.clip ? " and CLIP image understanding" : "")
      : `AI models not loaded — using TF-IDF/LSA. ${s.model_error || ""}`;
    const busy = ["starting", "loading", "indexing"].includes(s.state);
    $("#statusText").textContent = busy ? s.message : s.state === "error" ? s.message : `${s.counts.all} items · indexed ${s.last_built ? s.last_built.slice(11, 16) : ""}`;
    $("#statusText").title = (s.errors || []).join("\n") || s.message;
    $("#statusBar").style.width = `${Math.round((busy ? s.progress : 1) * 100)}%`;
    if (s.last_built && s.last_built !== state.lastBuilt) {
      state.lastBuilt = s.last_built;
      refresh();
    }
    setTimeout(pollStatus, busy ? 900 : 4000);
  }

  // ------------------------------------------------------------------ views
  function setView(view, keepExample = false) {
    state.view = view;
    state.kindFilter = null;
    if (!keepExample) state.example = null;
    $$("#nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    const sec = view === "graph" ? "graphView" : view === "ask" ? "askView" : view === "timeline" ? "timelineView" : "listView";
    ["listView", "graphView", "askView", "timelineView"].forEach((id) => $("#" + id).classList.toggle("hidden", id !== sec));
    if (view === "graph") Graph.show();
    else if (view === "ask") Ask.show();
    else if (view === "timeline") Timeline.load();
    else refresh();
  }

  async function refresh() {
    if (state.view === "graph") { Graph.load(); return; }
    if (state.view === "ask") return;
    if (state.view === "timeline") { Timeline.load(); return; }
    if (state.example) return renderExample();
    if (state.view === "duplicates") return renderDuplicates();
    if (state.q.trim()) return runSearch();
    const kind = state.view === "all" ? null : state.view;
    $("#viewTitle").textContent = kind ? KIND[kind].plural : "All items";
    $("#kindChips").innerHTML = "";
    $("#sort").classList.remove("hidden");
    let items = [];
    try { items = await api(`/api/items?kind=${kind || "all"}&sort=${state.sort}`); } catch {}
    $("#viewSub").textContent = `${items.length} item${items.length === 1 ? "" : "s"} in the archive`;
    const grid = $("#grid");
    grid.className = "grid";
    grid.innerHTML = items.map((d) => `
      <button class="card" data-id="${d.id}">
        ${thumbHtml(d)}
        <div class="card-body">
          <div class="card-title" title="${esc(d.title)}">${esc(d.title)}</div>
          <div class="card-meta" title="${esc(d.rel)}">${esc(metaLine(d))}</div>
          ${tagsHtml(d, 3)}
        </div>
      </button>`).join("");
    showEmpty(items.length === 0, kind);
  }

  function showEmpty(isEmpty, kind, searching = false) {
    const el = $("#empty");
    el.classList.toggle("hidden", !isEmpty);
    if (!isEmpty) return;
    if (searching) {
      el.innerHTML = `<h2>Nothing relevant found</h2><p>Try different words, switch to <b>Meaning</b> mode, or lower the relevance slider.</p>`;
    } else if (!state.counts.all) {
      el.innerHTML = `<h2>The archive is empty</h2><p>Put PDFs, photos, videos or documents into the <code>data</code> folder.<br>New files are picked up automatically.</p><p><button class="primary" id="emptyOpen">Open data folder</button></p>`;
      $("#emptyOpen").onclick = openDataFolder;
    } else {
      el.innerHTML = `<h2>No ${KIND[kind]?.plural.toLowerCase() || "items"} yet</h2><p>Add some to the data folder and they will appear here.</p>`;
    }
  }

  // ------------------------------------------------------------------ search
  let searchTimer = null, searchSeq = 0;
  function scheduleSearch(delay = 350) {
    clearTimeout(searchTimer);
    state.example = null;
    if (!LIST_VIEWS.has(state.view) && state.view !== "graph" || state.view === "duplicates") {
      if (state.q.trim()) { setView("all"); return; }
    }
    searchTimer = setTimeout(() => { if (state.view === "graph") Graph.highlightSearch(); else refresh(); }, delay);
  }

  async function fetchSearch() {
    const kinds = KIND[state.view] ? state.view : "";
    const url = `/api/search?q=${encodeURIComponent(state.q)}&mode=${state.mode}&min=${state.min}&kinds=${kinds}`;
    return api(url);
  }

  async function runSearch() {
    const seq = ++searchSeq;
    $("#viewTitle").textContent = "Searching…";
    let res = [];
    try { res = await fetchSearch(); } catch {}
    if (seq !== searchSeq) return;
    state.results = res;
    state.searchIds = new Set(res.map((r) => r.id));
    renderResults();
  }

  function renderResults() {
    const res = state.results;
    const scope = KIND[state.view] ? KIND[state.view].plural.toLowerCase() : "the whole archive";
    $("#viewTitle").innerHTML = `Results for “${esc(state.q)}”`;
    const modeName = { smart: "meaning + keywords", semantic: "meaning only", keyword: "exact words" }[state.mode];
    $("#viewSub").textContent = `${res.length} relevant item${res.length === 1 ? "" : "s"} in ${scope} · ${modeName}`;
    $("#sort").classList.add("hidden");
    // type chips (only when searching everything)
    const chips = $("#kindChips");
    if (state.view === "all" && res.length) {
      const c = {};
      res.forEach((r) => (c[r.kind] = (c[r.kind] || 0) + 1));
      chips.innerHTML = `<button class="chip ${!state.kindFilter ? "on" : ""}" data-kind="">All ${res.length}</button>` +
        Object.keys(KIND).filter((k) => c[k]).map((k) =>
          `<button class="chip ${state.kindFilter === k ? "on" : ""}" data-kind="${k}"><span class="sw" style="background:var(--${k})"></span>${KIND[k].plural} ${c[k]}</button>`).join("");
    } else chips.innerHTML = "";
    const shown = state.kindFilter ? res.filter((r) => r.kind === state.kindFilter) : res;
    const grid = $("#grid");
    grid.className = "grid results";
    grid.innerHTML = shown.map((r) => resultCard(r, state.q)).join("");
    showEmpty(shown.length === 0, null, true);
  }

  function resultCard(r, q = "") {
    const where = r.page ? `page ${r.page}` : r.at != null ? `best frame at ${fmtDur(r.at)}` : "";
    const date = r.date_label && !r.undated ? `<span class="date-pill">${esc(r.date_label)}</span>` : "";
    const score = r.score != null
      ? `<div class="score"><span>${Math.round(r.score * 100)}%</span><div class="meter"><div style="width:${Math.round(r.score * 100)}%"></div></div></div>` : "";
    return `
      <button class="card result" data-id="${r.id}" data-page="${r.page || ""}" data-at="${r.at ?? ""}">
        ${thumbHtml(r)}
        <div class="card-body">
          <div class="card-title">${highlight(r.title, q)}</div>
          <div class="card-meta">${date}${esc(r.rel)} · ${esc(metaLine(r))}</div>
          ${r.snippet ? `<div class="snippet">${highlight(r.snippet, q)}</div>` : ""}
          <div class="why">${(r.why || []).map((w) => `<span class="pill">${esc(w)}</span>`).join("")}${where ? `<span>${esc(where)}</span>` : ""}${tagsHtml(r, 4).replace('class="tags"', 'class="tags" style="margin:0"')}</div>
        </div>
        ${score}
      </button>`;
  }

  // ------------------------------------------------------------------ "show me items like…" result lists
  function showExample(title, sub, results) {
    state.q = ""; $("#q").value = "";
    state.example = { title, sub, results };
    const target = LIST_VIEWS.has(state.view) && state.view !== "duplicates" ? state.view : "all";
    if (target !== state.view || $("#listView").classList.contains("hidden")) setView(target, true);
    else renderExample();
  }
  function renderExample() {
    const ex = state.example;
    $("#viewTitle").textContent = ex.title;
    $("#viewSub").textContent = ex.sub || `${ex.results.length} item${ex.results.length === 1 ? "" : "s"}`;
    $("#sort").classList.add("hidden");
    $("#kindChips").innerHTML = `<button class="chip" id="clearExample">✕ Back to library</button>`;
    $("#clearExample").onclick = () => { state.example = null; refresh(); };
    const grid = $("#grid");
    grid.className = "grid results";
    grid.innerHTML = ex.results.map((r) => resultCard(r)).join("");
    const el = $("#empty");
    el.classList.toggle("hidden", ex.results.length > 0);
    el.innerHTML = `<h2>Nothing similar found</h2><p>No other item in the archive is close enough.</p>`;
  }
  async function findSimilar(id, title, page) {
    let res = [];
    try { res = await api(`/api/similar/${id}${page ? `?page=${page}` : ""}`); } catch {}
    showExample(page ? `Pages like page ${page} of “${title}”` : `Similar to “${title}”`,
      page ? `${res.length} passages from other items` : `${res.length} items with related content or look`, res);
  }
  async function showEntity(key) {
    let e;
    try { e = await api(`/api/entity/${encodeURIComponent(key)}`); } catch { return; }
    showExample(e.name, `${ETYPE[e.label]?.replace(/s$/, "") || e.label} · mentioned in ${e.items.length} item${e.items.length === 1 ? "" : "s"}`, e.items);
  }
  async function searchByImage(file) {
    if (!file || !file.type.startsWith("image/")) return;
    const fd = new FormData();
    fd.append("image", file);
    $("#viewTitle").textContent = "Looking for similar pictures…";
    let res = [];
    try {
      const r = await fetch("/api/search-image", { method: "POST", body: fd });
      res = await r.json();
      if (res.error) { alert(res.error); return; }
    } catch { return; }
    showExample(`Items like “${file.name}”`, `${res.length} items that look similar or show the same subject`, res);
  }

  // ------------------------------------------------------------------ duplicates
  async function renderDuplicates() {
    let groups = [];
    try { groups = await api("/api/duplicates"); } catch {}
    $("#viewTitle").textContent = "Possible duplicates";
    $("#viewSub").textContent = groups.length ? `${groups.length} group${groups.length === 1 ? "" : "s"} of near-identical items — review and delete extra copies in the data folder if you wish`
      : "No duplicates found";
    $("#sort").classList.add("hidden");
    $("#kindChips").innerHTML = "";
    const grid = $("#grid");
    grid.className = "dupe-list";
    grid.innerHTML = groups.map((g) => `
      <div class="dupe-group">
        <div class="dupe-reason">${esc(g.reason)}</div>
        <div class="dupe-items">${g.items.map((d) => `
          <button class="card" data-id="${d.id}">${thumbHtml(d)}
            <div class="card-body"><div class="card-title">${esc(d.title)}</div><div class="card-meta" title="${esc(d.rel)}">${esc(d.rel)}</div><div class="card-meta">${esc(metaLine(d))} · ${esc(d.modified)}</div></div>
          </button>`).join("")}</div>
      </div>`).join("");
    const el = $("#empty");
    el.classList.toggle("hidden", groups.length > 0);
    el.innerHTML = `<h2>No duplicates</h2><p>Every item in the archive looks unique.</p>`;
  }

  // ------------------------------------------------------------------ detail drawer
  async function openItem(id, opts = {}) {
    let d;
    try { d = await api(`/api/item/${id}`); } catch { return; }
    state.selected = id;
    $$(".card").forEach((c) => c.classList.toggle("sel", c.dataset.id === id));
    let preview = "";
    if (d.kind === "image") preview = `<img src="/media/${d.id}" alt="">`;
    else if (d.kind === "video") {
      preview = BROWSER_VIDEO.has(d.ext)
        ? `<video id="vid" controls preload="metadata" src="/media/${d.id}" ${d.thumb ? `poster="/thumb/${d.id}"` : ""}></video>`
        : `${d.thumb ? `<img src="/thumb/${d.id}" alt="">` : ""}<div class="note">.${esc(d.ext)} can’t play inside the app — use “Open”.</div>`;
    } else if (d.kind === "pdf") {
      const total = d.meta?.pages || 1, start = Math.min(Number(opts.page) || 1, total);
      preview = `<div class="pdfview" data-page="${start}" data-total="${total}"><img id="pdfImg" src="/pdfpage/${d.id}/${start}" alt="PDF page">
        <div class="pager"><button data-pg="-1" title="Previous page">‹</button><span id="pgLbl">Page ${start} of ${total}</span><button data-pg="1" title="Next page">›</button><button class="pg-like" id="pgLike" title="Find passages in other items that are like this page">Pages like this</button></div></div>`;
    }
    else preview = `<div class="doc-text">${esc(d.preview || "No text extracted.")}${(d.preview || "").length >= 600 ? "…" : ""}</div>`;

    const m = d.meta || {};
    const rows = [["Type", `${KIND[d.kind]?.label} (.${d.ext})`], ["Date", d.undated ? "Unknown (file modified " + d.modified + ")" : `${d.date_label} (from ${d.date_source})`],
      ["Location", d.rel], ["Size", fmtSize(d.size)], ["Modified", d.modified]];
    if (m.pages) rows.push(["Pages", m.pages]);
    if (m.author) rows.push(["Author", m.author]);
    if (m.duration) rows.push(["Duration", fmtDur(m.duration)]);
    if (m.width) rows.push(["Dimensions", `${m.width} × ${m.height}`]);
    if (m.taken) rows.push(["Taken", m.taken]);
    if (m.camera) rows.push(["Camera", m.camera]);
    if (m.words) rows.push(["Words", m.words.toLocaleString()]);
    if (m.scanned) rows.push(["Note", "Scanned PDF (analysed visually)"]);
    if (d.topic) rows.push(["Topic group", d.topic]);

    const frames = d.kind === "video" && BROWSER_VIDEO.has(d.ext) && d.frame_times?.length
      ? `<div class="d-sec"><h3>Jump to</h3><div class="frames">${d.frame_times.map((t) => `<button data-t="${t}">${fmtDur(t)}</button>`).join("")}</div></div>` : "";
    const chip = (x) => `<span class="tag" data-q="${esc(x)}">${esc(x)}</span>`;
    $("#drawerBody").innerHTML = `
      <div class="preview">${preview}</div>
      <div class="d-body">
        <div><h2 class="d-title">${esc(d.title)}</h2><div class="d-file">${esc(d.name)}</div></div>
        <div class="d-actions">
          <button class="primary" data-act="open">Open</button>
          <button class="ghost" data-act="reveal">Show in folder</button>
          <button class="ghost" data-act="graph">Show in graph</button>
          <button class="ghost" data-act="similar">Find similar</button>
          <button class="ghost" data-act="ask">Ask about this</button>
        </div>
        ${d.duplicates?.length ? `<div class="dupe-warn"><b>Possible duplicate</b> of ${d.duplicates.map((x) => `<a href="#" data-dup="${x.id}">${esc(x.name)}</a>`).join(", ")} — ${esc(d.duplicates[0].reason)}</div>` : ""}
        ${["person", "org", "place"].map((t) => {
          const list = (d.entities || []).filter((e) => e.label === t);
          return list.length ? `<div class="d-sec"><h3>${ETYPE[t]}</h3><div class="tags">${list.map((e) => `<span class="ent ${t}" data-ent="${esc(e.key)}" title="In ${e.count} item${e.count === 1 ? "" : "s"}"><span class="ico">${ICONS[t]}</span>${esc(e.name)}${e.count > 1 ? `<small>${e.count}</small>` : ""}</span>`).join("")}</div></div>` : "";
        }).join("")}
        ${d.error ? `<div class="err">Could not fully read this file: ${esc(d.error)}</div>` : ""}
        ${d.tags?.length ? `<div class="d-sec"><h3>Seen in ${d.kind === "video" ? "the video" : "the image"}</h3><div class="tags">${d.tags.map(chip).join("")}</div></div>` : ""}
        ${d.keywords?.length ? `<div class="d-sec"><h3>Key topics</h3><div class="tags">${d.keywords.map(chip).join("")}</div></div>` : ""}
        ${frames}
        <dl class="kv">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
        <div class="d-sec"><h3>Connected items</h3>${d.related.length ? d.related.map((r) => `
          <div class="rel" data-id="${r.id}">
            <div class="mini">${r.thumb ? `<img src="/thumb/${r.id}" alt="">` : `<span class="ico">${ICONS[r.kind]}</span>`}</div>
            <div class="t"><div>${esc(r.title)}</div><div>${KIND[r.kind]?.label} · ${Math.round(r.score * 100)}% ${r.via === "visual" ? "visual link" : "related content"}</div></div>
          </div>`).join("") : `<div class="sub">No strong connections yet.</div>`}</div>
      </div>`;
    const drawer = $("#drawer");
    drawer.classList.add("open");
    drawer.setAttribute("aria-hidden", "false");
    const vid = $("#vid");
    if (vid && opts.at) vid.addEventListener("loadedmetadata", () => { vid.currentTime = Number(opts.at); }, { once: true });
    const pv = $(".pdfview", drawer);
    if (pv) {
      const go = (delta) => {
        const total = Number(pv.dataset.total), pg = Math.max(1, Math.min(total, Number(pv.dataset.page) + delta));
        pv.dataset.page = pg;
        $("#pdfImg").src = `/pdfpage/${d.id}/${pg}`;
        $("#pgLbl").textContent = `Page ${pg} of ${total}`;
        $$("[data-pg]", pv).forEach((b) => (b.disabled = (b.dataset.pg === "-1" && pg <= 1) || (b.dataset.pg === "1" && pg >= total)));
      };
      $$("[data-pg]", pv).forEach((b) => (b.onclick = () => go(Number(b.dataset.pg))));
      $("#pgLike").onclick = () => findSimilar(d.id, d.title, Number(pv.dataset.page));
      go(0);
    }
    $$(".frames button").forEach((b) => (b.onclick = () => { const v = $("#vid"); if (v) { v.currentTime = Number(b.dataset.t); v.play(); } }));
    $$(".rel", drawer).forEach((el) => (el.onclick = () => openItem(el.dataset.id)));
    $$("[data-act]", drawer).forEach((b) => (b.onclick = () => {
      const a = b.dataset.act;
      if (a === "open") fetch(`/api/open/${d.id}`, { method: "POST" });
      if (a === "reveal") fetch(`/api/open/${d.id}?reveal=1`, { method: "POST" });
      if (a === "graph") { setView("graph"); Graph.focus(d.id); }
      if (a === "similar") findSimilar(d.id, d.title);
      if (a === "ask") { setView("ask"); Ask.prefill(`What is “${d.title}” about, and how does it relate to the rest of the archive?`); }
    }));
    $$("[data-ent]", drawer).forEach((el) => (el.onclick = () => showEntity(el.dataset.ent)));
    $$("[data-dup]", drawer).forEach((el) => (el.onclick = (ev) => { ev.preventDefault(); openItem(el.dataset.dup); }));
  }
  function closeDrawer() {
    const drawer = $("#drawer");
    drawer.classList.remove("open");
    drawer.setAttribute("aria-hidden", "true");
    const v = $("#vid"); if (v) v.pause();
    state.selected = null;
    $$(".card.sel").forEach((c) => c.classList.remove("sel"));
  }

  function setQuery(q, mode) {
    $("#q").value = q;
    state.q = q;
    if (mode) { state.mode = mode; $$("#mode button").forEach((b) => b.classList.toggle("on", b.dataset.mode === mode)); }
    if (state.view === "graph") Graph.highlightSearch(); else refresh();
  }
  const openDataFolder = () => fetch("/api/open-data-folder", { method: "POST" });

  // ------------------------------------------------------------------ knowledge graph
  const Graph = (() => {
    let network = null, nodesDS = null, edgesDS = null, data = null, physicsOn = true, pendingFocus = null;
    const hidden = new Set();
    const colorOf = (k) => css(`--${k}`) || "#888";

    function legend() {
      const items = [["pdf", "PDFs"], ["image", "Photographs"], ["video", "Videos"], ["document", "Documents"], ["person", "People"], ["org", "Organisations"], ["place", "Places"], ["topic", "Topic hubs"]];
      const shapeCls = { topic: "sq", person: "star", org: "sq", place: "tri" };
      $("#legend").innerHTML = items.map(([k, l]) => `<span data-k="${k}" class="${hidden.has(k) ? "off" : ""}"><i class="${shapeCls[k] || ""}" style="background:${colorOf(k)}"></i>${l}</span>`).join("") +
        `<span style="cursor:default"><i style="background:none;border-top:2px dashed ${css("--ink-3")};border-radius:0;height:0;width:16px"></i>visual link</span>`;
      $$("#legend span[data-k]").forEach((s) => (s.onclick = () => {
        const k = s.dataset.k; hidden.has(k) ? hidden.delete(k) : hidden.add(k); legend();
        if (k === "topic") $("#topics").checked = !hidden.has("topic");
        if (["person", "org", "place"].includes(k)) { applyEntityFilter(); return; }
        load();
      }));
    }

    async function load() {
      const thr = $("#thr").value / 100, per = $("#per").value;
      const kinds = Object.keys(KIND).filter((k) => !hidden.has(k)).join(",");
      const topics = $("#topics").checked && !hidden.has("topic") ? 1 : 0;
      const ents = $("#entities").checked ? 1 : 0;
      try { data = await api(`/api/graph?threshold=${thr}&per_node=${per}&topics=${topics}&entities=${ents}&kinds=${kinds}`); } catch { return; }
      draw();
    }

    function nodeStyle(n) {
      const c = colorOf(n.kind);
      if (n.kind === "topic") {
        return { id: n.id, label: n.label, shape: "box", color: { background: css("--panel"), border: c, highlight: { background: css("--accent-soft"), border: css("--accent") } },
          font: { color: css("--ink-2"), size: 13, face: "Georgia", bold: true }, borderWidth: 1.5, margin: 8, mass: 2,
          title: `Topic: ${n.label}\n${n.members.length} items`, kind: "topic" };
      }
      if (n.kind === "entity") {
        const c2 = colorOf(n.etype);
        return { id: n.id, label: n.label, kind: "entity", etype: n.etype, hidden: hidden.has(n.etype),
          shape: n.etype === "person" ? "star" : n.etype === "org" ? "square" : "triangle", size: 12 + Math.min(14, n.count * 2), mass: 1.5,
          color: { background: c2, border: c2, highlight: { background: c2, border: css("--ink") }, hover: { background: c2, border: css("--ink") } },
          font: { color: css("--ink"), size: 13, bold: true, strokeWidth: 4, strokeColor: css("--bg") },
          title: `${n.label}\n${ETYPE[n.etype]?.replace(/s$/, "") || n.etype} · in ${n.count} items\nClick to highlight · double-click to list them`, members: n.members };
      }
      const size = 14 + Math.min(16, n.degree * 2);
      const tip = `${n.title}\n${KIND[n.kind]?.label} · ${n.name}` + (n.tags.length ? `\nShows: ${n.tags.join(", ")}` : "") + (n.keywords.length ? `\nTopics: ${n.keywords.join(", ")}` : "");
      const base = { id: n.id, label: n.label, title: tip, kind: n.kind, size,
        font: { color: css("--ink"), size: 12, strokeWidth: 3, strokeColor: css("--bg") },
        color: { background: c, border: c, highlight: { background: c, border: css("--ink") }, hover: { background: c, border: css("--ink") } }, borderWidth: 3 };
      if (n.thumb && (n.kind === "image" || n.kind === "video")) return { ...base, shape: "circularImage", image: `/thumb/${n.id}`, brokenImage: undefined };
      return { ...base, shape: n.kind === "pdf" ? "dot" : n.kind === "document" ? "diamond" : "dot" };
    }
    function edgeStyle(e, i) {
      if (e.via === "entity") {
        return { id: `e${i}`, from: e.from, to: e.to, title: `mentions ${e.shared[0]}`, value: 0.3, width: 1,
          color: { color: css("--line-2"), opacity: 0.7, highlight: css("--accent") }, smooth: { type: "continuous" } };
      }
      const isTopic = e.via === "topic";
      const tip = isTopic ? "member of topic" : `${Math.round(e.value * 100)}% related${e.via === "visual" ? " (visual similarity)" : ""}` + (e.shared.length ? `\nShared: ${e.shared.join(", ")}` : "");
      return { id: `e${i}`, from: e.from, to: e.to, title: tip, value: isTopic ? 0.5 : e.value,
        dashes: e.via === "visual" ? [6, 5] : isTopic ? [2, 4] : false,
        color: { color: isTopic ? css("--line-2") : css("--ink-3"), opacity: isTopic ? 0.6 : 0.45, highlight: css("--accent") },
        width: isTopic ? 1 : 1 + e.value * 4, smooth: { type: "continuous" } };
    }

    function draw() {
      const container = $("#graph");
      nodesDS = new vis.DataSet(data.nodes.map(nodeStyle));
      edgesDS = new vis.DataSet(data.edges.map(edgeStyle));
      const docEdges = data.edges.filter((e) => e.via !== "topic" && e.via !== "entity").length;
      const docs = data.nodes.filter((n) => n.kind !== "topic" && n.kind !== "entity").length;
      const entN = data.nodes.filter((n) => n.kind === "entity").length;
      $("#graphInfo").textContent = `${docs} items · ${docEdges} link${docEdges === 1 ? "" : "s"} · ${entN} people, organisations & places — drag to explore, scroll to zoom, click for details`;
      if (network) network.destroy();
      physicsOn = true; $("#physBtn").textContent = "Freeze";
      network = new vis.Network(container, { nodes: nodesDS, edges: edgesDS }, {
        autoResize: true,
        interaction: { hover: true, tooltipDelay: 120, navigationButtons: false, keyboard: false },
        physics: { solver: "forceAtlas2Based", forceAtlas2Based: { gravitationalConstant: -60, centralGravity: 0.008, springLength: 120, springConstant: 0.06, avoidOverlap: 0.4 },
          stabilization: { iterations: 250, fit: true } },
        edges: { scaling: { min: 1, max: 5 }, selectionWidth: 2 },
        nodes: { shapeProperties: { useBorderWithImage: true, interpolation: true } },
      });
      network.on("click", (p) => {
        if (!p.nodes.length) return;
        const id = p.nodes[0];
        if (String(id).startsWith("topic-") || String(id).startsWith("ent:")) {
          const t = data.nodes.find((n) => n.id === id);
          network.selectNodes([id, ...t.members]);
          if (String(id).startsWith("ent:")) $("#graphInfo").textContent = `${t.label} — in ${t.members.length} items (highlighted). Double-click to list them.`;
          return;
        }
        openItem(id);
      });
      network.on("doubleClick", (p) => {
        if (!p.nodes.length) return;
        if (String(p.nodes[0]).startsWith("ent:")) { showEntity(String(p.nodes[0]).slice(4)); return; }
        network.focus(p.nodes[0], { scale: 1.4, animation: true });
      });
      network.once("stabilizationIterationsDone", () => { highlightSearch(); if (pendingFocus) { focus(pendingFocus); pendingFocus = null; } });
      if (!data.nodes.length) $("#graphInfo").textContent = "No items to show yet — add files to the data folder.";
    }

    async function highlightSearch() {
      if (!nodesDS) return;
      const on = $("#hlSearch").checked && state.q.trim();
      let ids = new Set();
      if (on) {
        try { const res = await fetchSearch(); ids = new Set(res.map((r) => r.id)); state.results = res; state.searchIds = ids; } catch {}
      }
      const upd = nodesDS.get().map((n) => {
        if (n.kind === "topic" || n.kind === "entity") return { id: n.id, opacity: on ? 0.35 : 1 };
        const hit = !on || ids.has(n.id);
        return { id: n.id, opacity: hit ? 1 : 0.15, font: { ...n.font, color: hit ? css("--ink") : css("--ink-3") } };
      });
      nodesDS.update(upd);
      $("#graphInfo").textContent = on ? `${ids.size} items match “${state.q}” — highlighted` : $("#graphInfo").textContent.replace(/^.*highlighted$/, "");
    }

    function focus(id) {
      if (!network || !nodesDS?.get(id)) { pendingFocus = id; return; }
      network.selectNodes([id]);
      network.focus(id, { scale: 1.3, animation: { duration: 600 } });
    }

    function applyEntityFilter() {
      if (!nodesDS) return;
      nodesDS.update(nodesDS.get().filter((n) => n.kind === "entity").map((n) => ({ id: n.id, hidden: hidden.has(n.etype) })));
    }
    function show() { legend(); if (!data) load(); else setTimeout(() => network && network.redraw(), 30); }

    $("#thr").oninput = () => ($("#thrVal").textContent = `${$("#thr").value}%`);
    $("#per").oninput = () => ($("#perVal").textContent = $("#per").value);
    $("#thr").onchange = load; $("#per").onchange = load; $("#topics").onchange = () => { $("#topics").checked ? hidden.delete("topic") : hidden.add("topic"); legend(); load(); };
    $("#hlSearch").onchange = highlightSearch;
    $("#entities").onchange = load;
    $("#fitBtn").onclick = () => network && network.fit({ animation: true });
    $("#physBtn").onclick = () => { physicsOn = !physicsOn; network && network.setOptions({ physics: { enabled: physicsOn } }); $("#physBtn").textContent = physicsOn ? "Freeze" : "Unfreeze"; };
    return { load, show, focus, highlightSearch };
  })();

  // ------------------------------------------------------------------ events
  $("#nav").addEventListener("click", (e) => { const b = e.target.closest("button[data-view]"); if (b) setView(b.dataset.view); });
  $("#q").addEventListener("input", (e) => { state.q = e.target.value; scheduleSearch(); });
  $("#q").addEventListener("keydown", (e) => { if (e.key === "Enter") scheduleSearch(0); if (e.key === "Escape") { setQuery(""); } });
  $("#mode").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    state.mode = b.dataset.mode;
    $$("#mode button").forEach((x) => x.classList.toggle("on", x === b));
    if (state.q.trim()) scheduleSearch(0);
  });
  $("#min").addEventListener("input", (e) => { state.min = e.target.value / 100; $("#minVal").textContent = `${e.target.value}%`; if (state.q.trim()) scheduleSearch(250); });
  $("#sort").addEventListener("change", (e) => { state.sort = e.target.value; refresh(); });
  $("#kindChips").addEventListener("click", (e) => { const b = e.target.closest(".chip"); if (!b) return; state.kindFilter = b.dataset.kind || null; renderResults(); });
  $("#grid").addEventListener("click", (e) => {
    const tag = e.target.closest(".tag");
    if (tag) { e.stopPropagation(); setQuery(tag.dataset.q); return; }
    const c = e.target.closest(".card"); if (c) openItem(c.dataset.id, { page: c.dataset.page, at: c.dataset.at });
  });
  $("#drawer").addEventListener("click", (e) => { const tag = e.target.closest(".tag"); if (tag) setQuery(tag.dataset.q); });
  $("#closeDrawer").onclick = closeDrawer;
  $("#reindexBtn").onclick = async () => { await fetch("/api/reindex", { method: "POST" }); $("#statusText").textContent = "Re-scanning…"; };
  $("#openFolderBtn").onclick = openDataFolder;
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $("#q").focus(); $("#q").select(); }
    if (e.key === "Escape" && document.activeElement !== $("#q")) closeDrawer();
  });

  // ---- search by picture: button + drag & drop anywhere
  $("#imgBtn").onclick = () => $("#imgFile").click();
  $("#imgFile").onchange = (e) => { searchByImage(e.target.files[0]); e.target.value = ""; };
  let dragDepth = 0;
  window.addEventListener("dragenter", (e) => { if ([...(e.dataTransfer?.types || [])].includes("Files")) { dragDepth++; $("#dropZone").classList.add("on"); } });
  window.addEventListener("dragleave", () => { dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) $("#dropZone").classList.remove("on"); });
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => {
    e.preventDefault(); dragDepth = 0; $("#dropZone").classList.remove("on");
    const f = [...(e.dataTransfer?.files || [])].find((x) => x.type.startsWith("image/"));
    if (f) searchByImage(f);
  });

  // ------------------------------------------------------------------ Ask the archive
  const Ask = (() => {
    let models = [], busy = false, loaded = false;

    async function loadModels() {
      let info;
      try { info = await api("/api/ask/models"); } catch { return; }
      models = info.models;
      const sel = $("#askModel");
      const keep = sel.value;
      sel.innerHTML = models.length ? models.map((m) => `<option ${m === (keep || info.default) ? "selected" : ""}>${esc(m)}</option>`).join("") : `<option value="">—</option>`;
      $("#askStatus").innerHTML = info.error
        ? `<span class="warn">${esc(info.error)}</span> <a href="#" id="askRetry">Check again</a>`
        : `<span class="ok">● Ollama connected</span>`;
      const r = $("#askRetry"); if (r) r.onclick = (e) => { e.preventDefault(); loadModels(); };
    }

    async function suggestions() {
      let ents = [];
      try { ents = await api("/api/entities?min_docs=1"); } catch {}
      const people = ents.filter((e) => e.label === "person").slice(0, 3).map((e) => `What does the archive say about ${e.name}?`);
      const qs = [...people, "Summarise the research papers in the archive.", "Which items connect nuclear physics to people in the photographs?"].slice(0, 5);
      $("#askSuggest").innerHTML = qs.map((q) => `<button class="chip" data-q="${esc(q)}">${esc(q)}</button>`).join("");
      $$("#askSuggest .chip").forEach((b) => (b.onclick = () => { $("#askInput").value = b.dataset.q; ask(); }));
    }

    function render(text) {
      let h = esc(text.trim());
      h = h.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
      h = h.replace(/^\s*[-*•]\s+(.*)$/gm, "<li>$1</li>").replace(/(<li>[\s\S]*?<\/li>)(?!\s*<li>)/g, "<ul>$1</ul>");
      h = h.replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, (m, nums) => nums.split(/\s*,\s*/).map((n) => `<a href="#" class="cite" data-n="${n}">${n}</a>`).join(""));
      return h.replace(/\n{2,}/g, "<br><br>").replace(/\n/g, "<br>");
    }

    async function ask() {
      const q = $("#askInput").value.trim();
      if (!q || busy) return;
      busy = true;
      $("#askBtn").disabled = true;
      $("#askInput").value = "";
      const turn = document.createElement("div");
      turn.className = "turn";
      turn.innerHTML = `<div class="q">${esc(q)}</div><div class="a"><div class="a-text"><span class="thinking">Searching the archive…</span></div><div class="a-meta"></div><div class="srcs"></div></div>`;
      $("#askThread").prepend(turn);
      const textEl = $(".a-text", turn), metaEl = $(".a-meta", turn), srcEl = $(".srcs", turn);
      let answer = "", sources = [];
      try {
        const res = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ q, model: $("#askModel").value }) });
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let nl;
          while ((nl = buf.indexOf("\n")) >= 0) {
            const line = buf.slice(0, nl); buf = buf.slice(nl + 1);
            if (!line.trim()) continue;
            const m = JSON.parse(line);
            if (m.type === "sources") {
              sources = m.sources;
              srcEl.innerHTML = sources.length ? `<h4>Sources</h4>` + sources.map((s, i) => `
                <div class="src" data-id="${s.id}" data-page="${s.page || ""}"><span class="n">${i + 1}</span>
                  <div class="mini">${s.thumb ? `<img src="/thumb/${s.id}" alt="">` : `<span class="ico">${ICONS[s.kind]}</span>`}</div>
                  <div class="t"><div>${esc(s.title)}${s.page ? ` · p.${s.page}` : ""}${s.date ? ` · ${esc(s.date)}` : ""}</div><div>${esc(s.text.slice(0, 170))}…</div></div></div>`).join("") : "";
              textEl.innerHTML = `<span class="thinking">Reading ${sources.length} passages…</span>`;
            } else if (m.type === "model") {
              metaEl.textContent = `Answered by ${m.name} on this computer`;
            } else if (m.type === "token") {
              answer += m.t;
              textEl.innerHTML = render(answer) + `<span class="caret"></span>`;
            } else if (m.type === "error") {
              textEl.innerHTML = `<div class="warn">${esc(m.message)}</div>` + (sources.length ? `<div class="sub">The most relevant passages are listed below.</div>` : "");
            }
          }
        }
        if (answer) textEl.innerHTML = render(answer);
      } catch (e) {
        textEl.innerHTML = `<div class="warn">Something went wrong: ${esc(e.message)}</div>`;
      }
      $$(".cite", turn).forEach((a) => (a.onclick = (ev) => {
        ev.preventDefault();
        const s = sources[Number(a.dataset.n) - 1];
        if (s) openItem(s.id, { page: s.page });
      }));
      $$(".src", turn).forEach((el) => (el.onclick = () => openItem(el.dataset.id, { page: el.dataset.page })));
      busy = false;
      $("#askBtn").disabled = false;
    }

    $("#askForm").onsubmit = (e) => { e.preventDefault(); ask(); };
    $("#askInput").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } });
    return {
      show() { if (!loaded) { loaded = true; suggestions(); } loadModels(); setTimeout(() => $("#askInput").focus(), 50); },
      prefill(q) { $("#askInput").value = q; $("#askInput").focus(); },
    };
  })();

  // ------------------------------------------------------------------ Timeline
  const Timeline = (() => {
    async function load() {
      let items = [];
      try { items = await api("/api/timeline"); } catch {}
      const showUndated = $("#tlUndated").checked;
      const dated = items.filter((d) => !d.undated), undated = items.filter((d) => d.undated);
      $("#tlSub").textContent = `${dated.length} dated item${dated.length === 1 ? "" : "s"}` + (dated.length ? ` from ${dated[0].year} to ${dated[dated.length - 1].year}` : "") +
        (undated.length ? ` · ${undated.length} without a known date` : "");
      const byYear = new Map();
      dated.forEach((d) => { if (!byYear.has(d.year)) byYear.set(d.year, []); byYear.get(d.year).push(d); });
      const decades = new Map();
      [...byYear.keys()].forEach((y) => { const dec = Math.floor(y / 10) * 10; decades.set(dec, (decades.get(dec) || 0) + byYear.get(y).length); });
      $("#tlDecades").innerHTML = [...decades].map(([dec, n]) => `<button class="chip" data-dec="${dec}">${dec}s <small>${n}</small></button>`).join("") +
        (undated.length && showUndated ? `<button class="chip" data-dec="undated">Undated <small>${undated.length}</small></button>` : "");
      const row = (d) => `
        <button class="tl-item" data-id="${d.id}">
          <div class="mini">${d.thumb ? `<img src="/thumb/${d.id}" alt="">` : `<span class="ico">${ICONS[d.kind]}</span>`}</div>
          <div class="t"><div class="tl-title">${esc(d.title)}</div>
            <div class="tl-meta"><span class="badge-s ${d.kind}">${KIND[d.kind]?.label}</span>${esc(d.date_label)} <span class="src-note">· date from ${esc(d.date_source)}</span></div></div>
        </button>`;
      let html = [...byYear].map(([y, list]) => `
        <div class="tl-year" id="tl-${y}" data-dec="${Math.floor(y / 10) * 10}">
          <div class="tl-label">${y}</div><div class="tl-dot"></div>
          <div class="tl-items">${list.map(row).join("")}</div>
        </div>`).join("");
      if (showUndated && undated.length) {
        html += `<div class="tl-year undated" id="tl-undated"><div class="tl-label">Undated</div><div class="tl-dot"></div>
          <div class="tl-items"><div class="sub" style="margin-bottom:6px">No date in the file name, text or photo details — shown by when the file was last changed.</div>${undated.map(row).join("")}</div></div>`;
      }
      $("#timeline").innerHTML = html || `<div class="empty"><h2>No dated items yet</h2><p>Dates are read from file names (e.g. 1944-03-12_letter.jpg), photo EXIF, descriptions and document text.</p></div>`;
      $$("#tlDecades .chip").forEach((b) => (b.onclick = () => {
        const target = b.dataset.dec === "undated" ? $("#tl-undated") : $(`.tl-year[data-dec="${b.dataset.dec}"]`);
        if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
      }));
      $$("#timeline .tl-item").forEach((el) => (el.onclick = () => openItem(el.dataset.id)));
    }
    $("#tlUndated").onchange = load;
    return { load };
  })();

  refresh();
  pollStatus();
})();
