(function () {
  "use strict";

  const COLORS = ["#64e6e4", "#ff735f", "#c7ef70", "#5ea8ff", "#c893ff", "#ffd166", "#47c9a2", "#f38bb9", "#81b3c8", "#f0a45d", "#75d7ff", "#a7df83", "#ff9185", "#61b8a9", "#9cacf5", "#e4c55d"];
  const CAT_NAMES = { A: "马列主义", B: "哲学宗教", C: "社会科学", D: "政治法律", E: "军事", F: "经济", G: "文教体育", H: "语言文字", I: "文学", J: "艺术", K: "历史地理", N: "自然科学", O: "数理化学", P: "天文地球", Q: "生物科学", R: "医药卫生", S: "农业科学", T: "工业技术", U: "交通运输", V: "航空航天", X: "环境安全", Z: "综合图书" };
  const CRUISE_LAYOUTS = ["galaxy", "category", "time", "color", "tile", "glyph"];
  const CRUISE_LABELS = { galaxy: "星系", category: "分类", time: "时间 / 排名", color: "色彩 / 指标", tile: "封面墙", glyph: "拼字" };
  const CRUISE_DWELL_MS = 10000;
  const CRUISE_MORPH_MS = 1800;
  const hash = (value) => { let h = 2166136261; for (const ch of String(value)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; };
  const esc = (value) => String(value ?? "").replace(/[&<>'"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" })[c]);
  const fmt = (n) => new Intl.NumberFormat("zh-CN").format(Math.round(Number(n) || 0));
  const compact = (n) => n >= 10000 ? `${(n / 10000).toFixed(n >= 1000000 ? 1 : 2)}万` : fmt(n);
  const svgNS = "http://www.w3.org/2000/svg";

  let report = null;
  let openBook = () => {};
  let deckView = null;
  let items = [];
  let iconAtlas = "";
  let iconMapping = {};
  let dataset = "borrowed";
  let layout = "galaxy";
  let forceMode = "off";
  let forceTick = 0;
  let viewState = { target: [0, 0, 0], rotationOrbit: 0, rotationX: 28, zoom: -1.2, minZoom: -5, maxZoom: 7 };
  let cruising = false;
  let cruiseFrame = 0;
  let cruiseTime = 0;
  let cruiseLayoutIndex = 0;
  let cruiseNextSwitch = 0;
  let cruiseTargetView = null;
  let cruisePreviousLayout = null;
  let cruiseLayoutChangedAt = 0;
  let tideTick = 0;
  let lastTideFrame = 0;
  let motionEnabled = true;
  let collectionCache = null;
  let activeFacet = "";
  let graphSimulation = null;
  let graphMode = "classification";

  const universePosition = (item) => item._tidePosition || item._disp || item._pos[layout] || item._pos.galaxy;
  const universeSize = (item) => item._size * (item._sizeBoost || 1) * (item._tideScale || 1);
  const universeColor = (item) => item._dimmed ? [150, 160, 165, 45] : [255, 255, 255, 255];
  const tideGlowColor = (item) => {
    const energy = item._dimmed ? 0 : (item._tideEnergy || 0);
    return [82 + energy * 42, 174 + energy * 66, 236 - energy * 58, 6 + energy * 52];
  };

  function init(data, actions = {}) {
    report = data;
    openBook = actions.openBook || openBook;
    if (!window.deck || !window.deck.Deck) {
      setStatus("当前浏览器无法启动 GPU 粒子，其他图表仍可正常阅读。", false);
    } else {
      mountDeck();
      useBorrowedDataset();
      wireUniverse();
    }
    if (window.d3 && window.d3.forceSimulation) {
      wireGraph();
      renderGraph("classification");
    }
    document.addEventListener("reading-motion-change", (event) => {
      motionEnabled = event.detail.motion;
      if (!motionEnabled) stopCruise();
    });
  }

  function mountDeck() {
    const { Deck, OrbitView } = window.deck;
    deckView = new Deck({
      canvas: "universeCanvas",
      views: new OrbitView({ orbitAxis: "Y", fovy: 48 }),
      viewState,
      controller: true,
      layers: [],
      onViewStateChange: ({ viewState: next }) => { if (cruising) stopCruise(); viewState = next; deckView.setProps({ viewState }); },
      onHover: handleParticleHover,
      onClick: ({ object }) => {
        if (!object) return;
        if (dataset === "borrowed") openBook(object.bib);
        else showCollectionDetail(object);
      },
      getCursor: ({ isDragging, isHovering }) => isDragging ? "grabbing" : isHovering ? "pointer" : "grab"
    });
  }

  function makeLayers() {
    const { IconLayer, ScatterplotLayer } = window.deck;
    const layers = [];
    const flatLayout = layout === "tile" || layout === "glyph";
    if (cruising && ScatterplotLayer) layers.push(new ScatterplotLayer({
      id: `reading-universe-tide-glow-${dataset}`,
      data: items,
      getPosition: universePosition,
      getRadius: (d) => universeSize(d) * (flatLayout ? .22 + (d._tideEnergy || 0) * .3 : .38 + (d._tideEnergy || 0) * .55),
      getFillColor: tideGlowColor,
      radiusUnits: "common",
      radiusMinPixels: 1,
      radiusMaxPixels: flatLayout ? (dataset === "collection" ? 5 : 8) : (dataset === "collection" ? 9 : 15),
      stroked: false,
      pickable: false,
      opacity: .46,
      updateTriggers: { getPosition: tideTick, getRadius: tideTick, getFillColor: `${forceTick}:${tideTick}` }
    }));
    layers.push(new IconLayer({
      id: `reading-universe-${dataset}`,
      data: items,
      iconAtlas,
      iconMapping,
      getIcon: (d) => d.id,
      getPosition: universePosition,
      getSize: universeSize,
      getColor: universeColor,
      sizeUnits: "common",
      sizeMinPixels: dataset === "collection" ? 2 : 4,
      sizeMaxPixels: dataset === "collection" ? 48 : 84,
      billboard: true,
      pickable: true,
      transitions: forceMode === "off" && !cruising ? { getPosition: { duration: 1250, easing: (t) => 1 - Math.pow(1 - t, 3) }, getColor: 300 } : { getColor: 200 },
      updateTriggers: { getPosition: `${layout}:${forceTick}:${tideTick}`, getSize: `${forceTick}:${tideTick}`, getColor: forceTick }
    }));
    return layers;
  }

  function refreshDeck() {
    if (deckView) deckView.setProps({ layers: makeLayers() });
  }

  function useBorrowedDataset() {
    dataset = "borrowed";
    layout = "galaxy";
    activeFacet = "";
    resetForce();
    const annual = new Map(report.top2025.map((d) => [String(d.bib_code), d]));
    const monthly = new Map();
    for (const row of report.rankFlows) {
      const key = String(row.bib_code);
      if (!monthly.has(key)) monthly.set(key, []);
      monthly.get(key).push(row);
    }
    const categories = [...new Set(report.books.map((d) => d.category))].sort();
    const catIndex = Object.fromEntries(categories.map((d, i) => [d, i]));
    const glyph = glyphPoints(report.books.length, "阅");
    const mapping = {};
    items = report.books.map((book, index) => {
      const stat = annual.get(String(book.bib));
      const flows = monthly.get(String(book.bib)) || [];
      const loan = stat?.regular || flows.reduce((sum, row) => sum + row.regular, 0);
      const inclusive = stat?.inclusive || loan;
      const renewal = loan ? Math.max(0, inclusive / loan - 1) : 0;
      const persistence = new Set(flows.map((d) => d.month)).size;
      const bestRank = Math.min(...flows.map((d) => d.rank), stat?.rank || 300);
      const firstMonth = flows.length ? Math.min(...flows.map((d) => Number(d.month.slice(5)))) : 12;
      const ci = catIndex[book.category] || 0;
      const angle = ci / categories.length * Math.PI * 2 + ((hash(book.bib) % 1000) / 1000 - .5) * .42;
      const rankRadius = 150 + Math.sqrt(Math.max(1, bestRank)) * 47;
      const clusterAngle = ci / categories.length * Math.PI * 2;
      const clusterCenter = [Math.cos(clusterAngle) * 780, Math.sin(clusterAngle) * 580];
      const jitterAngle = (hash(`${book.bib}:a`) % 6283) / 1000;
      const jitterRadius = 20 + (hash(`${book.bib}:r`) % 230);
      const metricAngle = ci / categories.length * Math.PI * 2;
      const metricRadius = 360 + Math.log1p(loan) * 24;
      const tileCols = 40;
      const item = {
        ...book,
        id: book.bib,
        theme: CAT_NAMES[book.category] || book.category,
        loan, renewal, persistence, bestRank,
        _size: 24 + Math.log1p(loan) * 2.7,
        _pos: {
          galaxy: [Math.cos(angle) * rankRadius, Math.sin(angle) * rankRadius * .72, (persistence - 5) * 48 + (hash(book.bib) % 70)],
          category: [clusterCenter[0] + Math.cos(jitterAngle) * jitterRadius, clusterCenter[1] + Math.sin(jitterAngle) * jitterRadius, (persistence - 4) * 52],
          time: [(firstMonth - 6.5) * 190, (150 - bestRank) * 5.2, (persistence - 5) * 72],
          color: [Math.cos(metricAngle) * metricRadius, (renewal - .35) * 1350, Math.sin(metricAngle) * metricRadius],
          tile: [((index % tileCols) - (tileCols - 1) / 2) * 38, (Math.floor(index / tileCols) - 17.5) * -50, 0],
          glyph: [glyph[index][0] * 12, glyph[index][1] * -12, ((hash(book.bib) % 80) - 40)]
        }
      };
      mapping[item.id] = { x: book.col * report.atlas.cellWidth, y: book.row * report.atlas.cellHeight, width: report.atlas.cellWidth, height: report.atlas.cellHeight, mask: false };
      return item;
    });
    iconAtlas = "./data/cover-atlas.webp";
    iconMapping = mapping;
    updateUniverseUI();
    refreshDeck();
    requestAnimationFrame(() => fitLayout(true));
    setStatus("1,440 张真实热门封面已进入 GPU 空间", true);
  }

  async function useCollectionDataset() {
    dataset = "collection";
    layout = "galaxy";
    activeFacet = "";
    resetForce();
    updateDatasetButtons();
    setStatus("正在按需载入 10,500 册馆藏样本与封面图集…", false);
    try {
      if (!collectionCache) {
        const response = await fetch("./data/collection-sample/catalog.json");
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        collectionCache = await response.json();
      }
      const source = collectionCache.items;
      const themes = collectionCache.facets.theme;
      const regions = collectionCache.facets.region;
      const themeIndex = Object.fromEntries(themes.map((d, i) => [d, i]));
      const regionIndex = Object.fromEntries(regions.map((d, i) => [d, i]));
      const glyph = glyphPoints(source.length, "阅");
      const grouped = new Map();
      for (const item of source) {
        if (!grouped.has(item.theme)) grouped.set(item.theme, []);
        grouped.get(item.theme).push(item);
      }
      const groupOrder = new Map([...grouped.values()].flatMap((group) => group.map((d, i) => [d.id, i])));
      items = source.map((sourceItem, index) => {
        const d = { ...sourceItem };
        const ti = themeIndex[d.theme] || 0;
        const ri = regionIndex[d.region] || 0;
        const year = d.years?.[0] || 2000;
        const clusterAngle = ti / themes.length * Math.PI * 2;
        const center = [Math.cos(clusterAngle) * 900, Math.sin(clusterAngle) * 680];
        const local = groupOrder.get(d.id) || 0;
        const localAngle = (hash(d.id) % 6283) / 1000;
        const localRadius = 20 + Math.sqrt(local) * 8.5;
        const hueAngle = Number(d.hue || 0) / 180 * Math.PI;
        const radius = 410 + (1 - Number(d.light || .5)) * 190;
        const tileCols = 110;
        d._size = 22;
        d._pos = {
          galaxy: [Number(d.ex || 0) * 1250, Number(d.ey || 0) * -1250, (ri - regions.length / 2) * 85 + (hash(d.id) % 90)],
          category: [center[0] + Math.cos(localAngle) * localRadius, center[1] + Math.sin(localAngle) * localRadius, (ri - 3) * 70],
          time: [(year - 1950) * 13, (ti - themes.length / 2) * -310 + ((hash(d.id) % 100) - 50), (ri - 3) * 95],
          color: [Math.cos(hueAngle) * radius, (Number(d.light || .5) - .5) * 1200, Math.sin(hueAngle) * radius],
          tile: [((index % tileCols) - (tileCols - 1) / 2) * 27, (Math.floor(index / tileCols) - 47) * -29, 0],
          glyph: [glyph[index][0] * 8.5, glyph[index][1] * -8.5, ((hash(d.id) % 70) - 35)]
        };
        return d;
      });
      iconAtlas = "./data/collection-sample/atlas.png";
      iconMapping = collectionCache.icon_mapping;
      updateUniverseUI();
      refreshDeck();
      requestAnimationFrame(() => fitLayout(true));
      setStatus("10,500 册馆藏样本已加载 · 当前为视觉相似空间", true);
    } catch (error) {
      console.error(error);
      setStatus(`馆藏样本加载失败：${error.message}`, false);
      useBorrowedDataset();
    }
  }

  function glyphPoints(count, text) {
    const canvas = document.createElement("canvas");
    canvas.width = 240;
    canvas.height = 180;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "white";
    ctx.font = "900 156px serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 120, 92);
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    const candidates = [];
    for (let y = 4; y < canvas.height; y += 3) for (let x = 4; x < canvas.width; x += 3) if (pixels[(y * canvas.width + x) * 4 + 3] > 80) candidates.push([x - 120, y - 90]);
    if (!candidates.length) return Array.from({ length: count }, (_, i) => [i % 40, Math.floor(i / 40)]);
    return Array.from({ length: count }, (_, i) => {
      const point = candidates[Math.floor(i * candidates.length / count) % candidates.length];
      const jitter = i >= candidates.length ? ((hash(i) % 100) / 100 - .5) * 2 : 0;
      return [point[0] + jitter, point[1] - jitter];
    });
  }

  function calculateLayoutView(targetLayout = layout, resetRotation = false) {
    if (!items.length || !deckView) return;
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const d of items) {
      const p = d._pos[targetLayout] || d._pos.galaxy;
      minX = Math.min(minX, p[0]); maxX = Math.max(maxX, p[0]); minY = Math.min(minY, p[1]); maxY = Math.max(maxY, p[1]);
    }
    const canvas = document.getElementById("universeCanvas");
    const width = canvas.clientWidth || 1000, height = canvas.clientHeight || 650;
    const worldW = Math.max(500, maxX - minX), worldH = Math.max(500, maxY - minY);
    let zoom = Math.min(Math.log2(width / (worldW * 1.18)), Math.log2(height / (worldH * 1.18)));
    zoom = Math.max(-5, Math.min(5, zoom));
    return { target: [(minX + maxX) / 2, (minY + maxY) / 2, 0], zoom, rotationOrbit: resetRotation ? 0 : viewState.rotationOrbit, rotationX: resetRotation ? (targetLayout === "tile" || targetLayout === "glyph" ? 0 : 28) : viewState.rotationX };
  }

  function fitLayout(resetRotation = false) {
    const next = calculateLayoutView(layout, resetRotation);
    if (!next) return;
    viewState = { ...viewState, ...next };
    deckView.setProps({ viewState });
  }

  function setUniverseLayout(nextLayout, fromCruise = false) {
    if (!CRUISE_LAYOUTS.includes(nextLayout)) return;
    const previousLayout = layout;
    layout = nextLayout;
    if (fromCruise && previousLayout !== nextLayout) {
      cruisePreviousLayout = previousLayout;
      cruiseLayoutChangedAt = performance.now();
    }
    resetParticleDisplacement();
    document.querySelectorAll("#universeLayouts button").forEach((button) => button.classList.toggle("active", button.dataset.layout === layout));
    refreshDeck();
    updateEncoding();
    if (fromCruise) {
      cruiseTargetView = calculateLayoutView(layout, true);
      updateCruiseHud();
    } else {
      setTimeout(() => fitLayout(layout === "tile" || layout === "glyph"), 80);
    }
  }

  function handleParticleHover(info) {
    const hover = document.getElementById("universeHover");
    if (!info.object) {
      hover.hidden = true;
      if (forceMode !== "off") resetParticleDisplacement();
      return;
    }
    const d = info.object;
    hover.hidden = false;
    hover.innerHTML = dataset === "borrowed"
      ? `<strong>${esc(d.title)}</strong><span><em>${esc(d.theme)}</em> · ${esc(d.clc || "分类未标注")}</span><span>借阅 ${fmt(d.loan)} · 最佳月榜 ${d.bestRank} · 上榜 ${d.persistence} 个月</span><span>${esc(d.author || "作者未标注")}</span>`
      : `<strong>${esc(d.title)}</strong><span><em>${esc(d.theme)}</em> · ${esc(d.subtheme || "分类未标注")}</span><span>${esc(d.era)} · ${esc(d.region)} · 封面色相 ${fmt(d.hue)}°</span><span>视觉坐标 (${Number(d.ex).toFixed(2)}, ${Number(d.ey).toFixed(2)})</span>`;
    const host = document.querySelector(".universe-viewport").getBoundingClientRect();
    const left = Math.min(host.width - 265, Math.max(12, info.x + 16));
    const top = Math.min(host.height - 140, Math.max(12, info.y + 16));
    hover.style.left = `${left}px`; hover.style.top = `${top}px`;
    if (forceMode !== "off") applyForce(d);
  }

  function applyForce(centerItem) {
    const center = centerItem._pos[layout] || centerItem._pos.galaxy;
    const radius = dataset === "collection" ? 150 : 250;
    for (const d of items) {
      const base = d._pos[layout] || d._pos.galaxy;
      const dx = base[0] - center[0], dy = base[1] - center[1];
      const distance = Math.hypot(dx, dy) || 1;
      d._disp = null; d._sizeBoost = 1;
      if (distance > radius) continue;
      const strength = (1 - distance / radius) * (dataset === "collection" ? 80 : 150);
      if (forceMode === "repel") d._disp = [base[0] + dx / distance * strength, base[1] + dy / distance * strength, base[2]];
      if (forceMode === "attract") d._disp = [base[0] - dx / distance * strength * .65, base[1] - dy / distance * strength * .65, base[2]];
      if (forceMode === "vortex") d._disp = [base[0] - dy / distance * strength, base[1] + dx / distance * strength, base[2] + strength * .4];
      if (forceMode === "focus") d._sizeBoost = 1 + (1 - distance / radius) * 3.2;
    }
    centerItem._sizeBoost = forceMode === "focus" ? 5 : 1.7;
    forceTick += 1;
    refreshDeck();
  }

  function resetParticleDisplacement() {
    let dirty = false;
    for (const d of items) if (d._disp || d._sizeBoost !== 1) { d._disp = null; d._sizeBoost = 1; dirty = true; }
    if (dirty) { forceTick += 1; refreshDeck(); }
  }
  function resetForce() { forceMode = "off"; resetParticleDisplacement(); document.querySelectorAll("#universeForces button").forEach((b) => b.classList.toggle("active", b.dataset.force === "off")); }

  function wireUniverse() {
    document.querySelectorAll("[data-universe-dataset]").forEach((button) => button.addEventListener("click", () => {
      if (button.dataset.universeDataset === dataset) return;
      stopCruise();
      button.dataset.universeDataset === "collection" ? useCollectionDataset() : useBorrowedDataset();
    }));
    document.querySelectorAll("#universeLayouts button").forEach((button) => button.addEventListener("click", () => {
      if (cruising) stopCruise();
      setUniverseLayout(button.dataset.layout, false);
    }));
    document.querySelectorAll("#universeForces button").forEach((button) => button.addEventListener("click", () => {
      if (cruising) stopCruise();
      forceMode = button.dataset.force;
      document.querySelectorAll("#universeForces button").forEach((b) => b.classList.toggle("active", b === button));
      if (forceMode === "off") resetParticleDisplacement();
    }));
    document.getElementById("universeReset").addEventListener("click", () => { if (cruising) stopCruise(); fitLayout(true); });
    document.getElementById("universeCruise").addEventListener("click", () => cruising ? stopCruise() : startCruise());
    addEventListener("resize", () => setTimeout(() => { if (cruising) cruiseTargetView = calculateLayoutView(layout, true); else fitLayout(false); }, 160));
  }

  function startCruise() {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setStatus("系统已启用“减少动态”，沉浸巡航保持关闭。", true);
      return;
    }
    if (!motionEnabled || !deckView) {
      setStatus("请先开启动态效果，再进入沉浸巡航。", true);
      return;
    }
    resetForce();
    cruising = true;
    cruiseTime = 0;
    lastTideFrame = 0;
    cruisePreviousLayout = null;
    cruiseLayoutChangedAt = 0;
    cruiseLayoutIndex = Math.max(0, CRUISE_LAYOUTS.indexOf(layout));
    cruiseNextSwitch = performance.now() + 7800;
    cruiseTargetView = calculateLayoutView(layout, true);
    const button = document.getElementById("universeCruise");
    button.classList.add("active");
    button.textContent = "停止巡航";
    button.setAttribute("aria-pressed", "true");
    document.querySelector(".universe-viewport")?.classList.add("cruising");
    const hud = document.getElementById("universeCruiseHud");
    if (hud) hud.hidden = false;
    updateCruiseHud();
    setStatus("沉浸巡航已启动 · 六种空间将自动轮换", true);
    let last = performance.now();
    const frame = (now) => {
      if (!cruising) return;
      const dt = Math.min(40, now - last);
      last = now;
      cruiseTime += dt / 1000;
      if (now >= cruiseNextSwitch) {
        cruiseLayoutIndex = (cruiseLayoutIndex + 1) % CRUISE_LAYOUTS.length;
        setUniverseLayout(CRUISE_LAYOUTS[cruiseLayoutIndex], true);
        cruiseNextSwitch = now + CRUISE_DWELL_MS;
      }
      const base = cruiseTargetView || calculateLayoutView(layout, true) || viewState;
      const ease = 1 - Math.exp(-dt * .0032);
      const flat = layout === "tile" || layout === "glyph";
      const tide = Math.sin(cruiseTime * .9);
      const cameraScale = flat ? .38 : 1;
      const desiredTarget = [
        base.target[0] + Math.cos(cruiseTime * .5) * 62 * cameraScale,
        base.target[1] + tide * 72 * cameraScale,
        Math.sin(cruiseTime * .66) * 76 * cameraScale
      ];
      const desiredOrbit = flat ? Math.sin(cruiseTime * .42) * 7 : (viewState.rotationOrbit + dt * .0075) % 360;
      const desiredTilt = flat ? 4 + Math.sin(cruiseTime * .76) * 4 : base.rotationX + Math.sin(cruiseTime * .58) * 13;
      viewState = {
        ...viewState,
        target: viewState.target.map((value, index) => value + (desiredTarget[index] - value) * ease),
        zoom: viewState.zoom + (base.zoom + tide * (flat ? .06 : .16) - viewState.zoom) * ease,
        rotationOrbit: desiredOrbit,
        rotationX: viewState.rotationX + (desiredTilt - viewState.rotationX) * ease,
      };
      deckView.setProps({ viewState });
      const tideInterval = dataset === "collection" ? 58 : 42;
      if (now - lastTideFrame > tideInterval) {
        const morphProgress = cruisePreviousLayout
          ? Math.min(1, Math.max(0, (now - cruiseLayoutChangedAt) / CRUISE_MORPH_MS))
          : 1;
        const morphEase = 1 - Math.pow(1 - morphProgress, 3);
        const amplitude = dataset === "collection" ? .72 : 1;
        for (const item of items) {
          const target = item._pos[layout] || item._pos.galaxy;
          const origin = cruisePreviousLayout ? (item._pos[cruisePreviousLayout] || item._pos.galaxy) : target;
          const x = origin[0] + (target[0] - origin[0]) * morphEase;
          const y = origin[1] + (target[1] - origin[1]) * morphEase;
          const z = origin[2] + (target[2] - origin[2]) * morphEase;
          const seed = ((hash(item.id) % 1000) / 1000 - .5) * .7;
          const wave = Math.sin(x * .0042 + y * .00245 - cruiseTime * 1.82);
          const crossWave = Math.sin(x * .00135 - y * .0041 + cruiseTime * .94 + seed);
          const curl = Math.sin(y * .0031 - cruiseTime * 1.08) * Math.cos(x * .00335 + cruiseTime * .72);
          const energy = Math.pow((wave + 1) * .5, 1.45);
          const dx = (flat ? curl * 7 : curl * 31 + crossWave * 13) * amplitude;
          const dy = (flat ? wave * 11 + crossWave * 4 : wave * 25 + curl * 18) * amplitude;
          const dz = (flat ? wave * 32 + crossWave * 12 : wave * 105 + crossWave * 42 + curl * 28) * amplitude;
          item._tidePosition = [x + dx, y + dy, z + dz];
          item._tideEnergy = energy;
          item._tideScale = flat
            ? .9 + energy * .3 + Math.max(0, crossWave) * .035
            : .76 + energy * .78 + Math.max(0, crossWave) * .08;
        }
        if (morphProgress >= 1) cruisePreviousLayout = null;
        tideTick += 1;
        lastTideFrame = now;
        refreshDeck();
      }
      cruiseFrame = requestAnimationFrame(frame);
    };
    cruiseFrame = requestAnimationFrame(frame);
  }
  function stopCruise() {
    cruising = false;
    cancelAnimationFrame(cruiseFrame);
    cruiseTargetView = null;
    cruisePreviousLayout = null;
    cruiseLayoutChangedAt = 0;
    for (const item of items) {
      item._tidePosition = null;
      item._tideEnergy = 0;
      item._tideScale = 1;
    }
    tideTick += 1;
    refreshDeck();
    document.querySelector(".universe-viewport")?.classList.remove("cruising");
    const hud = document.getElementById("universeCruiseHud");
    if (hud) hud.hidden = true;
    const button = document.getElementById("universeCruise");
    if (button) { button.classList.remove("active"); button.textContent = "沉浸巡航"; button.setAttribute("aria-pressed", "false"); }
  }

  function updateCruiseHud() {
    const hud = document.getElementById("universeCruiseHud");
    if (!hud) return;
    const index = Math.max(0, CRUISE_LAYOUTS.indexOf(layout));
    hud.innerHTML = `<span>沉浸巡航 · ${index + 1}/${CRUISE_LAYOUTS.length}</span><b>${esc(CRUISE_LABELS[layout])}</b><div>${CRUISE_LAYOUTS.map((name) => `<i class="${name === layout ? "active" : ""}" aria-hidden="true"></i>`).join("")}</div><small>空间位移 · 流光波场 · 自动轮换</small>`;
  }

  function updateDatasetButtons() { document.querySelectorAll("[data-universe-dataset]").forEach((b) => b.classList.toggle("active", b.dataset.universeDataset === dataset)); }
  function updateUniverseUI() {
    updateDatasetButtons();
    document.querySelectorAll("#universeLayouts button").forEach((b) => b.classList.toggle("active", b.dataset.layout === layout));
    if (dataset === "borrowed") {
      document.getElementById("universeScope").textContent = "热门借阅集合 · 真实指标";
      document.getElementById("universeCount").textContent = "1,440 个可交互封面";
      document.getElementById("universeNarrative").innerHTML = "<b>热门借阅星群</b>：每个粒子对应一个真实热门 bib。可切换分类、月份排名、续借指标、封面墙与‘阅’字布局。";
      document.getElementById("universeDataBadge").textContent = "Top 300 截断数据";
    } else {
      document.getElementById("universeScope").textContent = "馆藏均衡样本 · 独立数据空间";
      document.getElementById("universeCount").textContent = "10,500 个馆藏封面粒子";
      document.getElementById("universeNarrative").innerHTML = "<b>馆藏样本宇宙</b>：七个一级类各抽取 1,500 册，适合观察封面视觉、年代与语种结构；均衡抽样不代表真实馆藏占比。";
      document.getElementById("universeDataBadge").textContent = "均衡样本 · 非借阅数据";
    }
    updateEncoding();
    renderLegend();
  }
  function updateEncoding() {
    const borrowed = { galaxy: "半径＝最佳排名 · 深度＝上榜持续性", category: "位置＝中图一级分类 · 深度＝持续性", time: "横轴＝首次上榜月份 · 纵轴＝最佳排名", color: "环向＝分类 · 高度＝续借增量", tile: "1,440 张封面的证据墙", glyph: "真实热门封面拼成‘阅’字" };
    const collection = { galaxy: "封面视觉特征降维空间 · 非语义向量", category: "七类均衡样本聚类 · 每类 1,500 册", time: "横轴＝出版年 · 纵轴＝类别", color: "环向＝封面色相 · 高度＝明度", tile: "10,500 张封面的 GPU 图集", glyph: "馆藏样本封面拼成‘阅’字" };
    document.getElementById("universeEncoding").textContent = (dataset === "borrowed" ? borrowed : collection)[layout];
  }
  function renderLegend() {
    const labels = dataset === "borrowed" ? [...new Set(items.map((d) => d.theme))].slice(0, 10) : (collectionCache?.facets.theme || []);
    const host = document.getElementById("universeLegend");
    host.innerHTML = labels.map((label, i) => `<button type="button" data-facet="${esc(label)}"><i style="--legend:${COLORS[i % COLORS.length]}"></i>${esc(label)}</button>`).join("");
    host.querySelectorAll("button").forEach((button) => button.addEventListener("click", () => applyUniverseFacet(button.dataset.facet)));
  }
  function applyUniverseFacet(facet) {
    activeFacet = activeFacet === facet ? "" : facet;
    let visible = 0;
    for (const item of items) { item._dimmed = Boolean(activeFacet && item.theme !== activeFacet); if (!item._dimmed) visible += 1; }
    document.querySelectorAll("#universeLegend button").forEach((button) => button.classList.toggle("active", button.dataset.facet === activeFacet));
    document.getElementById("universeCount").textContent = activeFacet ? `${fmt(visible)} 个“${activeFacet}”封面` : `${fmt(items.length)} 个可交互封面`;
    forceTick += 1;
    refreshDeck();
  }
  function setStatus(message, autoHide) {
    const status = document.getElementById("universeStatus");
    if (!status) return;
    status.textContent = message; status.classList.remove("hidden");
    if (autoHide) setTimeout(() => status.classList.add("hidden"), 2300);
  }
  function showCollectionDetail(item) {
    const hover = document.getElementById("universeHover");
    hover.hidden = false;
    hover.style.left = "24px"; hover.style.top = "110px";
    hover.innerHTML = `<strong>${esc(item.title)}</strong><span><em>${esc(item.theme)}</em> · ${esc(item.subtheme)}</span><span>${esc(item.era)} · ${esc(item.region)}</span><span>当前为馆藏样本元数据，没有附加借阅量。</span>`;
  }

  function wireGraph() {
    document.querySelectorAll("[data-graph]").forEach((button) => button.addEventListener("click", () => {
      graphMode = button.dataset.graph;
      document.querySelectorAll("[data-graph]").forEach((b) => b.classList.toggle("active", b === button));
      renderGraph(graphMode);
    }));
  }

  function graphData(mode) {
    const root = { id: "root", label: "上海阅读", kind: "root", r: 29 };
    const nodes = [root], links = [];
    const addBook = (book, parent) => {
      const id = `book:${book.bib || book.bib_code}`;
      if (!nodes.some((d) => d.id === id)) nodes.push({ id, label: String(book.title || "未命名").replace(/\s*专著$/, ""), kind: "book", bib: String(book.bib || book.bib_code), r: 7 + Math.min(6, Math.log1p(book.regular || 0)) });
      links.push({ source: parent, target: id });
    };
    if (mode === "classification") {
      const categories = report.categories.slice(0, 12);
      for (const cat of categories) {
        const id = `cat:${cat.code}`;
        nodes.push({ id, label: `${cat.code} · ${CAT_NAMES[cat.code] || cat.name}`, kind: "group", r: 13 + Math.sqrt(cat.share || 0) * 24, value: cat.y2025, facet: CAT_NAMES[cat.code] || cat.name });
        links.push({ source: "root", target: id });
        report.top2025.filter((b) => String(b.clc || "").startsWith(cat.code)).slice(0, 4).forEach((book) => addBook({ ...book, bib: book.bib_code }, id));
      }
      return { nodes, links, title: "分类星系", description: "年度借阅中心连接主要中图一级分类，再连接各类代表性热门图书。", relation: "分类隶属", boundary: "节点大小反映借阅规模；分类之间没有画边，因此不暗示共同借阅。" };
    }
    if (mode === "editions") {
      root.label = "作品层";
      const groups = new Map();
      for (const book of report.books) {
        const key = normalizeTitle(book.title);
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(book);
      }
      const editions = [...groups.entries()].filter(([, books]) => books.length > 1).sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0], "zh-CN")).slice(0, 14);
      for (const [title, books] of editions) {
        const id = `work:${title}`;
        nodes.push({ id, label: title, kind: "group", r: 12 + books.length * 2, value: books.length });
        links.push({ source: "root", target: id });
        books.slice(0, 5).forEach((book) => addBook(book, id));
      }
      return { nodes, links, title: "作品与版本", description: "同名标题先聚合为抽象作品，再展开到不同 bib 版本，避免把新版与旧版误认为同一本实体。", relation: "作品—版本", boundary: "同名归并是一种规则化推断，仍需 ISBN、版次和责任者字段进一步消歧。" };
    }
    root.label = "持续阅读";
    for (const series of report.series.slice(0, 9)) {
      const id = `series:${series.series}`;
      nodes.push({ id, label: series.series, kind: "group", r: 13 + Math.min(12, Math.sqrt(series.regular) / 40), value: series.regular });
      links.push({ source: "root", target: id });
      report.top2025.filter((b) => b.series === series.series).slice(0, 6).forEach((book) => addBook({ ...book, bib: book.bib_code }, id));
    }
    return { nodes, links, title: "系列网络", description: "年度热门系列向具体书目版本展开，展示单册选择如何形成可持续的系列阅读路径。", relation: "系列归属", boundary: "这是书目与系列名称关系，不等同于同一位读者按顺序借阅了整套作品。" };
  }

  function normalizeTitle(title) { return String(title || "").replace(/\s*专著$/, "").replace(/[·﹒:：,，。()（）\[\]]/g, " ").replace(/\s+/g, " ").trim(); }

  function renderGraph(mode) {
    if (graphSimulation) graphSimulation.stop();
    const graph = graphData(mode);
    const svg = document.getElementById("relationGraph");
    svg.innerHTML = "";
    const edgeLayer = document.createElementNS(svgNS, "g");
    const nodeLayer = document.createElementNS(svgNS, "g");
    svg.append(edgeLayer, nodeLayer);
    const nodeById = new Map(graph.nodes.map((d) => [d.id, d]));
    const edgeEls = graph.links.map((edge) => {
      const line = document.createElementNS(svgNS, "line");
      line.classList.add("graph-edge"); edgeLayer.appendChild(line); return { edge, line };
    });
    const nodeEls = graph.nodes.map((node, index) => {
      node.x = 550 + Math.cos(index * 2.399) * (80 + index * 3.2);
      node.y = 340 + Math.sin(index * 2.399) * (80 + index * 2.4);
      const group = document.createElementNS(svgNS, "g");
      group.classList.add("graph-node", node.kind);
      const circle = document.createElementNS(svgNS, "circle");
      circle.setAttribute("r", node.r);
      circle.setAttribute("fill", node.kind === "root" ? "#ff735f" : node.kind === "group" ? "#078b93" : "#9acb62");
      const text = document.createElementNS(svgNS, "text");
      text.setAttribute("x", node.r + 5); text.setAttribute("y", "4");
      text.textContent = node.label.length > 17 ? `${node.label.slice(0, 16)}…` : node.label;
      group.append(circle, text); nodeLayer.appendChild(group);
      group.addEventListener("pointerenter", () => highlightGraph(node.id, graph, nodeEls, edgeEls));
      group.addEventListener("pointerleave", () => clearGraphHighlight(nodeEls, edgeEls));
      group.addEventListener("click", () => { updateGraphDetail(graph, node); if (node.bib) openBook(node.bib); if (node.facet && dataset === "borrowed") applyUniverseFacet(node.facet); });
      enableNodeDrag(group, node, svg);
      return { node, group };
    });
    const d3 = window.d3;
    graphSimulation = d3.forceSimulation(graph.nodes)
      .force("charge", d3.forceManyBody().strength((d) => d.kind === "root" ? -700 : d.kind === "group" ? -250 : -58).distanceMax(600))
      .force("link", d3.forceLink(graph.links).id((d) => d.id).distance((d) => d.target.kind === "book" ? 68 : 150).strength(.55))
      .force("collide", d3.forceCollide().radius((d) => d.r + (d.kind === "book" ? 8 : 18)).strength(.9).iterations(2))
      .force("x", d3.forceX(550).strength(.045))
      .force("y", d3.forceY(340).strength(.045))
      .alphaDecay(.025)
      .velocityDecay(.42)
      .on("tick", () => {
        for (const { edge, line } of edgeEls) {
          line.setAttribute("x1", edge.source.x); line.setAttribute("y1", edge.source.y); line.setAttribute("x2", edge.target.x); line.setAttribute("y2", edge.target.y);
        }
        for (const { node, group } of nodeEls) group.setAttribute("transform", `translate(${node.x},${node.y})`);
      });
    document.getElementById("graphNodeCount").textContent = `${graph.nodes.length} 节点 · ${graph.links.length} 关系`;
    updateGraphDetail(graph);
  }

  function highlightGraph(id, graph, nodeEls, edgeEls) {
    const related = new Set([id]);
    for (const link of graph.links) {
      const source = typeof link.source === "string" ? link.source : link.source.id;
      const target = typeof link.target === "string" ? link.target : link.target.id;
      if (source === id) related.add(target);
      if (target === id) related.add(source);
    }
    nodeEls.forEach(({ node, group }) => group.classList.toggle("dim", !related.has(node.id)));
    edgeEls.forEach(({ edge, line }) => {
      const source = edge.source.id || edge.source, target = edge.target.id || edge.target;
      const hot = source === id || target === id;
      line.classList.toggle("hot", hot); line.classList.toggle("dim", !hot);
    });
  }
  function clearGraphHighlight(nodeEls, edgeEls) { nodeEls.forEach(({ group }) => group.classList.remove("dim")); edgeEls.forEach(({ line }) => line.classList.remove("dim", "hot")); }

  function enableNodeDrag(element, node, svg) {
    let dragging = false;
    const point = (event) => {
      const rect = svg.getBoundingClientRect();
      return [(event.clientX - rect.left) * 1100 / rect.width, (event.clientY - rect.top) * 680 / rect.height];
    };
    element.addEventListener("pointerdown", (event) => { dragging = true; element.setPointerCapture(event.pointerId); const [x, y] = point(event); node.fx = x; node.fy = y; graphSimulation?.alphaTarget(.25).restart(); });
    element.addEventListener("pointermove", (event) => { if (!dragging) return; [node.fx, node.fy] = point(event); });
    element.addEventListener("pointerup", () => { dragging = false; node.fx = null; node.fy = null; graphSimulation?.alphaTarget(0); });
  }

  function updateGraphDetail(graph, node = null) {
    const detail = document.getElementById("graphDetail");
    const focus = node ? `<p class="kicker">当前节点 · ${node.kind === "book" ? "书目版本" : node.kind === "group" ? "关系分组" : "图谱中心"}</p><h3>${esc(node.label)}</h3><p>${node.kind === "book" ? "点击后可查看该 bib 的封面、作者、出版社与借阅指标。" : node.kind === "group" ? `该节点连接 ${node.value ? compact(node.value) : "多个"} 条相关数据。` : graph.description}</p>` : `<p class="kicker">结构概览</p><h3>${esc(graph.title)}</h3><p>${esc(graph.description)}</p>`;
    detail.innerHTML = `${focus}<dl><div><dt>关系口径</dt><dd>${esc(graph.relation)}</dd></div><div><dt>节点规模</dt><dd>${graph.nodes.length} 节点 · ${graph.links.length} 关系</dd></div><div><dt>操作</dt><dd>悬停追踪 · 拖拽节点 · 点击查看</dd></div></dl><p class="graph-boundary">${esc(graph.boundary)}</p>`;
  }

  window.ReadingExplorer = { init };
})();
