"use strict";

const state = {
  templates: [],
  roles: new Set(),
  formats: new Set(),
};

const els = {};
const selectIds = ["query", "role", "format"];

function $ (id) {
  return document.getElementById(id);
}

function init() {
  selectIds.forEach((id) => { els[id] = $(id); });
  els.detail = $("detail");
  els.detailClose = $("detail-close");
  els.detailTitle = $("detail-title");
  els.detailSummary = $("detail-summary");
  els.detailPoster = $("detail-poster");
  els.detailPreview = $("detail-preview");
  els.detailFacts = $("detail-facts");
  els.detailControls = $("detail-controls");
  els.detailProject = $("detail-project");
  els.detailTemplate = $("detail-template");
  els.detailInfo = $("detail-info");
  els.grid = $("grid");
  els.empty = $("empty");
  els.status = $("status");
  els.count = $("count");

  els.reset = $("reset");

  fetchCatalog();
  bind();
}

async function fetchCatalog() {
  try {
    const res = await fetch("/api/catalog");
    if (!res.ok) throw new Error(`catalog ${res.status}`);
    const data = await res.json();
    state.templates = Array.isArray(data.templates) ? data.templates : [];
  } catch (err) {
    els.status.textContent = "Could not reach the local catalog. Start `showrig kit-gallery`.";
    return;
  }
  state.templates.forEach((t) => {
    if (t.role) state.roles.add(t.role);
    if (t.format) state.formats.add(t.format);
  });
  populateFilters();
  render();
  els.status.textContent = `${state.templates.length} template${
    state.templates.length === 1 ? "" : "s"
  } in the kit`;
}

function populateFilters() {
  [...state.roles].sort().forEach((role) => {
    const o = document.createElement("option");
    o.value = role;
    o.textContent = role;
    els.role.appendChild(o);
  });
  [...state.formats].sort().forEach((fmt) => {
    const o = document.createElement("option");
    o.value = fmt;
    o.textContent = fmt;
    els.format.appendChild(o);
  });
}

function render() {
  const q = (els.query.value || "").trim().toLowerCase();
  const role = els.role.value;
  const fmt = els.format.value;

  const matches = state.templates.filter((t) => {
    if (role && t.role !== role) return false;
    if (fmt && t.format !== fmt) return false;
    if (q) {
      const hay = `${t.id} ${t.family} ${t.role} ${t.format} ${t.width}x${t.height}`.toLowerCase();
      return hay.includes(q);
    }
    return true;
  });

  els.grid.textContent = "";
  els.empty.hidden = true;
  els.count.textContent = matches.length === state.templates.length
    ? ""
    : `— ${matches.length} of ${state.templates.length} shown`;

  if (matches.length === 0) {
    els.empty.hidden = false;
    return;
  }

  matches.forEach((t) => {
    const card = document.createElement("article");
    card.className = "card";

    const ratio = t.width && t.height ? t.width / t.height : 16 / 9;
    const mediaRatio = ratio > 1.2 ? "ratio-wide" : ratio < 0.8 ? "ratio-tall" : "ratio-square";

    let posterHtml = "";
    if (t.poster) posterHtml = `<img class="detail-poster" src="/api/template/${encodeURIComponent(t.id)}/poster" alt="Preview frame">`;

    card.innerHTML = `
      <div class="card-media ${mediaRatio}">${posterHtml}</div>
      <div class="card-body">
        <div class="card-tags">
          <span class="tag">${escapeHtml(t.family)}</span>
          <span class="tag">${escapeHtml(t.role)}</span>
          <span class="tag">${escapeHtml(t.format)}</span>
        </div>
        <h3>${escapeHtml(t.id)}</h3>
        <p>${escapeHtml(String((t.meta && t.meta.name) || t.id))}</p>
        <div class="card-actions">
          <button type="button" class="detail-button" data-id="${escapeAttribute(t.id)}">Inspect</button>
          <a href="/api/template/${encodeURIComponent(t.id)}/template" class="button-link secondary">Download template</a>
        </div>
      </div>
    `;
    card.querySelector(".detail-button").addEventListener("click", () => openDetail(t));
    els.grid.appendChild(card);
  });
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c] || c));
}

function escapeAttribute(s) {
  return String(s).replace(/"/g, "&quot;");
}

function openDetail(t) {
  els.detailTitle.textContent = t.id;
  els.detailSummary.textContent = String((t.meta && t.meta.name) || t.id);

  els.detailPoster.hidden = true;
  els.detailPreview.hidden = true;

  if (t.poster) {
    els.detailPoster.src = `/api/template/${encodeURIComponent(t.id)}/poster`;
    els.detailPoster.hidden = false;
    els.detailPoster.alt = `Preview frame for ${t.id}`;
  } else {
    els.detailPoster.src = "";
    els.detailPoster.alt = "";
  }

  if (t.preview) {
    els.detailPreview.src = `/api/template/${encodeURIComponent(t.id)}/preview`;
    els.detailPreview.hidden = false;
  } else {
    els.detailPreview.src = "";
  }

  facts(t);
  controls(t);

  els.detailProject.href = t.project ? `/api/template/${encodeURIComponent(t.id)}/project` : "#";
  els.detailProject.hidden = !t.project;
  els.detailTemplate.href = `/api/template/${encodeURIComponent(t.id)}/template`;
  els.detailInfo.textContent = JSON.stringify(t, null, 2);

  els.detail.showModal();
}

function facts(t) {
  els.detailFacts.innerHTML = "";
  const rows = [
    ["Family", t.family],
    ["Role", t.role],
    ["Format", t.format],
    ["Size", `${t.width}x${t.height}`],
    ["Template", t.template || "—"],
    ["Project", t.project || "—"],
  ];
  rows.forEach(([label, value]) => {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value;
    els.detailFacts.appendChild(dt);
    els.detailFacts.appendChild(dd);
  });
}

function controls(t) {
  els.detailControls.innerHTML = "";
  const meta = t.meta || {};
  const info = (t.templateInfo || {}).controls || [];
  const controlNames = new Set(info.map((c) => c.name).filter(Boolean));
  const metaControls = (meta.controls || []).filter((c) => c.name && !controlNames.has(c.name));
  [...controlNames, ...metaControls.map((c) => c.name)].forEach((name) => {
    const li = document.createElement("li");
    const found = [...info, ...meta.controls || []].find((c) => c.name === name);
    li.textContent = name + (found && found.type ? ` · ${found.type}` : "");
    els.detailControls.appendChild(li);
  });
}

function bind() {
  selectIds.forEach((id) => els[id].addEventListener("input", render));
  els.reset.addEventListener("click", () => {
    els.query.value = "";
    els.role.value = "";
    els.format.value = "";
    render();
  });
  els.detailClose.addEventListener("click", () => els.detail.close());
  els.detail.addEventListener("click", (ev) => {
    if (ev.target === els.detail) els.detail.close();
  });
}

document.addEventListener("DOMContentLoaded", init);
