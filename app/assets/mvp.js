/*
 * Investment engine pages: NIFTY 500 ranked by TOPSIS per risk profile,
 * with buy / hold / sell actions and timing. Data: data/mvp/screen.json,
 * built by scripts/build_mvp.py or kept fresh by scripts/serve.py.
 * Helpers (charts, formatting, icons) come from app.js via window.UI.
 */
(function () {
  "use strict";
  const U = () => window.UI;
  const S = { screen: null, server: null, lastSeen: null, page: 1, sort: { key: "rank", dir: 1 }, filters: { q: "", industry: "", eligible: false, action: "" }, custom: null };

  // ------------------------------------------------------------------ persistence (per-viewer)
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage unavailable */ } },
  };
  const profile = () => store.get("ncapm-profile", "moderate");
  const holdings = () => store.get("ncapm-holdings", []);

  // ------------------------------------------------------------------ data
  async function loadScreen(force) {
    if (S.screen && !force) return S.screen;
    const res = await fetch("data/mvp/screen.json?t=" + Date.now(), { cache: "no-store" });
    if (!res.ok) throw new Error("screen.json not found");
    S.screen = await res.json();
    S.bySym = Object.fromEntries(S.screen.companies.map(c => [c.symbol, c]));
    S.factorBy = Object.fromEntries(S.screen.factors.map(f => [f.key, f]));
    updateChrome();
    return S.screen;
  }
  async function pollServer() {
    try {
      const r = await fetch("/api/status", { cache: "no-store" });
      if (!r.ok) throw new Error();
      S.server = await r.json();
    } catch (e) { S.server = null; }
    if (S.server && S.server.last_refresh && S.lastSeen && S.server.last_refresh !== S.lastSeen) {
      await loadScreen(true);
      const active = document.activeElement;
      if (isMvpRoute() && !(active && active.tagName === "INPUT")) window.dispatchEvent(new HashChangeEvent("hashchange"));
    }
    if (S.server) S.lastSeen = S.server.last_refresh;
    updateChrome();
  }
  const isMvpRoute = () => ["picks", "rankings", "golden", "weights", "company"].includes((location.hash.split("/")[1] || "picks"));

  function updateChrome() {
    const ui = U(); if (!ui || !S.screen) return;
    const sc = S.screen;
    const el = document.getElementById("live-status");
    if (el) el.textContent = `Engine: prices ${fmtDate(sc.last_bar_date)}${sc.intraday ? " (intraday)" : ""}`;
    const strip = document.getElementById("index-strip");
    if (strip && isMvpRoute()) strip.innerHTML = `NIFTY 50 <b>${ui.fmt.num(sc.index.close)}</b> <span class="${ui.signCls(sc.index.change_1d)}">${ui.fmt.pct(sc.index.change_1d)}</span>`;
    const st = document.getElementById("mvp-status");
    if (st) st.innerHTML = statusHTML();
    const rb = document.getElementById("mvp-refresh");
    if (rb) rb.disabled = !S.server || S.server.refreshing;
  }
  function fmtTime(iso) {
    if (!iso) return "–";
    return new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }) + " IST";
  }
  const fmtDate = s => U().fmt.date(s);

  function statusHTML() {
    const sc = S.screen, sv = S.server;
    const parts = [
      `<span><b>Prices</b> ${fmtDate(sc.last_bar_date)}${sc.intraday ? " (intraday, provisional)" : " close"} &middot; fetched ${fmtTime(sc.prices_fetched_at)}</span>`,
      `<span><b>Fundamentals</b> annual reports, cached ${sc.fundamentals_to ? fmtDate(sc.fundamentals_to.slice(0, 10)) : "–"}</span>`,
    ];
    if (sv) {
      parts.push(`<span><b>Market</b> ${sv.market_open ? '<span class="pos">Open</span>' : "Closed"} &middot; ${sv.refreshing ? "refreshing now" : "next refresh " + fmtTime(sv.next_refresh)}</span>`);
      if (sv.last_error) parts.push(`<span class="neg">Last refresh failed: ${U().esc(sv.last_error)}</span>`);
    } else {
      parts.push(`<span class="dim">Static mode. Run <code>python scripts/serve.py</code> for automatic refresh.</span>`);
    }
    return parts.join("");
  }

  // ------------------------------------------------------------------ formatting
  function fval(key, v, c) {
    const f = S.factorBy[key];
    if (key === "pledge") return '<span class="dim">Not available</span>';
    if (v == null) {
      if (key === "peg" && c && c.factors.crit.peg === 10) return '<span class="neg">No growth</span>';
      if (key === "pe" && c && c.factors.crit.pe != null && c.factors.crit.pe <= 0) return '<span class="neg">Loss</span>';
      return '<span class="dim">–</span>';
    }
    if (f.unit === "cr") return Math.round(v / 1e7).toLocaleString("en-IN") + " Cr";
    if (f.unit === "%") return (v * 100).toFixed(1) + "%";
    if (f.unit === "x") return (key === "pe" ? v.toFixed(1) : v.toFixed(2)) + "x";
    if (key === "rsi") return v.toFixed(0);
    return v.toFixed(2);
  }
  function historyPanel(h) {
    const ui = U();
    if (!h || (!h.years.length && !h.quarters.length)) return "";
    const cr = v => v == null ? '<span class="dim">–</span>' : Math.round(v / 1e7).toLocaleString("en-IN");
    const tbl = (title, heads, rows) => `<div><div class="kpi-label" style="margin-bottom:6px">${title}</div>
      <table class="data"><thead><tr><th>INR Cr</th>${heads.map(d => `<th class="num">${ui.esc(fmtDate(d))}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(([l, vals]) => `<tr><td>${l}</td>${heads.map((_, i) => `<td class="num">${cr(vals[i])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    const debtQ = h.q_debt_dates.length ? tbl("Debt, latest balance sheets (half-yearly)", h.q_debt_dates, [["Total debt", h.q_total_debt]]) : "";
    return `<section class="panel"><div class="panel-head"><h2>Revenue, profit and debt</h2><span class="sub">Last 3 years and last 3 quarters</span></div>
      <div class="panel-body"><div class="grid grid-2">
        ${h.years.length ? tbl("Annual (fiscal year end)", h.years, [["Revenue", h.revenue], ["Net profit", h.net_income], ["Total debt", h.total_debt]]) : '<div class="dim">No annual reports</div>'}
        <div>${h.quarters.length ? tbl("Quarterly (quarter end)", h.quarters, [["Revenue", h.q_revenue], ["Net profit", h.q_net_income]]) : '<div class="dim">No quarterly results</div>'}
        <div style="margin-top:12px">${debtQ}</div></div>
      </div></div></section>`;
  }
  const ACTIONS = {
    BUY: ["tag-good", "up", "Buy"], ADD: ["tag-good", "up", "Add"], HOLD: ["tag-accent", "check", "Hold"],
    WATCH: ["tag-accent", "eye", "Watch"], SELL: ["tag-bad", "down", "Sell"], AVOID: ["tag-bad", "cross", "Avoid"],
    NEUTRAL: ["tag-neutral", "minus", "Neutral"], NO_DATA: ["tag-neutral", "info", "No data"],
  };
  const actionTag = a => { const [c, i, l] = ACTIONS[a] || ACTIONS.NEUTRAL; return `<span class="tag ${c}">${U().icon(i)}${l}</span>`; };
  const TIMING = { NOW: "tag-good", ON_PULLBACK: "tag-warn", ON_GOLDEN_CROSS: "tag-accent", WAIT: "tag-neutral", UNKNOWN: "tag-neutral" };
  const timingTag = t => t ? `<span class="tag ${TIMING[t.code] || "tag-neutral"}" title="${U().esc(t.detail)}">${U().esc(t.label)}</span>` : "";
  function scoreBar(v, width = 80) {
    if (v == null) return '<span class="dim">–</span>';
    return `<div class="qbar"><div class="qbar-track" style="width:${width}px"><i class="ok" style="width:${Math.round(v * 100)}%"></i></div><span class="num">${(v * 100).toFixed(1)}</span></div>`;
  }
  const trendCell = c => {
    const g = c.golden || {};
    if (!g.state) return '<span class="dim">Short history</span>';
    return g.state === "golden" ? `<span class="tag tag-good">${U().icon("up")}50 &gt; 200</span>` : `<span class="tag tag-bad">${U().icon("down")}50 &lt; 200</span>`;
  };

  function profileCards(active) {
    const P = S.screen.profiles;
    return `<div class="profiles">${Object.values(P).map(p => {
      const L = p.limits;
      const lim = [L.max_beta != null ? `Beta up to ${L.max_beta}` : "Any beta", L.max_volatility != null ? `volatility up to ${Math.round(L.max_volatility * 100)}%` : "any volatility",
        L.max_debt_to_equity != null ? `debt/equity up to ${L.max_debt_to_equity}` : null, L.min_market_cap != null ? `market cap from INR ${(L.min_market_cap / 1e7).toLocaleString("en-IN")} Cr` : null].filter(Boolean).join(", ");
      return `<button class="profile ${p.key === active ? "on" : ""}" data-profile="${p.key}">
        <div class="p-name">${p.label}</div><div class="p-desc">${U().esc(p.description)}</div>
        <div class="p-lim">${lim}. ${p.eligible} of ${p.scored} companies qualify.</div></button>`;
    }).join("")}</div>`;
  }
  function bindProfileCards(view, rerender) {
    view.querySelectorAll("[data-profile]").forEach(b => b.addEventListener("click", () => { store.set("ncapm-profile", b.dataset.profile); rerender(); }));
  }
  function statusBar() {
    return `<div class="statusbar"><div id="mvp-status" class="status-items">${statusHTML()}</div>
      <button class="btn" id="mvp-refresh" ${S.server && !S.server.refreshing ? "" : "disabled"} title="Download fresh prices and re-rank now">${U().icon("activity")}Refresh now</button></div>`;
  }
  function bindRefresh() {
    const b = document.getElementById("mvp-refresh");
    if (!b) return;
    b.addEventListener("click", async () => {
      b.disabled = true;
      try { await fetch("/api/refresh", { method: "POST" }); } catch (e) { /* static mode */ }
      setTimeout(pollServer, 1500);
    });
  }

  // ------------------------------------------------------------------ page: recommendations
  async function renderPicks(view) {
    const ui = U(); const sc = await loadScreen();
    const pk = profile(), P = sc.profiles[pk];
    const top = P.top.map(s => S.bySym[s]);
    const held = holdings().filter(s => S.bySym[s]);
    const watch = sc.companies.filter(c => c.profiles[pk].eligible_rank && c.profiles[pk].eligible_rank > sc.top_n && c.profiles[pk].eligible_rank <= sc.top_n + 10)
      .sort((a, b) => a.profiles[pk].eligible_rank - b.profiles[pk].eligible_rank);

    view.innerHTML = `
      ${statusBar()}
      <section class="panel"><div class="panel-head"><h2>1. Your risk capacity</h2><span class="sub">Sets the factor weights and the risk limits. Fundamentals carry about 90% of the weight in every profile.</span></div>
        <div class="panel-body">${profileCards(pk)}</div></section>

      <section class="panel">
        <div class="panel-head"><h2>2. Top ${sc.top_n} to buy</h2><span class="sub">${P.label} profile &middot; ranked from ${P.scored} NIFTY 500 companies on ${sc.factors.length} factors (TOPSIS) &middot; ${P.eligible} within your risk limits</span></div>
        <div class="panel-body flush table-wrap"><table class="data">
          <thead><tr><th class="num">#</th><th>Company</th><th>Score</th><th class="num">Price</th><th class="num">P/E</th><th class="num">ROE</th><th class="num">Rev growth</th><th class="num">Beta</th><th>Trend</th><th>Action</th><th>When</th></tr></thead>
          <tbody>${top.map((c, i) => { const p = c.profiles[pk]; return `<tr class="clickable" data-sym="${c.symbol}">
            <td class="num"><b>${i + 1}</b></td>
            <td><div class="sym">${c.symbol}</div><div class="sym-sub">${ui.esc(c.name)} &middot; ${ui.esc(c.industry)}</div></td>
            <td>${scoreBar(p.closeness)}</td>
            <td class="num">${ui.fmt.num(c.price)}<div class="${ui.signCls(c.change_1d)}" style="font-size:12px">${ui.fmt.pct(c.change_1d)}</div></td>
            <td class="num">${fval("pe", c.factors.raw.pe, c)}</td><td class="num">${fval("roe", c.factors.raw.roe)}</td>
            <td class="num">${fval("revenue_growth", c.factors.raw.revenue_growth)}</td><td class="num">${c.beta == null ? "–" : c.beta.toFixed(2)}</td>
            <td>${trendCell(c)}</td><td>${actionTag(p.new.action)}</td>
            <td style="white-space:normal;min-width:240px">${timingTag(p.new.timing)}<div class="sym-sub" style="margin-top:3px">${ui.esc(p.new.timing ? p.new.timing.detail : "")}</div></td></tr>`; }).join("")}</tbody></table></div>
      </section>

      <div class="grid grid-3-1">
        <section class="panel">
          <div class="panel-head"><h2>3. Your holdings: hold or sell</h2><span class="sub">Stored only in this browser</span><span class="spacer"></span>
            <input list="mvp-syms" id="h-add" placeholder="Add a NIFTY 500 symbol" autocomplete="off" style="width:220px"><datalist id="mvp-syms">${sc.companies.map(c => `<option value="${c.symbol}">${ui.esc(c.name)}</option>`).join("")}</datalist>
            <button class="btn" id="h-add-btn">Add</button></div>
          <div class="panel-body flush table-wrap">${held.length ? `<table class="data">
            <thead><tr><th>Company</th><th class="num">Price</th><th class="num">Rank</th><th>Trend</th><th>Action</th><th>Why</th><th></th></tr></thead>
            <tbody>${held.map(s => { const c = S.bySym[s], p = c.profiles[pk]; return `<tr>
              <td><a href="#/company/${c.symbol}" class="sym">${c.symbol}</a><div class="sym-sub">${ui.esc(c.industry)}</div></td>
              <td class="num">${ui.fmt.num(c.price)}<div class="${ui.signCls(c.change_1d)}" style="font-size:12px">${ui.fmt.pct(c.change_1d)}</div></td>
              <td class="num">${p.rank ?? "–"}<span class="dim"> / ${P.scored}</span></td><td>${trendCell(c)}</td>
              <td>${actionTag(p.held.action)}</td>
              <td style="white-space:normal;min-width:260px;font-size:12.5px">${ui.esc(p.held.why)}${p.held.timing && p.held.action !== "SELL" ? `<div class="dim">${ui.esc(p.held.timing.detail)}</div>` : ""}</td>
              <td><button class="icon-btn" data-remove="${c.symbol}" title="Remove ${c.symbol}">${ui.icon("cross")}</button></td></tr>`; }).join("")}</tbody></table>`
            : '<div class="panel-body note">Add the stocks you own to see whether to hold, add or sell them under your risk profile.</div>'}</div>
        </section>
        <section class="panel">
          <div class="panel-head"><h2>Next in line</h2><span class="sub">Ranks ${sc.top_n + 1} to ${sc.top_n + 10}</span></div>
          <ul class="list">${watch.map(c => { const p = c.profiles[pk]; return `<li class="clickable" data-sym="${c.symbol}"><div><div class="li-title">${p.eligible_rank}. ${c.symbol}</div><div class="li-sub">${ui.esc(c.industry)}</div></div><span class="li-right">${timingTag(p.new.timing)}</span></li>`; }).join("")}</ul>
        </section>
      </div>
      <div class="callout">${ui.icon("info")} How to read this: <b>Action</b> comes from fundamentals (the TOPSIS rank within your risk limits). <b>When</b> comes from the 50/200-day trend, golden-cross outlook and RSI. Data is delayed Yahoo Finance data; bank asset quality (NPA, capital adequacy) and promoter pledging are not in the source yet. This is a screening aid, not investment advice.</div>`;

    bindProfileCards(view, () => renderPicks(view).then(() => ui.hydrateIcons(view)));
    bindRefresh();
    view.querySelectorAll("[data-sym]").forEach(el => el.addEventListener("click", () => location.hash = `#/company/${el.dataset.sym}`));
    const add = () => {
      const v = document.getElementById("h-add").value.trim().toUpperCase();
      if (!S.bySym[v]) { document.getElementById("h-add").setCustomValidity("Not a NIFTY 500 symbol"); document.getElementById("h-add").reportValidity(); return; }
      const h = holdings(); if (!h.includes(v)) h.push(v); store.set("ncapm-holdings", h);
      renderPicks(view).then(() => ui.hydrateIcons(view));
    };
    document.getElementById("h-add-btn").addEventListener("click", add);
    document.getElementById("h-add").addEventListener("keydown", e => { e.target.setCustomValidity(""); if (e.key === "Enter") add(); });
    view.querySelectorAll("[data-remove]").forEach(b => b.addEventListener("click", () => {
      store.set("ncapm-holdings", holdings().filter(s => s !== b.dataset.remove)); renderPicks(view).then(() => ui.hydrateIcons(view));
    }));
  }

  // ------------------------------------------------------------------ page: rankings
  async function renderRankings(view) {
    const ui = U(); const sc = await loadScreen();
    const pk = profile(), P = sc.profiles[pk];
    const industries = [...new Set(sc.companies.map(c => c.industry))].sort();
    const F = S.filters;
    view.innerHTML = `
      ${statusBar()}
      <section class="panel"><div class="panel-body"><div class="controls">
        <div class="field"><label>Risk profile</label><div class="seg" id="rk-prof">${Object.values(sc.profiles).map(p => `<button data-p="${p.key}" class="${p.key === pk ? "on" : ""}">${p.label}</button>`).join("")}</div></div>
        <div class="field"><label>Search</label><input type="search" id="rk-q" value="${ui.esc(F.q)}" placeholder="Symbol or name" style="width:200px"></div>
        <div class="field"><label>Industry</label><select id="rk-ind"><option value="">All industries</option>${industries.map(i => `<option ${i === F.industry ? "selected" : ""}>${ui.esc(i)}</option>`).join("")}</select></div>
        <div class="field"><label>Action</label><select id="rk-act"><option value="">Any</option>${["BUY", "WATCH", "NEUTRAL", "AVOID", "NO_DATA"].map(a => `<option value="${a}" ${a === F.action ? "selected" : ""}>${ACTIONS[a][2]}</option>`).join("")}</select></div>
        <label class="check"><input type="checkbox" id="rk-elig" ${F.eligible ? "checked" : ""}> Within my risk limits only</label>
      </div></div></section>
      <section class="panel"><div class="panel-head"><h2>NIFTY 500 ranked</h2><span class="sub" id="rk-sub"></span></div>
        <div class="panel-body flush table-wrap" id="rk-table"></div>
        <div class="panel-body pager" id="rk-pager"></div></section>`;

    const cols = [
      ["rank", "#", c => c.profiles[pk].rank, c => `<b>${c.profiles[pk].rank ?? "–"}</b>`, true],
      ["symbol", "Company", c => c.symbol, c => `<div class="sym">${c.symbol}</div><div class="sym-sub">${ui.esc(c.industry)}</div>`],
      ["score", "Score", c => c.profiles[pk].closeness, c => scoreBar(c.profiles[pk].closeness, 60)],
      ["pe", "P/E", c => c.factors.raw.pe, c => fval("pe", c.factors.raw.pe, c), true],
      ["roe", "ROE", c => c.factors.raw.roe, c => fval("roe", c.factors.raw.roe), true],
      ["roce", "ROCE / ROA", c => c.lender ? c.factors.raw.roa : c.factors.raw.roce, c => c.lender ? fval("roa", c.factors.raw.roa) + '<span class="dim"> ROA</span>' : fval("roce", c.factors.raw.roce), true],
      ["rev", "Rev growth", c => c.factors.raw.revenue_growth, c => fval("revenue_growth", c.factors.raw.revenue_growth), true],
      ["de", "D/E", c => c.factors.raw.debt_to_equity, c => c.lender ? '<span class="dim">Lender</span>' : fval("debt_to_equity", c.factors.raw.debt_to_equity), true],
      ["dy", "Div yield", c => c.factors.raw.dividend_yield, c => fval("dividend_yield", c.factors.raw.dividend_yield), true],
      ["beta", "Beta", c => c.beta, c => c.beta == null ? "–" : c.beta.toFixed(2), true],
      ["rsi", "RSI", c => c.rsi, c => c.rsi == null ? "–" : c.rsi.toFixed(0), true],
      ["trend", "Trend", c => c.golden && c.golden.gap, c => trendCell(c)],
      ["action", "Action", c => c.profiles[pk].new.action, c => actionTag(c.profiles[pk].new.action) + (c.profiles[pk].risk_reasons.length ? `<div class="sym-sub" title="${ui.esc(c.profiles[pk].risk_reasons.join("; "))}">${ui.esc(c.profiles[pk].risk_reasons[0])}</div>` : "")],
    ];
    const draw = () => {
      let rows = sc.companies.filter(c => {
        const p = c.profiles[pk];
        if (F.q && !(c.symbol.includes(F.q.toUpperCase()) || c.name.toUpperCase().includes(F.q.toUpperCase()))) return false;
        if (F.industry && c.industry !== F.industry) return false;
        if (F.eligible && p.risk_reasons.length) return false;
        if (F.action && p.new.action !== F.action) return false;
        return true;
      });
      const col = cols.find(c => c[0] === S.sort.key) || cols[0];
      rows.sort((a, b) => {
        const x = col[2](a), y = col[2](b);
        if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1;
        return (x < y ? -1 : x > y ? 1 : 0) * S.sort.dir;
      });
      const per = 50, pages = Math.max(1, Math.ceil(rows.length / per));
      S.page = Math.min(S.page, pages);
      const slice = rows.slice((S.page - 1) * per, S.page * per);
      document.getElementById("rk-sub").textContent = `${rows.length} companies · ${P.label} weights · click a column to sort`;
      document.getElementById("rk-table").innerHTML = `<table class="data"><thead><tr>${cols.map(c => `<th class="sortable ${c[4] ? "num" : ""}" data-k="${c[0]}">${c[1]}${S.sort.key === c[0] ? (S.sort.dir > 0 ? " &#9650;" : " &#9660;") : ""}</th>`).join("")}</tr></thead>
        <tbody>${slice.map(c => `<tr class="clickable" data-sym="${c.symbol}">${cols.map(k => `<td class="${k[4] ? "num" : ""}">${k[3](c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
      document.getElementById("rk-pager").innerHTML = pages > 1 ? `<div class="seg">${Array.from({ length: pages }, (_, i) => `<button data-pg="${i + 1}" class="${i + 1 === S.page ? "on" : ""}">${i + 1}</button>`).join("")}</div>` : "";
      ui.hydrateIcons(view);
      view.querySelectorAll("#rk-table th[data-k]").forEach(th => th.addEventListener("click", () => {
        S.sort = { key: th.dataset.k, dir: S.sort.key === th.dataset.k ? -S.sort.dir : (["rank", "pe", "de", "beta", "symbol"].includes(th.dataset.k) ? 1 : -1) }; draw();
      }));
      view.querySelectorAll("#rk-table tr[data-sym]").forEach(tr => tr.addEventListener("click", () => location.hash = `#/company/${tr.dataset.sym}`));
      view.querySelectorAll("#rk-pager button").forEach(b => b.addEventListener("click", () => { S.page = +b.dataset.pg; draw(); window.scrollTo(0, 0); }));
    };
    document.getElementById("rk-q").addEventListener("input", e => { F.q = e.target.value.trim(); S.page = 1; draw(); });
    document.getElementById("rk-ind").addEventListener("change", e => { F.industry = e.target.value; S.page = 1; draw(); });
    document.getElementById("rk-act").addEventListener("change", e => { F.action = e.target.value; S.page = 1; draw(); });
    document.getElementById("rk-elig").addEventListener("change", e => { F.eligible = e.target.checked; S.page = 1; draw(); });
    view.querySelectorAll("#rk-prof button").forEach(b => b.addEventListener("click", () => { store.set("ncapm-profile", b.dataset.p); renderRankings(view).then(() => ui.hydrateIcons(view)); }));
    bindRefresh();
    draw();
  }

  // ------------------------------------------------------------------ page: golden cross watch
  async function renderGolden(view) {
    const ui = U(); const sc = await loadScreen();
    const pk = profile(), P = sc.profiles[pk];
    const C = sc.companies.filter(c => c.golden && c.golden.state);
    const fresh = C.filter(c => c.golden.state === "golden" && c.golden.last_cross && c.golden.last_cross.type === "golden" && c.golden.last_cross.bars_ago <= 20);
    const near = C.filter(c => c.golden.state === "death" && c.golden.sessions_if_flat != null && c.golden.sessions_if_flat <= 30);
    const risk = C.filter(c => c.golden.state === "golden" && c.golden.sessions_if_flat != null && c.golden.sessions_if_flat <= 20);
    const byScore = (a, b) => (a.profiles[pk].rank ?? 1e9) - (b.profiles[pk].rank ?? 1e9);
    const table = (rows, kind) => rows.length ? `<table class="data"><thead><tr><th>Company</th><th class="num">Fundamental rank</th><th class="num">Price</th>
      ${kind === "fresh" ? '<th class="num">Crossed</th>' : '<th class="num">Sessions if flat</th><th class="num">Trigger price</th>'}<th class="num">50/200 gap</th><th class="num">RSI</th><th>Action</th></tr></thead>
      <tbody>${rows.sort(byScore).map(c => { const g = c.golden, p = c.profiles[pk]; const trig = g.trigger_price; return `<tr class="clickable" data-sym="${c.symbol}">
        <td><div class="sym">${c.symbol}</div><div class="sym-sub">${ui.esc(c.industry)}</div></td>
        <td class="num">${p.rank ?? "–"}<span class="dim"> / ${P.scored}</span></td><td class="num">${ui.fmt.num(c.price)}</td>
        ${kind === "fresh" ? `<td class="num">${g.last_cross.bars_ago} sessions ago<div class="sym-sub">${fmtDate(g.last_cross.date)}</div></td>`
          : `<td class="num"><b>${g.sessions_if_flat}</b></td><td class="num">${trig && Math.abs(trig / c.price - 1) <= 0.15 ? ui.fmt.num(trig) + `<div class="sym-sub ${ui.signCls(trig / c.price - 1)}">${ui.fmt.pct(trig / c.price - 1, 1)} from last</div>` : '<span class="dim">Needs a sustained move</span>'}</td>`}
        <td class="num ${ui.signCls(g.gap)}">${ui.fmt.pct(g.gap)}</td><td class="num">${c.rsi == null ? "–" : c.rsi.toFixed(0)}</td>
        <td>${actionTag(p.new.action)}</td></tr>`; }).join("")}</tbody></table>` : '<div class="panel-body note">None right now.</div>';

    view.innerHTML = `
      ${statusBar()}
      <div class="callout">${ui.icon("info")} A golden cross is the 50-day average crossing above the 200-day average; a death cross is the reverse. "Sessions if flat" projects the averages forward assuming the price stays at the last close. The trigger price is the close that would make them cross at the next session; it is shown only when it is within 15% of the last price. Lists are sorted by fundamental rank (${P.label} profile), because the engine treats a golden cross as timing for a good company, not a reason to buy on its own.</div>
      <section class="panel"><div class="panel-head"><h2>Approaching a golden cross</h2><span class="sub">50 below 200, cross within 30 sessions if the price holds &middot; ${near.length} companies</span></div>
        <div class="panel-body flush table-wrap">${table(near, "near")}</div></section>
      <section class="panel"><div class="panel-head"><h2>Fresh golden crosses</h2><span class="sub">Crossed in the last 20 sessions &middot; ${fresh.length} companies</span></div>
        <div class="panel-body flush table-wrap">${table(fresh, "fresh")}</div></section>
      <section class="panel"><div class="panel-head"><h2>Death cross risk</h2><span class="sub">50 above 200 but would cross down within 20 sessions if the price holds &middot; ${risk.length} companies</span></div>
        <div class="panel-body flush table-wrap">${table(risk, "risk")}</div></section>`;
    view.querySelectorAll("tr[data-sym]").forEach(tr => tr.addEventListener("click", () => location.hash = `#/company/${tr.dataset.sym}`));
    bindRefresh();
  }

  // ------------------------------------------------------------------ TOPSIS (mirror of neural_capm.screening.topsis)
  function quantile(sorted, q) {
    const pos = q * (sorted.length - 1), lo = Math.floor(pos), hi = Math.ceil(pos);
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }
  function betaCrit(b, mode) {
    if (b == null) return [null, true];
    if (mode === "low") return [b, false];
    if (mode === "target") return [-Math.abs(b - 1), true];
    return [b, true];
  }
  function applies(f, lender) { return lender ? f.lenders : f.non_lenders; }

  function topsisJS(companies, weights, betaMode) {
    const F = S.screen.factors, keys = F.map(f => f.key);
    const benefit = Object.fromEntries(F.map(f => [f.key, f.benefit]));
    benefit.beta = betaMode !== "low";
    const X = companies.map(c => keys.map(k => k === "beta" ? betaCrit(c.factors.crit.beta, betaMode)[0] : c.factors.crit[k]));
    const n = X.length, m = keys.length;
    const R = X.map(r => r.slice());
    const hasSource = new Array(m).fill(false), hasR = new Array(m).fill(false);
    for (let j = 0; j < m; j++) {
      const vals = X.map(r => r[j]).filter(v => v != null).sort((a, b) => a - b);
      if (!vals.length) { for (let i = 0; i < n; i++) R[i][j] = null; continue; }
      hasSource[j] = true;
      const lo = quantile(vals, 0.05), hi = quantile(vals, 0.95);
      let mn = Infinity, mx = -Infinity;
      for (let i = 0; i < n; i++) if (X[i][j] != null) { const v = Math.min(Math.max(X[i][j], lo), hi); R[i][j] = v; mn = Math.min(mn, v); mx = Math.max(mx, v); }
      const span = mx - mn;
      for (let i = 0; i < n; i++) {
        if (R[i][j] == null) continue;
        if (!(span > 0)) { R[i][j] = null; continue; }
        let r = (R[i][j] - mn) / span; if (!benefit[keys[j]]) r = 1 - r; R[i][j] = r; hasR[j] = true;
      }
    }
    return companies.map((c, i) => {
      let wsum = 0, appW = 0, haveW = 0;
      const row = R[i].slice();
      for (let j = 0; j < m; j++) {
        const app = applies(F[j], c.lender);
        if (!app && hasSource[j] && hasR[j]) row[j] = 0.5;
        const w = weights[keys[j]] || 0;
        if (app && hasSource[j]) appW += w;
        if (row[j] != null && w > 0) { wsum += w; if (app && hasSource[j]) haveW += w; }
      }
      let dp = 0, dn = 0;
      for (let j = 0; j < m; j++) {
        const w = weights[keys[j]] || 0;
        if (row[j] == null || !(w > 0)) continue;
        const wn = w / wsum;
        dp += (wn * (1 - row[j])) ** 2; dn += (wn * row[j]) ** 2;
      }
      dp = Math.sqrt(dp); dn = Math.sqrt(dn);
      return { symbol: c.symbol, closeness: dp + dn > 0 ? dn / (dp + dn) : null, coverage: appW > 0 ? Math.min(1, haveW / appW) : null };
    });
  }

  // ------------------------------------------------------------------ page: weightage analysis
  async function renderWeights(view) {
    const ui = U(); const sc = await loadScreen();
    const pk = profile(), base = sc.profiles[pk];
    const groups = [...new Set(sc.factors.map(f => f.group))];
    if (!S.custom || S.custom.base !== pk) S.custom = { base: pk, g: Object.assign({}, base.group_weights) };
    const PR = Object.values(sc.profiles);
    const E = sc.entropy_weights;

    view.innerHTML = `
      <section class="panel"><div class="panel-head"><h2>How the ranking works (TOPSIS)</h2></div>
        <div class="panel-body"><ol class="steps">
          <li><b>Collect ${sc.factors.length} factors</b> for every NIFTY 500 company: valuation, profitability, growth, last-3-quarter trend, balance sheet, cash flow, dividend, ownership, trend, beta and size. Lenders swap ROCE, ROIC and leverage ratios for return on assets.</li>
          <li><b>Make every factor comparable.</b> Ratios that break with negative numbers are inverted (P/E becomes earnings yield, so loss-makers rank last). Extremes are clipped at the 5th and 95th percentiles, then each factor is scaled 0 to 1 where 1 is best.</li>
          <li><b>Weight the factors</b> by your risk profile (table below). Fundamentals get about 90% of the weight.</li>
          <li><b>Measure distance</b> from an ideal company (best on every factor) and from an anti-ideal one (worst on every factor).</li>
          <li><b>Score = closeness to the ideal</b>, from 0 to 100. Factors that do not apply (EBITDA margin for a bank) score neutral; missing data is skipped, and companies with less than ${Math.round(sc.min_coverage * 100)}% of their factor weight available are not ranked.</li>
        </ol></div></section>

      <section class="panel"><div class="panel-head"><h2>Factor weights</h2><span class="sub">Profile weights are judgement-based. The entropy column is data-driven: factors that vary more across companies carry more information.</span></div>
        <div class="panel-body flush table-wrap"><table class="data"><thead><tr><th>Factor</th><th>Measures</th><th>Better when</th>${PR.map(p => `<th class="num">${p.label}</th>`).join("")}<th class="num">Entropy</th><th>Note</th></tr></thead>
        <tbody>${groups.map(g => `<tr><td colspan="${PR.length + 5}" class="grp">${ui.esc(g)}</td></tr>` + sc.factors.filter(f => f.group === g).map(f => `<tr>
          <td><b>${ui.esc(f.label)}</b></td><td class="dim">${ui.esc(f.meaning)}</td>
          <td>${f.key === "beta" ? "Depends on profile" : f.key === "rsi" ? "Near 55" : f.benefit ? "Higher" : "Lower"}</td>
          ${PR.map(p => `<td class="num">${(p.factor_weights[f.key] * 100).toFixed(1)}%</td>`).join("")}
          <td class="num">${E[f.key] != null ? (E[f.key] * 100).toFixed(1) + "%" : "–"}</td>
          <td class="dim" style="white-space:normal;min-width:220px;font-size:12.5px">${ui.esc(f.note || "")}${!f.lenders ? " Not used for lenders." : ""}${!f.non_lenders ? "" : ""}</td></tr>`).join("")).join("")}</tbody></table></div></section>

      <section class="panel"><div class="panel-head"><h2>Try your own weights</h2><span class="sub">Starts from the ${base.label} profile and re-ranks all ${base.scored} companies in the browser</span><span class="spacer"></span><button class="btn" id="w-reset">Reset to ${base.label}</button></div>
        <div class="panel-body"><div class="sliders">${groups.map(g => `<div class="slider"><label>${ui.esc(g)}</label><input type="range" min="0" max="40" step="1" data-g="${ui.esc(g)}" value="${Math.round((S.custom.g[g] || 0) * 100)}"><b class="num" data-gv="${ui.esc(g)}"></b></div>`).join("")}</div></div>
        <div class="panel-body flush table-wrap" id="w-table"></div></section>`;

    const draw = () => {
      const tot = Object.values(S.custom.g).reduce((a, b) => a + b, 0) || 1;
      groups.forEach(g => { view.querySelector(`[data-gv="${CSS.escape(g)}"]`).textContent = Math.round(S.custom.g[g] / tot * 100) + "%"; });
      const w = {};
      sc.factors.forEach(f => { const inG = sc.factors.filter(x => x.group === f.group).length; w[f.key] = (S.custom.g[f.group] || 0) / tot / inG; });
      const res = topsisJS(sc.companies, w, base.beta_mode).filter(r => r.coverage != null && r.coverage >= sc.min_coverage && r.closeness != null)
        .sort((a, b) => b.closeness - a.closeness);
      const top = res.filter(r => !S.bySym[r.symbol].profiles[pk].risk_reasons.length).slice(0, 15);
      document.getElementById("w-table").innerHTML = `<table class="data"><thead><tr><th class="num">#</th><th>Company</th><th>Custom score</th><th class="num">${base.label} rank</th><th class="num">Change</th><th>Industry</th></tr></thead>
        <tbody>${top.map((r, i) => { const c = S.bySym[r.symbol], er = c.profiles[pk].eligible_rank; const d = er ? er - (i + 1) : null; return `<tr class="clickable" data-sym="${c.symbol}">
          <td class="num"><b>${i + 1}</b></td><td><div class="sym">${c.symbol}</div><div class="sym-sub">${ui.esc(c.name)}</div></td><td>${scoreBar(r.closeness)}</td>
          <td class="num">${er ?? "–"}</td><td class="num ${d > 0 ? "pos" : d < 0 ? "neg" : ""}">${d == null ? "–" : d > 0 ? "+" + d : d === 0 ? "=" : d}</td><td class="dim">${ui.esc(c.industry)}</td></tr>`; }).join("")}</tbody></table>
        <div class="panel-body note">Top 15 within your ${base.label} risk limits. Change compares with the profile's own ranking.</div>`;
      view.querySelectorAll("#w-table tr[data-sym]").forEach(tr => tr.addEventListener("click", () => location.hash = `#/company/${tr.dataset.sym}`));
    };
    view.querySelectorAll(".sliders input").forEach(inp => inp.addEventListener("input", () => { S.custom.g[inp.dataset.g] = +inp.value / 100; draw(); }));
    document.getElementById("w-reset").addEventListener("click", () => { S.custom = null; renderWeights(view).then(() => ui.hydrateIcons(view)); });
    draw();
  }

  // ------------------------------------------------------------------ page: company
  async function renderCompany(view, sym) {
    const ui = U(); const sc = await loadScreen();
    const c = S.bySym[sym];
    if (!c) { view.innerHTML = `<div class="callout warn">${ui.esc(sym || "")} is not in the NIFTY 500 dataset.</div>`; return; }
    document.getElementById("page-title").textContent = c.symbol;
    document.getElementById("page-sub").textContent = `${c.name} · ${c.industry}${c.sub_industry ? " · " + c.sub_industry : ""}`;
    const pk = profile(), P = sc.profiles[pk], p = c.profiles[pk];
    const fw = P.factor_weights;
    const own = holdings().includes(c.symbol);
    const rec = own ? p.held : p.new;
    const groups = [...new Set(sc.factors.map(f => f.group))];
    const rOf = k => k === "beta" ? p.r_beta : (c.norm || {})[k];
    const appl = f => (c.lender ? f.lenders : f.non_lenders);
    const scored = sc.factors.filter(f => appl(f) && rOf(f.key) != null && fw[f.key] > 0);
    const strengths = scored.slice().sort((a, b) => fw[b.key] * rOf(b.key) - fw[a.key] * rOf(a.key)).filter(f => rOf(f.key) >= 0.7).slice(0, 4);
    const weaknesses = scored.slice().sort((a, b) => fw[b.key] * (1 - rOf(b.key)) - fw[a.key] * (1 - rOf(a.key))).filter(f => rOf(f.key) <= 0.3).slice(0, 4);
    const g = c.golden || {};
    let st = null; try { st = await ui.getJSON(`data/mvp/stocks/${c.symbol}.json?t=${Date.now()}`); } catch (e) { /* chart optional */ }

    view.innerHTML = `
      <a class="back" href="#/rankings">${ui.icon("arrowLeft")}Back to rankings</a>
      <section class="panel"><div class="panel-body"><div class="stock-head">
        <div><div class="kpi-label">Last price &middot; ${fmtDate(c.price_date)}</div><div class="price">${ui.fmt.num(c.price)}</div><div class="${ui.signCls(c.change_1d)}">${ui.fmt.pct(c.change_1d)} on the day</div></div>
        <div class="stat-row">
          <div><div class="k">Score (${P.label})</div><div class="v">${p.closeness == null ? "–" : (p.closeness * 100).toFixed(1)}</div></div>
          <div><div class="k">Rank</div><div class="v">${p.rank ?? "–"} <span class="dim">/ ${P.scored}</span></div></div>
          <div><div class="k">Within your limits</div><div class="v">${p.eligible_rank ? "#" + p.eligible_rank : "No"}</div></div>
          <div><div class="k">Market cap</div><div class="v">${c.market_cap ? "INR " + Math.round(c.market_cap / 1e7).toLocaleString("en-IN") + " Cr" : "–"}</div></div>
          <div><div class="k">1Y return</div><div class="v ${ui.signCls(c.return_1y)}">${ui.fmt.pct(c.return_1y, 1)}</div></div>
          <div><div class="k">Volatility</div><div class="v">${c.volatility == null ? "–" : (c.volatility * 100).toFixed(0) + "%"}</div></div>
        </div>
        <label class="check" style="margin-left:auto"><input type="checkbox" id="c-own" ${own ? "checked" : ""}> I own this stock</label>
      </div></div></section>

      <section class="panel"><div class="panel-head"><h2>Recommendation</h2><span class="sub">${P.label} profile, ${own ? "as a holding" : "as a new purchase"}</span><span class="spacer"></span>${actionTag(rec.action)}${rec.timing ? timingTag(rec.timing) : ""}</div>
        <div class="panel-body"><div class="callout ${["BUY", "ADD", "HOLD"].includes(rec.action) ? "" : "warn"}"><b>${ui.esc(rec.why)}.</b> ${rec.timing ? ui.esc(rec.timing.detail) : ""}</div>
        ${p.risk_reasons.length ? `<div class="note" style="margin-top:8px">Outside ${P.label} limits: ${ui.esc(p.risk_reasons.join("; "))}.</div>` : ""}
        <div class="grid grid-2" style="margin-top:14px">
          <div><div class="kpi-label" style="margin-bottom:6px">Strongest factors</div>${strengths.length ? strengths.map(f => `<div class="sw"><span>${ui.esc(f.label)}</span><span class="num">${fval(f.key, c.factors.raw[f.key], c)}</span></div>`).join("") : '<div class="dim">None stand out</div>'}</div>
          <div><div class="kpi-label" style="margin-bottom:6px">Weakest factors</div>${weaknesses.length ? weaknesses.map(f => `<div class="sw"><span>${ui.esc(f.label)}</span><span class="num">${fval(f.key, c.factors.raw[f.key], c)}</span></div>`).join("") : '<div class="dim">None stand out</div>'}</div>
        </div></div></section>

      <div class="grid grid-2">
        <section class="panel"><div class="panel-head"><h2>Price, 50 and 200-day averages</h2><span class="spacer"></span>${ui.legendHTML([["Close", ui.css("--ink")], ["50-DMA", ui.css("--series-3")], ["200-DMA", ui.css("--series-4")]])}</div>
          <div class="panel-body"><div class="chart-box"><canvas id="c-px" aria-label="Price with 50 and 200 day averages"></canvas></div>
          <div class="note" style="margin-top:8px">${g.state ? (g.state === "golden" ? "Uptrend: 50-DMA above 200-DMA" : "Downtrend: 50-DMA below 200-DMA") + ` (gap ${ui.fmt.pct(g.gap)}).` : "Fewer than 200 sessions of history."}
            ${g.last_cross ? ` Last ${g.last_cross.type} cross ${g.last_cross.bars_ago} sessions ago (${fmtDate(g.last_cross.date)}).` : ""}
            ${g.sessions_if_flat != null ? ` Next ${g.state === "golden" ? "death" : "golden"} cross in about ${g.sessions_if_flat} sessions if the price holds.` : g.state ? " No cross within 60 sessions if the price holds." : ""}
            ${g.trigger_price && Math.abs(g.trigger_price / c.price - 1) <= 0.15 ? ` Crossing price at the next session: ${ui.fmt.num(g.trigger_price)}.` : ""} RSI ${c.rsi == null ? "–" : c.rsi.toFixed(0)}.</div></div></section>
        <section class="panel"><div class="panel-head"><h2>Dynamic beta (Kalman filter)</h2><span class="sub">Sensitivity to NIFTY 50, re-estimated daily</span></div>
          <div class="panel-body"><div class="chart-box"><canvas id="c-beta" aria-label="Kalman beta over time"></canvas></div>
          <div class="note" style="margin-top:8px">Current beta ${c.beta == null ? "–" : c.beta.toFixed(2)}${c.beta_1y_ago != null ? `, one year ago ${c.beta_1y_ago.toFixed(2)}` : ""}. Above 1 means the stock tends to move more than the market.</div></div></section>
      </div>

      ${historyPanel(c.history)}

      <section class="panel"><div class="panel-head"><h2>All ${sc.factors.length} factors</h2><span class="sub">${c.lender ? "Lender rule set" : "Standard rule set"} &middot; annual reports ${ui.esc((c.fiscal_years || [])[0] || "–")} to ${ui.esc((c.fiscal_years || []).slice(-1)[0] || "–")} &middot; data coverage ${p.coverage == null ? "–" : Math.round(p.coverage * 100) + "%"}</span></div>
        <div class="panel-body flush table-wrap"><table class="data"><thead><tr><th>Factor</th><th>Measures</th><th class="num">Value</th><th>Score vs NIFTY 500 (0 to 100)</th><th class="num">Weight</th></tr></thead>
        <tbody>${groups.map(gr => `<tr><td colspan="5" class="grp">${ui.esc(gr)}</td></tr>` + sc.factors.filter(f => f.group === gr).map(f => {
          const ap = appl(f), r = rOf(f.key);
          const extra = f.key === "pe" && c.sector_median_pe ? `<div class="sym-sub">Industry median ${c.sector_median_pe.toFixed(1)}x</div>` : "";
          return `<tr class="${ap ? "" : "na"}"><td><b>${ui.esc(f.label)}</b></td><td class="dim">${ui.esc(f.meaning)}</td>
            <td class="num">${ap ? fval(f.key, c.factors.raw[f.key], c) : '<span class="dim">Not applicable</span>'}${extra}</td>
            <td>${ap && r != null ? scoreBar(r, 120) : `<span class="dim">${ap ? "No data" : "Neutral (lender)"}</span>`}</td>
            <td class="num">${(fw[f.key] * 100).toFixed(1)}%</td></tr>`; }).join("")).join("")}</tbody></table></div></section>`;

    document.getElementById("c-own").addEventListener("change", e => {
      const h = holdings().filter(s => s !== c.symbol); if (e.target.checked) h.push(c.symbol); store.set("ncapm-holdings", h);
      renderCompany(view, sym).then(() => ui.hydrateIcons(view));
    });
    if (st && st.close && st.close.length) {
      const s50 = Signals.sma(st.close, 50), s200 = Signals.sma(st.close, 200), i0 = Math.max(0, st.close.length - 252);
      ui.makeChart(document.getElementById("c-px"), { type: "line",
        data: { labels: st.dates.slice(i0), datasets: [ui.line("Close", st.close.slice(i0), ui.css("--ink"), { borderWidth: 1.5 }), ui.line("50-DMA", s50.slice(i0), ui.css("--series-3")), ui.line("200-DMA", s200.slice(i0), ui.css("--series-4"))] },
        options: ui.baseOptions({ plugins: { tooltip: { callbacks: { label: x => ` ${x.dataset.label}  ${ui.fmt.num(x.parsed.y)}` } } } }) });
      if (st.beta && st.beta.length) {
        const j0 = Math.max(0, st.beta.length - 252);
        ui.makeChart(document.getElementById("c-beta"), { type: "line",
          data: { labels: st.beta_dates.slice(j0), datasets: [ui.line("Kalman beta", st.beta.slice(j0), ui.css("--series-1")), ui.line("Market (1.0)", st.beta_dates.slice(j0).map(() => 1), ui.css("--series-muted"), { borderDash: [5, 4], borderWidth: 1.5 })] },
          options: ui.baseOptions({ plugins: { tooltip: { callbacks: { label: x => ` ${x.dataset.label}  ${x.parsed.y.toFixed(3)}` } } } }) });
      }
    }
  }

  // ------------------------------------------------------------------ registration
  const TAG = "Delayed prices · NIFTY 500";
  const TAG_TITLE = "Yahoo Finance prices (delayed) and annual-report fundamentals. Not a tick feed.";
  window.MVP = {
    routes: {
      picks: { title: "Recommendations", sub: "What to buy, hold or sell, and when, for your risk capacity", render: renderPicks, tag: TAG, tagTitle: TAG_TITLE },
      rankings: { title: "NIFTY 500 Rankings", sub: "Every company scored on 32 factors with TOPSIS", render: renderRankings, tag: TAG, tagTitle: TAG_TITLE },
      golden: { title: "Golden Cross Watch", sub: "50/200-day crossovers: approaching, fresh and at risk", render: renderGolden, tag: TAG, tagTitle: TAG_TITLE },
      weights: { title: "Weightage Analysis", sub: "Factor weights by risk profile, and your own", render: renderWeights, tag: TAG, tagTitle: TAG_TITLE },
      company: { title: "Company", sub: "", render: renderCompany, tag: TAG, tagTitle: TAG_TITLE, navAs: "rankings" },
    },
    topsisJS,
  };
  pollServer();
  setInterval(pollServer, 60000);
})();
