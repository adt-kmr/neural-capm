/* Neural CAPM Terminal: single-page app over app/data/*.json */
(function () {
  "use strict";

  // ------------------------------------------------------------------ icons
  // Stroke icons, 24px grid, drawn in currentColor.
  const ICONS = {
    grid: '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>',
    filter: '<path d="M3 5h18l-7 8v6l-4 2v-8z"/>',
    clipboard: '<rect x="5" y="4" width="14" height="17" rx="1"/><path d="M9 4V2.5h6V4"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/>',
    activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    network: '<circle cx="12" cy="5" r="2.2"/><circle cx="5" cy="18" r="2.2"/><circle cx="19" cy="18" r="2.2"/><path d="M11 7l-5 9M13 7l5 9M7.2 18h9.6"/>',
    table: '<rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9h18M3 14.5h18M9 4v16"/>',
    flag: '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    contrast: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor"/>',
    arrowLeft: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
    down: '<path d="M12 5v14M6 13l6 6 6-6"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    cross: '<path d="M6 6l12 12M18 6L6 18"/>',
    minus: '<path d="M6 12h12"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/>',
    target: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="0.8" fill="currentColor"/>',
    alert: '<path d="M12 3.5l9.5 16.5h-19z"/><path d="M12 10v4.5M12 17.2v.3"/>',
    info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.8v.3"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="1"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  };
  function icon(name) {
    return `<span data-icon="${name}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg></span>`;
  }
  function hydrateIcons(root) {
    root.querySelectorAll("[data-icon]:empty").forEach(el => { el.outerHTML = icon(el.dataset.icon); });
  }

  // ------------------------------------------------------------------ utils
  const $ = sel => document.querySelector(sel);
  const fmt = {
    num: (v, d = 2) => v == null ? "–" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }),
    pct: (v, d = 2) => v == null ? "–" : (v >= 0 ? "+" : "") + (v * 100).toFixed(d) + "%",
    int: v => v == null ? "–" : Math.round(v).toLocaleString("en-IN"),
    vol: v => v == null ? "–" : v >= 1e7 ? (v / 1e7).toFixed(2) + " Cr" : v >= 1e5 ? (v / 1e5).toFixed(2) + " L" : fmt.int(v),
    date: s => { if (!s) return "–"; const d = new Date(s + "T00:00:00"); return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }); },
    sci: v => v == null ? "–" : Number(v).toExponential(2),
  };
  const signCls = v => v == null ? "" : v > 0 ? "pos" : v < 0 ? "neg" : "";
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function signalTag(sig) {
    const map = {
      BUY: ["tag-good", "up", "Buy"], SELL: ["tag-bad", "down", "Sell"],
      WATCH: ["tag-accent", "eye", "Watch"], NEUTRAL: ["tag-neutral", "minus", "Neutral"],
    };
    const [cls, ic, label] = map[sig] || map.NEUTRAL;
    return `<span class="tag ${cls}">${icon(ic)}${label}</span>`;
  }
  function trendTag(t) {
    if (t == null) return '<span class="dim">Warm-up</span>';
    return t === "up"
      ? `<span class="tag tag-good">${icon("up")}Up</span>`
      : `<span class="tag tag-bad">${icon("down")}Down</span>`;
  }
  function boolTag(ok, yes = "Yes", no = "No") {
    return ok ? `<span class="tag tag-good">${icon("check")}${yes}</span>` : `<span class="tag tag-neutral">${icon("minus")}${no}</span>`;
  }

  // ------------------------------------------------------------------ tooltip
  const tip = $("#tooltip");
  function showTip(html, x, y) {
    tip.innerHTML = html; tip.hidden = false;
    const r = tip.getBoundingClientRect();
    let left = x + 14, top = y + 14;
    if (left + r.width > innerWidth - 8) left = x - r.width - 14;
    if (top + r.height > innerHeight - 8) top = y - r.height - 14;
    tip.style.left = left + "px"; tip.style.top = top + "px";
  }
  function hideTip() { tip.hidden = true; }

  // ------------------------------------------------------------------ data
  const state = { summary: null, stocks: {}, charts: [] };
  async function getJSON(url) {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
    return res.json();
  }
  async function loadStock(ticker) {
    if (!state.stocks[ticker]) state.stocks[ticker] = await getJSON(`data/stocks/${ticker.replace(".", "_")}.json`);
    return state.stocks[ticker];
  }
  const bySymbol = sym => state.summary.universe.find(u => u.symbol === sym);

  // ------------------------------------------------------------------ charts
  function destroyCharts() { state.charts.forEach(c => c.destroy()); state.charts = []; }

  function baseOptions(extra) {
    const grid = css("--grid"), muted = css("--muted"), text2 = css("--text-2");
    const o = {
      responsive: true, maintainAspectRatio: false, animation: false, normalized: true,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: css("--surface"), titleColor: css("--text"), bodyColor: text2,
          borderColor: css("--border-strong"), borderWidth: 1, padding: 10, boxPadding: 4,
          titleFont: { weight: "600" }, usePointStyle: true,
        },
      },
      scales: {
        x: { grid: { display: false }, border: { color: css("--axis") }, ticks: { color: muted, maxTicksLimit: 8, maxRotation: 0, autoSkip: true } },
        y: { grid: { color: grid }, border: { display: false }, ticks: { color: muted, maxTicksLimit: 6 } },
      },
    };
    return deepMerge(o, extra || {});
  }
  function deepMerge(a, b) {
    for (const k of Object.keys(b)) {
      if (b[k] && typeof b[k] === "object" && !Array.isArray(b[k]) && a[k] && typeof a[k] === "object") deepMerge(a[k], b[k]);
      else a[k] = b[k];
    }
    return a;
  }
  function line(label, data, color, opts) {
    return Object.assign({ label, data, borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0, spanGaps: false }, opts || {});
  }
  function makeChart(canvas, config) {
    if (typeof Chart === "undefined") {
      canvas.parentElement.innerHTML = '<div class="note" style="padding:24px">Charting library could not be loaded (offline). Tables remain available.</div>';
      return null;
    }
    const c = new Chart(canvas, config);
    state.charts.push(c);
    return c;
  }
  function legendHTML(items) {
    return `<div class="legend">${items.map(([label, color, dashed]) =>
      `<span><i class="${dashed ? "dash" : ""}" style="background:${color}"></i>${esc(label)}</span>`).join("")}</div>`;
  }
  function sliceRange(dates, range) {
    if (range === "all") return 0;
    const n = { "6m": 126, "1y": 252, "3y": 756, "5y": 1260 }[range] || 252;
    return Math.max(0, dates.length - n);
  }

  // ------------------------------------------------------------------ router
  const routes = {
    decision: { title: "What and When to Buy", sub: "Quality checklist and multi-timeframe trend, combined into one verdict", render: renderDecision, live: true },
    overview: { title: "Market Overview", sub: "NIFTY universe under study", render: renderOverview },
    screener: { title: "Trend Screener", sub: "When to buy: SMA crossover with volume confirmation", render: renderScreener },
    fundamentals: { title: "Fundamental Screen", sub: "What to buy: quality checklist", render: renderFundamentals, live: true },
    beta: { title: "Beta Lab", sub: "Time-varying systematic risk, interactive", render: renderBeta },
    structure: { title: "Market Structure", sub: "Co-movement across the universe", render: renderStructure },
    results: { title: "Research Results", sub: "Phase 1 and Phase 2 findings", render: renderResults },
    roadmap: { title: "Roadmap", sub: "From research platform to NIFTY 500 screener", render: renderRoadmap },
    stock: { title: "Instrument", sub: "", render: renderStock },
  };

  async function route() {
    const [, name = "overview", arg] = (location.hash || "#/overview").split("/");
    const r = routes[name] || routes.overview;
    destroyCharts(); hideTip();
    document.querySelectorAll(".nav a").forEach(a => a.classList.toggle("active", a.dataset.route === (name === "stock" ? "screener" : name)));
    $("#sidebar").classList.remove("open");
    $("#page-title").textContent = r.title;
    $("#page-sub").textContent = r.sub;
    const tag = $("#data-tag");
    tag.textContent = r.live ? "Delayed market data" : "Research snapshot to Dec 2024";
    tag.title = r.live ? "Yahoo Finance data fetched by scripts/fetch_market_data.py. Not a live feed." : "Stored end-of-day data used by the research phases.";
    const view = $("#view");
    view.innerHTML = "";
    try {
      await r.render(view, arg && decodeURIComponent(arg));
    } catch (e) {
      console.error(e);
      view.innerHTML = `<div class="callout warn">Could not render this page: ${esc(e.message)}</div>`;
    }
    hydrateIcons(view);
    window.scrollTo(0, 0);
  }

  // ------------------------------------------------------------------ decision (what + when)
  const TFS = ["1d", "1h", "15m", "5m"];
  const TF_LABEL = { "1d": "1D", "1h": "1H", "15m": "15M", "5m": "5M" };
  const TF_WEIGHTS = { "1d": 4, "1h": 3, "15m": 2, "5m": 1 };
  const VERDICT = {
    BUY: ["tag-good", "up", "Buy"],
    WATCHLIST: ["tag-accent", "eye", "Watchlist"],
    WAIT: ["tag-warn", "clock", "Wait"],
    SPECULATIVE: ["tag-warn", "alert", "Speculative"],
    AVOID: ["tag-bad", "cross", "Avoid"],
    IGNORE: ["tag-neutral", "minus", "Ignore"],
  };
  const verdictTag = v => { const [c, i, l] = VERDICT[v] || VERDICT.IGNORE; return `<span class="tag ${c}">${icon(i)}${l}</span>`; };
  const decisionState = { threshold: null, selected: null };

  // Mirror of neural_capm.screening.decision.decide
  function decideJS(qScore, tfs, threshold) {
    const d = tfs["1d"];
    const dailyUp = !!(d && d.long.trend === "up"), dailyDown = !!(d && d.long.trend === "down");
    const triggers = TFS.filter(t => tfs[t] && tfs[t].signal === "BUY");
    const sells = TFS.filter(t => tfs[t] && tfs[t].signal === "SELL");
    const ok = qScore != null && qScore >= threshold;
    const names = triggers.map(t => TF_LABEL[t]).join(", ");
    let verdict, reason;
    if (ok) {
      if (dailyUp && triggers.length) { verdict = "BUY"; reason = `Quality passes, daily 50/200 trend is up, confirmed entry on ${names}`; }
      else if (dailyUp) { verdict = "WATCHLIST"; reason = "Quality passes and the daily trend is up; wait for a volume-confirmed 5/20 cross"; }
      else { verdict = "WAIT"; reason = "Quality passes but the daily 50/200 trend is not up"; }
    } else if (dailyUp && triggers.length) { verdict = "SPECULATIVE"; reason = `Trend entry on ${names}, but quality is below the threshold`; }
    else if (sells.length || dailyDown) { verdict = "AVOID"; reason = "Quality below threshold and the trend is down"; }
    else { verdict = "IGNORE"; reason = "Quality below threshold"; }
    return { verdict, reason, quality_ok: ok, daily_trend_up: dailyUp, triggers };
  }

  function tfCell(s) {
    if (!s) return '<span class="dim">–</span>';
    const arrow = t => t === "up" ? `<span class="pos">${icon("up")}</span>` : t === "down" ? `<span class="neg">${icon("down")}</span>` : '<span class="dim">·</span>';
    const tipTxt = `5/20 ${s.short.trend || "warm-up"}, 50/200 ${s.long.trend || "warm-up"}`;
    return `<div class="tf-cell" title="${tipTxt}"><span class="tf-arrows">${arrow(s.short.trend)}${arrow(s.long.trend)}</span>${signalTag(s.signal)}</div>`;
  }

  function qualityBar(q, threshold) {
    if (q.score == null) return '<span class="dim">No data</span>';
    const pct = Math.round(q.score * 100);
    return `<div class="qbar"><div class="qbar-track"><i style="width:${pct}%" class="${q.score >= threshold ? "ok" : ""}"></i><b style="left:${threshold * 100}%"></b></div>
      <span class="num">${q.passed}/${q.applicable}</span></div>`;
  }

  async function renderDecision(view) {
    let D;
    try { D = state.decision || (state.decision = await getJSON("data/decision.json")); }
    catch (e) {
      view.innerHTML = `<div class="callout warn">No decision dataset found. Run <code>python scripts/fetch_market_data.py</code> and then <code>python scripts/build_demo_data.py</code>.</div>`;
      return;
    }
    if (decisionState.threshold == null) decisionState.threshold = D.quality_threshold;
    const fetched = new Date(D.fetched_at);
    const fetchedTxt = fetched.toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }) + " IST";
    const fy = D.stocks[0]?.fiscal_years || [];
    const fyTxt = fy.length ? `FY${fy[0].slice(0, 4)} to FY${fy[fy.length - 1].slice(0, 4)}` : "n/a";

    view.innerHTML = `
      <div class="callout">${icon("info")} Data from ${esc(D.source)}, fetched ${fetchedTxt}. Intraday bars run to the last completed bar before that time; fundamentals use annual reports ${fyTxt}. Yahoo fundamentals are unofficial and can differ from company filings (bank balance sheets especially), so verify before acting. This is a screening aid, not investment advice.</div>

      <section class="panel">
        <div class="panel-head"><h2>Conclusion</h2><span class="sub" id="dc-sub"></span><span class="spacer"></span>
          <div class="field" style="flex-direction:row;align-items:center;gap:10px"><label for="dc-thr">Quality pass mark</label>
            <input type="range" id="dc-thr" min="0.4" max="0.95" step="0.05" value="${decisionState.threshold}"><b id="dc-thr-v" class="num"></b></div></div>
        <div class="panel-body"><div class="matrix" id="dc-matrix"></div></div>
      </section>

      <section class="panel">
        <div class="panel-head"><h2>Screen by stock</h2><span class="sub">Arrows show the 5/20 and 50/200 trend on each timeframe. Select a row for the full reasoning.</span></div>
        <div class="panel-body flush table-wrap" id="dc-table"></div>
      </section>

      <div id="dc-detail"></div>`;

    const thr = $("#dc-thr");
    const compute = () => {
      const t = decisionState.threshold;
      $("#dc-thr-v").textContent = Math.round(t * 100) + "%";
      const rows = D.stocks.map(s => ({ s, d: decideJS(s.quality.score, s.timeframes, t) }));
      const order = { BUY: 0, WATCHLIST: 1, SPECULATIVE: 2, WAIT: 3, IGNORE: 4, AVOID: 5 };
      rows.sort((a, b) => order[a.d.verdict] - order[b.d.verdict] || (b.s.decision.timing_score ?? -999) - (a.s.decision.timing_score ?? -999));

      const nPass = rows.filter(r => r.d.quality_ok).length, nUp = rows.filter(r => r.d.daily_trend_up).length;
      const nTrig = rows.filter(r => r.d.triggers.length).length, nBuy = rows.filter(r => r.d.verdict === "BUY").length;
      $("#dc-sub").textContent = `${nPass} of ${rows.length} pass quality · ${nUp} in a daily uptrend · ${nTrig} with an entry trigger · ${nBuy} buy`;

      // matrix: rows = quality, cols = timing state
      const col = r => r.d.daily_trend_up ? (r.d.triggers.length ? 0 : 1) : 2;
      const cell = (ok, c) => rows.filter(r => r.d.quality_ok === ok && col(r) === c);
      const chips = list => list.length ? list.map(r => `<button class="chip" data-sym="${r.s.symbol}">${r.s.symbol}</button>`).join("") : '<span class="dim">None</span>';
      const head = ["Daily trend up, entry confirmed", "Daily trend up, no entry yet", "Daily trend not up"];
      const verdictFor = (ok, c, list) => ok ? ["BUY", "WATCHLIST", "WAIT"][c] : (c === 0 ? "SPECULATIVE" : c === 1 ? "IGNORE" : (list.some(r => r.d.verdict === "AVOID") ? "AVOID" : "IGNORE"));
      const desc = {
        BUY: "Good business, right time", WATCHLIST: "Good business, wait for the trigger", WAIT: "Good business, wrong time",
        SPECULATIVE: "Momentum only", IGNORE: "Not on the list", AVOID: "Weak business in a downtrend",
      };
      $("#dc-matrix").innerHTML = `
        <div class="mx-corner"></div>${head.map(h => `<div class="mx-head">${h}</div>`).join("")}
        ${[true, false].map(ok => `<div class="mx-row">${ok ? "Quality passes" : "Quality below mark"}<span>What to buy</span></div>${[0, 1, 2].map(c => {
          const list = cell(ok, c), v = verdictFor(ok, c, list);
          return `<div class="mx-cell ${ok && c === 0 ? "mx-best" : ""}"><div class="mx-v">${verdictTag(v)}<span class="dim">${desc[v]}</span></div><div class="chips">${chips(list)}</div></div>`;
        }).join("")}`).join("")}`;

      $("#dc-table").innerHTML = `<table class="data">
        <thead><tr><th>Instrument</th><th class="num">Price</th><th>What: quality</th>${TFS.map(t => `<th>${TF_LABEL[t]}</th>`).join("")}<th class="num">Timing</th><th>Verdict</th><th>Reason</th></tr></thead>
        <tbody>${rows.map(({ s, d }) => `<tr class="clickable ${decisionState.selected === s.symbol ? "sel" : ""}" data-sym="${s.symbol}">
          <td><div class="sym">${s.symbol}</div><div class="sym-sub">${esc(s.sector)}</div></td>
          <td class="num">${fmt.num(s.last_price)}<div class="${signCls(s.change)}" style="font-size:12px">${fmt.pct(s.change)}</div></td>
          <td>${qualityBar(s.quality, t)}</td>
          ${TFS.map(tf => `<td>${tfCell(s.timeframes[tf])}</td>`).join("")}
          <td class="num ${signCls(s.decision.timing_score)}">${s.decision.timing_score == null ? "–" : (s.decision.timing_score > 0 ? "+" : "") + s.decision.timing_score.toFixed(0)}</td>
          <td>${verdictTag(d.verdict)}</td>
          <td class="dim" style="white-space:normal;min-width:220px;font-size:12.5px">${esc(d.reason)}</td></tr>`).join("")}</tbody></table>`;

      view.querySelectorAll("[data-sym]").forEach(el => el.addEventListener("click", () => { decisionState.selected = el.dataset.sym; compute(); renderDetail(); }));
      hydrateIcons(view);
    };

    const renderDetail = (scroll = true) => {
      const box = $("#dc-detail");
      const s = D.stocks.find(x => x.symbol === decisionState.selected);
      destroyCharts();
      if (!s) { box.innerHTML = ""; return; }
      const d = decideJS(s.quality.score, s.timeframes, decisionState.threshold);
      const groups = [...new Set(s.quality.rules.map(r => r.group))];
      const st = r => r.status === "pass" ? `<span class="tag tag-good">${icon("check")}Pass</span>` : r.status === "fail" ? `<span class="tag tag-bad">${icon("cross")}Fail</span>` : '<span class="tag tag-neutral">N/A</span>';
      const crossTxt = c => c ? `${c.direction === "bullish" ? "Bullish" : "Bearish"} <span class="dim">${c.time && c.time !== "00:00" ? fmt.date(c.date) + " " + c.time : fmt.date(c.date)}, ${c.bars_ago} bars ago, ${c.volume_ratio != null ? c.volume_ratio.toFixed(2) + "x vol" : "vol n/a"}</span>` : '<span class="dim">None in window</span>';

      box.innerHTML = `
        <section class="panel" id="dc-detail-panel">
          <div class="panel-head"><h2>${s.symbol} &middot; ${esc(s.name)}</h2><span class="sub">${esc(s.sector)} &middot; ${s.quality.ruleset === "financials" ? "bank checklist" : "standard checklist"}</span><span class="spacer"></span>${verdictTag(d.verdict)}</div>
          <div class="panel-body"><div class="callout ${d.verdict === "BUY" ? "" : "warn"}"><b>${esc(d.reason)}.</b> Quality ${s.quality.passed} of ${s.quality.applicable} rules (${Math.round(s.quality.score * 100)}%, pass mark ${Math.round(decisionState.threshold * 100)}%). Timing score ${s.decision.timing_score > 0 ? "+" : ""}${s.decision.timing_score} on a scale of -100 to +100.</div></div>
          <div class="grid" style="padding:0 18px 18px">
            <div class="panel">
              <div class="panel-head"><h2>What to buy: checklist</h2><span class="sub">Annual reports ${esc(s.fiscal_years[0] || "")} to ${esc(s.fiscal_years[s.fiscal_years.length - 1] || "")}</span></div>
              <div class="panel-body flush table-wrap"><table class="data"><thead><tr><th>Rule</th><th class="num">Value</th><th>Threshold</th><th>Result</th></tr></thead>
              <tbody>${groups.map(g => `<tr><td colspan="4" class="grp">${esc(g)}</td></tr>` + s.quality.rules.filter(r => r.group === g).map(r =>
                `<tr><td>${esc(r.label)}</td><td class="num">${r.display ? esc(r.display) : '<span class="dim">Not available</span>'}</td><td class="dim">${esc(r.threshold)}</td><td>${st(r)}</td></tr>`).join("")).join("")}</tbody></table></div>
            </div>
            <div class="panel">
              <div class="panel-head"><h2>When to buy: timeframes</h2><span class="sub">Last completed bar on each timeframe</span></div>
              <div class="panel-body flush table-wrap"><table class="data"><thead><tr><th>TF</th><th>5/20 (short)</th><th>50/200 (long)</th><th>Vol confirmed</th><th>State</th></tr></thead>
              <tbody>${TFS.map(tf => { const x = s.timeframes[tf]; if (!x) return ""; return `<tr>
                <td><b>${TF_LABEL[tf]}</b><div class="sym-sub">${esc(x.last_bar)}</div></td>
                <td>${trendTag(x.short.trend)}<div style="font-size:12px;margin-top:3px">${crossTxt(x.short.last_cross)}</div></td>
                <td>${trendTag(x.long.trend)}<div style="font-size:12px;margin-top:3px">${crossTxt(x.long.last_cross)}</div></td>
                <td>${boolTag(x.volume_confirmed)}</td><td>${signalTag(x.signal)}</td></tr>`; }).join("")}</tbody></table></div>
              <div class="panel-body note">Intraday volume is compared with the same time of day over the previous 20 sessions; daily volume with the previous 20 days. A cross is fresh for 5 bars.</div>
            </div>
          </div>
          <div class="panel-body" style="padding-top:0">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:8px"><b style="font-size:14px">Daily price, last 12 months</b>
              ${legendHTML([["Close", css("--ink")], ["SMA 50", css("--series-3")], ["SMA 200", css("--series-4")]])}</div>
            <div class="chart-box"><canvas id="dc-chart" aria-label="Daily close with 50 and 200 day averages"></canvas></div>
          </div>
        </section>`;
      hydrateIcons(box);
      if (s.daily) {
        const c = s.daily.close, i0 = Math.max(0, c.length - 252);
        const s50 = Signals.sma(c, 50), s200 = Signals.sma(c, 200);
        makeChart($("#dc-chart"), {
          type: "line",
          data: { labels: s.daily.dates.slice(i0), datasets: [
            line("Close", c.slice(i0), css("--ink"), { borderWidth: 1.5 }),
            line("SMA 50", s50.slice(i0), css("--series-3")),
            line("SMA 200", s200.slice(i0), css("--series-4")),
          ] },
          options: baseOptions({ plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}  ${fmt.num(c.parsed.y)}` } } } }),
        });
      }
      if (scroll) $("#dc-detail-panel").scrollIntoView({ behavior: "smooth", block: "start" });
    };

    thr.addEventListener("input", () => { decisionState.threshold = Number(thr.value); compute(); if (decisionState.selected) renderDetail(false); });
    compute();
  }

  // ------------------------------------------------------------------ overview
  function renderOverview(view) {
    const s = state.summary;
    const p1 = s.phase1 || [], dm = s.phase1_dm || [], p2 = s.phase2 || [];
    const kalmanWins = p1.filter(r => r.Kalman_beats_Static).length;
    const sig = dm.filter(r => r.significant_at_5pct).length;
    const lstmWins = p2.filter(r => r.lstm_beats_persistence_test).length;
    const counts = { BUY: 0, SELL: 0, WATCH: 0, NEUTRAL: 0 };
    s.universe.forEach(u => counts[u.snapshot.signal]++);

    view.innerHTML = `
      <div class="kpis">
        <div class="kpi"><div class="kpi-label">NIFTY 50</div><div class="kpi-value">${fmt.num(s.index.last_close)}</div>
          <div class="kpi-note"><span class="${signCls(s.index.change_1d)}">${fmt.pct(s.index.change_1d)}</span> day &middot; <span class="${signCls(s.index.return_1y)}">${fmt.pct(s.index.return_1y, 1)}</span> 1Y</div></div>
        <div class="kpi"><div class="kpi-label">Universe</div><div class="kpi-value">${s.universe.length}</div><div class="kpi-note">NIFTY 50 large caps &middot; target 500</div></div>
        <div class="kpi"><div class="kpi-label">Kalman beats static</div><div class="kpi-value">${kalmanWins} / ${p1.length}</div><div class="kpi-note">${sig} significant at 5% (Diebold-Mariano)</div></div>
        <div class="kpi"><div class="kpi-label">LSTM beats persistence</div><div class="kpi-value">${lstmWins} / ${p2.length}</div><div class="kpi-note">Documented negative result</div></div>
        <div class="kpi"><div class="kpi-label">Trend signals today</div><div class="kpi-value">${counts.BUY + counts.SELL}</div><div class="kpi-note">${counts.WATCH} watch &middot; ${counts.NEUTRAL} neutral</div></div>
        <div class="kpi"><div class="kpi-label">Test suite</div><div class="kpi-value">${s.test_count ?? "–"}</div><div class="kpi-note">pytest, leakage and alignment checks</div></div>
      </div>

      <div class="grid grid-3-1">
        <section class="panel">
          <div class="panel-head"><h2>NIFTY 50 index</h2><span class="sub">Daily close</span><span class="spacer"></span>
            <div class="seg" id="idx-range">${["1y", "3y", "5y", "all"].map(r => `<button data-r="${r}" class="${r === "3y" ? "on" : ""}">${r.toUpperCase()}</button>`).join("")}</div></div>
          <div class="panel-body"><div class="chart-box"><canvas id="idx-chart" aria-label="NIFTY 50 daily close"></canvas></div></div>
        </section>
        <section class="panel">
          <div class="panel-head"><h2>Project status</h2></div>
          <ul class="list">
            ${[
              ["Phase 1", "Classical beta baselines", "Complete", "tag-good"],
              ["Phase 2", "LSTM beta estimation", "Complete", "tag-good"],
              ["Demo", "Terminal and trend signal core", "Complete", "tag-good"],
              ["Demo", "What and when to buy on delayed data", "Complete", "tag-good"],
              ["Next", "NIFTY 500 data platform", "Planned", "tag-neutral"],
              ["Next", "Intraday bars and live screener", "Planned", "tag-neutral"],
              ["Next", "Fundamental quality screen", "Planned", "tag-neutral"],
            ].map(([k, t, st, c]) => `<li><div><div class="li-title">${t}</div><div class="li-sub">${k}</div></div><span class="li-right tag ${c}">${st}</span></li>`).join("")}
          </ul>
        </section>
      </div>

      <section class="panel">
        <div class="panel-head"><h2>Market watch</h2><span class="sub">As of ${fmt.date(s.data_end)} close. Select a row for the instrument view.</span></div>
        <div class="panel-body flush table-wrap">${watchTable(s.universe)}</div>
      </section>`;

    view.querySelectorAll("tr[data-sym]").forEach(tr => tr.addEventListener("click", () => location.hash = `#/stock/${tr.dataset.sym}`));

    const draw = range => {
      destroyCharts();
      const i0 = sliceRange(s.index.dates, range);
      makeChart($("#idx-chart"), {
        type: "line",
        data: { labels: s.index.dates.slice(i0), datasets: [line("NIFTY 50", s.index.close.slice(i0), css("--series-1"))] },
        options: baseOptions({ plugins: { tooltip: { callbacks: { label: c => ` Close ${fmt.num(c.parsed.y)}` } } } }),
      });
    };
    view.querySelectorAll("#idx-range button").forEach(b => b.addEventListener("click", () => {
      view.querySelectorAll("#idx-range button").forEach(x => x.classList.toggle("on", x === b)); draw(b.dataset.r);
    }));
    draw("3y");
  }

  function watchTable(rows) {
    return `<table class="data">
      <thead><tr><th>Instrument</th><th>Sector</th><th class="num">Last</th><th class="num">1D</th><th class="num">1M</th><th class="num">1Y</th>
      <th class="num">Vol 1Y</th><th class="num">Beta (Kalman)</th><th>Short trend</th><th>Long trend</th><th>Signal</th></tr></thead>
      <tbody>${rows.map(u => `<tr class="clickable" data-sym="${u.symbol}">
        <td><div class="sym">${u.symbol}</div><div class="sym-sub">${esc(u.name)}</div></td>
        <td class="dim">${esc(u.sector)}</td>
        <td class="num">${fmt.num(u.last_close)}</td>
        <td class="num ${signCls(u.change_1d)}">${fmt.pct(u.change_1d)}</td>
        <td class="num ${signCls(u.return_1m)}">${fmt.pct(u.return_1m, 1)}</td>
        <td class="num ${signCls(u.return_1y)}">${fmt.pct(u.return_1y, 1)}</td>
        <td class="num">${fmt.pct(u.volatility_1y, 1).replace("+", "")}</td>
        <td class="num">${fmt.num(u.kalman_beta, 3)}</td>
        <td>${trendTag(u.snapshot.short.trend)}</td>
        <td>${trendTag(u.snapshot.long.trend)}</td>
        <td>${signalTag(u.snapshot.signal)}</td></tr>`).join("")}</tbody></table>`;
  }

  // ------------------------------------------------------------------ screener
  const screenerState = { params: Object.assign({}, Signals.DEFAULTS), asOf: null, filter: "ALL", tf: "1D" };

  async function renderScreener(view) {
    const s = state.summary;
    const all = await Promise.all(s.universe.map(u => loadStock(u.ticker)));
    const dates = all[0].price.dates;
    if (!screenerState.asOf) screenerState.asOf = s.data_end;
    const P = screenerState.params;

    view.innerHTML = `
      <section class="panel">
        <div class="panel-head"><h2>Screen parameters</h2><span class="sub">Rules run in the browser and mirror <code>neural_capm.signals.technical</code></span></div>
        <div class="panel-body">
          <div class="controls">
            <div class="field"><label>Timeframe</label>
              <div class="seg" id="tf">${["5m", "15m", "1H", "1D"].map(t => `<button data-tf="${t}" ${t !== "1D" ? 'disabled title="This page replays the research dataset (daily only). Intraday timeframes are on the What and When to Buy page."' : 'class="on"'}>${t}</button>`).join("")}</div></div>
            <div class="field"><label>Short-term pair</label><div><input type="number" id="p-sf" min="2" max="50" value="${P.shortFast}"> / <input type="number" id="p-ss" min="3" max="100" value="${P.shortSlow}"></div></div>
            <div class="field"><label>Long-term pair</label><div><input type="number" id="p-lf" min="10" max="150" value="${P.longFast}"> / <input type="number" id="p-ls" min="20" max="400" value="${P.longSlow}"></div></div>
            <div class="field"><label>Volume multiple</label><input type="number" id="p-vt" min="1" max="5" step="0.1" value="${P.volThreshold}"></div>
            <div class="field"><label>Fresh within (bars)</label><input type="number" id="p-lb" min="1" max="30" value="${P.lookback}"></div>
            <div class="field"><label>As-of date</label><input type="date" id="p-asof" min="${dates[260]}" max="${s.data_end}" value="${screenerState.asOf}"></div>
            <button class="btn" id="p-reset">Reset</button>
          </div>
          <div class="note" style="margin-top:12px">A <b>Buy</b> fires when the short-term fast SMA crosses above the slow SMA within the freshness window, on volume at least the chosen multiple of its 20-bar average, while the long-term trend is up. <b>Sell</b> is the mirror case. <b>Watch</b> means both trends agree but there is no fresh confirmed cross.</div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-head"><h2>Results</h2><span class="sub" id="scr-sub"></span><span class="spacer"></span>
          <div class="seg" id="scr-filter">${["ALL", "BUY", "SELL", "WATCH", "NEUTRAL"].map(f => `<button data-f="${f}" class="${f === screenerState.filter ? "on" : ""}">${f[0] + f.slice(1).toLowerCase()}</button>`).join("")}</div></div>
        <div class="panel-body flush table-wrap" id="scr-table"></div>
      </section>

      <section class="panel">
        <div class="panel-head"><h2>Historical signal evidence</h2><span class="sub">Every Buy and Sell the current rules produced, ${fmt.date(dates[0])} to ${fmt.date(s.data_end)}, across the universe</span></div>
        <div class="panel-body" id="scr-evidence"></div>
      </section>`;

    const readParams = () => {
      const v = id => Number($(id).value);
      Object.assign(P, { shortFast: v("#p-sf"), shortSlow: v("#p-ss"), longFast: v("#p-lf"), longSlow: v("#p-ls"), volThreshold: v("#p-vt"), lookback: v("#p-lb") });
      screenerState.asOf = $("#p-asof").value || s.data_end;
    };

    const compute = () => {
      const pres = all.map(st => Signals.prepare(st.price.close, st.price.volume, P));
      let t = dates.findIndex(d => d > screenerState.asOf) - 1;
      if (t < 0) t = dates.length - 1;
      const asOfDate = dates[t];

      const rows = s.universe.map((u, k) => {
        const snap = Signals.snapshotAt(pres[k], t);
        return { u, snap, close: all[k].price.close[t], dates: all[k].price.dates };
      });
      const shown = rows.filter(r => screenerState.filter === "ALL" || r.snap.signal === screenerState.filter);
      const order = { BUY: 0, SELL: 1, WATCH: 2, NEUTRAL: 3 };
      shown.sort((a, b) => order[a.snap.signal] - order[b.snap.signal] || (a.snap.short.cross?.barsAgo ?? 999) - (b.snap.short.cross?.barsAgo ?? 999));

      $("#scr-sub").textContent = `As of ${fmt.date(asOfDate)} close, ${shown.length} of ${rows.length} instruments`;
      $("#scr-table").innerHTML = shown.length ? `<table class="data">
        <thead><tr><th>Instrument</th><th class="num">Close</th><th>SMA ${P.shortFast}/${P.shortSlow}</th><th>Last short cross</th><th class="num">Vol x at cross</th>
        <th>Volume confirmed</th><th>SMA ${P.longFast}/${P.longSlow}</th><th>Last long cross</th><th>Signal</th></tr></thead>
        <tbody>${shown.map(r => {
          const sc = r.snap.short.cross, lc = r.snap.long.cross;
          return `<tr class="clickable" data-sym="${r.u.symbol}">
            <td><div class="sym">${r.u.symbol}</div><div class="sym-sub">${esc(r.u.sector)}</div></td>
            <td class="num">${fmt.num(r.close)}</td>
            <td>${trendTag(r.snap.short.trend)}</td>
            <td>${sc ? `${sc.dir === "bullish" ? "Bullish" : "Bearish"} <span class="dim">&middot; ${sc.barsAgo}d ago</span>` : '<span class="dim">None</span>'}</td>
            <td class="num">${sc && sc.vr != null ? sc.vr.toFixed(2) + "x" : "–"}</td>
            <td>${boolTag(r.snap.confirmed)}</td>
            <td>${trendTag(r.snap.long.trend)}</td>
            <td>${lc ? `${lc.dir === "bullish" ? "Golden" : "Death"} cross <span class="dim">&middot; ${fmt.date(r.dates[lc.index])}</span>` : '<span class="dim">None</span>'}</td>
            <td>${signalTag(r.snap.signal)}</td></tr>`;
        }).join("")}</tbody></table>` : '<div class="panel-body note">No instruments match this filter on the selected date.</div>';
      $("#scr-table").querySelectorAll("tr[data-sym]").forEach(tr => tr.addEventListener("click", () => location.hash = `#/stock/${tr.dataset.sym}`));
      hydrateIcons($("#scr-table"));

      // evidence across the full history
      const ev = { BUY: [], SELL: [] };
      let baseSum = 0, baseN = 0;
      pres.forEach(pre => {
        Signals.signalEvents(pre, [5, 20]).forEach(e => ev[e.type].push(e));
        const c = pre.close;
        for (let i = 0; i + 20 < c.length; i++) { baseSum += c[i + 20] / c[i] - 1; baseN++; }
      });
      const base20 = baseSum / baseN;
      const stat = (arr, h, good) => {
        const xs = arr.map(e => e.fwd[h]).filter(x => x != null);
        if (!xs.length) return { n: 0 };
        const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
        const hit = xs.filter(x => good(x)).length / xs.length;
        return { n: xs.length, mean, hit };
      };
      const b5 = stat(ev.BUY, 5, x => x > 0), b20 = stat(ev.BUY, 20, x => x > 0);
      const s5 = stat(ev.SELL, 5, x => x < 0), s20 = stat(ev.SELL, 20, x => x < 0);
      $("#scr-evidence").innerHTML = `
        <div class="table-wrap"><table class="data">
          <thead><tr><th>Signal</th><th class="num">Events</th><th class="num">Avg 5D fwd</th><th class="num">Hit rate 5D</th><th class="num">Avg 20D fwd</th><th class="num">Hit rate 20D</th></tr></thead>
          <tbody>
            <tr><td>${signalTag("BUY")}</td><td class="num">${ev.BUY.length}</td><td class="num ${signCls(b5.mean)}">${fmt.pct(b5.mean)}</td><td class="num">${b5.n ? (b5.hit * 100).toFixed(1) + "%" : "–"}</td><td class="num ${signCls(b20.mean)}">${fmt.pct(b20.mean)}</td><td class="num">${b20.n ? (b20.hit * 100).toFixed(1) + "%" : "–"}</td></tr>
            <tr><td>${signalTag("SELL")}</td><td class="num">${ev.SELL.length}</td><td class="num ${signCls(s5.mean)}">${fmt.pct(s5.mean)}</td><td class="num">${s5.n ? (s5.hit * 100).toFixed(1) + "%" : "–"}</td><td class="num ${signCls(s20.mean)}">${fmt.pct(s20.mean)}</td><td class="num">${s20.n ? (s20.hit * 100).toFixed(1) + "%" : "–"}</td></tr>
          </tbody></table></div>
        <div class="note" style="margin-top:12px">Baseline: the average 20-day forward return of any day in the sample is <b>${fmt.pct(base20)}</b>. A rule is only useful if its Buy events beat that baseline after costs. For a Sell, a hit means the price fell. This is an in-sample, cost-free look at 12 survivors; a proper walk-forward backtest is a roadmap item.</div>`;
      hydrateIcons($("#scr-evidence"));
    };

    view.querySelectorAll(".controls input").forEach(el => el.addEventListener("change", () => { readParams(); compute(); }));
    $("#p-reset").addEventListener("click", () => {
      Object.assign(P, Signals.DEFAULTS); screenerState.asOf = s.data_end;
      [["#p-sf", P.shortFast], ["#p-ss", P.shortSlow], ["#p-lf", P.longFast], ["#p-ls", P.longSlow], ["#p-vt", P.volThreshold], ["#p-lb", P.lookback], ["#p-asof", s.data_end]].forEach(([id, v]) => $(id).value = v);
      compute();
    });
    view.querySelectorAll("#scr-filter button").forEach(b => b.addEventListener("click", () => {
      screenerState.filter = b.dataset.f;
      view.querySelectorAll("#scr-filter button").forEach(x => x.classList.toggle("on", x === b));
      compute();
    }));
    compute();
  }

  // ------------------------------------------------------------------ stock detail
  async function renderStock(view, sym) {
    const u = bySymbol(sym);
    if (!u) { view.innerHTML = `<div class="callout warn">Unknown instrument ${esc(sym || "")}.</div>`; return; }
    $("#page-title").textContent = `${u.symbol}`;
    $("#page-sub").textContent = `${u.name} · ${u.sector} · NSE`;
    const st = await loadStock(u.ticker);
    const P = screenerState.params;
    const pre = Signals.prepare(st.price.close, st.price.volume, P);
    const snap = Signals.snapshotAt(pre, st.price.close.length - 1);
    const events = Signals.signalEvents(pre, [5, 20]).slice().reverse();

    view.innerHTML = `
      <a class="back" href="#/screener">${icon("arrowLeft")}Back to screener</a>
      <section class="panel"><div class="panel-body">
        <div class="stock-head">
          <div><div class="kpi-label">Last close &middot; ${fmt.date(u.last_date)}</div><div class="price">${fmt.num(u.last_close)}</div>
            <div class="${signCls(u.change_1d)}">${fmt.pct(u.change_1d)} on the day</div></div>
          <div class="stat-row">
            <div><div class="k">1Y return</div><div class="v ${signCls(u.return_1y)}">${fmt.pct(u.return_1y, 1)}</div></div>
            <div><div class="k">52W range</div><div class="v">${fmt.num(u.low_52w)} – ${fmt.num(u.high_52w)}</div></div>
            <div><div class="k">Avg vol 20D</div><div class="v">${fmt.vol(u.avg_volume_20d)}</div></div>
            <div><div class="k">Beta static</div><div class="v">${fmt.num(u.static_beta, 3)}</div></div>
            <div><div class="k">Beta Kalman</div><div class="v">${fmt.num(u.kalman_beta, 3)}</div></div>
          </div>
          <div style="margin-left:auto;display:flex;gap:8px;align-items:center">${trendTag(snap.short.trend)}${trendTag(snap.long.trend)}${signalTag(snap.signal)}</div>
        </div>
      </div></section>

      <section class="panel">
        <div class="panel-head"><h2>Price and moving averages</h2><span class="spacer"></span>
          ${legendHTML([["Close", css("--ink")], [`SMA ${P.shortFast}`, css("--series-1")], [`SMA ${P.shortSlow}`, css("--series-2")], [`SMA ${P.longFast}`, css("--series-3")], [`SMA ${P.longSlow}`, css("--series-4")]])}
          <div class="seg" id="px-range">${["6m", "1y", "3y", "all"].map(r => `<button data-r="${r}" class="${r === "1y" ? "on" : ""}">${r.toUpperCase()}</button>`).join("")}</div></div>
        <div class="panel-body">
          <div class="chart-box lg"><canvas id="px-chart" aria-label="Price with moving averages"></canvas></div>
          <div class="chart-box sm" style="margin-top:8px"><canvas id="vol-chart" aria-label="Daily volume"></canvas></div>
          <div class="note" style="margin-top:6px">Volume bars are drawn darker on days at or above ${P.volThreshold}x their 20-day average.</div>
        </div>
      </section>

      <div class="grid grid-2">
        <section class="panel">
          <div class="panel-head"><h2>Systematic risk (beta)</h2><span class="spacer"></span>
            ${legendHTML([["Kalman", css("--series-1")], ["Rolling 250D", css("--series-2")], ["Static", css("--series-muted"), true]])}</div>
          <div class="panel-body"><div class="chart-box"><canvas id="beta-chart" aria-label="Beta estimates over time"></canvas></div></div>
        </section>
        <section class="panel">
          <div class="panel-head"><h2>Signal history</h2><span class="sub">${events.length} confirmed signals under current rules</span></div>
          <div class="panel-body flush table-wrap" style="max-height:340px;overflow-y:auto">
            ${events.length ? `<table class="data"><thead><tr><th>Date</th><th>Signal</th><th class="num">Close</th><th class="num">Vol x</th><th class="num">5D fwd</th><th class="num">20D fwd</th></tr></thead>
            <tbody>${events.map(e => `<tr><td>${fmt.date(st.price.dates[e.index])}</td><td>${signalTag(e.type)}</td><td class="num">${fmt.num(e.close)}</td><td class="num">${e.vr.toFixed(2)}x</td>
              <td class="num ${signCls(e.fwd[5])}">${fmt.pct(e.fwd[5])}</td><td class="num ${signCls(e.fwd[20])}">${fmt.pct(e.fwd[20])}</td></tr>`).join("")}</tbody></table>`
              : '<div class="panel-body note">No confirmed signals for this instrument under the current rules.</div>'}
          </div>
        </section>
      </div>`;

    const draw = range => {
      destroyCharts();
      const d = st.price.dates, i0 = sliceRange(d, range);
      const sl = a => a.slice(i0);
      makeChart($("#px-chart"), {
        type: "line",
        data: { labels: sl(d), datasets: [
          line("Close", sl(st.price.close), css("--ink"), { borderWidth: 1.5 }),
          line(`SMA ${P.shortFast}`, sl(pre.sF), css("--series-1")),
          line(`SMA ${P.shortSlow}`, sl(pre.sS), css("--series-2")),
          line(`SMA ${P.longFast}`, sl(pre.lF), css("--series-3")),
          line(`SMA ${P.longSlow}`, sl(pre.lS), css("--series-4")),
        ] },
        options: baseOptions({ plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}  ${fmt.num(c.parsed.y)}` } } } }),
      });
      const hi = css("--seq-5"), lo = css("--seq-1");
      makeChart($("#vol-chart"), {
        type: "bar",
        data: { labels: sl(d), datasets: [{ label: "Volume", data: sl(st.price.volume), borderWidth: 0,
          backgroundColor: sl(pre.vr).map(v => v != null && v >= P.volThreshold ? hi : lo) }] },
        options: baseOptions({ scales: { x: { display: false }, y: { ticks: { callback: v => fmt.vol(v) } } },
          plugins: { tooltip: { callbacks: { label: c => ` Volume ${fmt.vol(c.parsed.y)}  (${pre.vr[i0 + c.dataIndex] != null ? pre.vr[i0 + c.dataIndex].toFixed(2) + "x avg" : "n/a"})` } } } }),
      });
      const bd = st.beta.dates, j0 = sliceRange(bd, range === "6m" || range === "1y" ? "3y" : range);
      makeChart($("#beta-chart"), {
        type: "line",
        data: { labels: bd.slice(j0), datasets: [
          line("Kalman", st.beta.kalman.slice(j0), css("--series-1")),
          line("Rolling 250D", st.beta.rolling.slice(j0), css("--series-2")),
          line("Static", bd.slice(j0).map(() => st.beta.static), css("--series-muted"), { borderDash: [5, 4], borderWidth: 1.5 }),
        ] },
        options: baseOptions({ plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}  ${c.parsed.y == null ? "–" : c.parsed.y.toFixed(3)}` } } } }),
      });
    };
    view.querySelectorAll("#px-range button").forEach(b => b.addEventListener("click", () => {
      view.querySelectorAll("#px-range button").forEach(x => x.classList.toggle("on", x === b)); draw(b.dataset.r);
    }));
    draw("1y");
  }

  // ------------------------------------------------------------------ beta lab
  const betaState = { sym: "RELIANCE", logQ: -5 };
  async function renderBeta(view) {
    const s = state.summary;
    view.innerHTML = `
      <section class="panel">
        <div class="panel-head"><h2>Kalman filter explorer</h2><span class="sub">Re-filters beta in the browser as the process noise Q changes</span></div>
        <div class="panel-body">
          <div class="controls">
            <div class="field"><label>Instrument</label><select id="b-sym">${s.universe.map(u => `<option value="${u.symbol}" ${u.symbol === betaState.sym ? "selected" : ""}>${u.symbol} – ${esc(u.name)}</option>`).join("")}</select></div>
            <div class="field"><label>Process noise Q = <span id="b-qv"></span></label><input type="range" id="b-q" min="-8" max="-2" step="0.25" value="${betaState.logQ}"></div>
            <div class="stat-row" id="b-stats"></div>
          </div>
        </div>
        <div class="panel-body" style="padding-top:0">
          <div style="display:flex;justify-content:flex-end;margin-bottom:8px">${legendHTML([["Kalman (selected Q)", css("--series-1")], ["Rolling 250D", css("--series-2")], ["Static", css("--series-muted"), true]])}</div>
          <div class="chart-box lg"><canvas id="b-chart" aria-label="Beta over time"></canvas></div>
          <div class="note" style="margin-top:10px">Small Q gives a slow, smooth beta close to the static estimate; large Q lets beta chase daily noise. The project's default is Q = 1e-5. Errors below are one-day return prediction RMSE (beta x market return), the Phase 1 scoring rule.</div>
        </div>
      </section>
      <section class="panel">
        <div class="panel-head"><h2>Current beta across the universe</h2><span class="sub">Kalman estimate at ${fmt.date(s.data_end)}, sorted. Reference line at beta = 1.</span></div>
        <div class="panel-body"><div class="chart-box"><canvas id="b-bars" aria-label="Current beta by stock"></canvas></div></div>
      </section>`;

    let chart = null, st = null, staticR = null, rollR = null;
    const upd = async (reload) => {
      if (reload) {
        st = await loadStock(bySymbol(betaState.sym).ticker);
        staticR = Signals.returnRmse(st.beta.static, st.beta.stock_ret, st.beta.mkt_ret);
        rollR = Signals.returnRmse(st.beta.rolling, st.beta.stock_ret, st.beta.mkt_ret);
      }
      const Q = Math.pow(10, betaState.logQ);
      $("#b-qv").textContent = Q.toExponential(1);
      const k = Signals.kalmanBeta(st.beta.stock_ret, st.beta.mkt_ret, Q);
      const kR = Signals.returnRmse(k, st.beta.stock_ret, st.beta.mkt_ret);
      const best = Math.min(staticR, rollR, kR);
      const cell = (label, v) => `<div><div class="k">${label}</div><div class="v">${(v * 100).toFixed(4)}%${v === best ? ` <span class="tag tag-good">${icon("check")}Best</span>` : ""}</div></div>`;
      $("#b-stats").innerHTML = cell("RMSE static", staticR) + cell("RMSE rolling", rollR) + cell("RMSE Kalman", kR) +
        `<div><div class="k">Kalman vs static</div><div class="v ${signCls(staticR - kR)}">${fmt.pct((staticR - kR) / staticR)}</div></div>`;
      const data = { labels: st.beta.dates, datasets: [
        line("Kalman", k, css("--series-1")),
        line("Rolling 250D", st.beta.rolling, css("--series-2")),
        line("Static", st.beta.dates.map(() => st.beta.static), css("--series-muted"), { borderDash: [5, 4], borderWidth: 1.5 }),
      ] };
      if (chart && !reload) { chart.data.datasets[0].data = k; chart.update("none"); }
      else {
        if (chart) { chart.destroy(); state.charts = state.charts.filter(c => c !== chart); }
        chart = makeChart($("#b-chart"), { type: "line", data,
          options: baseOptions({ plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}  ${c.parsed.y == null ? "–" : c.parsed.y.toFixed(3)}` } } } }) });
      }
      hydrateIcons($("#b-stats"));
    };
    $("#b-sym").addEventListener("change", e => { betaState.sym = e.target.value; upd(true); });
    $("#b-q").addEventListener("input", e => { betaState.logQ = Number(e.target.value); upd(false); });
    await upd(true);

    const sorted = s.universe.slice().sort((a, b) => b.kalman_beta - a.kalman_beta);
    const refLine = {
      id: "ref", afterDatasetsDraw(c) {
        const x = c.scales.x.getPixelForValue(1), { top, bottom } = c.chartArea, g = c.ctx;
        g.save(); g.strokeStyle = css("--muted"); g.setLineDash([4, 4]); g.lineWidth = 1;
        g.beginPath(); g.moveTo(x, top); g.lineTo(x, bottom); g.stroke(); g.restore();
      },
    };
    makeChart($("#b-bars"), {
      type: "bar",
      data: { labels: sorted.map(u => u.symbol), datasets: [{ label: "Kalman beta", data: sorted.map(u => u.kalman_beta),
        backgroundColor: css("--series-1"), borderRadius: 4, borderSkipped: "start", barPercentage: 0.7, categoryPercentage: 0.9 }] },
      options: baseOptions({ indexAxis: "y", interaction: { mode: "nearest", intersect: true, axis: "y" },
        scales: { x: { grid: { color: css("--grid") }, min: 0 }, y: { grid: { display: false }, ticks: { color: css("--text-2") } } },
        plugins: { tooltip: { callbacks: { label: c => { const u = sorted[c.dataIndex]; return [` Kalman ${u.kalman_beta.toFixed(3)}`, ` Static ${u.static_beta.toFixed(3)}`, ` One year ago ${u.kalman_beta_1y_ago?.toFixed(3) ?? "–"}`]; } } } } }),
      plugins: [refLine],
    });
  }

  // ------------------------------------------------------------------ structure
  function renderStructure(view) {
    const s = state.summary, { tickers, matrix } = s.correlation;
    const sym = t => t.replace(".NS", "");
    const steps = [0, 1, 2, 3, 4, 5, 6].map(i => css(`--seq-${i}`));
    const lo = 0, hi = 0.8;
    const color = v => steps[Math.max(0, Math.min(6, Math.floor((v - lo) / (hi - lo) * 7)))];
    const darkText = i => i <= 2;
    const sector = Object.fromEntries(s.universe.map(u => [u.ticker, u.sector]));

    // strongest pairs
    const pairs = [];
    for (let i = 0; i < tickers.length; i++) for (let j = i + 1; j < tickers.length; j++) pairs.push([tickers[i], tickers[j], matrix[i][j]]);
    pairs.sort((a, b) => b[2] - a[2]);

    view.innerHTML = `
      <div class="grid grid-3-1">
        <section class="panel">
          <div class="panel-head"><h2>Return correlation, last 252 sessions</h2><span class="spacer"></span>
            <div class="scale"><span>${lo.toFixed(1)}</span><span class="bar">${steps.map(c => `<i style="background:${c}"></i>`).join("")}</span><span>${hi.toFixed(1)}+</span></div></div>
          <div class="panel-body table-wrap">
            <table class="heatmap" id="hm"><thead><tr><th></th>${tickers.map(t => `<th class="col">${sym(t)}</th>`).join("")}</tr></thead>
            <tbody>${matrix.map((row, i) => `<tr><th class="row">${sym(tickers[i])}</th>${row.map((v, j) => {
              const idx = Math.max(0, Math.min(6, Math.floor((v - lo) / (hi - lo) * 7)));
              const ink = i === j ? "transparent" : (darkText(idx) ? "#0b0b0b" : "#ffffff");
              const bg = i === j ? "var(--surface-2)" : color(v);
              return `<td data-i="${i}" data-j="${j}" style="background:${bg};color:${ink}">${i === j ? "" : v.toFixed(2)}</td>`;
            }).join("")}</tr>`).join("")}</tbody></table>
          </div>
        </section>
        <section class="panel">
          <div class="panel-head"><h2>Most connected pairs</h2></div>
          <ul class="list">${pairs.slice(0, 8).map(([a, b, v]) => `<li><div><div class="li-title">${sym(a)} &middot; ${sym(b)}</div>
            <div class="li-sub">${sector[a] === sector[b] ? "Same sector: " + esc(sector[a]) : esc(sector[a]) + " / " + esc(sector[b])}</div></div><span class="li-right num"><b>${v.toFixed(2)}</b></span></li>`).join("")}</ul>
        </section>
      </div>
      <div class="callout">These co-movement links are the raw material for the planned graph-temporal model, where a stock's beta is conditioned on its neighbours in this network rather than on its own history alone.</div>`;
    view.querySelectorAll("#hm td").forEach(td => {
      td.addEventListener("mousemove", e => {
        const i = +td.dataset.i, j = +td.dataset.j; if (i === j) return;
        showTip(`<b>${sym(tickers[i])} / ${sym(tickers[j])}</b><br>Correlation ${matrix[i][j].toFixed(3)}<br><span class="dim">${esc(sector[tickers[i]])} / ${esc(sector[tickers[j]])}</span>`, e.clientX, e.clientY);
      });
      td.addEventListener("mouseleave", hideTip);
    });
  }

  // ------------------------------------------------------------------ results
  function renderResults(view) {
    const s = state.summary;
    const dm = Object.fromEntries((s.phase1_dm || []).map(r => [r.ticker, r]));
    const p1 = s.phase1 || [], p2 = s.phase2 || [];
    view.innerHTML = `
      <section class="panel">
        <div class="panel-head"><h2>Phase 1: classical beta estimators</h2><span class="sub">One-day return prediction RMSE, 2015 to 2024, Diebold-Mariano test of Kalman against static</span></div>
        <div class="panel-body flush table-wrap"><table class="data">
          <thead><tr><th>Ticker</th><th class="num">Static RMSE</th><th class="num">Rolling RMSE</th><th class="num">Kalman RMSE</th><th class="num">Kalman improvement</th><th class="num">DM statistic</th><th class="num">p-value</th><th>Significant at 5%</th></tr></thead>
          <tbody>${p1.map(r => { const d = dm[r.ticker] || {}; const imp = (r.Static_RMSE - r.Kalman_RMSE) / r.Static_RMSE; return `<tr>
            <td class="sym">${r.ticker.replace(".NS", "")}</td>
            <td class="num">${(r.Static_RMSE * 100).toFixed(4)}%</td><td class="num">${(r.Rolling_RMSE * 100).toFixed(4)}%</td><td class="num">${(r.Kalman_RMSE * 100).toFixed(4)}%</td>
            <td class="num ${signCls(imp)}">${fmt.pct(imp)}</td><td class="num">${d.dm_statistic?.toFixed(3) ?? "–"}</td><td class="num">${d.p_value?.toFixed(4) ?? "–"}</td>
            <td>${boolTag(d.significant_at_5pct)}</td></tr>`; }).join("")}</tbody></table></div>
        <div class="panel-body"><div class="callout">Kalman-filtered beta beats static CAPM on all ${p1.length} stocks and the difference is statistically significant on ${(s.phase1_dm || []).filter(r => r.significant_at_5pct).length}. Beta is measurably time-varying in this universe.</div></div>
      </section>

      <section class="panel">
        <div class="panel-head"><h2>Phase 2: LSTM against a persistence baseline</h2><span class="sub">Test-set MSE ratio; below 1.0 would mean the LSTM wins</span></div>
        <div class="panel-body"><div class="chart-box"><canvas id="p2-chart" aria-label="LSTM to persistence MSE ratio by stock"></canvas></div></div>
        <div class="panel-body flush table-wrap"><table class="data">
          <thead><tr><th>Ticker</th><th class="num">Val ratio</th><th class="num">Test LSTM MSE</th><th class="num">Test persistence MSE</th><th class="num">Test ratio</th><th>LSTM wins</th></tr></thead>
          <tbody>${p2.map(r => `<tr><td class="sym">${r.ticker.replace(".NS", "")}</td><td class="num">${r.val_lstm_vs_persistence_ratio.toFixed(2)}</td>
            <td class="num">${fmt.sci(r.test_lstm_mse)}</td><td class="num">${fmt.sci(r.test_persistence_mse)}</td><td class="num">${r.test_lstm_vs_persistence_ratio.toFixed(2)}</td>
            <td>${boolTag(r.lstm_beats_persistence_test)}</td></tr>`).join("")}</tbody></table></div>
        <div class="panel-body"><div class="callout warn">The LSTM does not beat "tomorrow's beta equals today's" on any stock. Kalman beta is close to a random walk by construction, so persistence is near optimal at a one-day horizon. The project records this as a finding and re-targets later phases at longer horizons and cross-sectional structure.</div></div>
      </section>`;

    const sorted = p2.slice().sort((a, b) => a.test_lstm_vs_persistence_ratio - b.test_lstm_vs_persistence_ratio);
    const ref = { id: "ref1", afterDatasetsDraw(c) {
      const x = c.scales.x.getPixelForValue(1), { top, bottom } = c.chartArea, g = c.ctx;
      g.save(); g.strokeStyle = css("--muted"); g.setLineDash([4, 4]); g.beginPath(); g.moveTo(x, top); g.lineTo(x, bottom); g.stroke(); g.restore();
    } };
    makeChart($("#p2-chart"), {
      type: "bar",
      data: { labels: sorted.map(r => r.ticker.replace(".NS", "")), datasets: [{ label: "Test MSE ratio", data: sorted.map(r => r.test_lstm_vs_persistence_ratio),
        backgroundColor: css("--series-2"), borderRadius: 4, borderSkipped: "start", barPercentage: 0.7 }] },
      options: baseOptions({ indexAxis: "y", interaction: { mode: "nearest", intersect: true, axis: "y" },
        scales: { x: { type: "logarithmic", grid: { color: css("--grid") }, ticks: { callback: v => [0.5, 1, 2, 5, 10, 20, 50].includes(v) ? v + "x" : "" } }, y: { grid: { display: false }, ticks: { color: css("--text-2") } } },
        plugins: { tooltip: { callbacks: { label: c => ` LSTM error is ${c.parsed.x.toFixed(2)}x persistence` } } } }),
      plugins: [ref],
    });
  }

  // ------------------------------------------------------------------ fundamentals
  const FUNDAMENTALS = [
    ["Profitability", [
      ["roe", "Return on equity (ROE)", "> 15%", "Latest year", "Net profit / average shareholders' equity"],
      ["roce", "Return on capital employed (ROCE)", "> 15%", "Latest year", "EBIT / (total assets - current liabilities). Not applied to banks"],
      ["roa", "Return on assets (banks only)", "> 1%", "Trailing 12M", "Replaces ROCE and leverage rules for banks"],
      ["op_margin", "Operating margin trend", "Not down > 1 pp", "3Y", "Change in operating income / revenue. Not applied to banks"],
      ["net_margin", "Net profit margin trend", "Not down > 1 pp", "3Y", "Change in net income / revenue"],
    ]],
    ["Growth", [
      ["revenue_cagr", "Revenue CAGR", "> 10%", "3Y", "Compound annual growth of total revenue"],
      ["eps_cagr", "EPS growth", "> 10%", "3Y CAGR", "Diluted EPS"],
    ]],
    ["Balance sheet and cash flow", [
      ["debt_to_equity", "Debt to equity", "< 1.0", "Latest", "Total debt / equity. Not applied to banks"],
      ["interest_cover", "Interest coverage", "> 3x", "Latest", "EBIT / interest expense; debt-free passes"],
      ["cash_conversion", "Operating cash flow / net income", "> 0.8", "4 years summed", "Profits backed by cash"],
      ["fcf", "Free cash flow positive", "60% of years", "4 years", "Operating cash flow minus capex"],
    ]],
    ["Valuation and ownership", [
      ["pe", "Price to earnings", "< 40", "Trailing 12M", "Absolute cap until sector medians are available"],
      ["peg", "PEG ratio", "< 1.5", "3Y EPS CAGR", "P/E divided by EPS growth in %; no growth fails"],
      ["promoter", "Promoter / insider holding", "> 40%", "Latest", "Yahoo insider share as a proxy for promoter holding; pledge not available"],
      ["institutional", "Institutional holding", "> 25%", "Latest", "FII and DII share"],
    ]],
  ];
  async function renderFundamentals(view) {
    let D = null;
    try { D = state.decision || (state.decision = await getJSON("data/decision.json")); } catch (e) { /* no live data */ }
    const ruleStats = key => {
      if (!D) return null;
      const rs = D.stocks.map(s => s.quality.rules.find(r => r.key === key)).filter(r => r && r.status !== "na");
      return { pass: rs.filter(r => r.status === "pass").length, n: rs.length };
    };
    const allKeys = FUNDAMENTALS.flatMap(([, rows]) => rows.map(r => r[0]));
    const mark = r => !r || r.status === "na" ? '<span class="dim">–</span>'
      : r.status === "pass" ? `<span class="pos" title="${esc(r.display || "")}">${icon("check")}</span>` : `<span class="neg" title="${esc(r.display || "")}">${icon("cross")}</span>`;
    const short = { roe: "ROE", roce: "ROCE", roa: "ROA", op_margin: "OPM", net_margin: "NPM", revenue_cagr: "Rev", eps_cagr: "EPS", debt_to_equity: "D/E", interest_cover: "ICR", cash_conversion: "CFO", fcf: "FCF", pe: "P/E", peg: "PEG", promoter: "Prom", institutional: "Inst" };

    view.innerHTML = `
      ${D ? `<div class="callout">${icon("info")} Scored on annual reports from Yahoo Finance (fetched ${esc(D.fetched_at.slice(0, 10))}). The combined verdict with timing is on the <a href="#/decision">What and When to Buy</a> page.</div>`
          : `<div class="callout warn">${icon("lock")} No fundamentals dataset yet. Run <code>python scripts/fetch_market_data.py</code> then <code>python scripts/build_demo_data.py</code>.</div>`}
      ${D ? `<section class="panel">
        <div class="panel-head"><h2>Company scorecard</h2><span class="sub">Hover a mark for the value. Banks use their own rule set.</span></div>
        <div class="panel-body flush table-wrap"><table class="data scorecard">
          <thead><tr><th>Company</th><th class="num">Score</th>${allKeys.map(k => `<th title="${k}">${short[k]}</th>`).join("")}</tr></thead>
          <tbody>${D.stocks.slice().sort((a, b) => (b.quality.score ?? -1) - (a.quality.score ?? -1)).map(s => `<tr>
            <td><div class="sym">${s.symbol}</div><div class="sym-sub">${esc(s.sector)}</div></td>
            <td class="num"><b>${Math.round(s.quality.score * 100)}%</b> <span class="dim">${s.quality.passed}/${s.quality.applicable}</span></td>
            ${allKeys.map(k => `<td>${mark(s.quality.rules.find(r => r.key === k))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      </section>` : ""}
      <section class="panel">
        <div class="panel-head"><h2>Quality checklist</h2><span class="sub">Each rule is pass, fail or not applicable. The score is the share of applicable rules passed.</span></div>
        <div class="panel-body flush table-wrap"><table class="data">
          <thead><tr><th>Group</th><th>Metric</th><th>Threshold</th><th>Window</th><th>Definition</th><th>Universe</th></tr></thead>
          <tbody>${FUNDAMENTALS.map(([g, rows]) => rows.map((r, i) => { const st = ruleStats(r[0]); return `<tr>
            <td>${i === 0 ? `<b>${esc(g)}</b>` : ""}</td><td>${esc(r[1])}</td><td><b>${esc(r[2])}</b></td><td class="dim">${esc(r[3])}</td>
            <td class="dim" style="white-space:normal;min-width:240px">${esc(r[4])}</td>
            <td>${st ? `<span class="num">${st.pass} of ${st.n} pass</span>` : `<span class="tag tag-neutral">${icon("clock")}Awaiting data</span>`}</td></tr>`; }).join("")).join("")}</tbody></table></div>
      </section>`;
  }

  // ------------------------------------------------------------------ roadmap
  const PHASES = [
    ["0", "Demo terminal and signal core", "This dashboard, tested SMA crossover and volume confirmation module, quality checklist and buy-decision page on delayed Yahoo data for 12 stocks.", "Complete", "tag-good"],
    ["1", "NIFTY 500 universe and data platform", "Constituent master, symbol mapping, adjusted daily history for 500 stocks, storage, scheduled updates, data-quality checks.", "Next", "tag-accent"],
    ["2", "Intraday market data", "Broker API (Kite Connect or Upstox), live tick stream, 5m, 15m and 1h bar builder, market calendar, backfill.", "Planned", "tag-neutral"],
    ["3", "Multi-timeframe trend engine", "Incremental SMA and volume state per symbol and timeframe, confluence scoring, signal store, walk-forward backtests with costs.", "Planned", "tag-neutral"],
    ["4", "Fundamental quality screen", "Quarterly financials and shareholding ingestion, point-in-time metrics, sector-aware rules, quality score.", "Planned", "tag-neutral"],
    ["5", "Ranking and risk overlay", "Combine what and when, Kalman beta risk sizing, sector and correlation limits.", "Planned", "tag-neutral"],
    ["6", "Service layer and live UI", "FastAPI and WebSocket backend, live screener, watchlists, alerts, authentication.", "Planned", "tag-neutral"],
    ["7", "Validation and paper trading", "Out-of-sample tracking, survivorship-free tests, paper trade journal, monitoring.", "Planned", "tag-neutral"],
    ["8", "Production and compliance", "Deployment, observability, security review, SEBI research analyst and algo trading rules if offered to others.", "Planned", "tag-neutral"],
  ];
  function renderRoadmap(view) {
    view.innerHTML = `
      <section class="panel">
        <div class="panel-head"><h2>Product track</h2><span class="sub">Full implementation detail in docs/development_phases.md</span></div>
        <ul class="list">${PHASES.map(([n, t, d, st, c]) => `<li><div style="min-width:64px" class="dim">Phase ${n}</div><div><div class="li-title">${t}</div><div class="li-sub">${d}</div></div><span class="li-right tag ${c}">${st}</span></li>`).join("")}</ul>
      </section>
      <section class="panel">
        <div class="panel-head"><h2>Research track</h2><span class="sub">Runs alongside the product track and feeds the risk overlay</span></div>
        <ul class="list">${[
          ["Classical baselines: static, rolling and Kalman beta with significance tests", "Complete", "tag-good"],
          ["LSTM beta estimation, negative result documented", "Complete", "tag-good"],
          ["Bayesian uncertainty on beta", "Planned", "tag-neutral"],
          ["Graph-temporal beta model over the co-movement network", "Planned", "tag-neutral"],
          ["Beta-aware portfolio construction and backtest", "Planned", "tag-neutral"],
        ].map(([t, st, c]) => `<li><div class="li-title" style="font-weight:500">${t}</div><span class="li-right tag ${c}">${st}</span></li>`).join("")}</ul>
      </section>`;
  }

  // ------------------------------------------------------------------ boot
  async function boot() {
    hydrateIcons(document);
    $("#menu-btn").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
    try {
      state.summary = await getJSON("data/summary.json");
    } catch (e) {
      $("#view").innerHTML = `<div class="callout warn">Could not load <code>data/summary.json</code>. Run <code>python scripts/build_demo_data.py</code>, then serve the <code>app</code> folder over HTTP (opening the file directly will not work).<br><span class="dim">${esc(e.message)}</span></div>`;
      return;
    }
    const s = state.summary;
    $("#data-range").textContent = `${fmt.date(s.data_start)} to ${fmt.date(s.data_end)}`;
    $("#index-strip").innerHTML = `NIFTY 50 <b>${fmt.num(s.index.last_close)}</b> <span class="${signCls(s.index.change_1d)}">${fmt.pct(s.index.change_1d)}</span>`;
    window.addEventListener("hashchange", route);
    route();
  }
  boot();
})();
