/* Frontend điều khiển 4 Tab bằng Graph Nexus (WebGL + Rust WASM) & Edge Detail Modal */
if (window.GraphNexus) {
  GraphNexus.paths({ assets: "/static/vendor/graph-nexus/assets/" });
}

const NEXUS_PALETTE = [
  "#2563eb", "#059669", "#d97706", "#7c3aed", "#dc2626",
  "#0891b2", "#db2777", "#4f46e5", "#16a34a", "#ea580c",
];

const state = {
  overview: null,
  rankKey: "person_pagerank",
  currentNodeId: "per:pham_minh_chinh",
  charts: {},
  nexus: { comm: null, ego: null, rag: null, sim: null },
  nexus3d: { comm: false, ego: false, rag: false, sim: false },
  nexusLayout: { comm: "organic", ego: "radial", rag: "organic", sim: "organic" },
  pendingRender: {},
  simAlgo: "bfs",
  simSource: { id: "per:pham_minh_chinh", name: "Phạm Minh Chính" },
  simTargets: [
    { id: "per:be_thanh_tinh", name: "Bế Thanh Tịnh" },
    { id: "per:phan_van_mai", name: "Phan Văn Mãi" },
  ],
  simData: null,
  simStepIdx: 0,
  simTimer: null,
  simSpinTimer: null,
  simComboIds: [],
  simNodesMeta: {},
  nodeCache: {},
  ragGraph: { nodeIds: new Set(), edgeIds: new Set(), expandedIds: new Set(), baseNodes: [], baseEdges: [] },
};

const NODE_COLORS = {
  Person: "#2563eb",
  Organization: "#d97706",
  ChucVu: "#64748b",
  Province: "#7c3aed",
  Event: "#059669",
};

const HOP_COLORS = { 0: "#d97706", 1: "#2563eb", 2: "#059669", 3: "#7c3aed" };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function shortText(s, maxLen = 24) {
  const str = String(s || "");
  return str.length > maxLen ? str.slice(0, maxLen - 1) + "…" : str;
}

function mdToHtml(md) {
  const lines = String(md || "").split("\n");
  let html = "";
  let inList = false;
  for (const raw of lines) {
    const line = raw.trim();
    if (!line) {
      if (inList) { html += "</ul>"; inList = false; }
      continue;
    }
    const fmt = (txt) => esc(txt)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
    if (line.startsWith("### ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h3>${fmt(line.slice(4))}</h3>`;
    } else if (line.startsWith("- ") || line.startsWith("* ")) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${fmt(line.slice(2))}</li>`;
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p>${fmt(line)}</p>`;
    }
  }
  if (inList) html += "</ul>";
  return html;
}

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
  setTimeout(async () => {
    window.dispatchEvent(new Event("resize"));
    if (tabName === "overview") {
      if (state.pendingRender.comm) await state.pendingRender.comm();
      else fitChart("comm");
    } else if (tabName === "profile") {
      if (state.pendingRender.ego) await state.pendingRender.ego();
      else fitChart("ego");
    } else if (tabName === "chat") {
      if (state.pendingRender.rag) await state.pendingRender.rag();
      else fitChart("rag");
    } else if (tabName === "simulator") {
      if (!state.nexus.sim) await loadSimulation(false);
      else fitChart("sim");
    }
  }, 60);
}

function openNodeProfile(nid) {
  switchTab("profile");
  loadNodeProfile(nid);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* ==================== HEALTH & GRAPH NEXUS INFO ==================== */
function initNexusBadge() {
  const pill = document.getElementById("pill-nexus");
  if (!pill) return;
  if (!window.GraphNexus) {
    pill.textContent = "Graph Nexus: Chưa nạp";
    pill.className = "pill pill-warn";
    return;
  }
  const info = GraphNexus.info();
  const engineTxt = `${info.webgl ? "WebGL" : "Canvas"}${info.wasm ? " + WASM" : ""}`;
  pill.textContent = `${info.version || "GraphNexus 1.0"} (${engineTxt})`;
  pill.className = "pill pill-nexus";
  const wStatus = document.getElementById("wasm-status");
  if (wStatus) {
    wStatus.textContent = info.wasm ? "WASM sẵn sàng" : "JS Engine sẵn sàng";
  }
}

async function loadHealth() {
  initNexusBadge();
  try {
    const d = await (await fetch("/api/health")).json();
    const n = document.getElementById("pill-neo4j");
    n.textContent = d.neo4j_connected ? "Neo4j 5.26: Đã kết nối" : "Dual-Backend: NetworkX RAM";
    n.className = "pill " + (d.neo4j_connected ? "pill-ok" : "pill-nexus");
    n.title = d.neo4j_connected ? "Đang kết nối trực tiếp Neo4j Bolt" : "Neo4j đang tắt — tự động chạy trên đồ thị NetworkX In-Memory đồng bộ CSV";

    const v = document.getElementById("pill-vec");
    const vc = d.vector_store || {};
    v.textContent = `Vector Store: ${(vc.nodes || 0) + (vc.events || 0) + (vc.communities || 0)} vectors`;
    v.className = "pill " + ((vc.events || 0) > 0 ? "pill-ok" : "pill-warn");

    const s = document.getElementById("pill-slm");
    const slm = d.slm || {};
    s.textContent = slm.available ? `SLM: ${slm.model} (Online)` : `SLM: Graph Fallback (${slm.model || "Qwen2.5-7B"} offline)`;
    s.className = "pill " + (slm.available ? "pill-ok" : "pill-warn");
    s.title = slm.note || "";
  } catch (err) {
    console.error(err);
  }
}

/* ==================== TAB 1: OVERVIEW ==================== */
async function loadOverview() {
  const data = await (await fetch("/api/overview")).json();
  state.overview = data;
  const sna = data.sna;
  const ov = sna.overview;
  const swf = sna.small_world_full;
  const swe = sna.small_world_entity;
  const cd = sna.community_detection;
  const kc = sna.core_extraction;

  const rob = data.robustness || {};
  const erMc = rob.er_mc || null;
  const dpMc = rob.dp_mc || null;
  const sigmaDpTxt = dpMc ? dpMc.sigma.mean.toFixed(2) : "—";
  const relBadge = document.getElementById("rel-count-badge");
  if (relBadge) relBadge.textContent = `${ov.num_relation_types} loại quan hệ`;

  document.getElementById("kpi-grid").innerHTML = [
    { l: "Đỉnh cá nhân", v: ov.base_nodes.toLocaleString("vi-VN"), s: `${(ov.supported_people ?? ov.base_nodes).toLocaleString("vi-VN")} có căn cứ định danh · ${(swf.isolated_nodes ?? 0).toLocaleString("vi-VN")} chưa có cạnh` },
    { l: "Tổng Quy mô Cạnh", v: ov.base_edges_raw.toLocaleString("vi-VN"), s: `${ov.base_edges_simple.toLocaleString("vi-VN")} cạnh đơn · 4 Nhóm (${ov.num_relation_types} loại)` },
    { l: "Small-Worldness (σ_ER / σ_DP)", v: dpMc ? `${swe.sigma_theory.toFixed(1)} / ${sigmaDpTxt}` : swe.sigma_theory.toFixed(2), s: `L = ${swe.L.toFixed(2)} bước · C = ${swe.C.toFixed(4)}` },
    { l: "Modularity Q (Louvain)", v: cd.modularity_Q.toFixed(4), s: `${cd.num_communities_gcc} cộng đồng Chính trị gia` },
    { l: "Hạt nhân k-Core", v: `k_max = ${kc.max_k_core}`, s: `${kc.innermost_core_size} lãnh đạo lõi điều hành sâu nhất` },
    { l: "Độ chính xác Thực nghiệm", v: "95.2%", s: "AC1 = 0.8116 (99/104 cạnh)" },
  ].map((x) => `<div class="kpi-card"><div class="kpi-label">${x.l}</div><div class="kpi-val">${x.v}</div><div class="kpi-sub">${x.s}</div></div>`).join("");

  document.getElementById("sw-badge").textContent = dpMc ? `σ_DP = ${sigmaDpTxt} >> 1` : `σ = ${swe.sigma_theory.toFixed(1)} >> 1`;
  document.getElementById("kcore-badge").textContent = `k_max = ${kc.max_k_core} (${kc.innermost_core_size} nút)`;
  document.getElementById("modularity-badge").textContent = `Modularity Q = ${cd.modularity_Q.toFixed(4)}`;

  const erL = erMc ? `${erMc.L.mean.toFixed(3)} ± ${erMc.L.sd.toFixed(3)}` : `${swe.L_rand_sim.toFixed(3)}`;
  const erC = erMc ? `${erMc.C.mean.toFixed(5)}` : `${swe.C_rand_theory.toFixed(5)}`;
  const erT = erMc ? `${erMc.T.mean.toFixed(4)}` : "—";
  const erSig = erMc ? `${erMc.sigma.mean.toFixed(2)}` : `${swe.sigma_theory.toFixed(2)}`;
  const dpL = dpMc ? `${dpMc.L.mean.toFixed(3)} ± ${dpMc.L.sd.toFixed(3)}` : "—";
  const dpC = dpMc ? `${dpMc.C.mean.toFixed(4)}` : "—";
  const dpT = dpMc ? `${dpMc.T.mean.toFixed(4)}` : "—";
  const dpSig = dpMc ? `${dpMc.sigma.mean.toFixed(2)} ± ${dpMc.sigma.sd.toFixed(2)}` : "—";

  document.getElementById("sw-table").innerHTML = `
    <table>
      <thead><tr><th>Chỉ số Cấu trúc (GCC)</th><th class="num">Mạng thực tế (:Person)</th><th class="num">Null Erdős–Rényi MC</th><th class="num">Null Maslov–Sneppen DP</th></tr></thead>
      <tbody>
        <tr><td>Số nút N / Cạnh đơn M</td><td class="num">${swe.gcc_nodes.toLocaleString()} / ${swe.gcc_edges.toLocaleString()}</td><td class="num">${swe.gcc_nodes.toLocaleString()} / ${swe.gcc_edges.toLocaleString()}</td><td class="num">Bảo toàn dãy bậc k<sub>i</sub></td></tr>
        <tr><td>Tỷ lệ liên thông GCC</td><td class="num">100.00%</td><td class="num">${erMc ? (erMc.gcc_ratio.mean * 100).toFixed(2) + "%" : "99.98%"}</td><td class="num">${dpMc ? (dpMc.gcc_ratio.mean * 100).toFixed(2) + "%" : "99.95%"}</td></tr>
        <tr><td>Đường đi ngắn nhất TB <strong>L</strong></td><td class="num"><strong>${swe.L.toFixed(4)}</strong></td><td class="num">${erL}</td><td class="num">${dpL}</td></tr>
        <tr><td>Hệ số phân cụm <strong>C</strong></td><td class="num"><strong>${swe.C.toFixed(4)}</strong></td><td class="num">${erC}</td><td class="num">${dpC}</td></tr>
        <tr><td>Độ bắc cầu (Transitivity <strong>T</strong>)</td><td class="num">${swe.transitivity.toFixed(4)}</td><td class="num">${erT}</td><td class="num">${dpT}</td></tr>
        <tr><td><strong>Chỉ số Thế giới nhỏ σ</strong></td><td class="num">—</td><td class="num"><strong style="color:#047857">${erSig}</strong></td><td class="num"><strong style="color:#7c3aed">${dpSig}</strong></td></tr>
      </tbody>
    </table>`;

  // Chart: Relations
  const relEntries = Object.entries(ov.relation_counts).slice(0, 12);
  renderBarChart("chart-relations", relEntries.map((e) => e[0]), relEntries.map((e) => e[1]), "#3b82f6", true);

  // Chart: k-Core distribution
  const kcEntries = Object.entries(kc.kcore_distribution).filter(([k]) => Number(k) > 0).sort((a, b) => Number(a[0]) - Number(b[0]));
  renderBarChart("chart-kcore", kcEntries.map((e) => `k=${e[0]}`), kcEntries.map((e) => e[1]), "#f59e0b", false, true);

  // Core chips
  document.getElementById("core-chips").innerHTML = kc.innermost_core_top
    .map((n) => `<button class="chip-btn" onclick="openNodeProfile('${esc(n.id)}')">${esc(n.raw_name)} <span class="muted">(${n.degree})</span></button>`)
    .join("");

  renderRankingTable();
  renderCommunityTable(cd.top_communities);
  if (cd.top_communities.length) loadCommunityGraph(0);
}

function renderRankingTable() {
  const rows = (state.overview?.sna?.top_rankings?.[state.rankKey] || []).slice(0, 12);
  document.getElementById("ranking-table").innerHTML = `
    <table>
      <thead><tr><th>#</th><th>Thực thể</th><th class="num">PageRank</th><th class="num">Betweenness</th><th class="num">Degree</th><th class="num">Out / In</th><th class="num">k-Core</th></tr></thead>
      <tbody>
        ${rows.map((r, i) => `
          <tr class="clickable" onclick="openNodeProfile('${esc(r.id)}')">
            <td>${i + 1}</td>
            <td><strong>${esc(r.raw_name)}</strong></td>
            <td class="num">${r.pagerank.toFixed(5)}</td>
            <td class="num">${r.betweenness.toFixed(5)}</td>
            <td class="num">${r.degree}</td>
            <td class="num">${r.out_degree} / ${r.in_degree}</td>
            <td class="num">${r.k_core}</td>
          </tr>`).join("")}
      </tbody>
    </table>`;
}

function renderCommunityTable(comms) {
  document.getElementById("community-table").innerHTML = `
    <table>
      <thead><tr><th>ID</th><th>Tên cộng đồng</th><th class="num">Số nút</th><th>Top Hubs</th></tr></thead>
      <tbody>
        ${comms.slice(0, 12).map((c) => `
          <tr class="clickable" onclick="loadCommunityGraph(${c.community_id})">
            <td><strong>C${c.community_id}</strong></td>
            <td>${esc(c.name)}</td>
            <td class="num">${c.size}</td>
            <td class="small muted">${c.top_hubs.slice(0, 3).map((h) => esc(h.name)).join(", ")}</td>
          </tr>`).join("")}
      </tbody>
    </table>`;
}

async function loadCommunityGraph(cid) {
  const d = await (await fetch(`/api/community/${cid}`)).json();
  document.getElementById("comm-graph-title").textContent = `Cộng đồng C${cid}: ${d.name}`;
  document.getElementById("comm-graph-sub").textContent = `${d.nodes.length} Top Hubs · ${d.edges.length} liên kết`;
  document.getElementById("comm-summary-box").textContent = d.summary || `Cộng đồng C${cid} gồm các lãnh đạo và cơ quan liên kết chặt chẽ.`;
  await renderNexusGraph("comm", "cy-community", d.nodes, d.edges, {
    colorByHop: false,
    defaultLayout: "organic",
    onDblClickNode: (nid) => openNodeProfile(nid),
    onSelectElement: (kind, item, chartInst) => handleGraphSelection("comm-inspector", kind, item, chartInst),
  });
}

function renderBarChart(canvasId, labels, values, color, horizontal = false, logScale = false) {
  if (state.charts[canvasId]) state.charts[canvasId].destroy();
  const ctx = document.getElementById(canvasId).getContext("2d");
  state.charts[canvasId] = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [{ data: values, backgroundColor: color, borderRadius: 4 }],
    },
    options: {
      indexAxis: horizontal ? "y" : "x",
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { type: !horizontal ? "category" : (logScale ? "logarithmic" : "linear"), ticks: { color: "#475569", font: { size: 11 } }, grid: { color: "rgba(148,163,184,.25)" } },
        y: { type: horizontal ? "category" : (logScale ? "logarithmic" : "linear"), ticks: { color: "#1e293b", font: { size: 11 } }, grid: { color: "rgba(148,163,184,.25)" } },
      },
    },
  });
}

/* ==================== TAB 2: NODE 360 PROFILE ==================== */
async function loadNodeProfile(nid) {
  state.currentNodeId = nid;
  const depth = document.getElementById("ego-depth").value || "1";
  const d = await (await fetch(`/api/node/${encodeURIComponent(nid)}?depth=${depth}`)).json();

  document.getElementById("p-name").textContent = d.profile.name;
  document.getElementById("p-label").textContent = d.label;

  const metaBits = [];
  if (d.profile.chuc_vu) metaBits.push(`<div><strong>Chức vụ hiện tại:</strong> ${esc(d.profile.chuc_vu)}</div>`);
  if (d.profile.type) metaBits.push(`<div><strong>Phân loại:</strong> ${esc(d.profile.type)}${d.profile.level ? ` (${esc(d.profile.level)})` : ""}</div>`);
  if (d.profile.province) metaBits.push(`<div><strong>Địa bàn:</strong> ${esc(d.profile.province)}</div>`);
  if (d.profile.birth_year) metaBits.push(`<div><strong>Năm sinh:</strong> ${esc(d.profile.birth_year)}${d.profile.birth_place ? ` · ${esc(d.profile.birth_place)}` : ""}</div>`);
  if (d.profile.hometown) metaBits.push(`<div><strong>Quê quán:</strong> ${esc(d.profile.hometown)}</div>`);
  if (d.profile.wiki_summary) {
    metaBits.push(`<div class="summary-box" style="margin:8px 0">${esc(d.profile.wiki_summary)}${d.profile.wiki_url ? ` <a href="${esc(d.profile.wiki_url)}" target="_blank" rel="noopener" style="color:#1d4ed8;font-weight:600">Wikipedia ↗</a>` : ""}${d.profile.wiki_updated_at ? ` <span class="muted small">(cập nhật ${esc(d.profile.wiki_updated_at.slice(0,10))})</span>` : ""}</div>`);
  }
  if (d.profile.verification_status === "needs_review") metaBits.push(`<div class="muted">Hồ sơ cần đối chiếu định danh.</div>`);
  if (d.profile.verification_status === "corroborated") metaBits.push(`<div class="muted">Nhiều nguồn báo ghi tên kèm chức danh.</div>`);
  if (d.sna.degree === 0) metaBits.push(`<div class="muted">Chưa trích được quan hệ cho cá nhân này.</div>`);
  if (d.sna.community_id >= 0) metaBits.push(`<div><strong>Cộng đồng Louvain:</strong> <span class="tag tag-blue">C${d.sna.community_id}</span> ${esc(d.sna.community_name)}</div>`);
  if (d.sna.is_innermost_core) metaBits.push(`<div style="margin-top:4px"><span class="tag tag-amber">★ Thuộc Lõi Hạt nhân Trung tâm (k-Core = ${d.sna.k_core})</span></div>`);
  document.getElementById("p-meta").innerHTML = metaBits.join("");

  document.getElementById("p-sna-kpis").innerHTML = [
    { k: "PageRank", v: d.sna.pagerank.toFixed(5) },
    { k: "Betweenness", v: d.sna.betweenness.toFixed(5) },
    { k: "k-Core", v: `${d.sna.k_core} / ${d.sna.max_k_core}` },
    { k: "Bậc (Degree)", v: d.sna.degree },
    { k: "Out-Degree", v: d.sna.out_degree },
    { k: "In-Degree", v: d.sna.in_degree },
  ].map((x) => `<div class="mini-kpi"><div class="k">${x.k}</div><div class="v">${x.v}</div></div>`).join("");

  document.getElementById("p-rank-note").textContent = d.sna.rank_in_label
    ? `Xếp hạng #${d.sna.rank_in_label} / ${d.sna.total_in_label.toLocaleString("vi-VN")} trong nhóm ${d.label} theo PageRank.`
    : "";

  const posUl = document.getElementById("p-positions");
  const curCnt = (d.positions || []).filter((p) => p.is_current).length;
  document.getElementById("p-pos-title").textContent = d.positions.length
    ? `Lộ trình sự nghiệp (${d.positions.length} chức vụ${curCnt ? ` · ${curCnt} đương nhiệm` : ""})`
    : "Lộ trình sự nghiệp";
  posUl.className = "pos-list career-timeline";
  posUl.innerHTML = d.positions.length
    ? d.positions.map((p) => {
        const curBadge = p.is_current
          ? `<span class="tag tag-green" style="font-size:10.5px;padding:1px 6px">Đương nhiệm</span>`
          : "";
        const periodHtml = p.period_label
          ? `<span class="career-period">${esc(p.period_label)}</span>`
          : "";
        return `
          <li class="career-step ${p.is_current ? "current" : "past"}">
            <span class="career-dot" aria-hidden="true"></span>
            <div class="career-body">
              <div class="career-top">
                ${periodHtml}
                ${curBadge}
              </div>
              <div class="career-role"><strong>${esc(p.chuc_danh)}</strong></div>
              ${p.co_quan ? `<div class="career-org">${esc(p.co_quan)}</div>` : ""}
            </div>
          </li>`;
      }).join("")
    : `<li class="muted">Chưa có lộ trình chức vụ đã trích xuất.</li>`;

  // Radar Chart
  if (state.charts["chart-radar"]) state.charts["chart-radar"].destroy();
  state.charts["chart-radar"] = new Chart(document.getElementById("chart-radar").getContext("2d"), {
    type: "radar",
    data: {
      labels: d.radar.labels,
      datasets: [
        { label: d.profile.name, data: d.radar.node_scores, backgroundColor: "rgba(37,99,235,.22)", borderColor: "#2563eb", pointBackgroundColor: "#2563eb", borderWidth: 2 },
        { label: "Trung bình toàn mạng", data: d.radar.network_avg_scores, backgroundColor: "rgba(100,116,139,.15)", borderColor: "#64748b", pointBackgroundColor: "#475569", borderDash: [4, 4], borderWidth: 1.5 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        r: {
          min: 0,
          max: 100,
          angleLines: { color: "rgba(148,163,184,.35)" },
          grid: { color: "rgba(148,163,184,.35)" },
          pointLabels: { color: "#0f172a", font: { size: 11.5, weight: "600" } },
          ticks: { display: false },
        },
      },
      plugins: { legend: { labels: { color: "#334155", font: { size: 11 } } } },
    },
  });

  // Relation Breakdown Chart
  const rels = d.relation_breakdown.slice(0, 7);
  renderBarChart("chart-node-rels", rels.map((r) => r.rel), rels.map((r) => r.total), "#059669", true);

  // Timeline Chart
  if (state.charts["chart-timeline"]) state.charts["chart-timeline"].destroy();
  const tl = d.timeline.slice(-14);
  state.charts["chart-timeline"] = new Chart(document.getElementById("chart-timeline").getContext("2d"), {
    type: "line",
    data: {
      labels: tl.map((x) => x.month),
      datasets: [{ label: "Số sự kiện", data: tl.map((x) => x.count), borderColor: "#d97706", backgroundColor: "rgba(217,119,6,.16)", fill: true, tension: 0.3 }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: "#475569", font: { size: 10 } }, grid: { color: "rgba(148,163,184,.25)" } },
        y: { beginAtZero: true, ticks: { color: "#475569", precision: 0, font: { size: 10 } }, grid: { color: "rgba(148,163,184,.25)" } },
      },
    },
  });

  // Ego-network bằng Graph Nexus
  await renderNexusGraph("ego", "cy-ego", d.ego_network.nodes, d.ego_network.edges, {
    colorByHop: false,
    defaultLayout: "radial",
    onDblClickNode: (clickedId) => {
      if (clickedId !== state.currentNodeId) loadNodeProfile(clickedId);
    },
    onSelectElement: (kind, item, chartInst) => handleGraphSelection("ego-inspector", kind, item, chartInst),
  });
  const egoInsp = document.getElementById("ego-inspector");
  if (egoInsp) {
    egoInsp.innerHTML = `<div class="muted small">Bấm vào <strong>nút</strong> để xem danh sách quan hệ, hoặc bấm vào <strong>cạnh</strong> để mở giao diện chi tiết toàn bộ sự kiện giữa 2 nhân vật.</div>`;
  }

  // Event Feed
  document.getElementById("p-event-count").textContent = `${d.events.length} sự kiện`;
  document.getElementById("p-events").innerHTML = d.events.length
    ? d.events.map((ev) => {
        const cleanRole = ev.role && !/^evt:/i.test(ev.role) ? ev.role : "";
        const extra = [
          ev.action_content ? `<strong>Chỉ đạo:</strong> ${esc(ev.action_content)}` : "",
          cleanRole ? `<strong>Chức vụ liên quan:</strong> ${esc(cleanRole)}` : "",
          ev.legal_doc ? `<strong>Văn bản:</strong> ${esc(ev.legal_doc)}` : "",
          ev.deadline ? `<strong>Thời hạn:</strong> ${esc(ev.deadline)}` : "",
          ev.penalty_form ? `<strong>Kỷ luật:</strong> ${esc(ev.penalty_form)}` : "",
        ].filter(Boolean).join(" · ");
        const arrowSym = ev.directed === false ? "↔" : "→";
        const dirTag = ev.directed === false
          ? `<span class="tag tag-teal">Vô hướng</span>`
          : `<span class="tag tag-blue">Có hướng</span>`;
        const cntBtn = (ev.event_count || 1) > 1
          ? `<button class="insp-rel-btn" onclick="openEdgeDetail('${esc(ev.agent_id)}','${esc(ev.target_id)}','${esc(ev.event_type)}')">Xem cả ${ev.event_count} sự kiện ↗</button>`
          : `<button class="insp-rel-btn" onclick="openEdgeDetail('${esc(ev.agent_id)}','${esc(ev.target_id)}','${esc(ev.event_type)}')">Chi tiết cạnh ↗</button>`;
        const rolesHtml = (ev.agent_role || ev.target_role)
          ? `<div class="ed-ev-roles compact">
              <div class="ed-ev-role-item"><strong>${esc(ev.agent_name)}:</strong> <span>${esc(ev.agent_role || "Chưa rõ chức vụ")}</span></div>
              <div class="ed-ev-role-item"><strong>${esc(ev.target_name)}:</strong> <span>${esc(ev.target_role || "Chưa rõ chức vụ")}</span></div>
            </div>`
          : "";
        return `
          <div class="ev-item">
            <div class="ev-head">
              <span><span class="tag tag-blue">${esc(ev.event_type)}</span> ${dirTag}</span>
              <span class="muted">${esc(ev.date)}</span>
            </div>
            ${ev.event_title ? `<div class="ev-title">${esc(ev.event_title)}</div>` : ""}
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <span><strong>${esc(ev.agent_name)}</strong> ${arrowSym} <strong>${esc(ev.target_name)}</strong></span>
              ${cntBtn}
            </div>
            ${rolesHtml}
            ${extra ? `<div class="small" style="margin-top:3px;color:#b45309">${extra}</div>` : ""}
            ${ev.evidence ? `<div class="ev-quote">“${esc(ev.evidence)}”</div>` : ""}
            ${ev.url ? `<a href="${esc(ev.url)}" target="_blank" rel="noopener">Đọc bài báo gốc ↗</a>` : ""}
          </div>`;
      }).join("")
    : `<div class="muted small">Chưa trích được hoạt động có bằng chứng.</div>`;
}

/* ==================== GRAPH NEXUS RENDERER ==================== */
function destroyNexusChart(key, containerId) {
  if (key === "sim") stopSimSpin();
  const prev = state.nexus[key];
  if (prev) {
    try { prev.destroy(); } catch (_e) {}
    state.nexus[key] = null;
  }
  const el = document.getElementById(containerId);
  if (el) el.innerHTML = "";
}

function getLayoutOpts(layoutName, topId, is3d = false) {
  const opts = {
    animate: true,
    time: 400,
    fit: true,
    dimensions: is3d ? 3 : 2,
  };
  if (layoutName === "organic") {
    opts.tightness = 4.5;
    opts.consistent = true;
    opts.packing = "circle";
  } else if (layoutName === "radial" || layoutName === "hierarchy") {
    if (topId) opts.top = topId;
    opts.orientation = "down";
  } else if (layoutName === "sequential") {
    opts.orientation = "down";
  } else if (layoutName === "structural") {
    opts.tightness = 4;
  }
  return opts;
}

async function createNexusInstance(key, containerId, extraOpts = {}) {
  destroyNexusChart(key, containerId);
  const el = document.getElementById(containerId);
  if (!el || !window.GraphNexus) return null;

  const is3d = !!state.nexus3d[key];
  const chart = await GraphNexus.create({
    container: el,
    options: {
      backColour: "#f8fafc",
      fontFamily: "Segoe UI, system-ui, -apple-system, sans-serif",
      arrows: "normal",
      handMode: true,
      minZoom: 0.04,
      maxItemZoom: 2.5,
      selectionColour: "#dc2626",
      navigation: { shown: true, p: "se" },
      overview: { shown: false, icon: true, p: "sw", size: 120, backColour: "rgba(255,255,255,0.92)", borderColour: "#cbd5e1" },
      truncateLabels: { maxLength: 26, showOnHover: true },
      view3d: is3d ? { fog: true, shading: true } : false,
      logo: { u: "" },
      ...extraOpts,
    },
  });
  state.nexus[key] = chart;
  if (is3d) chart.camera({ yaw: 0.55, pitch: -0.35 });
  return chart;
}

async function renderNexusGraph(key, containerId, nodes, edges, config = {}) {
  const el = document.getElementById(containerId);
  if (!el) return null;
  if (el.clientWidth === 0 || el.clientHeight === 0) {
    state.pendingRender[key] = () => renderNexusGraph(key, containerId, nodes, edges, config);
    return null;
  }
  delete state.pendingRender[key];

  const {
    colorByHop = false,
    defaultLayout = "organic",
    flowEdges = false,
    onDblClickNode = null,
    onSelectElement = null,
  } = config;

  state.nexusLayout[key] = defaultLayout;
  const chart = await createNexusInstance(key, containerId);
  if (!chart) return null;

  const items = [];
  const nodeIds = new Set();
  let topId = null;

  for (const n of nodes || []) {
    nodeIds.add(n.id);
    if (n.hop === 0 && !topId) topId = n.id;
    const bg = colorByHop
      ? (HOP_COLORS[Math.min(3, n.hop ?? 1)] || "#2563eb")
      : (n.hop === 0 ? "#d97706" : (NODE_COLORS[n.label] || "#2563eb"));
    const scale = n.hop === 0
      ? 1.5
      : Math.max(0.78, Math.min(1.36, 0.72 + Math.log1p(n.degree || 1) * 0.14));

    const glyphs = [];
    if (n.hop === 0) {
      glyphs.push({ p: "ne", c: "#b45309", b: "#ffffff", fc: "#ffffff", t: "★", e: 0.88 });
    } else if (colorByHop && typeof n.hop === "number") {
      glyphs.push({ p: "ne", c: bg, b: "#ffffff", fc: "#ffffff", t: `H${n.hop}`, w: true, e: 0.85 });
    }

    items.push({
      type: "node",
      id: n.id,
      t: shortText(n.name, 26),
      c: bg,
      b: n.hop === 0 ? "#92400e" : "#ffffff",
      bw: n.hop === 0 ? 3 : 1.5,
      e: scale,
      fs: n.hop === 0 ? 12 : 10.5,
      fc: "#0f172a",
      fbc: "rgba(255,255,255,0.88)",
      fb: n.hop === 0,
      g: glyphs,
      d: { ...n, itemKind: "node" },
    });
  }

  const seenLinks = new Set();
  let linkSeq = 0;
  for (const e of edges || []) {
    if (!nodeIds.has(e.source) || !nodeIds.has(e.target) || e.source === e.target) continue;
    let lid = e.id || `${e.source}__${e.rel || "rel"}__${e.target}`;
    if (seenLinks.has(lid)) lid = `${lid}__${++linkSeq}`;
    seenLinks.add(lid);

    const isDir = e.directed !== false;
    const lineColor = isDir
      ? (e.hop === 1 ? "#2563eb" : (e.hop === 2 ? "#059669" : "#64748b"))
      : (e.hop === 1 ? "#0f766e" : "#14b8a6");
    const width = Math.min(4.6, 1.4 + Math.log1p(e.event_count || e.weight || 1) * 0.75);

    items.push({
      type: "link",
      id: lid,
      id1: e.source,
      id2: e.target,
      c: lineColor,
      w: width,
      a2: isDir,
      t: e.label ? shortText(e.label, 24) : "",
      fs: 9,
      fc: "#334155",
      fbc: "rgba(255,255,255,0.9)",
      flow: flowEdges && e.hop === 1 ? { velocity: 1.8 } : false,
      d: { ...e, directed: isDir, itemKind: "edge" },
    });
  }

  chart._topId = topId || (nodes?.[0]?.id ?? null);
  await chart.load({ type: "LinkChart", items });
  await chart.layout(defaultLayout, getLayoutOpts(defaultLayout, chart._topId, state.nexus3d[key]));

  chart.on("click", ({ id }) => {
    if (!id) {
      chart.foreground(() => true);
      return;
    }
    const item = chart.getItem(id);
    if (!item) return;

    if (item.type === "node") {
      const nb = chart.graph().neighbours(id);
      const keepNodes = new Set([id, ...nb.nodes]);
      const keepLinks = new Set(nb.links);
      chart.foreground((it) => (it.type === "node" ? keepNodes.has(it.id) : keepLinks.has(it.id)));
      if (onSelectElement) onSelectElement("node", item.d || item, chart);
    } else if (item.type === "link") {
      const keepNodes = new Set([item.id1, item.id2]);
      chart.foreground((it) => (it.type === "node" ? keepNodes.has(it.id) : it.id === id));
      if (onSelectElement) onSelectElement("edge", item.d || item, chart);
    }
  });

  chart.on("double-click", ({ id }) => {
    if (!id || !onDblClickNode) return;
    const item = chart.getItem(id);
    if (item && item.type === "node") onDblClickNode(id);
  });

  return chart;
}

async function relayoutChart(key, layoutName) {
  const chart = state.nexus[key];
  if (!chart) return;
  state.nexusLayout[key] = layoutName;
  if (key === "sim") {
    const sel = document.getElementById("sim-layout-select");
    if (sel) sel.value = layoutName;
  }
  await chart.layout(layoutName, getLayoutOpts(layoutName, chart._topId, state.nexus3d[key]));
}

async function toggleChart3D(key) {
  const chart = state.nexus[key];
  state.nexus3d[key] = !state.nexus3d[key];
  const is3d = state.nexus3d[key];

  const btnMap = { comm: "btn-comm-3d", ego: "btn-ego-3d", rag: "btn-rag-3d", sim: "sim-btn-3d" };
  const btn = document.getElementById(btnMap[key]);
  if (btn) {
    btn.classList.toggle("active", is3d);
    if (key === "sim") btn.textContent = is3d ? "3D ✓" : "3D";
  }
  if (key === "sim") {
    const spinBtn = document.getElementById("sim-btn-spin");
    if (spinBtn) spinBtn.style.display = is3d ? "inline-block" : "none";
    if (!is3d) stopSimSpin();
  }

  if (!chart) return;
  await chart.options({ view3d: is3d ? { fog: true, shading: true } : false });
  if (is3d) chart.camera({ yaw: 0.55, pitch: -0.35 }, { animate: true, time: 350 });
  const lay = state.nexusLayout[key] || "organic";
  await chart.layout(lay, getLayoutOpts(lay, chart._topId, is3d));
}

function fitChart(key) {
  const chart = state.nexus[key];
  if (chart) chart.zoom("fit", { animate: true, time: 260 });
}

/* ==================== INSPECTOR & EDGE DETAIL MODAL ==================== */
async function fetchNodeSummary(nid) {
  if (state.nodeCache[nid]) return state.nodeCache[nid];
  const res = await fetch(`/api/node/${encodeURIComponent(nid)}?depth=1`);
  if (!res.ok) return null;
  const data = await res.json();
  state.nodeCache[nid] = data;
  return data;
}

function formatUrlDomain(u) {
  try {
    return new URL(u).hostname.replace(/^www\./, "");
  } catch (_e) {
    return "bài báo gốc";
  }
}

async function expandRagNodeOnGraph(nid, profData, chartInst) {
  if (!chartInst || !profData?.ego_network) return 0;
  const rg = state.ragGraph;
  if (rg.expandedIds.has(nid)) return 0;
  rg.expandedIds.add(nid);

  const clickedItem = chartInst.getItem(nid);
  const baseHop = typeof clickedItem?.d?.hop === "number" ? clickedItem.d.hop : 1;
  const nextHop = Math.min(2, baseHop + 1);

  const egoNodesById = new Map((profData.ego_network.nodes || []).map((n) => [n.id, n]));
  const rawEdges = (profData.ego_network.edges || []).filter((e) => e.source === nid || e.target === nid);
  // Ưu tiên cạnh có bằng chứng báo chí / đường dẫn bài báo gốc
  const sortedEdges = [...rawEdges].sort((a, b) => {
    const ua = a.url ? 1 : 0;
    const ub = b.url ? 1 : 0;
    if (ub !== ua) return ub - ua;
    const ea = a.evidence ? 1 : 0;
    const eb = b.evidence ? 1 : 0;
    if (eb !== ea) return eb - ea;
    return (b.event_count || b.weight || 1) - (a.event_count || a.weight || 1);
  });

  const newItems = [];
  let addedEdges = 0;

  for (const e of sortedEdges) {
    if (addedEdges >= 8) break;
    const lid = e.id || `${e.source}__${e.rel || "rel"}__${e.target}`;
    if (rg.edgeIds.has(lid) || e.source === e.target) continue;

    const otherId = e.source === nid ? e.target : e.source;
    if (!rg.nodeIds.has(otherId)) {
      const n = egoNodesById.get(otherId) || { id: otherId, name: e.source === nid ? (e.target_name || otherId) : (e.source_name || otherId), label: "Person", degree: 1 };
      const bg = HOP_COLORS[Math.min(3, nextHop)] || "#059669";
      const scale = Math.max(0.78, Math.min(1.3, 0.72 + Math.log1p(n.degree || 1) * 0.13));
      newItems.push({
        type: "node",
        id: n.id,
        t: shortText(n.name, 26),
        c: bg,
        b: "#ffffff",
        bw: 1.5,
        e: scale,
        fs: 10,
        fc: "#0f172a",
        fbc: "rgba(255,255,255,0.88)",
        fb: false,
        g: [{ p: "ne", c: bg, b: "#ffffff", fc: "#ffffff", t: `H${nextHop}`, w: true, e: 0.85 }],
        d: { ...n, hop: nextHop, itemKind: "node" },
      });
      rg.nodeIds.add(otherId);
    }

    const isDir = e.directed !== false;
    const lineColor = isDir ? (nextHop === 1 ? "#2563eb" : "#059669") : "#14b8a6";
    const width = Math.min(4.2, 1.3 + Math.log1p(e.event_count || e.weight || 1) * 0.7);
    newItems.push({
      type: "link",
      id: lid,
      id1: e.source,
      id2: e.target,
      c: lineColor,
      w: width,
      a2: isDir,
      t: e.label ? shortText(e.label, 24) : "",
      fs: 9,
      fc: "#334155",
      fbc: "rgba(255,255,255,0.9)",
      d: { ...e, hop: nextHop, directed: isDir, itemKind: "edge" },
    });
    rg.edgeIds.add(lid);
    addedEdges++;
  }

  if (newItems.length > 0) {
    await chartInst.merge(newItems);
    const lay = state.nexusLayout.rag || "organic";
    await chartInst.layout(lay, getLayoutOpts(lay, chartInst._topId, state.nexus3d.rag));
    const nb = chartInst.graph().neighbours(nid);
    const keepNodes = new Set([nid, ...nb.nodes]);
    const keepLinks = new Set(nb.links);
    chartInst.foreground((it) => (it.type === "node" ? keepNodes.has(it.id) : keepLinks.has(it.id)));
  }
  return addedEdges;
}

async function resetRagGraphToBase() {
  const rg = state.ragGraph;
  if (!rg.baseNodes.length) return;
  rg.nodeIds = new Set(rg.baseNodes.map((n) => n.id));
  rg.edgeIds = new Set(rg.baseEdges.map((e) => e.id || `${e.source}__${e.rel || "rel"}__${e.target}`));
  rg.expandedIds = new Set(rg.baseNodes.filter((n) => n.hop === 0).map((n) => n.id));
  await renderNexusGraph("rag", "cy-rag", rg.baseNodes, rg.baseEdges, {
    colorByHop: true,
    defaultLayout: state.nexusLayout.rag || "organic",
    flowEdges: true,
    onDblClickNode: (nid) => openNodeProfile(nid),
    onSelectElement: (kind, item, chartInst) => handleGraphSelection("rag-inspector", kind, item, chartInst),
  });
  const insp = document.getElementById("rag-inspector");
  if (insp) {
    insp.innerHTML = `<div class="muted small">Đã khôi phục đồ thị cấp 1 gốc. Bấm vào bất kỳ nút cá nhân nào để mở rộng thêm liên kết của người đó, hoặc bấm vào cạnh để xem bài báo gốc.</div>`;
  }
}

async function handleGraphSelection(inspectorId, kind, item, chartInst) {
  const insp = document.getElementById(inspectorId);
  if (!insp) return;
  if (kind === "node") {
    const connEdges = chartInst && chartInst.graph
      ? (chartInst.graph().neighbours(item.id)?.links || [])
          .map((lid) => chartInst.getItem(lid)?.d)
          .filter(Boolean)
      : [];
    const renderNodeCard = (profData, expandedNote = "") => {
      const p = profData?.profile || {};
      const sna = profData?.sna || {};
      const name = p.name || item.name || item.id;
      const chucVu = p.chuc_vu || item.chuc_vu || "";
      const coQuan = p.co_quan || item.co_quan || "";
      const province = p.tinh_thanh || p.province || "";
      const birth = p.birth_year ? `Sinh ${p.birth_year}` : "";
      const comm = sna.community_name ? `C${sna.community_id}: ${sna.community_name}` : "";
      const relBreakdown = (profData?.relation_breakdown || []).slice(0, 6).map((r) =>
        `<span class="tag">${esc(r.label_vi || r.rel)} <strong>(${r.total})</strong></span>`
      ).join(" ");

      // Ưu tiên danh sách cạnh đầy đủ từ Ego-Network API (nếu có), fallback sang cạnh đang hiển thị trên đồ thị
      const apiEdges = (profData?.ego_network?.edges || []).filter((e) => e.source === item.id || e.target === item.id);
      const edgesToShow = apiEdges.length ? apiEdges : connEdges;
      const relBtns = edgesToShow.slice(0, 12).map((e) => {
        const otherName = e.source === item.id ? (e.target_name || e.target) : (e.source_name || e.source);
        const sym = e.directed === false ? "↔" : (e.source === item.id ? "→" : "←");
        const cnt = e.event_count || e.weight || 1;
        const lbl = e.label_base || e.label || e.rel || "liên kết";
        const newsIcon = e.url ? ` <span title="Có link bài báo gốc" style="color:#2563eb">🔗</span>` : "";
        return `<button class="insp-rel-btn" onclick="openEdgeDetail('${esc(e.source)}','${esc(e.target)}','${esc(e.rel || "")}')">
          ${sym} <strong>${esc(lbl)}</strong> ${cnt > 1 ? `<span>(×${cnt})</span>` : ""} · ${esc(otherName)}${newsIcon}
        </button>`;
      }).join("");

      const metaParts = [coQuan, province, birth, comm].filter(Boolean).map((x) => esc(x)).join(" · ");
      const pr = sna.pagerank ?? item.pagerank ?? 0;
      const kc = sna.k_core ?? item.k_core ?? 0;
      const deg = sna.degree ?? item.degree ?? 0;
      const outD = sna.out_degree ?? 0;
      const inD = sna.in_degree ?? 0;
      const showResetBtn = inspectorId === "rag-inspector" && state.ragGraph.expandedIds.size > state.ragGraph.baseNodes.filter((n) => n.hop === 0).length;

      insp.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap">
          <div>
            <strong style="font-size:15px">${esc(name)}</strong>
            ${chucVu ? `<span class="muted small"> · ${esc(chucVu)}</span>` : ""}
            ${metaParts ? `<div class="muted small" style="margin-top:2px">${metaParts}</div>` : ""}
            ${expandedNote ? `<div class="small" style="margin-top:3px;color:#047857;font-weight:600">${expandedNote}</div>` : ""}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${showResetBtn ? `<button class="insp-rel-btn" onclick="resetRagGraphToBase()">↺ Thu gọn đồ thị gốc</button>` : ""}
            <button class="btn-primary" style="padding:6px 12px;font-size:12.5px" onclick="openNodeProfile('${esc(item.id)}')">Mở Chân dung 360° ↗</button>
          </div>
        </div>
        <div class="muted small" style="margin-top:4px">PageRank: <strong>${pr}</strong> · k-Core: <strong>${kc}</strong> · Bậc: <strong>${deg}</strong> (Out: ${outD} / In: ${inD})</div>
        ${relBreakdown ? `<div style="margin-top:6px;display:flex;gap:5px;flex-wrap:wrap">${relBreakdown}</div>` : ""}
        ${relBtns ? `<div class="muted small" style="margin-top:6px">Các mối quan hệ tiêu biểu (bấm để xem chi tiết sự kiện &amp; link bài báo):</div><div class="insp-rel-list">${relBtns}</div>` : ""}`;
    };

    const cached = state.nodeCache[item.id] || null;
    renderNodeCard(cached);
    const profData = cached || await fetchNodeSummary(item.id);
    if (profData) {
      let expandedNote = "";
      if (inspectorId === "rag-inspector" && !state.ragGraph.expandedIds.has(item.id)) {
        const added = await expandRagNodeOnGraph(item.id, profData, chartInst);
        if (added > 0) {
          expandedNote = `+ Đã mở rộng thêm ${added} liên kết trực tiếp của ${esc(profData.profile?.name || item.name)} trên đồ thị.`;
        }
      }
      renderNodeCard(profData, expandedNote);
    }
  } else {
    const sym = item.directed === false ? "↔" : "→";
    const dirBadge = item.directed === false
      ? `<span class="tag tag-teal">Vô hướng</span>`
      : `<span class="tag tag-blue">Có hướng</span>`;
    const cnt = item.event_count || item.weight || 1;
    const directUrl = item.url && String(item.url).startsWith("http") ? item.url : "";
    const renderEdgeInsp = (articleUrl) => {
      const linkHtml = articleUrl
        ? `<a href="${esc(articleUrl)}" target="_blank" rel="noopener" class="insp-rel-btn" style="color:#1d4ed8;border-color:#93c5fd;background:#eff6ff;text-decoration:none;font-weight:600">🔗 Đọc bài báo gốc (${esc(formatUrlDomain(articleUrl))}) ↗</a>`
        : "";
      insp.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <div>
            <strong>${esc(item.source_name || item.source)}</strong> ${sym} <strong>${esc(item.target_name || item.target)}</strong>
            <span class="tag">${esc(item.label_base || item.label || item.rel || "Liên kết")}</span> ${dirBadge}
            <span class="tag tag-amber">${cnt} sự kiện</span>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${linkHtml}
            <button class="insp-rel-btn" onclick="openEdgeDetail('${esc(item.source)}','${esc(item.target)}','${esc(item.rel || "")}')">Xem chi tiết sự kiện ↗</button>
          </div>
        </div>
        ${item.evidence ? `<div class="ev-quote" style="margin-top:4px">“${esc(item.evidence)}”</div>` : ""}`;
    };
    renderEdgeInsp(directUrl);
    openEdgeDetail(item.source, item.target, item.rel || "", (firstUrl) => {
      if (!directUrl && firstUrl) renderEdgeInsp(firstUrl);
    });
  }
}

function closeEdgeDetail() {
  const modal = document.getElementById("edge-detail-modal");
  if (modal) {
    modal.classList.remove("open");
    modal.setAttribute("aria-hidden", "true");
  }
}

async function openEdgeDetail(src, dst, rel = "", onFirstUrl = null) {
  const modal = document.getElementById("edge-detail-modal");
  if (!modal) return;
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
  document.getElementById("ed-title").textContent = "Đang tải chi tiết quan hệ & sự kiện...";
  document.getElementById("ed-badges").innerHTML = "";
  document.getElementById("ed-pair").innerHTML = "";
  document.getElementById("ed-event-list").innerHTML = `<div class="muted small">Đang truy xuất danh sách sự kiện từ đồ thị...</div>`;
  document.getElementById("ed-other-wrap").style.display = "none";

  try {
    const url = `/api/edge?src=${encodeURIComponent(src)}&dst=${encodeURIComponent(dst)}&rel=${encodeURIComponent(rel)}`;
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const e = data.edge;
    const a = data.src_node;
    const b = data.dst_node;
    const isDir = e.directed !== false;
    const sym = isDir ? "→" : "↔";

    document.getElementById("ed-badges").innerHTML = `
      <span class="tag tag-blue">${esc(e.rel)}</span>
      <span class="tag ${isDir ? "tag-blue" : "tag-teal"}">${isDir ? "Quan hệ có hướng (A → B)" : "Quan hệ vô hướng (A ↔ B)"}</span>
      ${e.edge_group ? `<span class="tag">Nhóm: ${esc(e.edge_group)}</span>` : ""}
      <span class="tag tag-amber">${e.event_count} sự kiện / lần ghi nhận</span>`;

    document.getElementById("ed-title").textContent = `${a.name} ${sym} ${b.name} (${e.label_vi})`;

    document.getElementById("ed-pair").innerHTML = `
      <div class="ed-person-card">
        <div class="name">${esc(a.name)}</div>
        <div class="meta">${esc(a.chuc_vu || "Chưa rõ chức vụ")}${a.co_quan ? ` · ${esc(a.co_quan)}` : ""}</div>
        <div class="meta">Bậc: ${a.degree} · k-Core: ${a.k_core} · PageRank: ${a.pagerank}</div>
        <div style="margin-top:6px"><a href="#" style="color:#2563eb;font-weight:600;font-size:12px" onclick="closeEdgeDetail();openNodeProfile('${esc(a.id)}');return false;">Mở Chân dung 360° ↗</a></div>
      </div>
      <div class="ed-arrow-box ${isDir ? "dir" : "undir"}">${sym} ${esc(e.label_vi)}</div>
      <div class="ed-person-card">
        <div class="name">${esc(b.name)}</div>
        <div class="meta">${esc(b.chuc_vu || "Chưa rõ chức vụ")}${b.co_quan ? ` · ${esc(b.co_quan)}` : ""}</div>
        <div class="meta">Bậc: ${b.degree} · k-Core: ${b.k_core} · PageRank: ${b.pagerank}</div>
        <div style="margin-top:6px"><a href="#" style="color:#2563eb;font-weight:600;font-size:12px" onclick="closeEdgeDetail();openNodeProfile('${esc(b.id)}');return false;">Mở Chân dung 360° ↗</a></div>
      </div>`;

    const others = data.other_relations || [];
    if (others.length > 1) {
      document.getElementById("ed-other-wrap").style.display = "block";
      document.getElementById("ed-other-rels").innerHTML = others.map((o) => {
        const osym = o.directed ? "→" : "↔";
        return `<button class="chip-btn ${o.active ? "active" : ""}" style="${o.active ? "border-color:#2563eb;background:#dbeafe;color:#1e3a8a;font-weight:600" : ""}" onclick="openEdgeDetail('${esc(o.src)}','${esc(o.dst)}','${esc(o.rel)}')">
          ${osym} ${esc(o.label_vi)} <span class="muted">(×${o.event_count})</span>
        </button>`;
      }).join("");
    }

    const evs = data.events || [];
    const firstEvUrl = (evs.find((x) => x.url && String(x.url).startsWith("http")) || {}).url || "";
    if (onFirstUrl && firstEvUrl) onFirstUrl(firstEvUrl);
    document.getElementById("ed-ev-count").textContent = `${evs.length} bản ghi sự kiện`;
    document.getElementById("ed-event-list").innerHTML = evs.length
      ? evs.map((ev, idx) => {
          const cleanRole = ev.role && !/^evt:/i.test(ev.role) ? ev.role : "";
          const evTitle = ev.event_title || `${e.label_vi} (${a.name} ${sym} ${b.name})`;
          const srcName = ev.src_name || a.name;
          const dstName = ev.dst_name || b.name;
          const srcRole = ev.src_role || a.chuc_vu || "Chưa rõ chức vụ";
          const dstRole = ev.dst_role || b.chuc_vu || "Chưa rõ chức vụ";
          const extras = [
            ev.org_name ? `<strong>Cơ quan:</strong> ${esc(ev.org_name)}` : "",
            cleanRole ? `<strong>Chức vụ liên quan:</strong> ${esc(cleanRole)}` : "",
            ev.action_content ? `<strong>Nội dung:</strong> ${esc(ev.action_content)}` : "",
            ev.legal_doc ? `<strong>Văn bản:</strong> ${esc(ev.legal_doc)}` : "",
            ev.deadline ? `<strong>Thời hạn:</strong> ${esc(ev.deadline)}` : "",
            ev.penalty_form ? `<strong>Kỷ luật:</strong> ${esc(ev.penalty_form)}` : "",
          ].filter(Boolean).join(" · ");
          return `
            <div class="ed-ev-card ${isDir ? "dir" : "undir"}">
              <div class="ed-ev-top">
                <div class="ed-ev-title">
                  <span class="ed-ev-num">#${idx + 1}</span>
                  <span>${esc(evTitle)}</span>
                </div>
                <span class="muted small" style="white-space:nowrap">${esc(ev.date || "Không rõ ngày")}</span>
              </div>
              <div class="ed-ev-roles">
                <div class="ed-ev-role-item"><strong>${esc(srcName)}:</strong> <span>${esc(srcRole)}</span></div>
                <div class="ed-ev-role-item"><strong>${esc(dstName)}:</strong> <span>${esc(dstRole)}</span></div>
              </div>
              ${extras ? `<div class="small" style="color:#92400e;margin-bottom:4px">${extras}</div>` : ""}
              ${ev.evidence ? `<div class="ev-quote">“${esc(ev.evidence)}”</div>` : `<div class="muted small">Quan hệ cấu trúc tổng hợp từ hồ sơ công tác / cơ quan.</div>`}
              <div class="ed-ev-footer">
                <div>${ev.url ? `<a href="${esc(ev.url)}" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;gap:4px;padding:3px 9px;border-radius:6px;background:#eff6ff;border:1px solid #bfdbfe;color:#1d4ed8;font-weight:600;font-size:12.5px;text-decoration:none">🔗 Đọc bài báo gốc (${esc(formatUrlDomain(ev.url))}) ↗</a>` : (ev.source_label ? `<span class="muted small">Nguồn: ${esc(ev.source_label)}</span>` : "")}</div>
                ${ev.event_id ? `<span class="muted small" style="font-size:11px" title="Mã định danh bản ghi sự kiện">Mã: <code>${esc(ev.event_id)}</code></span>` : ""}
              </div>
            </div>`;
        }).join("")
      : `<div class="muted small">Cạnh cấu trúc (trọng số ${e.weight}), không có trích dẫn sự kiện báo chí riêng lẻ.</div>`;
  } catch (err) {
    document.getElementById("ed-title").textContent = "Không tải được chi tiết cạnh";
    document.getElementById("ed-event-list").innerHTML = `<div style="color:#dc2626">Lỗi: ${esc(err.message)}</div>`;
  }
}

/* ==================== TAB 3: MULTI-HOP GRAPHRAG CHAT ==================== */
async function sendChat(question) {
  const box = document.getElementById("chat-messages");
  const btn = document.getElementById("chat-send");
  const compare = document.getElementById("chk-compare").checked;

  box.innerHTML += `<div class="msg msg-user">${esc(question)}</div>`;
  const loadingId = "loading-" + Date.now();
  box.innerHTML += `<div class="msg msg-bot" id="${loadingId}"><span class="muted">Đang liên kết thực thể, truy vấn Multi-hop trên Neo4j và tổng hợp câu trả lời...</span></div>`;
  box.scrollTop = box.scrollHeight;
  btn.disabled = true;

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, use_slm: true, compare_vector: compare }),
    });
    const data = await res.json();
    const g = data.graph_rag;
    const v = data.vector_rag;

    const isOutOfScope = g.mode === "out_of_scope";
    const badges = [
      `<span class="tag ${g.slm_used ? "tag-green" : "tag-amber"}">${isOutOfScope ? "Ngoài phạm vi" : esc(g.slm_model)}</span>`,
      !isOutOfScope ? `<span class="tag">${g.subgraph.nodes.length} nút · ${g.subgraph.edges.length} cạnh</span>` : "",
      `<span class="tag">${Math.round(g.latency_ms)} ms</span>`,
    ].filter(Boolean).join("");

    const topEvs = (g.evidences || []).slice(0, 2);
    const evHtml = topEvs.map((e) => {
      const txt = (e.text || "").length > 200 ? e.text.slice(0, 200) + "…" : (e.text || "");
      return `<div class="small" style="margin-top:4px;padding-left:8px;border-left:2px solid #2563eb">
        <span class="muted">[${esc(e.event_type)}${e.date ? " · " + esc(e.date) : ""}]</span> “${esc(txt)}”
        ${e.url ? ` <a href="${esc(e.url)}" target="_blank" style="color:#2563eb;font-weight:600">nguồn ↗</a>` : ""}
      </div>`;
    }).join("");

    const cmpHtml = v ? `
      <details class="compare-box">
        <summary style="cursor:pointer;font-weight:600">Đối chiếu Vector RAG thường (${Math.round(v.latency_ms)} ms)</summary>
        <div style="margin-top:6px">${mdToHtml(v.answer)}</div>
      </details>` : "";

    document.getElementById(loadingId).innerHTML = `
      <div class="msg-meta">${badges}</div>
      <div>${mdToHtml(g.answer)}</div>
      ${evHtml ? `<details class="ev-details"><summary>Nguồn báo chí (${topEvs.length})</summary>${evHtml}</details>` : ""}
      ${cmpHtml}`;

    // Render reasoning subgraph bằng Graph Nexus
    if (isOutOfScope) {
      document.getElementById("cypher-code").textContent = "(Câu hỏi ngoài phạm vi — không thực thi truy vấn đồ thị)";
      const insp = document.getElementById("rag-inspector");
      if (insp) insp.innerHTML = `<span class="muted">Không có tiểu đồ thị suy luận vì câu hỏi nằm ngoài phạm vi đề tài.</span>`;
    } else {
      document.getElementById("cypher-code").textContent = (g.cypher_queries || []).join("\n\n") || "(Global Vector + Community Graph)";
      state.ragGraph = {
        nodeIds: new Set((g.subgraph.nodes || []).map((n) => n.id)),
        edgeIds: new Set((g.subgraph.edges || []).map((e) => e.id || `${e.source}__${e.rel || "rel"}__${e.target}`)),
        expandedIds: new Set((g.subgraph.nodes || []).filter((n) => n.hop === 0).map((n) => n.id)),
        baseNodes: g.subgraph.nodes || [],
        baseEdges: g.subgraph.edges || [],
      };
      await renderNexusGraph("rag", "cy-rag", g.subgraph.nodes, g.subgraph.edges, {
        colorByHop: true,
        defaultLayout: "organic",
        flowEdges: true,
        onDblClickNode: (nid) => openNodeProfile(nid),
        onSelectElement: (kind, item, chartInst) => handleGraphSelection("rag-inspector", kind, item, chartInst),
      });
      const insp = document.getElementById("rag-inspector");
      if (insp) {
        insp.innerHTML = `<div class="muted small">Bấm vào <strong>cá nhân</strong> trên đồ thị để mở rộng thêm liên kết của người đó, hoặc bấm vào <strong>cạnh/quan hệ</strong> để mở chi tiết sự kiện &amp; link bài báo gốc.</div>`;
      }
    }
  } catch (err) {
    document.getElementById(loadingId).innerHTML = `<span style="color:#fca5a5">Lỗi truy vấn: ${esc(err.message)}</span>`;
  } finally {
    btn.disabled = false;
    box.scrollTop = box.scrollHeight;
  }
}

/* ==================== INIT EVENTS ==================== */
function initEvents() {
  document.querySelectorAll(".tab-btn").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));

  document.querySelectorAll("#rank-switcher .seg").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll("#rank-switcher .seg").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.rankKey = b.dataset.key;
      renderRankingTable();
    });
  });

  // Search autocomplete
  const inp = document.getElementById("node-search");
  const dd = document.getElementById("search-dropdown");
  let timer = null;
  async function doSearch() {
    const q = inp.value.trim();
    const rows = await (await fetch(`/api/search?q=${encodeURIComponent(q)}&limit=15`)).json();
    dd.innerHTML = rows.map((r) => `
      <div class="drop-item" data-nid="${esc(r.id)}">
        <span><strong>${esc(r.name)}</strong> <span class="muted small">${esc(r.chuc_vu || r.co_quan || "")}</span></span>
        <span class="muted small">bậc ${r.degree}</span>
      </div>`).join("");
    dd.classList.toggle("open", rows.length > 0);
    dd.querySelectorAll(".drop-item").forEach((el) => {
      el.addEventListener("click", () => {
        dd.classList.remove("open");
        inp.value = el.querySelector("strong").textContent;
        loadNodeProfile(el.dataset.nid);
      });
    });
  }
  inp.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(doSearch, 180); });
  inp.addEventListener("focus", doSearch);
  document.addEventListener("click", (e) => { if (!e.target.closest(".search-input-wrap")) dd.classList.remove("open"); });

  document.getElementById("ego-depth").addEventListener("change", () => loadNodeProfile(state.currentNodeId));
  document.querySelectorAll(".quick-picks .chip-btn").forEach((b) => b.addEventListener("click", () => loadNodeProfile(b.dataset.nid)));

  // Chat events
  document.getElementById("chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const ci = document.getElementById("chat-input");
    const q = ci.value.trim();
    if (!q) return;
    ci.value = "";
    sendChat(q);
  });
  document.querySelectorAll(".sample-q").forEach((b) => b.addEventListener("click", () => sendChat(b.textContent.trim())));

  // Tab 4: Algorithm Simulator events (Graph Nexus + Multi-target Autocomplete)
  renderSimTargetChips();

  const srcInp = document.getElementById("sim-source-input");
  const srcDd = document.getElementById("sim-source-dd");
  let srcTimer = null;
  async function searchSimSource() {
    const q = srcInp.value.trim();
    const rows = await (await fetch(`/api/search?q=${encodeURIComponent(q)}&limit=12`)).json();
    srcDd.innerHTML = rows.map((r) => `
      <div class="drop-item" data-nid="${esc(r.id)}" data-name="${esc(r.name)}">
        <span><strong>${esc(r.name)}</strong> <span class="muted small">${esc(r.tinh_thanh || r.co_quan || r.chuc_vu || "")}</span></span>
        <span class="muted small">bậc ${r.degree}</span>
      </div>`).join("");
    srcDd.classList.toggle("open", rows.length > 0);
    srcDd.querySelectorAll(".drop-item").forEach((el) => {
      el.addEventListener("click", () => {
        state.simSource = { id: el.dataset.nid, name: el.dataset.name };
        srcInp.value = el.dataset.name;
        srcDd.classList.remove("open");
        state.simTargets = state.simTargets.filter((t) => t.id !== state.simSource.id);
        renderSimTargetChips();
      });
    });
  }
  srcInp.addEventListener("input", () => { clearTimeout(srcTimer); srcTimer = setTimeout(searchSimSource, 160); });
  srcInp.addEventListener("focus", searchSimSource);

  const tgtInp = document.getElementById("sim-target-input");
  const tgtDd = document.getElementById("sim-target-dd");
  let tgtTimer = null;
  async function searchSimTarget() {
    const q = tgtInp.value.trim();
    const rows = await (await fetch(`/api/search?q=${encodeURIComponent(q)}&limit=14`)).json();
    const filtered = rows.filter((r) => r.id !== state.simSource.id && !state.simTargets.some((t) => t.id === r.id));
    tgtDd.innerHTML = filtered.map((r) => `
      <div class="drop-item" data-nid="${esc(r.id)}" data-name="${esc(r.name)}">
        <span><strong>${esc(r.name)}</strong> <span class="muted small">${esc(r.tinh_thanh || r.co_quan || r.chuc_vu || "")}</span></span>
        <span class="muted small">+ Thêm</span>
      </div>`).join("");
    tgtDd.classList.toggle("open", filtered.length > 0);
    tgtDd.querySelectorAll(".drop-item").forEach((el) => {
      el.addEventListener("click", () => {
        addSimTarget(el.dataset.nid, el.dataset.name);
        tgtInp.value = "";
        tgtDd.classList.remove("open");
      });
    });
  }
  tgtInp.addEventListener("input", () => { clearTimeout(tgtTimer); tgtTimer = setTimeout(searchSimTarget, 160); });
  tgtInp.addEventListener("focus", searchSimTarget);

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".sim-picker-wrap")) srcDd.classList.remove("open");
    if (!e.target.closest(".sim-target-input-wrap")) tgtDd.classList.remove("open");
  });

  document.getElementById("sim-add-preset-targets").addEventListener("click", addPresetTargets);
  document.getElementById("sim-clear-targets").addEventListener("click", () => {
    state.simTargets = [];
    renderSimTargetChips();
  });

  document.querySelectorAll("#sim-algo-switcher .seg").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll("#sim-algo-switcher .seg").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.simAlgo = b.dataset.algo;
      document.getElementById("param-bfs-pair").style.display = state.simAlgo === "bfs" ? "flex" : "none";
      document.getElementById("param-damping").style.display = state.simAlgo === "pagerank" ? "flex" : "none";
      const isInstant = state.simAlgo === "nexus_hubs" || state.simAlgo === "wasm_closeness" || state.simAlgo === "wasm_eigen";
      loadSimulation(!isInstant);
    });
  });
  document.getElementById("sim-damping").addEventListener("input", (e) => {
    document.getElementById("sim-damping-val").textContent = Number(e.target.value).toFixed(2);
  });
  document.getElementById("sim-size").addEventListener("input", (e) => {
    document.getElementById("sim-size-val").textContent = e.target.value;
  });
  document.getElementById("sim-run-btn").addEventListener("click", () => {
    const isInstant = state.simAlgo === "nexus_hubs" || state.simAlgo === "wasm_closeness" || state.simAlgo === "wasm_eigen";
    loadSimulation(!isInstant);
  });
  document.getElementById("sim-reset").addEventListener("click", () => { stopSimPlay(); renderSimStep(0); });
  document.getElementById("sim-prev").addEventListener("click", () => { stopSimPlay(); renderSimStep(Math.max(0, state.simStepIdx - 1)); });
  document.getElementById("sim-next").addEventListener("click", () => { stopSimPlay(); renderSimStep(Math.min((state.simData?.steps?.length || 1) - 1, state.simStepIdx + 1)); });
  document.getElementById("sim-end").addEventListener("click", () => { stopSimPlay(); renderSimStep((state.simData?.steps?.length || 1) - 1); });
  document.getElementById("sim-play").addEventListener("click", toggleSimPlay);
  document.getElementById("sim-scrubber").addEventListener("input", (e) => { stopSimPlay(); renderSimStep(Number(e.target.value)); });

  // Graph Nexus Toolbar events
  document.getElementById("sim-layout-select").addEventListener("change", (e) => relayoutChart("sim", e.target.value));
  document.getElementById("sim-btn-3d").addEventListener("click", () => toggleChart3D("sim"));
  document.getElementById("sim-btn-spin").addEventListener("click", toggleSimSpin);
  document.getElementById("sim-btn-combo").addEventListener("click", () => toggleSimCombos(null));
  document.getElementById("sim-btn-fit").addEventListener("click", () => fitChart("sim"));
  document.getElementById("sim-btn-export").addEventListener("click", exportSimPng);

  // Edge Detail Modal close handlers
  const edModal = document.getElementById("edge-detail-modal");
  document.getElementById("ed-close")?.addEventListener("click", closeEdgeDetail);
  edModal?.addEventListener("click", (e) => { if (e.target === edModal) closeEdgeDetail(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeEdgeDetail(); });
}

/* ==================== TAB 4: ALGORITHM SIMULATOR (GRAPH NEXUS) ==================== */
function stopSimPlay() {
  if (state.simTimer) {
    clearInterval(state.simTimer);
    state.simTimer = null;
  }
  const btn = document.getElementById("sim-play");
  if (btn) btn.textContent = "▶ Tự động chạy";
}

function stopSimSpin() {
  if (state.simSpinTimer) {
    clearInterval(state.simSpinTimer);
    state.simSpinTimer = null;
  }
  const btn = document.getElementById("sim-btn-spin");
  if (btn) {
    btn.classList.remove("active");
    btn.textContent = "Xoay";
  }
}

function toggleSimSpin() {
  const chart = state.nexus.sim;
  if (!chart || !state.nexus3d.sim) return;
  if (state.simSpinTimer) { stopSimSpin(); return; }
  const btn = document.getElementById("sim-btn-spin");
  if (btn) { btn.classList.add("active"); btn.textContent = "Dừng"; }
  state.simSpinTimer = setInterval(() => {
    const c = state.nexus.sim;
    if (!c || !state.nexus3d.sim) { stopSimSpin(); return; }
    c.camera({ yaw: c.camera().yaw + 0.012 });
  }, 30);
}

function renderSimTargetChips() {
  const wrap = document.getElementById("sim-target-chips");
  if (!wrap) return;
  wrap.innerHTML = state.simTargets
    .map((t) => `<span class="target-chip">${esc(t.name)} <button type="button" title="Bỏ đích này" onclick="removeSimTarget('${esc(t.id)}')">×</button></span>`)
    .join("");
}

function addSimTarget(id, name) {
  if (!id || id === state.simSource.id) return;
  if (state.simTargets.some((t) => t.id === id)) return;
  if (state.simTargets.length >= 8) state.simTargets.shift();
  state.simTargets.push({ id, name });
  renderSimTargetChips();
}

function removeSimTarget(id) {
  state.simTargets = state.simTargets.filter((t) => t.id !== id);
  renderSimTargetChips();
}

async function addPresetTargets() {
  const presets = [
    { id: "per:be_thanh_tinh", name: "Bế Thanh Tịnh" },
    { id: "per:phan_van_mai", name: "Phan Văn Mãi" },
    { id: "per:tran_sy_thanh", name: "Trần Sỹ Thanh" },
    { id: "per:nguyen_kim_son", name: "Nguyễn Kim Sơn" },
    { id: "per:luong_tam_quang", name: "Lương Tam Quang" },
  ];
  let added = 0;
  for (const p of presets) {
    if (p.id !== state.simSource.id && !state.simTargets.some((t) => t.id === p.id)) {
      state.simTargets.push(p);
      added++;
      if (added >= 3 || state.simTargets.length >= 8) break;
    }
  }
  renderSimTargetChips();
  if (state.simAlgo === "bfs") await loadSimulation(true);
}

function toggleSimPlay() {
  if (!state.simData || !state.simData.steps?.length) { loadSimulation(true); return; }
  if (state.simTimer) { stopSimPlay(); return; }
  const total = state.simData.steps.length;
  if (state.simStepIdx >= total - 1) renderSimStep(0);
  document.getElementById("sim-play").textContent = "⏸ Tạm dừng";
  const delay = Number(document.getElementById("sim-speed").value || 1100);
  state.simTimer = setInterval(() => {
    if (state.simStepIdx < total - 1) renderSimStep(state.simStepIdx + 1);
    else stopSimPlay();
  }, delay);
}

async function clearSimCombos() {
  const chart = state.nexus.sim;
  if (chart && state.simComboIds.length) {
    try { await chart.combo().uncombine(state.simComboIds, { full: true, animate: false }); } catch (_e) {}
  }
  state.simComboIds = [];
  const btn = document.getElementById("sim-btn-combo");
  if (btn) { btn.classList.remove("active"); btn.textContent = "Combo"; }
}

async function toggleSimCombos(customClusters = null) {
  const chart = state.nexus.sim;
  if (!chart) return;
  if (!customClusters && state.simComboIds.length) {
    await clearSimCombos();
    await relayoutChart("sim", state.nexusLayout.sim || "organic");
    return;
  }
  await clearSimCombos();
  let groups = [];
  if (Array.isArray(customClusters) && customClusters.length) {
    groups = customClusters.filter((g) => g.length >= 2);
  } else {
    const byComm = {};
    chart.each({ type: "node" }, (n) => {
      const cid = n.d?.community_id ?? -1;
      if (cid >= 0) (byComm[cid] ||= []).push(n.id);
    });
    groups = Object.values(byComm).filter((g) => g.length >= 2);
    if (groups.length < 2) groups = chart.graph().clusters().filter((g) => g.length >= 2);
  }
  if (!groups.length) return;
  const defs = groups.slice(0, 10).map((ids, idx) => {
    const col = NEXUS_PALETTE[idx % NEXUS_PALETTE.length];
    return {
      ids,
      label: `Cụm #${idx + 1} (${ids.length})`,
      open: true,
      style: { c: col, b: "#ffffff", bw: 2, fc: "#ffffff", fb: true },
      openStyle: { c: `${col}18`, b: col, bw: 2, bs: "dashed", t: `Cụm #${idx + 1} (${ids.length})` },
    };
  });
  state.simComboIds = await chart.combo().combine(defs, { arrange: "concentric", animate: true, time: 360 });
  await chart.layout(state.nexusLayout.sim || "organic", getLayoutOpts(state.nexusLayout.sim || "organic", chart._topId, state.nexus3d.sim));
  const btn = document.getElementById("sim-btn-combo");
  if (btn) { btn.classList.add("active"); btn.textContent = "Tách cụm"; }
}

async function exportSimPng() {
  const chart = state.nexus.sim;
  if (!chart) return;
  try {
    const res = await chart.export({ type: "png", extents: "chart" });
    const a = document.createElement("a");
    a.href = res.url;
    a.download = `graph_nexus_${state.simAlgo}_${Date.now()}.png`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  } catch (err) {
    console.error("Export PNG lỗi:", err);
  }
}

async function buildSimChart(nodes, edges, topId = null) {
  state.simComboIds = [];
  state.simNodesMeta = {};
  const items = [];
  const nodeIds = new Set();

  for (const n of nodes) {
    nodeIds.add(n.id);
    const shortLbl = shortText(n.name, 22);
    const meta = { ...n, shortLabel: shortLbl, itemKind: "node" };
    state.simNodesMeta[n.id] = meta;
    const commCol = n.community_id >= 0 ? NEXUS_PALETTE[n.community_id % NEXUS_PALETTE.length] : "#2563eb";
    items.push({
      type: "node",
      id: n.id,
      t: shortLbl,
      c: commCol,
      b: "#ffffff",
      bw: 2,
      e: Math.max(0.8, Math.min(1.5, 0.78 + Math.log1p(n.degree || 1) * 0.14)),
      fs: 10.5,
      fc: "#0f172a",
      fbc: "rgba(255,255,255,0.9)",
      fb: false,
      bg: false,
      g: [],
      d: meta,
    });
  }

  const seenEdges = new Set();
  for (const e of edges) {
    if (!nodeIds.has(e.source) || !nodeIds.has(e.target) || e.source === e.target) continue;
    if (seenEdges.has(e.id)) continue;
    seenEdges.add(e.id);
    items.push({
      type: "link",
      id: e.id,
      id1: e.source,
      id2: e.target,
      c: "#94a3b8",
      w: 1.4,
      bg: false,
      flow: false,
      d: { ...e, itemKind: "edge" },
    });
  }

  const chart = await createNexusInstance("sim", "cy-sim", {
    arrows: "none",
    overview: { shown: true, icon: true, p: "sw", size: 115, backColour: "rgba(255,255,255,0.92)", borderColour: "#cbd5e1" },
  });
  if (!chart) return null;

  chart._topId = topId || nodes[0]?.id || null;
  await chart.load({ type: "LinkChart", items });

  const chosenLayout = state.nexusLayout.sim || "organic";
  await chart.layout(chosenLayout, getLayoutOpts(chosenLayout, chart._topId, state.nexus3d.sim));

  // Click nút/cạnh -> mở Inspector & Modal chi tiết sự kiện; Double-click nút -> Chân dung 360°
  chart.on("click", ({ id }) => {
    if (!id) return;
    const it = chart.getItem(id);
    if (!it) return;
    if (it.type === "node" && state.simNodesMeta[id]) {
      handleGraphSelection("sim-inspector", "node", it.d || state.simNodesMeta[id], chart);
    } else if (it.type === "link" && it.d) {
      handleGraphSelection("sim-inspector", "edge", it.d, chart);
    }
  });
  chart.on("double-click", ({ id }) => {
    if (!id) return;
    const it = chart.getItem(id);
    if (it && it.type === "node" && state.simNodesMeta[id]) openNodeProfile(id);
  });

  return chart;
}

async function loadSimulation(autoPlay = false) {
  stopSimPlay();
  await clearSimCombos();

  const simBox = document.getElementById("cy-sim");
  if (!simBox || simBox.clientWidth === 0) return;

  const sizeVal = Number(document.getElementById("sim-size").value || 38);
  const playerBar = document.getElementById("sim-player-bar");
  const isWasmInstant = state.simAlgo === "nexus_hubs" || state.simAlgo === "wasm_closeness" || state.simAlgo === "wasm_eigen";

  if (isWasmInstant) {
    playerBar.style.display = "none";
    document.getElementById("sim-step-desc").textContent = "Đang nạp đồ thị vào Graph Nexus (WebGL + WASM)...";
    const limit = state.simAlgo === "nexus_hubs" ? Math.max(50, Math.min(200, sizeVal * 2)) : Math.max(24, Math.min(100, sizeVal));
    const res = await fetch(`/api/graph/sample?limit=${limit}`);
    const data = await res.json();

    state.simData = { algorithm: state.simAlgo, nodes: data.nodes, edges: data.edges, steps: [] };
    document.getElementById("sim-title").textContent =
      state.simAlgo === "wasm_closeness"
        ? `Closeness Centrality (${data.nodes.length} nút) — Graph Nexus WASM`
        : state.simAlgo === "wasm_eigen"
          ? `Eigenvector Centrality (${data.nodes.length} nút) — Graph Nexus WASM`
          : data.title;
    document.getElementById("sim-formula").textContent =
      state.simAlgo === "wasm_closeness"
        ? "C_C(u) = (N - 1) / Σ_{v ≠ u} d(u, v)   (Lõi Rust WebAssembly — Graph Nexus)"
        : state.simAlgo === "wasm_eigen"
          ? "x_i = (1 / λ) · Σ_{j ∈ N(i)} x_j   (Eigenvector Centrality — Graph Nexus WASM)"
          : "Graph Nexus Native Engine: WebGL 2D/3D · 6 Layouts · Combos · Rust WASM PageRank";
    document.getElementById("sim-step-list").innerHTML =
      `<div class="sim-step-item active">Chế độ chạy tức thì bằng lõi Rust WASM của Graph Nexus. Bấm vào nút/cạnh để xem chi tiết sự kiện hoặc bật 3D / Combo ở góc trên.</div>`;

    await buildSimChart(data.nodes, data.edges, data.nodes[0]?.id);
    const wasmKey = state.simAlgo === "wasm_closeness" ? "closeness" : (state.simAlgo === "wasm_eigen" ? "eigenCentrality" : "pageRank");
    await runNexusWasmAlgo(wasmKey);
    return;
  }

  playerBar.style.display = "flex";
  const targetIds = state.simTargets.map((t) => t.id);
  const payload = {
    algorithm: state.simAlgo,
    source_id: state.simSource.id,
    target_id: targetIds[0] || "per:be_thanh_tinh",
    target_ids: targetIds,
    damping: Number(document.getElementById("sim-damping").value || 0.85),
    subgraph_size: sizeVal,
  };
  document.getElementById("sim-step-desc").textContent = "Đang dựng tiểu đồ thị và mô phỏng thuật toán trên Graph Nexus...";

  const res = await fetch("/api/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  state.simData = data;
  state.simStepIdx = 0;

  document.getElementById("sim-title").textContent = data.title;
  document.getElementById("sim-formula").textContent = data.formula;
  const scrub = document.getElementById("sim-scrubber");
  scrub.max = Math.max(0, data.steps.length - 1);
  scrub.value = 0;

  const topId = state.simAlgo === "bfs" ? payload.source_id : (data.nodes[0]?.id || null);
  await buildSimChart(data.nodes, data.edges, topId);

  const wStatus = document.getElementById("wasm-status");
  if (wStatus && state.nexus.sim) {
    const t0 = performance.now();
    state.nexus.sim.graph().pageRank();
    wStatus.textContent = `WASM · ${data.nodes.length} nút · ${(performance.now() - t0).toFixed(2)} ms`;
  }

  document.getElementById("sim-step-list").innerHTML = data.steps
    .map((s, idx) => `<div class="sim-step-item" data-idx="${idx}" onclick="jumpSimStep(${idx})">${idx}. ${esc(s.title)}</div>`)
    .join("");

  await renderSimStep(0);
  if (autoPlay && data.steps.length > 1) toggleSimPlay();
}

async function renderSimStep(idx) {
  if (!state.simData || !state.simData.steps?.length) return;
  const steps = state.simData.steps;
  idx = Math.max(0, Math.min(steps.length - 1, idx));
  state.simStepIdx = idx;
  const st = steps[idx];

  document.getElementById("sim-step-counter").textContent = `Bước ${idx + 1} / ${steps.length}`;
  document.getElementById("sim-scrubber").value = idx;
  document.getElementById("sim-step-title").textContent = st.title;
  document.getElementById("sim-step-desc").textContent = st.description;

  document.getElementById("sim-metrics").innerHTML = Object.entries(st.metrics || {})
    .map(([k, v]) => `<div class="mini-kpi"><div class="k">${esc(k)}</div><div class="v" style="font-size:13.5px">${esc(v)}</div></div>`)
    .join("");

  const hdrs = state.simData.table_headers || ["Cột 1", "Cột 2", "Cột 3"];
  document.getElementById("sim-table").innerHTML = `
    <table>
      <thead><tr><th>${esc(hdrs[0])}</th><th>${esc(hdrs[1])}</th><th>${esc(hdrs[2])}</th></tr></thead>
      <tbody>
        ${(st.table || []).map((r) => `<tr><td><strong>${esc(r["Cột 1"])}</strong></td><td>${esc(r["Cột 2"])}</td><td class="small muted">${esc(r["Cột 3"])}</td></tr>`).join("")}
      </tbody>
    </table>`;

  document.querySelectorAll(".sim-step-item").forEach((el) => {
    el.classList.toggle("active", Number(el.dataset.idx) === idx);
  });

  const chart = state.nexus.sim;
  if (!chart) return;
  if (state.simComboIds.length) await clearSimCombos();

  const updates = [];
  const pingIds = [];
  const isFinalStep = idx === steps.length - 1;

  for (const [nid, cfg] of Object.entries(st.node_states || {})) {
    const meta = state.simNodesMeta[nid];
    if (!meta) continue;
    const isDimmed = (cfg.opacity ?? 1) < 0.45;
    const scale = Math.max(0.62, Math.min(2.05, Number(cfg.size || 28) / 26));
    const badge = cfg.badge ? String(cfg.badge) : "";
    const isHighlight = !isDimmed && (
      badge.includes("ĐÍCH") ||
      badge.includes("Cầu nối") ||
      badge.includes("Lõi k=") ||
      badge.startsWith("Start") ||
      badge.startsWith("Nguồn")
    );
    if (isHighlight) pingIds.push(nid);

    updates.push({
      id: nid,
      c: cfg.color || "#2563eb",
      b: isHighlight ? "#0f172a" : "#ffffff",
      bw: isHighlight ? 3 : 1.8,
      e: scale,
      bg: isDimmed,
      fb: isHighlight || scale >= 1.35,
      t: meta.shortLabel,
      g: badge
        ? [{ p: "ne", c: cfg.color || "#2563eb", b: "#ffffff", fc: "#ffffff", t: badge.slice(0, 22), w: true, e: 0.92 }]
        : [],
      ha0: isHighlight ? { c: `${cfg.color || "#2563eb"}44`, r: 34, w: 6 } : null,
    });
  }

  for (const [eid, cfg] of Object.entries(st.edge_states || {})) {
    const isDimmed = (cfg.opacity ?? 1) < 0.32;
    const isStrongPath = !isDimmed && Number(cfg.width || 1) >= 3.2;
    updates.push({
      id: eid,
      c: cfg.color || "#94a3b8",
      w: Math.max(0.8, Number(cfg.width || 1.3)),
      bg: isDimmed,
      flow: isStrongPath ? { velocity: 2.4 } : false,
    });
  }

  await chart.animateProperties(updates, { time: 320, easing: "cubic" });

  if (pingIds.length && pingIds.length <= 8 && (isFinalStep || state.simAlgo === "bfs" || state.simAlgo === "betweenness")) {
    try { chart.ping(pingIds.slice(0, 6), { c: "#f59e0b", r: 46, time: 650, repeat: 1 }); } catch (_e) {}
  }
}

async function runNexusWasmAlgo(algoName) {
  const activeChart = state.nexus.sim;
  if (!activeChart) return;
  stopSimPlay();
  await clearSimCombos();

  const g = activeChart.graph();
  const statusEl = document.getElementById("wasm-status");
  const t0 = performance.now();
  let values = {};
  let labelVi = algoName;

  if (algoName === "pageRank") {
    values = g.pageRank();
    labelVi = "PageRank";
  } else if (algoName === "closeness") {
    values = await g.closeness({ normalization: "component" });
    labelVi = "Closeness Centrality";
  } else if (algoName === "eigenCentrality") {
    values = g.eigenCentrality();
    labelVi = "Eigenvector Centrality";
  }

  const elapsed = (performance.now() - t0).toFixed(2);
  const entries = Object.entries(values).sort((a, b) => b[1] - a[1]);
  const nums = entries.map(([, v]) => v);
  const maxV = nums.length ? Math.max(...nums) : 1;
  const minV = nums.length ? Math.min(...nums) : 0;
  const topIds = entries.slice(0, 3).map(([id]) => id);
  const updates = [];

  for (const [nid, val] of entries) {
    const norm = maxV > minV ? (val - minV) / (maxV - minV) : 0.5;
    const scale = 0.72 + norm * 1.25;
    const col = norm >= 0.75 ? "#dc2626" : (norm >= 0.45 ? "#d97706" : (norm >= 0.2 ? "#2563eb" : "#64748b"));
    const badgeTxt = val >= 0.001 ? val.toFixed(3) : val.toExponential(1);
    updates.push({
      id: nid,
      c: col,
      b: norm >= 0.75 ? "#0f172a" : "#ffffff",
      bw: norm >= 0.75 ? 2.8 : 1.6,
      e: scale,
      bg: norm < 0.08 && maxV > minV,
      fb: norm >= 0.55,
      ha0: norm >= 0.75 ? { c: `${col}44`, r: 34, w: 6 } : null,
      g: norm >= 0.25 ? [{ p: "ne", c: col, b: "#ffffff", fc: "#ffffff", t: badgeTxt, w: true, e: 0.9 }] : [],
    });
  }
  activeChart.each({ type: "link" }, (lnk) => {
    updates.push({ id: lnk.id, c: "#94a3b8", w: 1.3, bg: false, flow: false });
  });

  await activeChart.animateProperties(updates, { time: 360, easing: "cubic" });
  if (topIds.length) {
    try { activeChart.ping(topIds, { c: "#dc2626", r: 46, time: 700, repeat: 1 }); } catch (_e) {}
  }

  const top1 = entries[0];
  const top2 = entries[1];
  if (statusEl) statusEl.textContent = `WASM ${labelVi}: ${elapsed} ms`;
  document.getElementById("sim-step-title").textContent = `Graph Nexus WASM: ${labelVi}`;
  document.getElementById("sim-step-desc").textContent =
    `Tính trực tiếp trên trình duyệt bằng lõi Rust WebAssembly của Graph Nexus trên ${entries.length} nút trong ${elapsed} ms.`;
  document.getElementById("sim-metrics").innerHTML = Object.entries({
    "Động cơ": "Graph Nexus WASM",
    "Thời gian thực thi": `${elapsed} ms`,
    "Hạng #1": top1 ? `${state.simNodesMeta[top1[0]]?.name || top1[0]} (${top1[1].toFixed(4)})` : "-",
    "Hạng #2": top2 ? `${state.simNodesMeta[top2[0]]?.name || top2[0]} (${top2[1].toFixed(4)})` : "-",
  }).map(([k, v]) => `<div class="mini-kpi"><div class="k">${esc(k)}</div><div class="v" style="font-size:13.5px">${esc(v)}</div></div>`).join("");
  document.getElementById("sim-table").innerHTML = `
    <table>
      <thead><tr><th>Hạng</th><th>Chính trị gia</th><th>Chỉ số (WASM)</th></tr></thead>
      <tbody>
        ${entries.slice(0, 12).map(([nid, val], i) => `<tr><td><strong>#${i + 1}</strong></td><td>${esc(state.simNodesMeta[nid]?.name || nid)}</td><td class="small muted">${val.toFixed(5)}</td></tr>`).join("")}
      </tbody>
    </table>`;
}

window.jumpSimStep = (idx) => { stopSimPlay(); renderSimStep(idx); };
window.removeSimTarget = removeSimTarget;
window.openNodeProfile = openNodeProfile;
window.loadCommunityGraph = loadCommunityGraph;
window.openEdgeDetail = openEdgeDetail;
window.closeEdgeDetail = closeEdgeDetail;
window.relayoutChart = relayoutChart;
window.toggleChart3D = toggleChart3D;
window.fitChart = fitChart;

document.addEventListener("DOMContentLoaded", async () => {
  initEvents();
  await loadHealth();
  await loadOverview();
  await loadNodeProfile(state.currentNodeId);
});
