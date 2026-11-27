/* Elevaidash · front mínimo sem dependências.
   Todo conteúdo vindo da API entra na página via textContent (nunca innerHTML),
   porque os dados vêm do banco. */
"use strict";

const FILTERS = [
  ["company", "Empresa"], ["branch", "Filial"], ["year_month", "Ano/Mês"],
  ["technician", "Técnico"], ["area", "Área"], ["contract", "Contrato"], ["status", "Status"],
];
const state = { page: "chamados", filters: {}, drill: {}, charts: [], echarts: false };

/* Filtros efetivos = seletores do topo + caminho de drill-down de cada gráfico (cross-filter). */
const DRILLS = {};   // id -> lista de dimensões [chave, nome, tipo]; preenchido por drillChart()
function queryFor() {
  const q = { ...state.filters };
  for (const [id, path] of Object.entries(state.drill)) {
    path.forEach((value, i) => { q[DRILLS[id][i][0]] = value; });
  }
  return q;
}
const SVG_NS = "http://www.w3.org/2000/svg";

/* ---------------------------------------------------------------- helpers */
function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") node.className = v; else node.setAttribute(k, v);
  }
  for (const c of children) node.append(c instanceof Node ? c : document.createTextNode(String(c ?? "")));
  return node;
}
function svg(tag, attrs) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
  return node;
}
const fmt = (n, d = 0) => n == null ? "–" : Number(n).toLocaleString("pt-BR", { maximumFractionDigits: d });
const minutes = (m) => m == null ? "–" : (m >= 60 ? `${fmt(m / 60, 1)} h` : `${fmt(m)} min`);

function card(title, body, span = 6) {
  return el("section", { class: `card span-${span}` }, el("h2", {}, title), body);
}
function kpi(title, value, unit = "", span = 3, accent = false) {
  const v = el("div", { class: "value" }, value, unit ? el("span", { class: "unit" }, unit) : "");
  return el("section", { class: `card kpi span-${span}${accent ? " accent" : ""}` }, el("h2", {}, title), v);
}
function bars(items, valueKey = "value", onPick = null, selected = null) {
  const max = Math.max(1, ...items.map((i) => i[valueKey]));
  const wrap = el("div", { class: "bars" });
  for (const i of items) {
    const fill = el("div", { class: "fill" });
    fill.style.width = `${(100 * i[valueKey]) / max}%`;
    const row = el("div", { class: "bar" + (onPick ? " clickable" : "") + (i.label === selected ? " selected" : "") },
      el("span", { class: "name", title: i.label }, i.label),
      el("div", { class: "track" }, fill), el("span", { class: "num" }, fmt(i[valueKey])));
    if (onPick) {
      row.tabIndex = 0;
      row.setAttribute("role", "button");
      row.addEventListener("click", () => onPick(i.label));
      row.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(i.label); } });
    }
    wrap.append(row);
  }
  return items.length ? wrap : el("p", {}, "Sem dados para os filtros selecionados.");
}
function lineChart(items, color = "#2196E9") {
  const W = 600, H = 220, P = { l: 36, r: 10, t: 10, b: 28 };
  const root = svg("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img" });
  const values = items.map((i) => i.value ?? 0);
  if (!values.length) return el("p", {}, "Sem dados para os filtros selecionados.");
  const max = Math.max(1, ...values);
  const x = (i) => P.l + (items.length === 1 ? 0 : (i * (W - P.l - P.r)) / (items.length - 1));
  const y = (v) => H - P.b - (v / max) * (H - P.t - P.b);
  root.append(svg("line", { x1: P.l, x2: W - P.r, y1: H - P.b, y2: H - P.b, stroke: "#dde3ee" }));
  for (const t of [0, max / 2, max]) {
    const label = svg("text", { x: P.l - 6, y: y(t) + 4, "text-anchor": "end" });
    label.textContent = fmt(t, max < 10 ? 1 : 0);
    root.append(label);
  }
  root.append(svg("polyline", {
    fill: "none", stroke: color, "stroke-width": 2.5, "stroke-linejoin": "round",
    points: items.map((i, n) => `${x(n)},${y(i.value ?? 0)}`).join(" "),
  }));
  [0, Math.floor((items.length - 1) / 2), items.length - 1].forEach((n) => {
    const label = svg("text", { x: x(n), y: H - 8, "text-anchor": n === 0 ? "start" : n === items.length - 1 ? "end" : "middle" });
    label.textContent = items[n].label;
    root.append(label);
  });
  return root;
}
function table(columns, rows) {
  const head = el("tr", {}, ...columns.map(([, name]) => el("th", {}, name)));
  const body = rows.map((r) => el("tr", {}, ...columns.map(([key]) => {
    const v = r[key];
    return el("td", {}, typeof v === "boolean" ? (v ? "Sim" : "Não") : v);
  })));
  return el("div", { class: "tablewrap" }, el("table", {}, el("thead", {}, head), el("tbody", {}, ...body)));
}
function scatter(points) {
  const W = 600, H = 360;
  const root = svg("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Chamados por coordenada" });
  if (!points.length) return el("p", {}, "Sem coordenadas para os filtros selecionados.");
  const lats = points.map((p) => p.latitude), lons = points.map((p) => p.longitude);
  const [la0, la1, lo0, lo1] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  for (const p of points) {
    root.append(svg("circle", {
      cx: 20 + ((p.longitude - lo0) / (lo1 - lo0 || 1)) * (W - 40),
      cy: H - 20 - ((p.latitude - la0) / (la1 - la0 || 1)) * (H - 40),
      r: 4, fill: "#2196E9", "fill-opacity": 0.55,
    }));
  }
  return root;
}

/* ------------------------------------------------------------ drill-down */
/* dims: [[chave, nome do nível, tipo], ...]. Clicar num item desce um nível e o item vira filtro
   para a página inteira; as "migalhas" no topo do gráfico permitem voltar. No último nível, o clique
   seleciona/desmarca o item (drill-through: a tabela de chamados da página já reflete a seleção). */
function paintEcharts(host, items, kind, selected, onPick) {
  const color = (label) => (label === selected ? "#FFB703" : "#2196E9");
  const horizontal = kind === "bar";
  host.style.height = horizontal ? `${Math.max(180, items.length * 34 + 40)}px` : "300px";
  const option = {
    grid: { left: 8, right: 24, top: 16, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    [horizontal ? "yAxis" : "xAxis"]: { type: "category", data: items.map((i) => i.label), inverse: horizontal },
    [horizontal ? "xAxis" : "yAxis"]: { type: "value", minInterval: 1 },
    series: [kind === "line"
      ? { type: "line", data: items.map((i) => i.value), symbolSize: 8, cursor: "pointer",
          itemStyle: { color: "#2196E9" }, lineStyle: { width: 2.5 } }
      : { type: "bar", barMaxWidth: 22, cursor: "pointer",
          data: items.map((i) => ({ value: i.value, itemStyle: { color: color(i.label), borderRadius: 4 } })) }],
  };
  // O gráfico só é criado quando o elemento já está na página e tem largura (senão o ECharts mede 0).
  let chart = null;
  const observer = new ResizeObserver(() => {
    if (!chart) {
      if (!host.clientWidth) return;
      chart = window.echarts.init(host);
      chart.setOption(option);
      chart.on("click", (p) => onPick(p.name));
    } else {
      chart.resize();
    }
  });
  observer.observe(host);
  state.charts.push({ dispose() { observer.disconnect(); if (chart) chart.dispose(); } });
}

async function drillChart(id, title, dims, q, span = 6) {
  DRILLS[id] = dims;
  const path = state.drill[id] || (state.drill[id] = []);
  const level = Math.min(path.length, dims.length - 1);
  const [key, levelName, kind] = dims[level];
  const { items } = await api("/api/chamados/agrupado", { ...q, by: key });
  const atLeaf = path.length === dims.length;
  const selected = atLeaf ? path[path.length - 1] : null;

  const pick = (label) => {
    if (atLeaf) path.pop(); else path.push(label);
    render();
  };
  const crumbs = el("div", { class: "crumbs" });
  const goTo = (n) => { path.length = n; render(); };
  const root = el("button", { type: "button", class: "crumb" }, "Todos");
  root.addEventListener("click", () => goTo(0));
  crumbs.append(root);
  path.forEach((value, i) => {
    const b = el("button", { type: "button", class: "crumb" }, value);
    b.title = dims[i][1];
    b.addEventListener("click", () => goTo(i + 1));
    crumbs.append(el("span", { class: "sep" }, "›"), b);
  });
  crumbs.append(el("span", { class: "level" }, `por ${levelName.toLowerCase()}`));

  const host = el("div", { class: "drillhost" });
  if (!items.length) host.append(el("p", {}, "Sem dados para os filtros selecionados."));
  else if (state.echarts) paintEcharts(host, items, kind, selected, pick);
  else if (kind === "line") host.append(lineChart(items.map((i) => ({ label: i.label, value: i.value }))));
  else host.append(bars(items, "value", pick, selected));

  const hint = !state.echarts
    ? el("p", { class: "drillhint" }, "Modo simplificado: coloque vendor/echarts.min.js para gráficos interativos.") : "";
  const section = card(title, el("div", {}, crumbs, host, hint), span);
  return section;
}

/* ------------------------------------------------------------------ páginas */
const PAGES = {
  chamados: ["Chamados", async (q) => {
    const [d, list] = await Promise.all([api("/api/chamados/resumo", q), api("/api/chamados?limit=100", q)]);
    return [
      kpi("Total de chamados", fmt(d.total), "", 4), kpi("Tempo médio de atendimento", minutes(d.tempo_medio_atendimento_min), "", 4),
      kpi("Média de chamados por dia", fmt(d.media_chamados_dia, 1), "", 4, true),
      await drillChart("evolucao", "Evolução dos chamados",
        [["year_month", "Mês", "column"], ["date", "Dia", "line"]], q, 8),
      card("Chamados por técnico", bars(d.por_tecnico), 4),
      card("Chamados por defeito relatado", bars(d.por_defeito), 4), card("Chamados por dia da semana", bars(d.por_dia_semana), 4),
      await drillChart("area", "Chamados por área",
        [["area", "Área", "bar"], ["contract", "Contrato", "bar"], ["equipment", "Equipamento", "bar"]], q, 4),
      card("Relação de chamados", table([["code", "Código"], ["contract", "Contrato"], ["created_at", "Abertura"],
        ["status", "Status"], ["description", "Defeito"], ["equipment", "Equipamento"], ["technician", "Técnico"]], list.items), 12),
    ];
  }],
  preventivas: ["Preventivas", async (q) => {
    const d = await api("/api/preventivas/resumo", q);
    return [
      kpi("Total de preventivas", fmt(d.total)), kpi("Realizadas", `${fmt(d.fechadas)}`, `(${fmt(d.pct_fechadas, 1)}%)`),
      kpi("Pendentes", fmt(d.pendentes), `(${fmt(d.pct_pendentes, 1)}%)`, 3, true),
      card("Previstas vs. realizadas por área", bars(d.previstas_vs_realizadas.map((a) => ({ label: a.label, value: a.realizadas })), "value"), 3),
      card("Preventivas realizadas por semana", bars(d.por_semana), 12),
      card("Relação das preventivas", table([["code", "Código"], ["contract", "Contrato"], ["status", "Status"],
        ["created_at", "Data"], ["technician", "Técnico"]], d.lista), 12),
    ];
  }],
  indicadores: ["Indicadores de performance", async (q) => {
    const d = await api("/api/indicadores", q);
    return [
      kpi("Total de chamados", fmt(d.total_chamados), "", 2), kpi("Tempo de atendimento", minutes(d.tempo_atendimento_min), "", 2),
      kpi("Carteira atual", fmt(d.carteira_atual), "", 2), kpi("Fechados com pendência", fmt(d.fechados_pendencia), "", 2),
      kpi("3+ (últ. 30 dias)", fmt(d.tres_mais_30_dias), "", 2, true), kpi("Índice de chamados", fmt(d.indice_chamados, 2), "", 2),
      card("Tempo de atendimento dos chamados fechados", bars(d.faixas_tma.map((f) => ({ label: `${f.label} (${fmt(f.pct, 1)}%)`, value: f.value }))), 4),
      card("Evolução da carteira", lineChart(d.evolucao_carteira, "#FFB703"), 4), card("Evolução dos chamados", lineChart(d.evolucao_chamados), 4),
      card("Tempo médio de atendimento (mensal)", lineChart(d.tma_mensal), 6), card("Evolução do índice de chamados", lineChart(d.indice_mensal, "#FFB703"), 6),
    ];
  }],
  equipamentos: ["Equipamentos", async (q) => {
    const d = await api("/api/equipamentos", q);
    return [
      kpi("Total de equipamentos", fmt(d.total), "", 4), card("Equipamentos por marca", bars(d.por_marca), 8),
      card("Equipamentos por quantidade de portas", bars(d.por_portas), 6), card("Equipamentos por quantidade de paradas", bars(d.por_paradas), 6),
      card("Contratos e equipamentos", table([["contract", "Contrato"], ["equipment", "Equipamento"], ["brand", "Marca"], ["model", "Modelo"],
        ["type", "Tipo"], ["stops", "Paradas"], ["doors", "Portas"], ["contact_name", "Contato"], ["contact_phone", "Telefone"]], d.itens), 12),
    ];
  }],
  tresmais: ["Gestão dos 3 ou +", async (q) => {
    const d = await api("/api/tres-mais", q);
    return [kpi("Equipamentos 3+", fmt(d.total), "", 4, true),
      card("Contratos e equipamentos 3+", table([["contract", "Contrato"], ["equipment", "Equipamento"],
        ["tres_mais_30", "3+ em 30 dias"], ["tres_mais_60", "3+ em 60 dias"], ["tres_mais_90", "3+ em 90 dias"]], d.itens), 12)];
  }],
  mapa: ["Mapa dos chamados", async (q) => {
    const d = await api("/api/mapa", q);
    return [kpi("Chamados no mapa", fmt(d.total), "", 4),
      card("Distribuição geográfica (prévia; o mapa Azure Maps vem depois)", scatter(d.pontos), 12)];
  }],
};

/* ---------------------------------------------------------------- dados / UI */
class ApiError extends Error { constructor(status, body) { super(body.detail || body.error || `HTTP ${status}`); this.status = status; } }

async function api(path, query) {
  const url = new URL(path, location.href);
  for (const [k, v] of Object.entries(query)) if (v) url.searchParams.set(k, v);
  const res = await fetch(url, { headers: window.ELEVAI_API_KEY ? { "X-API-Key": window.ELEVAI_API_KEY } : {} });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, body);
  return body;
}

async function render() {
  const view = document.getElementById("view");
  state.charts.forEach((c) => c.dispose());
  state.charts = [];
  view.replaceChildren(el("p", {}, "Carregando…"));
  try {
    const nodes = await PAGES[state.page][1](queryFor());
    view.replaceChildren(...nodes);
  } catch (err) {
    const msg = err.status === 501 ? "Esta página ainda não está mapeada para o SQL Server: " : "Não foi possível carregar os dados: ";
    view.replaceChildren(el("div", { class: "notice" }, msg, el("code", {}, err.message)));
  }
}

function renderTabs() {
  const tabs = document.getElementById("tabs");
  tabs.replaceChildren(...Object.entries(PAGES).map(([id, [name]]) => {
    const b = el("button", { type: "button" }, name);
    if (id === state.page) b.setAttribute("aria-current", "page");
    b.addEventListener("click", () => { state.page = id; renderTabs(); render(); });
    return b;
  }));
}

async function renderFilters() {
  const box = document.getElementById("filters");
  const options = await api("/api/filtros", {}).catch(() => ({}));
  box.replaceChildren(...FILTERS.filter(([key]) => options[key]).map(([key, label]) => {
    const select = el("select", { id: `f-${key}` }, el("option", { value: "" }, "Todos"),
      ...options[key].map((o) => el("option", { value: o }, o)));
    select.addEventListener("change", () => { state.filters[key] = select.value; render(); });
    return el("label", {}, label, select);
  }));
  const clear = el("button", { type: "button", class: "clear" }, "Limpar seleção");
  clear.addEventListener("click", () => {
    state.filters = {}; state.drill = {};
    box.querySelectorAll("select").forEach((s) => { s.value = ""; });
    render();
  });
  box.append(clear);
}

/* ECharts é opcional: se vendor/echarts.min.js existir, os gráficos do drill-down viram interativos. */
async function loadEcharts() {
  if (window.echarts) return true;
  const health = await api("/api/health", {}).catch(() => ({}));
  if (!health.echarts) return false;
  return new Promise((resolve) => {
    const s = document.createElement("script");
    s.src = "vendor/echarts.min.js";
    s.onload = () => resolve(Boolean(window.echarts));
    s.onerror = () => resolve(false);
    document.head.append(s);
  });
}

loadEcharts().then((ok) => {
  state.echarts = ok;
  renderTabs();
  renderFilters();
  render();
});
