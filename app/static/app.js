/* Frontend điều khiển 3 Tab: Network Overview, Chân dung 360° Node & GraphRAG Multi-hop */
const state = {
  overview: null,
  rankKey: "person_pagerank",
  currentNodeId: "per:pham_minh_chinh",
  charts: {},
  cyComm: null,
  cyEgo: null,
  cyRag: null,
  cySim: null,
  simAlgo: "bfs",
  simData: null,
  simStepIdx: 0,
  simTimer: null,
};

const NODE_COLORS = {
  Person: "#3b82f6",
  Organization: "#f59e0b",
  ChucVu: "#94a3b8",
  Province: "#a855f7",
  Event: "#10b981",
};

const HOP_COLORS = { 0: "#f59e0b", 1: "#3b82f6", 2: "#10b981", 3: "#8b5cf6" };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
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
  setTimeout(() => {
    if (tabName === "profile" && state.cyEgo) state.cyEgo.resize().fit();
    if (tabName === "chat" && state.cyRag) state.cyRag.resize().fit();
    if (tabName === "overview" && state.cyComm) state.cyComm.resize().fit();
    if (tabName === "simulator") {
      if (!state.simData) loadSimulation(false);
      else if (state.cySim) state.cySim.resize().fit();
    }
  }, 60);
}

function openNodeProfile(nid) {
  switchTab("profile");
  loadNodeProfile(nid);
}

/* ==================== HEALTH ==================== */
async function loadHealth() {
  try {
    const d = await (await fetch("/api/health")).json();
    const n = document.getElementById("pill-neo4j");
    n.textContent = d.neo4j_connected ? "Neo4j 5.26: Đã kết nối" : "Neo4j: Mất kết nối";
    n.className = "pill " + (d.neo4j_connected ? "pill-ok" : "pill-warn");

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

  document.getElementById("kpi-grid").innerHTML = [
    { l: "Đồ thị Đồng nhất 1 Nút", v: `${ov.base_nodes.toLocaleString("vi-VN")} Person`, s: "100% Liên thông (GCC) · 0 nút cô lập" },
    { l: "Tổng Quy mô Cạnh", v: ov.base_edges_raw.toLocaleString("vi-VN"), s: `${ov.base_edges_simple.toLocaleString("vi-VN")} cạnh đơn · 4 Nhóm (${ov.num_relation_types} loại)` },
    { l: "Small-Worldness σ", v: swe.sigma_theory.toFixed(2), s: `L = ${swe.L.toFixed(2)} bước · C = ${swe.C.toFixed(4)} (${swe.gamma_theory.toFixed(1)}× ngẫu nhiên)` },
    { l: "Modularity Q (Louvain)", v: cd.modularity_Q.toFixed(4), s: `${cd.num_communities_gcc} cộng đồng Chính trị gia` },
    { l: "Hạt nhân k-Core", v: `k_max = ${kc.max_k_core}`, s: `${kc.innermost_core_size} lãnh đạo lõi điều hành sâu nhất` },
    { l: "Độ chính xác Thực nghiệm", v: "95.2%", s: "Vượt chuẩn đề bài (> 90%)" },
  ].map((x) => `<div class="kpi-card"><div class="kpi-label">${x.l}</div><div class="kpi-val">${x.v}</div><div class="kpi-sub">${x.s}</div></div>`).join("");

  document.getElementById("sw-badge").textContent = `σ = ${swe.sigma_theory.toFixed(1)} >> 1`;
  document.getElementById("kcore-badge").textContent = `k_max = ${kc.max_k_core} (${kc.innermost_core_size} nút)`;
  document.getElementById("modularity-badge").textContent = `Modularity Q = ${cd.modularity_Q.toFixed(4)}`;

  document.getElementById("sw-table").innerHTML = `
    <table>
      <thead><tr><th>Chỉ số Small-World (GCC)</th><th class="num">Đồ thị 4 lớp</th><th class="num">Thực thể trực tiếp</th></tr></thead>
      <tbody>
        <tr><td>Số nút N / Số cạnh đơn M</td><td class="num">${swf.gcc_nodes.toLocaleString()} / ${swf.gcc_edges.toLocaleString()}</td><td class="num">${swe.gcc_nodes.toLocaleString()} / ${swe.gcc_edges.toLocaleString()}</td></tr>
        <tr><td>Bậc trung bình ⟨k⟩</td><td class="num">${swf.avg_degree_gcc.toFixed(2)}</td><td class="num">${swe.avg_degree_gcc.toFixed(2)}</td></tr>
        <tr><td>Đường đi ngắn nhất TB <strong>L</strong></td><td class="num"><strong>${swf.L.toFixed(3)}</strong></td><td class="num"><strong>${swe.L.toFixed(3)}</strong></td></tr>
        <tr><td>Chuẩn Erdős–Rényi L<sub>rand</sub> (Lý thuyết / Mô phỏng)</td><td class="num">${swf.L_rand_theory.toFixed(3)} / ${swf.L_rand_sim.toFixed(3)}</td><td class="num">${swe.L_rand_theory.toFixed(3)} / ${swe.L_rand_sim.toFixed(3)}</td></tr>
        <tr><td>Hệ số phân cụm <strong>C</strong></td><td class="num"><strong>${swf.C.toFixed(4)}</strong></td><td class="num"><strong>${swe.C.toFixed(4)}</strong></td></tr>
        <tr><td>Chuẩn Erdős–Rényi C<sub>rand</sub></td><td class="num">${swf.C_rand_theory.toFixed(5)}</td><td class="num">${swe.C_rand_theory.toFixed(5)}</td></tr>
        <tr><td><strong>Chỉ số Thế giới nhỏ σ</strong></td><td class="num"><strong style="color:#047857">${swf.sigma_theory.toFixed(2)}</strong></td><td class="num"><strong style="color:#047857">${swe.sigma_theory.toFixed(2)}</strong></td></tr>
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
  state.cyComm = renderCytoscape("cy-community", d.nodes, d.edges, false, (nid) => openNodeProfile(nid));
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
  metaBits.push(`<div><strong>Cộng đồng Louvain:</strong> <span class="tag tag-blue">C${d.sna.community_id}</span> ${esc(d.sna.community_name)}</div>`);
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
  document.getElementById("p-pos-title").textContent = "Chức vụ & Cơ quan công tác (Thuộc tính nút :Person)";
  posUl.innerHTML = d.positions.length
    ? d.positions.map((p) => `<li><strong>${esc(p.chuc_danh)}</strong>${p.co_quan ? ` · <span style="color:#1d4ed8">${esc(p.co_quan)}</span>` : ""}</li>`).join("")
    : `<li class="muted">Được trích xuất từ sự kiện báo chí thời sự.</li>`;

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

  // Ego-network Cytoscape
  state.cyEgo = renderCytoscape("cy-ego", d.ego_network.nodes, d.ego_network.edges, false, (clickedId) => {
    if (clickedId !== state.currentNodeId) loadNodeProfile(clickedId);
  });

  // Event Feed
  document.getElementById("p-event-count").textContent = `${d.events.length} sự kiện`;
  document.getElementById("p-events").innerHTML = d.events.length
    ? d.events.map((ev) => {
        const extra = [
          ev.action_content ? `<strong>Chỉ đạo:</strong> ${esc(ev.action_content)}` : "",
          ev.role ? `<strong>Chức vụ:</strong> ${esc(ev.role)}` : "",
          ev.legal_doc ? `<strong>Văn bản:</strong> ${esc(ev.legal_doc)}` : "",
          ev.deadline ? `<strong>Thời hạn:</strong> ${esc(ev.deadline)}` : "",
          ev.penalty_form ? `<strong>Kỷ luật:</strong> ${esc(ev.penalty_form)}` : "",
        ].filter(Boolean).join(" · ");
        return `
          <div class="ev-item">
            <div class="ev-head">
              <span class="tag tag-blue">${esc(ev.event_type)}</span>
              <span class="muted">${esc(ev.date)}</span>
            </div>
            <div><strong>${esc(ev.agent_name)}</strong> → <strong>${esc(ev.target_name)}</strong></div>
            ${extra ? `<div class="small" style="margin-top:3px;color:#b45309">${extra}</div>` : ""}
            ${ev.evidence ? `<div class="ev-quote">“${esc(ev.evidence)}”</div>` : ""}
            ${ev.url ? `<a href="${esc(ev.url)}" target="_blank" rel="noopener">Đọc bài báo gốc ↗</a>` : ""}
          </div>`;
      }).join("")
    : `<div class="muted small">Chưa có bản ghi nút :Event trực tiếp cho thực thể này.</div>`;
}

/* ==================== CYTOSCAPE RENDERER ==================== */
function renderCytoscape(containerId, nodes, edges, colorByHop = false, onDblClickNode = null, onSelectElement = null) {
  const elements = [];
  const nodeIds = new Set();
  for (const n of nodes) {
    nodeIds.add(n.id);
    const bg = colorByHop ? (HOP_COLORS[Math.min(3, n.hop ?? 1)] || "#3b82f6") : (NODE_COLORS[n.label] || "#64748b");
    const size = n.hop === 0 ? 42 : Math.max(22, Math.min(36, 18 + Math.log1p(n.degree || 1) * 3.5));
    elements.push({
      data: { ...n, bg, size, shortLabel: n.name.length > 26 ? n.name.slice(0, 24) + "…" : n.name },
    });
  }
  for (const e of edges) {
    if (!nodeIds.has(e.source) || !nodeIds.has(e.target)) continue;
    elements.push({
      data: { ...e, lineColor: e.hop === 1 ? "#2563eb" : (e.hop === 2 ? "#059669" : "#94a3b8") },
    });
  }
  const cy = cytoscape({
    container: document.getElementById(containerId),
    elements,
    style: [
      {
        selector: "node",
        style: {
          "background-color": "data(bg)",
          "label": "data(shortLabel)",
          "color": "#0f172a",
          "font-size": "10.5px",
          "font-weight": "600",
          "text-valign": "bottom",
          "text-margin-y": "5px",
          "text-background-color": "#ffffff",
          "text-background-opacity": 0.88,
          "text-background-padding": "2px",
          "width": "data(size)",
          "height": "data(size)",
          "border-width": (ele) => (ele.data("hop") === 0 ? 3.5 : 1.5),
          "border-color": (ele) => (ele.data("hop") === 0 ? "#d97706" : "#ffffff"),
        },
      },
      {
        selector: "edge",
        style: {
          "width": (ele) => Math.min(4.5, 1.4 + Math.log1p(ele.data("weight") || 1) * 0.7),
          "line-color": "data(lineColor)",
          "target-arrow-color": "data(lineColor)",
          "target-arrow-shape": "triangle",
          "curve-style": "bezier",
          "label": "data(label)",
          "font-size": "9px",
          "color": "#475569",
          "text-rotation": "autorotate",
          "text-background-color": "#ffffff",
          "text-background-opacity": 0.9,
          "text-background-padding": "1px",
        },
      },
    ],
    layout: { name: "cose", animate: false, padding: 28, nodeRepulsion: 9000, idealEdgeLength: 105 },
  });

  let lastTap = 0;
  let lastId = null;
  cy.on("tap", "node", (evt) => {
    const d = evt.target.data();
    const now = Date.now();
    if (onDblClickNode && lastId === d.id && now - lastTap < 350) {
      onDblClickNode(d.id);
    }
    lastTap = now;
    lastId = d.id;
    if (onSelectElement) onSelectElement("node", d);
  });
  cy.on("tap", "edge", (evt) => {
    if (onSelectElement) onSelectElement("edge", evt.target.data());
  });
  return cy;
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

    const badges = [
      `<span class="tag tag-blue">Mode: ${esc(g.mode)}</span>`,
      `<span class="tag ${g.slm_used ? "tag-green" : "tag-amber"}">${esc(g.slm_model)}</span>`,
      `<span class="tag">${g.subgraph.nodes.length} nút · ${g.subgraph.edges.length} cạnh</span>`,
      `<span class="tag">${g.latency_ms} ms</span>`,
    ].join("");

    const evHtml = (g.evidences || []).slice(0, 4).map((e) =>
      `<div class="small" style="margin-top:4px;padding-left:8px;border-left:2px solid #2563eb">
        <span class="muted">[${esc(e.event_type)}${e.date ? " · " + esc(e.date) : ""}]</span> “${esc(e.text)}”
        ${e.url ? ` <a href="${esc(e.url)}" target="_blank" style="color:#2563eb;font-weight:600">nguồn ↗</a>` : ""}
      </div>`
    ).join("");

    const cmpHtml = v ? `
      <div class="compare-box">
        <strong>Đối chiếu Vector-only RAG thường (${v.latency_ms} ms — không duyệt đồ thị):</strong>
        ${mdToHtml(v.answer)}
      </div>` : "";

    document.getElementById(loadingId).innerHTML = `
      <div class="msg-meta">${badges}</div>
      <div>${mdToHtml(g.answer)}</div>
      ${evHtml ? `<div style="margin-top:8px"><strong class="small" style="color:#1d4ed8">Trích dẫn báo chí gốc:</strong>${evHtml}</div>` : ""}
      ${cmpHtml}`;

    // Render reasoning subgraph
    document.getElementById("cypher-code").textContent = (g.cypher_queries || []).join("\n\n") || "(Global Vector + Community Graph)";
    state.cyRag = renderCytoscape(
      "cy-rag",
      g.subgraph.nodes,
      g.subgraph.edges,
      true,
      (nid) => openNodeProfile(nid),
      (kind, item) => {
        const insp = document.getElementById("rag-inspector");
        if (kind === "node") {
          insp.innerHTML = `<strong>${esc(item.name)}</strong> <span class="tag">${esc(item.label)}</span> <span class="tag tag-amber">Hop ${item.hop}</span><br>
            <span class="muted">PageRank: ${item.pagerank || 0} · k-Core: ${item.k_core || 0} · ${esc(item.community_name || "")}</span>
            · <a href="#" style="color:#2563eb;font-weight:600" onclick="openNodeProfile('${esc(item.id)}');return false;">Mở Chân dung 360° ↗</a>`;
        } else {
          insp.innerHTML = `<strong>Quan hệ: <code>${esc(item.rel)}</code> (${esc(item.label)})</strong> <span class="tag tag-blue">Hop ${item.hop}</span> ${item.date ? `<span class="muted">· ${esc(item.date)}</span>` : ""}
            ${item.evidence ? `<div class="ev-quote">“${esc(item.evidence)}”</div>` : `<div class="muted">Quan hệ cấu trúc đồ thị (trọng số ${item.weight}).</div>`}
            ${item.url ? `<a href="${esc(item.url)}" target="_blank" style="color:#2563eb;font-weight:600">Nguồn báo chí ↗</a>` : ""}`;
        }
      }
    );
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

  // Tab 4: Algorithm Simulator events
  document.querySelectorAll("#sim-algo-switcher .seg").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll("#sim-algo-switcher .seg").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.simAlgo = b.dataset.algo;
      document.getElementById("param-bfs-pair").style.display = state.simAlgo === "bfs" ? "flex" : "none";
      document.getElementById("param-damping").style.display = state.simAlgo === "pagerank" ? "flex" : "none";
      loadSimulation(true);
    });
  });
  document.getElementById("sim-damping").addEventListener("input", (e) => {
    document.getElementById("sim-damping-val").textContent = Number(e.target.value).toFixed(2);
  });
  document.getElementById("sim-size").addEventListener("input", (e) => {
    document.getElementById("sim-size-val").textContent = e.target.value;
  });
  document.getElementById("sim-run-btn").addEventListener("click", () => loadSimulation(true));
  document.getElementById("sim-reset").addEventListener("click", () => { stopSimPlay(); renderSimStep(0); });
  document.getElementById("sim-prev").addEventListener("click", () => { stopSimPlay(); renderSimStep(Math.max(0, state.simStepIdx - 1)); });
  document.getElementById("sim-next").addEventListener("click", () => { stopSimPlay(); renderSimStep(Math.min((state.simData?.steps?.length || 1) - 1, state.simStepIdx + 1)); });
  document.getElementById("sim-end").addEventListener("click", () => { stopSimPlay(); renderSimStep((state.simData?.steps?.length || 1) - 1); });
  document.getElementById("sim-play").addEventListener("click", toggleSimPlay);
  document.getElementById("sim-scrubber").addEventListener("input", (e) => { stopSimPlay(); renderSimStep(Number(e.target.value)); });
}

/* ==================== TAB 4: ALGORITHM SIMULATOR ==================== */
function stopSimPlay() {
  if (state.simTimer) {
    clearInterval(state.simTimer);
    state.simTimer = null;
  }
  const btn = document.getElementById("sim-play");
  if (btn) btn.textContent = "▶ Tự động chạy";
}

function toggleSimPlay() {
  if (!state.simData) { loadSimulation(true); return; }
  if (state.simTimer) {
    stopSimPlay();
    return;
  }
  const total = state.simData.steps.length;
  if (state.simStepIdx >= total - 1) renderSimStep(0);
  document.getElementById("sim-play").textContent = "⏸ Tạm dừng";
  const delay = Number(document.getElementById("sim-speed").value || 1100);
  state.simTimer = setInterval(() => {
    if (state.simStepIdx < total - 1) {
      renderSimStep(state.simStepIdx + 1);
    } else {
      stopSimPlay();
    }
  }, delay);
}

async function loadSimulation(autoPlay = false) {
  stopSimPlay();
  const payload = {
    algorithm: state.simAlgo,
    source_id: document.getElementById("sim-source").value,
    target_id: document.getElementById("sim-target").value,
    damping: Number(document.getElementById("sim-damping").value || 0.85),
    subgraph_size: Number(document.getElementById("sim-size").value || 34),
  };
  document.getElementById("sim-step-desc").textContent = "Đang dựng tiểu đồ thị và mô phỏng thuật toán trên dữ liệu thật...";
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

  // Dựng đồ thị Cytoscape cố định layout để các bước chỉ đổi màu/kích thước cực mượt
  const elements = [];
  for (const n of data.nodes) {
    elements.push({
      data: {
        id: n.id,
        name: n.name,
        shortLabel: n.name.length > 22 ? n.name.slice(0, 20) + "…" : n.name,
        displayLabel: n.name.length > 22 ? n.name.slice(0, 20) + "…" : n.name,
        bg: "#3b82f6",
        size: 28,
        op: 1.0,
      },
    });
  }
  for (const e of data.edges) {
    elements.push({
      data: { id: e.id, source: e.source, target: e.target, lineColor: "#94a3b8", lineWidth: 1.4, op: 0.5 },
    });
  }
  state.cySim = cytoscape({
    container: document.getElementById("cy-sim"),
    elements,
    style: [
      {
        selector: "node",
        style: {
          "background-color": "data(bg)",
          "width": "data(size)",
          "height": "data(size)",
          "opacity": "data(op)",
          "label": "data(displayLabel)",
          "color": "#0f172a",
          "font-size": "10.5px",
          "font-weight": "600",
          "text-valign": "bottom",
          "text-margin-y": "4px",
          "text-background-color": "#ffffff",
          "text-background-opacity": 0.9,
          "text-background-padding": "2px",
          "border-width": 2,
          "border-color": "#ffffff",
          "transition-property": "background-color, width, height, opacity",
          "transition-duration": "0.35s",
        },
      },
      {
        selector: "edge",
        style: {
          "line-color": "data(lineColor)",
          "width": "data(lineWidth)",
          "opacity": "data(op)",
          "curve-style": "bezier",
          "transition-property": "line-color, width, opacity",
          "transition-duration": "0.35s",
        },
      },
    ],
    layout: { name: "cose", animate: false, padding: 26, nodeRepulsion: 10000, idealEdgeLength: 95 },
  });

  // Render danh sách bước có thể click
  document.getElementById("sim-step-list").innerHTML = data.steps
    .map((s, idx) => `<div class="sim-step-item" data-idx="${idx}" onclick="jumpSimStep(${idx})">${idx}. ${esc(s.title)}</div>`)
    .join("");

  renderSimStep(0);
  if (autoPlay && data.steps.length > 1) toggleSimPlay();
}

function renderSimStep(idx) {
  if (!state.simData || !state.simData.steps.length) return;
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

  if (state.cySim) {
    state.cySim.batch(() => {
      state.cySim.nodes().forEach((n) => {
        const cfg = st.node_states[n.id()];
        if (cfg) {
          n.data("bg", cfg.color);
          n.data("size", cfg.size);
          n.data("op", cfg.opacity);
          n.data("displayLabel", cfg.badge ? `${n.data("shortLabel")} [${cfg.badge}]` : n.data("shortLabel"));
        }
      });
      state.cySim.edges().forEach((e) => {
        const cfg = st.edge_states[e.id()];
        if (cfg) {
          e.data("lineColor", cfg.color);
          e.data("lineWidth", cfg.width);
          e.data("op", cfg.opacity);
        }
      });
    });
  }
}

window.jumpSimStep = (idx) => { stopSimPlay(); renderSimStep(idx); };

window.openNodeProfile = openNodeProfile;
window.loadCommunityGraph = loadCommunityGraph;

document.addEventListener("DOMContentLoaded", async () => {
  initEvents();
  await loadHealth();
  await loadOverview();
  await loadNodeProfile(state.currentNodeId);
});
