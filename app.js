const DATA_URL = "./data/report.json";
const READER_SAMPLE_URL = "./data/reader-sample.json";
const ATLAS_URL = "./data/cover-atlas.webp";
const COLORS = ["#64e6e4", "#ff735f", "#c7ef70", "#5ea8ff", "#c893ff", "#ffd166", "#47c9a2", "#f38bb9", "#81b3c8", "#f0a45d", "#75d7ff", "#a7df83", "#ff9185", "#61b8a9", "#9cacf5", "#e4c55d"];
const CAT_NAMES = { A: "马克思主义、列宁主义、毛泽东思想、邓小平理论", B: "哲学、宗教", C: "社会科学总论", D: "政治、法律", E: "军事", F: "经济", G: "文化、科学、教育、体育", H: "语言、文字", I: "文学", J: "艺术", K: "历史、地理", N: "自然科学总论", O: "数理科学和化学", P: "天文学、地球科学", Q: "生物科学", R: "医药、卫生", S: "农业科学", T: "工业技术", U: "交通运输", V: "航空、航天", X: "环境科学、安全科学", Z: "综合性图书" };

const state = { data: null, sample: null, sampleAge: "ALL", metric: "regular", category: "I", coverCategory: "ALL", coverLimit: 240, motion: true, signal: 0 };
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const fmt = (n) => new Intl.NumberFormat("zh-CN").format(Math.round(Number(n) || 0));
const compact = (n) => n >= 10000000 ? `${(n / 10000000).toFixed(2)}千万` : n >= 10000 ? `${(n / 10000).toFixed(n >= 1000000 ? 1 : 2)}万` : fmt(n);
const pct = (n, digits = 1) => `${(Number(n) * 100).toFixed(digits)}%`;
const esc = (s) => String(s ?? "").replace(/[&<>'"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[c]);
const ns = "http://www.w3.org/2000/svg";

boot().catch((error) => {
  console.error(error);
  document.body.innerHTML = `<main style="padding:10vw;color:white"><h1>报告数据加载失败</h1><p>${esc(error.message)}</p></main>`;
});

async function boot() {
  const [reportRes, sampleRes] = await Promise.all([fetch(DATA_URL), fetch(READER_SAMPLE_URL)]);
  if (!reportRes.ok) throw new Error(`无法加载年度数据：HTTP ${reportRes.status}`);
  if (!sampleRes.ok) throw new Error(`无法加载样本数据：HTTP ${sampleRes.status}`);
  state.data = await reportRes.json();
  state.sample = await sampleRes.json();
  renderAll();
  bindEvents();
  observeReveals();
  startHeroCanvas();
  if (window.ReadingExplorer) window.ReadingExplorer.init(state.data, { openBook });
}

function renderAll() {
  renderKpis();
  renderSignals();
  renderPulse();
  renderCategories();
  renderHeatmap();
  renderL3();
  renderRankFlow();
  renderMigrations();
  renderSeries();
  renderCoverFilters();
  renderCovers();
  renderSampleLab();
  renderQuality();
}

function renderKpis() {
  const d = state.data;
  const allRegular = d.totals.reduce((sum, row) => sum + row.regular, 0);
  const allInclusive = d.totals.reduce((sum, row) => sum + row.inclusive, 0);
  const y25 = d.totals.find((row) => row.year === 2025);
  const y24 = d.totals.find((row) => row.year === 2024);
  const yoy = y25.regular / y24.regular - 1;
  const items = [
    ["数据窗常规借阅", compact(allRegular), "册次", "2024-01 至 2026-08-17"],
    ["2025 常规借阅", compact(y25.regular), "2025", `${pct(yoy)} 同比`],
    ["2025 含续借", compact(y25.inclusive), "续", `续借增量 ${pct(y25.renewal_rate)}`],
    ["热门封面", fmt(d.quality.availableCovers), "封", "月度 Top 300 唯一 bib 全覆盖"],
  ];
  $("#kpis").innerHTML = items.map(([label, value, unit, note]) => `<article class="kpi reveal" data-unit="${esc(unit)}"><span>${esc(label)}</span><strong>${esc(value)}</strong><small>${esc(note)}</small></article>`).join("");
  $("#yoyValue").textContent = pct(yoy);
  $("#renewalValue").textContent = `+${pct(y25.renewal_rate)}`;
  $("#editionCount").textContent = fmt(d.quality.multiEditionTitles);
}

function insights() {
  const d = state.data;
  const y25 = d.totals.find((row) => row.year === 2025);
  const y24 = d.totals.find((row) => row.year === 2024);
  const lit = d.categories.find((row) => row.code === "I");
  const art = d.categories.find((row) => row.code === "J");
  const topShare = d.topShare.find((row) => row.year === 2025);
  return [
    `2025 年常规借阅 ${compact(y25.regular)}，同比 ${pct(y25.regular / y24.regular - 1)}。`,
    `文学占有效一级分类借阅的 ${pct(lit.share)}，仍是城市阅读的绝对底色。`,
    `艺术类 2025 年逆势增长 ${pct(art.growth)}，其中 J22 绘画表现最突出。`,
    `2025 年续借把借阅记录抬高了 ${pct(y25.renewal_rate)}，持续阅读值得单独观察。`,
    `年度 Top 300 仅占全年常规借阅的 ${pct(topShare.share)}，热门之外仍有巨大的长尾。`,
    `${d.quality.multiEditionTitles} 个同名标题对应多个 bib，作品热度与版本迁移必须分层解释。`,
    `月度 Top 300 的 ${fmt(d.quality.uniqueMonthlyTopBooks)} 个唯一 bib 均有封面，可直接用于封面粒子和数字策展。`,
  ];
}

function renderSignals() {
  const list = insights();
  $("#signalText").textContent = list[state.signal % list.length];
}

function renderPulse() {
  const data = state.data.monthly;
  const host = $("#pulseChart");
  const width = Math.max(host.clientWidth || 900, 720);
  const height = 420, m = { top: 34, right: 22, bottom: 44, left: 64 };
  const values = data.map((d) => d[state.metric]);
  const max = Math.max(...values) * 1.08;
  const x = (i) => m.left + i * (width - m.left - m.right) / (data.length - 1);
  const y = (v) => height - m.bottom - v / max * (height - m.top - m.bottom);
  const line = data.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(d[state.metric]).toFixed(1)}`).join(" ");
  const area = `${line} L${x(data.length - 1)},${height - m.bottom} L${x(0)},${height - m.bottom} Z`;
  const ticks = Array.from({ length: 5 }, (_, i) => max * i / 4);
  const partialIndex = data.findIndex((d) => d.month === state.data.meta.partialMonth);
  host.innerHTML = `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true">
    <defs><linearGradient id="pulseGradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#64e6e4" stop-opacity=".42"/><stop offset="1" stop-color="#64e6e4" stop-opacity="0"/></linearGradient></defs>
    ${ticks.map((t) => `<g><line class="grid-line" x1="${m.left}" x2="${width - m.right}" y1="${y(t)}" y2="${y(t)}"/><text class="axis-label" x="${m.left - 10}" y="${y(t) + 4}" text-anchor="end">${compact(t)}</text></g>`).join("")}
    ${data.map((d, i) => (i % 3 === 0 || i === data.length - 1) ? `<text class="axis-label" x="${x(i)}" y="${height - 16}" text-anchor="middle">${d.month}</text>` : "").join("")}
    <path class="area-path" d="${area}"/><path class="line-path" d="${line}"/>
    ${partialIndex >= 0 ? `<line class="partial-line" x1="${x(partialIndex) - 8}" x2="${x(partialIndex) - 8}" y1="${m.top}" y2="${height - m.bottom}"/><text x="${x(partialIndex) - 13}" y="${m.top + 8}" fill="#ff735f" font-size="10" text-anchor="end">不完整月</text>` : ""}
    ${data.map((d, i) => `<circle class="point-hit" cx="${x(i)}" cy="${y(d[state.metric])}" r="10" data-index="${i}"/>`).join("")}
  </svg>`;
  $$(".point-hit", host).forEach((node) => {
    node.addEventListener("pointerenter", (event) => showPulsePoint(Number(node.dataset.index), event));
    node.addEventListener("pointermove", moveTooltip);
    node.addEventListener("pointerleave", hideTooltip);
  });
  const latestFull = data.find((row) => row.month === "2025-12");
  $("#pulseValue").textContent = compact(latestFull[state.metric]);
  $("#pulseLabel").textContent = `2025-12 · ${state.metric === "regular" ? "常规借阅" : "含续借"}`;
}

function showPulsePoint(index, event) {
  const row = state.data.monthly[index];
  $("#pulseValue").textContent = compact(row[state.metric]);
  $("#pulseLabel").textContent = `${row.month} · ${state.metric === "regular" ? "常规借阅" : "含续借"}`;
  showTooltip(`<b>${row.month}</b><br>常规借阅 ${fmt(row.regular)}<br>含续借 ${fmt(row.inclusive)}<br>续借增量 ${pct(row.renewal_rate)}`, event);
}

function renderCategories() {
  const rows = state.data.categories.slice(0, 16);
  const host = $("#categoryBubbles");
  const w = host.clientWidth || 850, h = 600;
  const max = Math.max(...rows.map((r) => r.y2025));
  const nodes = rows.map((r, i) => ({ ...r, radius: 36 + Math.sqrt(r.y2025 / max) * 98, angle: i * 2.39996 }));
  const placed = [];
  nodes.forEach((node, i) => {
    if (i === 0) { node.x = w * .48; node.y = h * .49; }
    else {
      let dist = 62 + i * 18;
      for (let attempt = 0; attempt < 260; attempt++) {
        const angle = node.angle + attempt * .17;
        node.x = w * .5 + Math.cos(angle) * dist;
        node.y = h * .5 + Math.sin(angle) * dist * .66;
        const inside = node.x > node.radius && node.x < w - node.radius && node.y > node.radius && node.y < h - node.radius;
        const clear = placed.every((p) => Math.hypot(node.x - p.x, node.y - p.y) > node.radius + p.radius + 6);
        if (inside && clear) break;
        dist += 1.5;
      }
    }
    placed.push(node);
  });
  host.innerHTML = nodes.map((r) => {
    const tone = r.growth > .015 ? "#6dd8aa" : r.growth < -.08 ? "#f3947f" : "#74cbd7";
    return `<button class="bubble ${r.code === state.category ? "active" : ""}" data-code="${r.code}" style="width:${r.radius * 2}px;height:${r.radius * 2}px;left:${r.x - r.radius}px;top:${r.y - r.radius}px;background:${tone}"><span><b>${r.code}</b><small>${esc(r.name)}<br>${compact(r.y2025)}</small></span></button>`;
  }).join("");
  $$(".bubble", host).forEach((button) => button.addEventListener("click", () => { state.category = button.dataset.code; renderCategories(); renderCategoryDetail(); }));
  renderCategoryDetail();
}

function renderCategoryDetail() {
  const row = state.data.categories.find((r) => r.code === state.category) || state.data.categories[0];
  $("#categoryDetail").innerHTML = `<div><span class="detail-code">${esc(row.code)}</span><h3>${esc(row.name)}</h3></div>
    <div class="detail-row"><span>2025 常规借阅</span><b>${fmt(row.y2025)}</b></div>
    <div class="detail-row"><span>有效分类占比</span><b>${pct(row.share)}</b></div>
    <div class="detail-row"><span>同比 2024</span><b class="${row.growth >= 0 ? "up" : "down"}">${row.growth >= 0 ? "+" : ""}${pct(row.growth)}</b></div>
    <div class="detail-row"><span>续借增量率</span><b>${pct(row.renewal_rate)}</b></div>
    <div class="detail-row"><span>每活跃 bib-月借阅</span><b>${row.intensity.toFixed(2)}</b></div>
    <p class="note">“每活跃 bib-月借阅”是强度指标，不是馆藏周转率。</p>`;
}

function renderHeatmap() {
  const d = state.data;
  const catMap = Object.fromEntries(d.categories.map((r) => [r.code, r.name]));
  const rows = d.heatmap.rows.map((row) => {
    const min = Math.min(...row.values), max = Math.max(...row.values);
    const cells = row.values.map((value, i) => {
      const v = max === min ? .5 : (value - min) / (max - min);
      return `<span class="heat-cell" style="--v:${(.12 + v * .88).toFixed(3)}" data-label="${esc(d.heatmap.months[i])}" data-value="${value}"></span>`;
    }).join("");
    return `<div class="heat-row"><span class="heat-label">${row.code} · ${esc(catMap[row.code])}</span>${cells}</div>`;
  }).join("");
  const months = `<div class="heat-row heat-months"><span></span>${d.heatmap.months.map((m, i) => `<span>${i % 2 ? "" : m}</span>`).join("")}</div>`;
  $("#categoryHeatmap").innerHTML = months + rows;
  $$(".heat-cell").forEach((cell) => {
    cell.addEventListener("pointerenter", (event) => showTooltip(`<b>${cell.dataset.label}</b><br>常规借阅 ${fmt(cell.dataset.value)}`, event));
    cell.addEventListener("pointermove", moveTooltip);
    cell.addEventListener("pointerleave", hideTooltip);
  });
}

function renderL3() {
  const list = (rows, mode) => rows.slice(0, 7).map((r) => `<div class="rank-item"><span class="rank-code">${esc(r.code)}</span><span class="rank-name"><b>${esc(r.parent)}</b><small>${esc(String(r.representative || "").replace(/ 专著$/, ""))}</small></span><strong class="rank-change ${mode}">${r.growth > 0 ? "+" : ""}${pct(r.growth)}</strong></div>`).join("");
  $("#growthList").innerHTML = list(state.data.l3Growth, "up");
  $("#declineList").innerHTML = list(state.data.l3Decline, "down");
}

function renderRankFlow() {
  const rows = state.data.rankFlows;
  const groups = [...new Set(rows.map((r) => r.bib_code))].map((bib) => ({ bib, title: rows.find((r) => r.bib_code === bib).title, rows: rows.filter((r) => r.bib_code === bib) }));
  const months = [...new Set(rows.map((r) => r.month))].sort();
  const width = 1120, height = 500, m = { top: 30, right: 30, bottom: 42, left: 48 };
  const x = (month) => m.left + months.indexOf(month) * (width - m.left - m.right) / (months.length - 1);
  const y = (rank) => m.top + (rank - 1) / 299 * (height - m.top - m.bottom);
  const grid = [1, 50, 100, 150, 200, 250, 300].map((rank) => `<g><line class="grid-line" x1="${m.left}" x2="${width - m.right}" y1="${y(rank)}" y2="${y(rank)}"/><text class="axis-label" x="${m.left - 10}" y="${y(rank) + 4}" text-anchor="end">${rank}</text></g>`).join("");
  const lines = groups.map((group, i) => {
    const lookup = Object.fromEntries(group.rows.map((r) => [r.month, r]));
    let path = "";
    months.forEach((month) => { const r = lookup[month]; if (r) path += `${path ? "L" : "M"}${x(month).toFixed(1)},${y(r.rank).toFixed(1)} `; });
    return `<path class="flow-line" data-bib="${group.bib}" stroke="${COLORS[i % COLORS.length]}" d="${path}"/>${group.rows.map((r) => `<circle class="flow-point" data-bib="${group.bib}" data-title="${esc(group.title)}" data-month="${r.month}" data-rank="${r.rank}" data-regular="${r.regular}" cx="${x(r.month)}" cy="${y(r.rank)}" r="3.3" fill="${COLORS[i % COLORS.length]}"/>`).join("")}`;
  }).join("");
  $("#rankFlow").innerHTML = `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true">${grid}${months.map((month) => `<text class="axis-label" x="${x(month)}" y="${height - 14}" text-anchor="middle">${month.slice(5)}</text>`).join("")}${lines}</svg>`;
  $("#flowLegend").innerHTML = groups.slice(0, 8).map((g, i) => `<span class="flow-chip" data-bib="${g.bib}" style="--c:${COLORS[i]}"><i></i>${esc(g.title)}</span>`).join("");
  $$(".flow-point").forEach((node) => {
    node.addEventListener("pointerenter", (event) => { highlightFlow(node.dataset.bib); showTooltip(`<b>${node.dataset.title}</b><br>${node.dataset.month} · 第 ${node.dataset.rank} 名<br>常规借阅 ${fmt(node.dataset.regular)}`, event); });
    node.addEventListener("pointermove", moveTooltip);
    node.addEventListener("pointerleave", () => { highlightFlow(null); hideTooltip(); });
  });
  $$(".flow-chip").forEach((chip) => { chip.addEventListener("pointerenter", () => highlightFlow(chip.dataset.bib)); chip.addEventListener("pointerleave", () => highlightFlow(null)); });
}

function highlightFlow(bib) {
  $$(".flow-line").forEach((line) => { line.style.opacity = !bib || line.dataset.bib === bib ? "1" : ".08"; line.style.strokeWidth = line.dataset.bib === bib ? "5" : "2.2"; });
  $$(".flow-point").forEach((point) => { point.style.opacity = !bib || point.dataset.bib === bib ? "1" : ".08"; });
}

function renderMigrations() {
  $("#rankRisers").innerHTML = state.data.rankPairs.slice(0, 7).map((r) => `<div class="migration-row"><span><b>${esc(r.书名)}</b><small>bib ${r.bib_code} · 借阅 ${r.loan_growth >= 0 ? "+" : ""}${pct(r.loan_growth)}</small></span><strong>${r.rank_2024} → ${r.rank_2025}</strong></div>`).join("");
  $("#editionList").innerHTML = state.data.editions.slice(0, 6).map((r) => `<div class="migration-row"><span><b>${esc(r.书名)}</b><small>跨年度榜单累计 ${fmt(r.regular)} 次</small></span><strong>${r.editions} 版</strong></div>`).join("");
}

function renderSeries() {
  const rows = state.data.series;
  const host = $("#seriesIslands");
  const w = host.clientWidth || 1100, h = 640;
  const max = Math.max(...rows.map((r) => r.regular));
  const spots = [[.20,.35],[.48,.48],[.74,.27],[.80,.67],[.35,.76],[.59,.16],[.12,.72],[.62,.77],[.42,.18]];
  host.innerHTML = rows.map((r, i) => {
    const size = 92 + Math.sqrt(r.regular / max) * 160;
    const [px, py] = spots[i % spots.length];
    return `<div class="island" style="width:${size}px;height:${size}px;left:${px * w - size / 2}px;top:${py * h - size / 2}px;background:${COLORS[(i + 1) % COLORS.length]};animation-delay:${-i * .7}s"><b>${esc(r.series)}</b><span>${r.titles} 个 bib · ${compact(r.regular)}</span></div>`;
  }).join("");
}

function renderCoverFilters() {
  const counts = {};
  state.data.books.forEach((b) => { counts[b.category] = (counts[b.category] || 0) + 1; });
  const codes = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
  $("#coverFilters").innerHTML = `<button class="active" data-cat="ALL">全部 ${state.data.books.length}</button>` + codes.map((code) => `<button data-cat="${esc(code)}">${esc(code)} ${counts[code]}</button>`).join("");
  $$("#coverFilters button").forEach((button) => button.addEventListener("click", () => { state.coverCategory = button.dataset.cat; $$("#coverFilters button").forEach((b) => b.classList.toggle("active", b === button)); renderCovers(); }));
}

function atlasStyle(book) {
  const { columns, rows } = state.data.atlas;
  const bx = columns <= 1 ? 0 : book.col / (columns - 1) * 100;
  const by = rows <= 1 ? 0 : book.row / (rows - 1) * 100;
  return `--cols:${columns};--rows:${rows};--bx:${bx}%;--by:${by}%;--tilt:${book.slot % 2 ? "1.4deg" : "-1.4deg"}`;
}

function renderCovers() {
  const q = $("#coverSearch").value.trim().toLowerCase();
  const books = state.data.books.filter((book) => (state.coverCategory === "ALL" || book.category === state.coverCategory) && (!q || [book.title, book.author, book.publisher, book.clc].some((v) => String(v || "").toLowerCase().includes(q))));
  const visible = books.slice(0, state.coverLimit);
  $("#coverWall").innerHTML = visible.map((book) => `<button class="cover-card" data-bib="${book.bib}" aria-label="${esc(book.title)}" title="${esc(book.title)}" style="${atlasStyle(book)}"></button>`).join("");
  $("#coverCount").textContent = `显示 ${fmt(visible.length)} / 匹配 ${fmt(books.length)}`;
  $("#coverMore").hidden = visible.length >= books.length;
  $$(".cover-card").forEach((card) => card.addEventListener("click", () => openBook(card.dataset.bib)));
}

function openBook(bib) {
  const book = state.data.books.find((b) => b.bib === bib);
  const annual = state.data.top2025.find((b) => b.bib_code === bib);
  $("#bookDialogBody").innerHTML = `<div class="book-detail"><div class="book-cover-large" style="${atlasStyle(book)}"></div><div><p class="kicker">热门封面 · bib ${esc(book.bib)}</p><h3>${esc(book.title)}</h3><dl><dt>作者</dt><dd>${esc(book.author || "未标注")}</dd><dt>出版社</dt><dd>${esc(book.publisher || "未标注")}</dd><dt>分类号</dt><dd>${esc(book.clc || "未标注")}</dd>${annual ? `<dt>2025 排名</dt><dd>第 ${annual.rank} 名</dd><dt>常规借阅</dt><dd>${fmt(annual.regular)} 次</dd><dt>含续借</dt><dd>${fmt(annual.inclusive)} 次</dd>` : ""}</dl></div></div>`;
  $("#bookDialog").showModal();
}

function renderQuality() {
  const q = state.data.quality;
  const rows = [[fmt(q.monthlyCategoryRows), "月度分类记录"], [fmt(q.monthlyTopRows), "月度榜单记录"], [fmt(q.uniqueMonthlyTopBooks), "月榜唯一热门 bib"], ["100%", "热门 bib 封面匹配"], ["10,500", "馆藏样本封面粒子"], ["3", "关系图谱视图"]];
  $("#qualityGrid").innerHTML = rows.map(([value, label]) => `<article class="quality reveal"><strong>${value}</strong><span>${label}</span></article>`).join("");
}

function renderSampleLab() {
  const d = state.sample;
  if (!d) return;
  const s = d.summary;
  const kpis = [
    [fmt(d.meta.sampleEvents), "条业务事件", `${d.meta.periodStart}—${d.meta.periodEnd}`],
    [fmt(s.activeReaders), "名样本读者", "原始编号不公开"],
    [fmt(s.regularLoans), "次常规借书", "主分析口径"],
    [fmt(s.distinctBibs), "种书目", "按 bib# 连续截取"],
    [fmt(s.servicePoints), "个服务网点", "表示业务发生地点"],
  ];
  $("#sampleKpis").innerHTML = kpis.map(([value, label, note]) => `<article class="sample-kpi reveal"><strong>${value}</strong><span>${esc(label)}</span><small>${esc(note)}</small></article>`).join("");
  renderReaderNebula();
  renderSampleAgeDetail();
  renderSampleAgeCategory();
  renderSampleCategories();
  renderSampleActions();
  renderSampleTimeline();
  renderSampleTimeBands();
  renderSampleRegions();
  renderSampleQuality();
}

function sampleParticleStyle(index, count, colorIndex) {
  const angle = index * 2.399963 + colorIndex * .73;
  const radius = 7 + Math.sqrt((index + 1) / Math.max(count, 1)) * 39;
  const x = 50 + Math.cos(angle) * radius;
  const y = 50 + Math.sin(angle) * radius * .84;
  const size = 3.5 + ((index * 7 + colorIndex * 3) % 5) * .7;
  return `--x:${x.toFixed(2)}%;--y:${y.toFixed(2)}%;--s:${size.toFixed(1)}px;--delay:${(-index * .13).toFixed(2)}s;--particle:${COLORS[colorIndex]}`;
}

function renderReaderNebula() {
  const bands = state.sample.age.bands;
  $("#readerNebula").innerHTML = bands.map((band, bandIndex) => {
    const particles = Array.from({ length: band.activeReaders }, (_, index) => `<i style="${sampleParticleStyle(index, band.activeReaders, bandIndex)}"></i>`).join("");
    return `<button class="reader-cluster ${state.sampleAge === band.key ? "active" : ""}" type="button" data-age="${band.key}" aria-label="${esc(band.label)}，${band.activeReaders}名活跃读者"><span class="particle-cloud">${particles}</span><b>${esc(band.label)}</b><strong>${fmt(band.activeReaders)}</strong><small>名活跃读者</small></button>`;
  }).join("");
  $$(".reader-cluster").forEach((button) => button.addEventListener("click", () => {
    state.sampleAge = state.sampleAge === button.dataset.age ? "ALL" : button.dataset.age;
    renderReaderNebula();
    renderSampleAgeDetail();
    renderSampleAgeCategory();
  }));
}

function renderSampleAgeDetail() {
  const d = state.sample;
  const band = d.age.bands.find((row) => row.key === state.sampleAge);
  const allReaders = d.age.bands.reduce((sum, row) => sum + row.activeReaders, 0);
  const allLoans = d.age.bands.reduce((sum, row) => sum + row.loanEvents, 0);
  const allRenewals = d.age.bands.reduce((sum, row) => sum + row.renewalEvents, 0);
  $("#sampleAgeTitle").textContent = band ? band.label : "全部年龄有效群体";
  $("#sampleAgeValue").textContent = `${fmt(band ? band.activeReaders : allReaders)} 人`;
  const loans = band ? band.loanEvents : allLoans;
  const renewals = band ? band.renewalEvents : allRenewals;
  $("#sampleAgeNarrative").innerHTML = `产生 <b>${fmt(loans)}</b> 次常规借书与 <b>${fmt(renewals)}</b> 次续借动作。${band ? "再次点击星群可返回全部。" : "点击左侧任一星群查看群体差异。"}`;
  const genderMax = Math.max(...d.gender.groups.map((row) => row.activeReaders));
  $("#sampleGender").innerHTML = d.gender.groups.map((row, index) => `<div><span>${esc(row.label)}</span><i><em style="width:${row.activeReaders / genderMax * 100}%;background:${COLORS[index ? 7 : 3]}"></em></i><b>${fmt(row.activeReaders)}人</b></div>`).join("");
}

function renderSampleAgeCategory() {
  const d = state.sample.ageCategory;
  const categories = state.sample.categories;
  const cells = new Map(d.cells.map((cell) => [`${cell.age}:${cell.category}`, cell]));
  const rows = d.ageBands.map((age) => {
    const selected = state.sampleAge === "ALL" || state.sampleAge === age.key;
    const items = d.categories.map((code) => {
      const cell = cells.get(`${age.key}:${code}`);
      return `<span class="sample-heat-cell level-${cell.readerLevel}" title="${esc(age.label)} × ${esc(code)}：${esc(cell.readerBand)}名活跃读者"><i>${esc(cell.readerBand)}</i></span>`;
    }).join("");
    return `<div class="sample-heat-row ${selected ? "selected" : "dim"}"><b>${esc(age.label)}</b>${items}</div>`;
  }).join("");
  const head = `<div class="sample-heat-row sample-heat-head"><b>年龄</b>${d.categories.map((code) => { const row = categories.find((item) => item.code === code); return `<span title="${esc(row?.name || code)}">${esc(code)}</span>`; }).join("")}</div>`;
  $("#sampleAgeCategory").innerHTML = `${head}${rows}<p>${esc(d.metric)} · ${esc(d.privacyRule)}</p>`;
}

function renderSampleCategories() {
  const rows = state.sample.categories;
  const max = Math.max(...rows.map((row) => row.loanEvents));
  $("#sampleCategories").innerHTML = rows.map((row, index) => `<div class="sample-bar-row"><span><b>${esc(row.code)}</b><small>${esc(row.name)}</small></span><i><em style="width:${row.loanEvents / max * 100}%;background:${COLORS[index % COLORS.length]}"></em></i><strong>${fmt(row.loanEvents)}</strong><small class="reader-band">读者 ${esc(row.readerBand)}</small></div>`).join("");
}

function renderSampleActions() {
  const rows = state.sample.actions;
  const total = rows.reduce((sum, row) => sum + row.events, 0);
  $("#sampleActions").innerHTML = rows.map((row, index) => `<article style="--share-pct:${(row.events / total * 100).toFixed(1)}%;--action:${COLORS[[0,3,8,1][index]]}"><span>${esc(row.label)}</span><strong>${fmt(row.events)}</strong><small>${pct(row.events / total)} 事件占比</small><i></i></article>`).join("");
}

function renderSampleTimeline() {
  const rows = state.sample.timeline.months;
  const width = 940, height = 300, m = { top: 26, right: 20, bottom: 42, left: 46 };
  const max = Math.max(...rows.map((row) => row.loan + row.renewal + row.return)) * 1.08;
  const step = (width - m.left - m.right) / rows.length;
  const barWidth = Math.min(64, step * .62);
  const y = (value) => height - m.bottom - value / max * (height - m.top - m.bottom);
  const colors = { loan: COLORS[0], renewal: COLORS[3], return: COLORS[1] };
  const labels = { loan: "常规借书", renewal: "续借", return: "归还" };
  const bars = rows.map((row, index) => {
    const x = m.left + step * index + (step - barWidth) / 2;
    let bottom = height - m.bottom;
    const segments = ["loan", "renewal", "return"].map((key) => {
      const segmentHeight = (row[key] / max) * (height - m.top - m.bottom);
      bottom -= segmentHeight;
      return `<rect class="sample-time-segment" x="${x}" y="${bottom}" width="${barWidth}" height="${segmentHeight}" rx="4" fill="${colors[key]}" data-label="${row.month} · ${labels[key]}" data-value="${row[key]}"/>`;
    }).join("");
    return `${segments}<text x="${x + barWidth / 2}" y="${height - 16}" text-anchor="middle">${row.month.slice(5)}月</text>`;
  }).join("");
  const ticks = [0, .25, .5, .75, 1].map((ratio) => {
    const value = max * ratio;
    return `<line x1="${m.left}" x2="${width - m.right}" y1="${y(value)}" y2="${y(value)}"/><text x="${m.left - 9}" y="${y(value) + 4}" text-anchor="end">${Math.round(value)}</text>`;
  }).join("");
  $("#sampleTimeline").innerHTML = `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true"><g class="sample-time-grid">${ticks}</g>${bars}</svg>`;
  $$(".sample-time-segment").forEach((node) => {
    node.addEventListener("pointerenter", (event) => showTooltip(`<b>${esc(node.dataset.label)}</b><br>${fmt(node.dataset.value)} 条事件`, event));
    node.addEventListener("pointermove", moveTooltip);
    node.addEventListener("pointerleave", hideTooltip);
  });
}

function renderSampleTimeBands() {
  const rows = state.sample.timeline.hourBands;
  const max = Math.max(...rows.map((row) => row.loanEvents));
  $("#sampleTimeBands").innerHTML = `<div><span>常规借书发生时段</span>${rows.map((row, index) => `<article><b>${esc(row.label)}</b><i><em style="height:${Math.max(12, row.loanEvents / max * 100)}%;background:${COLORS[(index + 4) % COLORS.length]}"></em></i><strong>${fmt(row.loanEvents)}</strong></article>`).join("")}</div><p><b>上午是样本中的高频窗口。</b>08—11时共发生 ${fmt(rows[0].loanEvents + rows[1].loanEvents)} 次常规借书，占 ${pct((rows[0].loanEvents + rows[1].loanEvents) / state.sample.summary.regularLoans)}。</p>`;
}

function renderSampleRegions() {
  const d = state.sample.regions;
  const maxRegion = Math.max(...d.districts.map((row) => row.loanEvents));
  $("#sampleRegions").innerHTML = d.districts.map((row, index) => `<div><span>${esc(row.name)}</span><i><em style="width:${row.loanEvents / maxRegion * 100}%;background:${COLORS[(index + 2) % COLORS.length]}"></em></i><b>${fmt(row.loanEvents)}</b></div>`).join("") + `<p>${esc(d.meaning)}</p>`;
  const maxBranch = Math.max(...d.branches.map((row) => row.loanEvents));
  $("#sampleBranches").innerHTML = d.branches.map((row, index) => `<article style="--intensity:${row.loanEvents / maxBranch}"><span>${String(index + 1).padStart(2, "0")}</span><b>${esc(row.name)}</b><strong>${fmt(row.loanEvents)}</strong><small>常规借书事件</small></article>`).join("");
}

function renderSampleQuality() {
  const d = state.sample;
  const q = d.quality;
  const checks = [
    [pct(q.birthCoverage), "出生日期字段"],
    [pct(q.genderCoverage), "性别字段"],
    [pct(q.itemCoverage), "册条码字段"],
    [pct(q.isbnCoverage), "ISBN字段"],
  ];
  $("#sampleQuality").innerHTML = `<div class="sample-quality-metrics">${checks.map(([value, label]) => `<article><strong>${value}</strong><span>${esc(label)}</span></article>`).join("")}</div><div class="sample-boundaries"><p class="kicker">四条不可跨越的解释边界</p>${q.warnings.map((warning, index) => `<p><b>${String(index + 1).padStart(2, "0")}</b>${esc(warning)}</p>`).join("")}</div>`;
}

function bindEvents() {
  $$(".metric-toggle button").forEach((button) => button.addEventListener("click", () => { state.metric = button.dataset.metric; $$(".metric-toggle button").forEach((b) => b.classList.toggle("active", b === button)); renderPulse(); }));
  $("#nextSignal").addEventListener("click", () => { state.signal += 1; renderSignals(); });
  $("#heroInsight").addEventListener("click", () => { const list = insights(); const current = $("#randomInsight").textContent; let next = current; while (next === current) next = list[Math.floor(Math.random() * list.length)]; $("#randomInsight").textContent = next; });
  $("#coverSearch").addEventListener("input", renderCovers);
  $("#coverMore").addEventListener("click", () => { state.coverLimit = state.data.books.length; renderCovers(); });
  $("#motionToggle").addEventListener("click", () => { state.motion = !state.motion; document.body.classList.toggle("motion-paused", !state.motion); $("#motionToggle").textContent = state.motion ? "暂停动态" : "继续动态"; $("#motionToggle").setAttribute("aria-pressed", String(!state.motion)); document.dispatchEvent(new CustomEvent("reading-motion-change", { detail: { motion: state.motion } })); });
  $(".dialog-close").addEventListener("click", () => $("#bookDialog").close());
  $("#bookDialog").addEventListener("click", (event) => { if (event.target === $("#bookDialog")) $("#bookDialog").close(); });
  addEventListener("scroll", updateProgress, { passive: true });
  let timer;
  addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(() => { renderPulse(); renderCategories(); renderSeries(); }, 180); });
}

function observeReveals() {
  const observer = new IntersectionObserver((entries) => entries.forEach((entry) => { if (entry.isIntersecting) { entry.target.classList.add("visible"); observer.unobserve(entry.target); } }), { threshold: .08 });
  $$(".reveal").forEach((node) => observer.observe(node));
}

function updateProgress() {
  const max = document.documentElement.scrollHeight - innerHeight;
  $("#progress").style.width = `${max > 0 ? scrollY / max * 100 : 0}%`;
}

function showTooltip(html, event) { const tip = $("#tooltip"); tip.innerHTML = html; tip.classList.add("show"); moveTooltip(event); }
function moveTooltip(event) { const tip = $("#tooltip"); tip.style.left = `${Math.min(innerWidth - 280, event.clientX)}px`; tip.style.top = `${Math.min(innerHeight - 110, event.clientY)}px`; }
function hideTooltip() { $("#tooltip").classList.remove("show"); }

function startHeroCanvas() {
  const canvas = $("#heroCanvas"), ctx = canvas.getContext("2d", { alpha: true });
  const image = new Image(); image.src = ATLAS_URL;
  let nodes = [], raf = 0, pointer = { x: 0, y: 0 };
  let seed = 2025;
  const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
  function resize() {
    const dpr = Math.min(devicePixelRatio || 1, 2), rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr; canvas.height = rect.height * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    nodes = state.data.books.slice(0, 64).map((book, i) => ({ book, angle: rand() * Math.PI * 2, radius: 120 + rand() * Math.min(rect.width, rect.height) * .5, speed: (.00004 + rand() * .00009) * (i % 2 ? 1 : -1), size: 18 + rand() * 28, phase: rand() * 10 }));
  }
  function draw(time) {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    ctx.clearRect(0, 0, w, h); ctx.save(); ctx.translate(pointer.x * 10, pointer.y * 8);
    nodes.forEach((node, i) => {
      const a = node.angle + time * node.speed;
      const x = w / 2 + Math.cos(a) * node.radius * (w > 700 ? 1.25 : .72);
      const y = h / 2 + Math.sin(a) * node.radius * .62 + Math.sin(time * .0007 + node.phase) * 12;
      const alpha = .22 + (Math.sin(time * .001 + node.phase) + 1) * .14;
      if (image.complete && image.naturalWidth) {
        const aw = state.data.atlas.cellWidth, ah = state.data.atlas.cellHeight;
        ctx.globalAlpha = alpha;
        ctx.drawImage(image, node.book.col * aw, node.book.row * ah, aw, ah, x - node.size / 2, y - node.size * .69, node.size, node.size * 1.38);
      }
      if (i < 24) {
        ctx.globalAlpha = .12; ctx.strokeStyle = COLORS[i % COLORS.length]; ctx.beginPath(); ctx.moveTo(w / 2, h / 2); ctx.lineTo(x, y); ctx.stroke();
      }
    });
    ctx.restore(); ctx.globalAlpha = 1;
    raf = requestAnimationFrame(draw);
  }
  addEventListener("pointermove", (event) => { pointer.x = event.clientX / innerWidth - .5; pointer.y = event.clientY / innerHeight - .5; }, { passive: true });
  addEventListener("resize", resize); resize(); raf = requestAnimationFrame(draw);
  document.addEventListener("visibilitychange", () => { if (document.hidden) cancelAnimationFrame(raf); else raf = requestAnimationFrame(draw); });
}
