from __future__ import annotations

import html as html_lib
import math
import re
from collections import Counter
from typing import Iterable

from .models import AnalysisResult, BranchComparison, Commit, ContributorStats, FileDelta, FileHotspot


RISK_COLORS = {"Low": "#34d399", "Medium": "#fbbf24", "High": "#fb7185"}

CATEGORY_COLORS = {
    "Feature": "#38bdf8",
    "Bug Fix": "#fb7185",
    "Refactor": "#a78bfa",
    "Documentation": "#5eead4",
    "Test": "#facc15",
    "Configuration": "#fb923c",
    "Security": "#f472b6",
    "Performance": "#2dd4bf",
    "Build Artifacts": "#94a3b8",
    "Merge": "#818cf8",
    "Revert": "#f87171",
    "Other": "#64748b",
}

CSS = r"""
:root {
  color-scheme: dark;
  --bg: #060a12;
  --bg-2: #08101c;
  --panel: rgba(13, 20, 36, 0.92);
  --panel-solid: #0d1424;
  --panel-2: #111b2e;
  --text: #e9effc;
  --muted: #8fa3c4;
  --faint: #64748b;
  --border: #20304a;
  --border-strong: #2d4262;
  --accent: #5eead4;
  --accent-2: #7dd3fc;
  --accent-3: #c4b5fd;
  --ok: #34d399;
  --warn: #fbbf24;
  --danger: #fb7185;
  --shadow: 0 24px 60px rgba(0, 0, 0, 0.34);
  --radius: 18px;
  --mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
  --sans: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}
[data-theme="light"] {
  color-scheme: light;
  --bg: #eef3f9;
  --bg-2: #e6edf6;
  --panel: rgba(255, 255, 255, 0.92);
  --panel-solid: #ffffff;
  --panel-2: #f5f8fc;
  --text: #0f1b2d;
  --muted: #526789;
  --faint: #7185a5;
  --border: #d7e1ee;
  --border-strong: #bccbdd;
  --accent: #0f766e;
  --accent-2: #0369a1;
  --accent-3: #6d28d9;
  --ok: #047857;
  --warn: #b45309;
  --danger: #be123c;
  --shadow: 0 20px 50px rgba(15, 27, 45, 0.10);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; scroll-padding-top: 150px; }
body {
  margin: 0;
  color: var(--text);
  background:
    radial-gradient(circle at 12% -8%, rgba(94, 234, 212, 0.14), transparent 30%),
    radial-gradient(circle at 88% 2%, rgba(125, 211, 252, 0.12), transparent 32%),
    radial-gradient(circle at 50% 110%, rgba(196, 181, 253, 0.08), transparent 40%),
    linear-gradient(160deg, var(--bg), var(--bg-2) 55%, var(--bg));
  font-family: var(--sans);
  line-height: 1.55;
  min-height: 100vh;
}
a { color: var(--accent-2); text-decoration: none; }
a:hover { text-decoration: underline; }
code, .mono { font-family: var(--mono); font-size: 0.9em; }
code { background: rgba(125, 211, 252, 0.08); border: 1px solid var(--border); border-radius: 6px; padding: 1px 6px; }
h1, h2, h3, h4 { letter-spacing: -0.02em; line-height: 1.2; margin: 0; }
h1 { font-size: clamp(1.9rem, 3.4vw, 3.1rem); }
h2 { font-size: clamp(1.2rem, 2vw, 1.55rem); }
h3 { font-size: 1rem; }
p { margin: 0; }
ul { margin: 0; padding-left: 18px; }
li { margin: 0 0 7px; }
.mono { font-family: var(--mono); }
.muted { color: var(--muted); }
.faint { color: var(--faint); }
.small { font-size: 0.8rem; }
.tiny { font-size: 0.72rem; }
.nowrap { white-space: nowrap; }
.wrap { overflow-wrap: anywhere; }
.hidden { display: none !important; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }

.masthead {
  position: sticky;
  top: 0;
  z-index: 40;
  backdrop-filter: blur(18px);
  background: rgba(6, 10, 18, 0.82);
  border-bottom: 1px solid var(--border);
}
[data-theme="light"] .masthead { background: rgba(255, 255, 255, 0.86); }
.brandbar {
  max-width: 1280px;
  margin: 0 auto;
  padding: 12px 20px 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}
.brand { display: flex; align-items: center; gap: 12px; min-width: 0; }
.brand-mark {
  width: 38px; height: 38px; border-radius: 12px; flex: 0 0 auto;
  display: grid; place-items: center;
  background: linear-gradient(145deg, rgba(94, 234, 212, 0.24), rgba(125, 211, 252, 0.12));
  border: 1px solid rgba(94, 234, 212, 0.36);
  color: var(--accent);
  font-weight: 800;
  letter-spacing: -0.08em;
}
.brand-title { font-weight: 800; letter-spacing: -0.03em; font-size: 1.02rem; }
.brand-sub { color: var(--muted); font-size: 0.76rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.actions { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
.btn {
  appearance: none; border: 1px solid var(--border-strong); background: var(--panel-2);
  color: var(--text); border-radius: 10px; padding: 7px 11px; font: inherit; font-size: 0.8rem;
  cursor: pointer; display: inline-flex; align-items: center; gap: 6px; white-space: nowrap;
}
.btn:hover { border-color: var(--accent); }
.btn:focus-visible, .sort:focus-visible, input:focus-visible, select:focus-visible, summary:focus-visible, a:focus-visible {
  outline: 2px solid var(--accent); outline-offset: 2px;
}
.btn-primary { background: linear-gradient(135deg, rgba(94, 234, 212, 0.18), rgba(125, 211, 252, 0.14)); border-color: rgba(94, 234, 212, 0.5); }
.topnav {
  max-width: 1280px; margin: 0 auto; padding: 0 14px 9px;
  display: flex; gap: 2px; overflow-x: auto; scrollbar-width: thin;
}
.topnav a {
  color: var(--muted); font-size: 0.78rem; font-weight: 600; padding: 7px 10px; border-radius: 8px; white-space: nowrap;
}
.topnav a:hover, .topnav a.active { color: var(--text); background: rgba(125, 211, 252, 0.10); text-decoration: none; }

.container { max-width: 1280px; margin: 0 auto; padding: 24px 20px 70px; }
.hero {
  display: grid; gap: 18px; padding: 26px; border-radius: 24px;
  border: 1px solid var(--border);
  background: linear-gradient(135deg, rgba(94, 234, 212, 0.09), rgba(125, 211, 252, 0.05) 40%, rgba(196, 181, 253, 0.07));
  box-shadow: var(--shadow);
}
.hero-top { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 18px; }
.hero-kicker { color: var(--accent); text-transform: uppercase; letter-spacing: 0.14em; font-size: 0.7rem; font-weight: 800; margin-bottom: 8px; }
.hero-sub { color: var(--muted); max-width: 78ch; margin-top: 9px; }
.pill-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.pill {
  display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 999px;
  border: 1px solid var(--border-strong); background: rgba(125, 211, 252, 0.06);
  color: var(--muted); font-size: 0.74rem; white-space: nowrap;
}
.pill strong { color: var(--text); font-weight: 650; }
.grid-kpi { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
.kpi {
  border: 1px solid var(--border); border-radius: 14px; padding: 13px 14px;
  background: rgba(13, 20, 36, 0.62);
}
[data-theme="light"] .kpi { background: rgba(255, 255, 255, 0.66); }
.kpi-label { color: var(--muted); font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.1em; font-weight: 700; }
.kpi-value { font-size: 1.55rem; font-weight: 800; letter-spacing: -0.04em; margin-top: 4px; }
.kpi-sub { color: var(--faint); font-size: 0.72rem; margin-top: 2px; }
.kpi.risk-low { border-color: rgba(52, 211, 153, 0.36); }
.kpi.risk-medium { border-color: rgba(251, 191, 36, 0.38); }
.kpi.risk-high { border-color: rgba(251, 113, 133, 0.42); }

.section { margin-top: 26px; }
.section-head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 10px; margin-bottom: 12px; }
.section-note { color: var(--muted); font-size: 0.84rem; max-width: 95ch; margin-top: 4px; }
.tag {
  display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px;
  font-size: 0.65rem; font-weight: 800; letter-spacing: 0.1em; text-transform: uppercase;
}
.tag-fact { color: var(--accent-2); background: rgba(125, 211, 252, 0.10); border: 1px solid rgba(125, 211, 252, 0.24); }
.tag-detected { color: var(--accent-3); background: rgba(196, 181, 253, 0.10); border: 1px solid rgba(196, 181, 253, 0.24); }
.tag-heuristic { color: var(--warn); background: rgba(251, 191, 36, 0.10); border: 1px solid rgba(251, 191, 36, 0.24); }
.tag-impact { color: var(--danger); background: rgba(251, 113, 133, 0.10); border: 1px solid rgba(251, 113, 133, 0.24); }

.card {
  background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 18px; box-shadow: var(--shadow);
}
.card + .card { margin-top: 12px; }
.card-title { font-size: 0.82rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.1em; font-weight: 750; margin-bottom: 10px; }
.two-col { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(300px, 0.55fr); gap: 14px; }
.stack { display: grid; gap: 12px; }
.split { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.summary-text { color: #dbe7fb; line-height: 1.8; font-size: 0.96rem; }
[data-theme="light"] .summary-text { color: #1c2d46; }
.callout {
  border-left: 3px solid var(--accent); padding: 10px 0 10px 13px; color: var(--muted); font-size: 0.86rem;
}
.caveat { color: var(--muted); font-size: 0.78rem; margin-top: 10px; }

.stat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 9px; }
.stat-row { display: flex; justify-content: space-between; gap: 12px; border-bottom: 1px solid var(--border); padding: 8px 0; font-size: 0.86rem; }
.stat-row:last-child { border-bottom: 0; }
.stat-row span:first-child { color: var(--muted); }
.stat-row span:last-child { text-align: right; font-weight: 600; }

.chart-wrap { overflow-x: auto; }
.chart { width: 100%; min-width: 620px; height: auto; display: block; }
.chart text { fill: var(--muted); font-family: var(--sans); font-size: 10px; }
.chart .grid-line { stroke: var(--border); stroke-width: 1; }
.chart .bar { fill: url(#barGradient); }
.chart .bar:hover { opacity: 0.82; }
.chart .line-add { fill: none; stroke: var(--accent); stroke-width: 2.4; }
.chart .line-del { fill: none; stroke: var(--danger); stroke-width: 2.4; }
.chart .dot-add { fill: var(--accent); }
.chart .dot-del { fill: var(--danger); }
.legend { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 8px; font-size: 0.76rem; color: var(--muted); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }

.donut-wrap { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: 16px; align-items: center; }
.donut { width: 180px; height: 180px; }
.donut text { font-family: var(--sans); }
.donut .donut-total { fill: var(--text); font-size: 22px; font-weight: 800; text-anchor: middle; }
.donut .donut-label { fill: var(--muted); font-size: 9px; text-anchor: middle; text-transform: uppercase; letter-spacing: 0.1em; }
.donut-legend { display: grid; gap: 7px; }
.legend-row { display: grid; grid-template-columns: 10px minmax(0, 1fr) auto; gap: 8px; align-items: center; font-size: 0.8rem; }
.legend-row i { width: 10px; height: 10px; border-radius: 3px; }
.legend-row span:last-child { color: var(--muted); font-variant-numeric: tabular-nums; }

.bars { display: grid; gap: 10px; }
.bar-row { display: grid; gap: 4px; }
.bar-label { display: flex; justify-content: space-between; gap: 10px; font-size: 0.78rem; color: var(--muted); }
.bar-track { height: 8px; border-radius: 999px; background: rgba(125, 211, 252, 0.10); overflow: hidden; }
.bar-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--accent), var(--accent-2)); }
.bar-fill.warn { background: linear-gradient(90deg, var(--warn), var(--danger)); }

.badge {
  display: inline-flex; align-items: center; gap: 5px; border-radius: 999px; padding: 3px 8px;
  font-size: 0.68rem; font-weight: 750; letter-spacing: 0.02em; white-space: nowrap;
  border: 1px solid var(--border-strong); background: rgba(125, 211, 252, 0.08); color: var(--text);
}
.badge-cat { border-color: color-mix(in srgb, var(--cat-color) 55%, transparent); background: color-mix(in srgb, var(--cat-color) 14%, transparent); color: var(--cat-color); }
.badge-ok { color: var(--ok); border-color: rgba(52, 211, 153, 0.4); background: rgba(52, 211, 153, 0.08); }
.badge-warn { color: var(--warn); border-color: rgba(251, 191, 36, 0.4); background: rgba(251, 191, 36, 0.08); }
.badge-danger { color: var(--danger); border-color: rgba(251, 113, 133, 0.4); background: rgba(251, 113, 133, 0.08); }
.badge-muted { color: var(--muted); }
.confidence { font-size: 0.68rem; color: var(--muted); font-weight: 600; margin-left: 5px; }

.domain-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }
.domain-card { border: 1px solid var(--border); border-radius: 14px; padding: 14px; background: rgba(13, 20, 36, 0.5); }
[data-theme="light"] .domain-card { background: rgba(245, 248, 252, 0.8); }
.domain-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
.domain-name { font-weight: 750; }
.evidence { color: var(--muted); font-size: 0.78rem; line-height: 1.5; overflow-wrap: anywhere; }

.risk-panel { display: grid; grid-template-columns: 190px minmax(0, 1fr); gap: 18px; align-items: start; }
.risk-score { border-radius: 16px; border: 1px solid color-mix(in srgb, var(--risk) 45%, var(--border)); background: color-mix(in srgb, var(--risk) 10%, transparent); padding: 18px; text-align: center; }
.risk-score .level { font-size: 2rem; font-weight: 850; color: var(--risk); letter-spacing: -0.04em; }
.risk-score .label { color: var(--muted); text-transform: uppercase; letter-spacing: 0.1em; font-size: 0.68rem; font-weight: 750; }
.risk-score .conf { color: var(--muted); font-size: 0.75rem; margin-top: 6px; }
.risk-reasons { display: grid; gap: 8px; }
.risk-reason { border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; color: var(--muted); font-size: 0.84rem; background: rgba(125, 211, 252, 0.03); }
.formula { margin-top: 12px; color: var(--faint); font-size: 0.76rem; line-height: 1.6; }

.table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 14px; }
table { width: 100%; border-collapse: collapse; min-width: 620px; }
th, td { padding: 9px 11px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--border); font-size: 0.82rem; }
th { color: var(--muted); font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.09em; font-weight: 750; background: rgba(125, 211, 252, 0.035); white-space: nowrap; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr:hover td { background: rgba(125, 211, 252, 0.035); }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.share-track { width: 92px; height: 6px; border-radius: 999px; background: rgba(125, 211, 252, 0.12); overflow: hidden; display: inline-block; vertical-align: middle; margin-right: 7px; }
.share-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--accent), var(--accent-2)); }
.delta-add { color: var(--ok); }
.delta-del { color: var(--danger); }
.sort { appearance: none; border: 0; background: transparent; color: inherit; font: inherit; font-size: inherit; text-transform: inherit; letter-spacing: inherit; padding: 0; cursor: pointer; }
.sort:hover { color: var(--text); }
.sort::after { content: "↕"; opacity: 0.4; margin-left: 4px; font-size: 0.8em; }
.sort[data-direction="asc"]::after { content: "↑"; opacity: 0.9; }
.sort[data-direction="desc"]::after { content: "↓"; opacity: 0.9; }

.filters { display: flex; flex-wrap: wrap; align-items: end; gap: 9px; margin-bottom: 11px; }
.field { display: grid; gap: 4px; }
.field label { color: var(--muted); font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.08em; font-weight: 750; }
input[type="search"], input[type="text"], select {
  appearance: none; border: 1px solid var(--border-strong); background: var(--panel-2); color: var(--text);
  border-radius: 9px; padding: 7px 10px; font: inherit; font-size: 0.8rem; min-width: 160px;
}
select { min-width: 130px; }
.check { display: flex; align-items: center; gap: 7px; color: var(--muted); font-size: 0.8rem; padding-bottom: 7px; }
.check input { accent-color: var(--accent); }
.filter-count { color: var(--muted); font-size: 0.76rem; padding-bottom: 8px; }

details { border: 1px solid var(--border); border-radius: 12px; padding: 10px 12px; background: rgba(125, 211, 252, 0.025); }
details + details { margin-top: 8px; }
summary { cursor: pointer; color: var(--text); font-weight: 650; font-size: 0.84rem; }
summary::marker { color: var(--accent); }
.detail-files { margin-top: 10px; }
.detail-files table { min-width: 500px; }
.truncate { max-width: 56ch; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.message-cell { max-width: 52ch; overflow-wrap: anywhere; }
.hash { color: var(--accent-2); font-weight: 650; }
.commit-detail td { background: rgba(6, 10, 18, 0.38); padding: 12px 16px 16px; }
[data-theme="light"] .commit-detail td { background: rgba(238, 243, 249, 0.8); }
.detail-note { color: var(--muted); font-size: 0.76rem; margin-bottom: 8px; }
.status { font-family: var(--mono); font-size: 0.72rem; color: var(--accent); border: 1px solid var(--border); border-radius: 5px; padding: 1px 5px; }
.generated { color: var(--warn); }
.empty { border: 1px dashed var(--border-strong); border-radius: 12px; padding: 18px; color: var(--muted); font-size: 0.84rem; }

.phase-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
.phase { border: 1px solid var(--border); border-radius: 14px; padding: 13px; background: rgba(125, 211, 252, 0.025); }
.phase-label { color: var(--accent); font-size: 0.7rem; font-weight: 800; letter-spacing: 0.1em; text-transform: uppercase; }
.phase-date { color: var(--muted); font-size: 0.74rem; margin-top: 3px; }
.phase-stats { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px; margin-top: 10px; font-size: 0.76rem; }
.phase-stats span { color: var(--muted); }
.phase-stats strong { display: block; color: var(--text); font-size: 0.9rem; }

.footer { margin-top: 36px; padding-top: 18px; border-top: 1px solid var(--border); color: var(--faint); font-size: 0.75rem; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px; }

@media (max-width: 900px) {
  .two-col, .split, .risk-panel, .donut-wrap { grid-template-columns: 1fr; }
  .donut { margin: 0 auto; }
  .brand-sub { max-width: 54vw; }
}
@media (max-width: 620px) {
  .container { padding: 16px 12px 50px; }
  .hero { padding: 18px; border-radius: 18px; }
  .brandbar { padding: 10px 12px 7px; }
  .topnav { padding: 0 8px 7px; }
  .card { padding: 14px; }
  .actions .btn span { display: none; }
  .kpi-value { font-size: 1.3rem; }
  .truncate { max-width: 34ch; }
}
@media print {
  body { background: #fff; color: #111; }
  .masthead, .actions, .topnav, .filters, .btn, .sort::after { display: none !important; }
  .container { max-width: none; padding: 0; }
  .card, .hero, .kpi, .phase, .domain-card { box-shadow: none; break-inside: avoid; }
  a { color: #111; }
  .section { break-inside: avoid; }
  .table-wrap { overflow: visible; }
  table { min-width: 0; }
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  * { transition: none !important; animation: none !important; }
}
"""

JS = r"""
(function () {
  "use strict";

  const root = document.documentElement;
  const themeButton = document.getElementById("themeToggle");
  function readTheme() {
    try { return localStorage.getItem("glz-theme"); } catch (error) { return null; }
  }
  function writeTheme(value) {
    try { localStorage.setItem("glz-theme", value); } catch (error) { /* file:// or privacy mode */ }
  }
  const storedTheme = readTheme();
  if (storedTheme === "light" || storedTheme === "dark") {
    root.dataset.theme = storedTheme;
  }
  if (themeButton) {
    themeButton.addEventListener("click", function () {
      const next = root.dataset.theme === "light" ? "dark" : "light";
      root.dataset.theme = next;
      writeTheme(next);
      themeButton.setAttribute("aria-label", "Switch to " + (next === "light" ? "dark" : "light") + " theme");
    });
  }

  const printButton = document.getElementById("printReport");
  if (printButton) {
    printButton.addEventListener("click", function () { window.print(); });
  }

  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      const value = button.getAttribute("data-copy");
      if (!value) return;
      const done = function () {
        const old = button.textContent;
        button.textContent = "Copied";
        setTimeout(function () { button.textContent = old; }, 1200);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(value).then(done).catch(function () {});
      }
    });
  });

  const links = Array.from(document.querySelectorAll(".topnav a[href^='#']"));
  const sections = links.map(function (link) {
    return document.querySelector(link.getAttribute("href"));
  }).filter(Boolean);
  if ("IntersectionObserver" in window && sections.length) {
    const observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        links.forEach(function (link) {
          link.classList.toggle("active", link.getAttribute("href") === "#" + entry.target.id);
        });
      });
    }, { rootMargin: "-25% 0px -65% 0px", threshold: 0 });
    sections.forEach(function (section) { observer.observe(section); });
  }

  function normalize(value) {
    return (value || "").toLowerCase().trim();
  }

  function initCommitTable() {
    const table = document.getElementById("commitsTable");
    if (!table) return;
    const tbody = table.querySelector("tbody");
    const rows = Array.from(tbody.querySelectorAll("tr.commit-row"));
    const search = document.getElementById("commitSearch");
    const category = document.getElementById("commitCategory");
    const author = document.getElementById("commitAuthor");
    const mergesOnly = document.getElementById("commitMerges");
    const count = document.getElementById("commitCount");
    const showAll = document.getElementById("commitShowAll");
    const empty = document.getElementById("commitEmpty");
    const detailFor = function (hash) {
      return tbody.querySelector('tr.commit-detail[data-detail-for="' + hash + '"]');
    };
    const expanded = new Set();
    let showAllRows = false;

    function activeFilter() {
      return Boolean(normalize(search.value) || category.value || author.value || mergesOnly.checked);
    }

    function apply() {
      const query = normalize(search.value);
      const selectedCategory = category.value;
      const selectedAuthor = author.value;
      const mergeFilter = mergesOnly.checked;
      const filtering = activeFilter();
      let shown = 0;
      rows.forEach(function (row, index) {
        const matches = (!query || normalize(row.dataset.search).includes(query)) &&
          (!selectedCategory || row.dataset.category === selectedCategory) &&
          (!selectedAuthor || row.dataset.author === selectedAuthor) &&
          (!mergeFilter || row.dataset.merge === "true");
        const withinLimit = showAllRows || filtering || index < 100;
        const visible = matches && withinLimit;
        row.hidden = !visible;
        if (visible) shown += 1;
        const detail = detailFor(row.dataset.hash);
        if (detail) detail.hidden = !(visible && expanded.has(row.dataset.hash));
        const expand = row.querySelector(".expand-commit");
        if (expand) expand.setAttribute("aria-expanded", expanded.has(row.dataset.hash) ? "true" : "false");
      });
      if (count) count.textContent = shown + " of " + rows.length + " commits";
      if (empty) empty.hidden = shown !== 0;
      if (showAll) showAll.hidden = filtering || showAllRows || rows.length <= 100;
      return shown;
    }

    rows.forEach(function (row) {
      const expand = row.querySelector(".expand-commit");
      if (!expand) return;
      expand.addEventListener("click", function () {
        const hash = row.dataset.hash;
        if (expanded.has(hash)) expanded.delete(hash); else expanded.add(hash);
        apply();
      });
    });

    [search, category, author, mergesOnly].forEach(function (element) {
      element.addEventListener("input", apply);
      element.addEventListener("change", apply);
    });
    if (showAll) {
      showAll.addEventListener("click", function () {
        showAllRows = true;
        apply();
      });
    }
    apply();

    table.querySelectorAll("button.sort").forEach(function (button) {
      button.addEventListener("click", function () {
        const key = button.dataset.key;
        const type = button.dataset.type || "text";
        const direction = button.dataset.direction === "asc" ? "desc" : "asc";
        table.querySelectorAll("button.sort").forEach(function (other) {
          if (other !== button) other.removeAttribute("data-direction");
        });
        button.dataset.direction = direction;
        const pairs = rows.map(function (row) { return [row, detailFor(row.dataset.hash)]; });
        pairs.sort(function (left, right) {
          const a = left[0].dataset[key] || "";
          const b = right[0].dataset[key] || "";
          const result = type === "number" ? (parseFloat(a) || 0) - (parseFloat(b) || 0) : String(a).localeCompare(String(b));
          return direction === "asc" ? result : -result;
        });
        pairs.forEach(function (pair) {
          tbody.appendChild(pair[0]);
          if (pair[1]) tbody.appendChild(pair[1]);
        });
      });
    });
  }

  function initHotspotTable() {
    const table = document.getElementById("hotspotsTable");
    if (!table) return;
    const rows = Array.from(table.querySelectorAll("tbody tr.hotspot-row"));
    const search = document.getElementById("hotspotSearch");
    const area = document.getElementById("hotspotArea");
    const count = document.getElementById("hotspotCount");
    if (!rows.length) return;

    function apply() {
      const query = normalize(search ? search.value : "");
      const selectedArea = area ? area.value : "";
      let shown = 0;
      rows.forEach(function (row) {
        const visible = (!query || normalize(row.dataset.search).includes(query)) &&
          (!selectedArea || row.dataset.area === selectedArea);
        row.hidden = !visible;
        if (visible) shown += 1;
      });
      if (count) count.textContent = shown + " of " + rows.length + " files";
    }

    [search, area].forEach(function (element) {
      if (element) {
        element.addEventListener("input", apply);
        element.addEventListener("change", apply);
      }
    });
    apply();

    table.querySelectorAll("button.sort").forEach(function (button) {
      button.addEventListener("click", function () {
        const key = button.dataset.key;
        const type = button.dataset.type || "number";
        const direction = button.dataset.direction === "asc" ? "desc" : "asc";
        table.querySelectorAll("button.sort").forEach(function (other) {
          if (other !== button) other.removeAttribute("data-direction");
        });
        button.dataset.direction = direction;
        rows.sort(function (a, b) {
          const left = a.dataset[key] || "";
          const right = b.dataset[key] || "";
          const result = type === "number" ? (parseFloat(left) || 0) - (parseFloat(right) || 0) : String(left).localeCompare(String(right));
          return direction === "asc" ? result : -result;
        });
        const tbody = table.querySelector("tbody");
        rows.forEach(function (row) { tbody.appendChild(row); });
      });
    });
  }

  function initExcludedSearch() {
    const search = document.getElementById("excludedSearch");
    if (!search) return;
    const rows = Array.from(document.querySelectorAll("#excludedList li"));
    search.addEventListener("input", function () {
      const query = normalize(search.value);
      rows.forEach(function (row) {
        row.hidden = Boolean(query) && !normalize(row.textContent).includes(query);
      });
    });
  }

  initCommitTable();
  initHotspotTable();
  initExcludedSearch();
})();
"""


def generate_html_report(result: AnalysisResult) -> str:
    """Generate a polished, fully self-contained HTML dashboard."""
    body = "".join(
        [
            _masthead(
                result.repository_name or "Git repository",
                f"{result.branch or 'unknown branch'} · {result.revision_range or 'HEAD'}",
                comparison=False,
            ),
            '<main class="container">',
            _hero(result),
            _overview(result),
            _repository_stats(result),
            _activity_section(result),
            _contributors_section(result),
            _categories_section(result),
            _domains_section(result),
            _hotspots_section(result),
            _directories_section(result),
            _evolution_section(result),
            _impact_section(result),
            _commits_section(result),
            _excluded_section(result),
            _footer(result),
            "</main>",
        ]
    )
    title = f"GitLens Zero · {result.repository_name or 'Repository'} · {result.revision_range or 'HEAD'}"
    return _document(title, body)


def generate_comparison_html(comparison: BranchComparison) -> str:
    """Generate a self-contained branch-comparison dashboard."""
    body = "".join(
        [
            _masthead(
                f"{comparison.left} vs {comparison.right}",
                "Branch comparison",
                comparison=True,
            ),
            '<main class="container">',
            _comparison_hero(comparison),
            _comparison_sides(comparison),
            _comparison_commits(comparison),
            _comparison_files(comparison),
            _comparison_footer(comparison),
            "</main>",
        ]
    )
    title = f"GitLens Zero · compare {comparison.left} vs {comparison.right}"
    return _document(title, body)


def _document(title: str, body: str) -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en" data-theme="dark">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        '  <meta name="color-scheme" content="dark light" />\n'
        '  <meta name="description" content="Offline Git repository analytics generated by GitLens Zero." />\n'
        f"  <title>{_esc(title)}</title>\n"
        "  <style>\n" + CSS + "\n  </style>\n"
        "</head>\n"
        "<body>\n"
        + body
        + "\n<script>\n" + JS + "\n</script>\n</body>\n</html>\n"
    )


def _esc(value: object) -> str:
    return html_lib.escape(str(value), quote=True)


def _display_date(value: str) -> str:
    if not value or value == "unknown":
        return "unknown"
    return value.replace("T", " ").replace("Z", "")[:16]


def _short_hash(value: str) -> str:
    return value[:10] if value else ""


def _pct(part: int, total: int) -> float:
    return (part / total * 100) if total else 0.0


def _category_color(category: str) -> str:
    return CATEGORY_COLORS.get(category, CATEGORY_COLORS["Other"])


def _category_badge(category: str) -> str:
    color = _category_color(category)
    return f'<span class="badge badge-cat" style="--cat-color: {color}">{_esc(category)}</span>'


def _risk_class(level: str) -> str:
    return {"Low": "risk-low", "Medium": "risk-medium", "High": "risk-high"}.get(level, "")


def _risk_badge(level: str) -> str:
    kind = {"Low": "badge-ok", "Medium": "badge-warn", "High": "badge-danger"}.get(level, "badge-muted")
    return f'<span class="badge {kind}">{_esc(level)}</span>'


def _masthead(title: str, subtitle: str, comparison: bool) -> str:
    nav_items = (
        [
            ("#overview", "Overview"),
            ("#left", "Left branch"),
            ("#right", "Right branch"),
            ("#commits", "Commits"),
            ("#files", "Files"),
        ]
        if comparison
        else [
            ("#overview", "Overview"),
            ("#stats", "Statistics"),
            ("#activity", "Activity"),
            ("#contributors", "Contributors"),
            ("#categories", "Categories"),
            ("#domains", "Domains"),
            ("#hotspots", "Hotspots"),
            ("#evolution", "Evolution"),
            ("#impact", "Impact"),
            ("#commits", "Commits"),
            ("#excluded", "Artifacts"),
        ]
    )
    links = "".join(f'<a href="{href}">{label}</a>' for href, label in nav_items)
    return (
        '<header class="masthead">'
        '<div class="brandbar">'
        '<div class="brand">'
        '<div class="brand-mark" aria-hidden="true">GZ</div>'
        "<div>"
        f'<div class="brand-title">GitLens Zero</div>'
        f'<div class="brand-sub">{_esc(title)} · {_esc(subtitle)}</div>'
        "</div>"
        "</div>"
        '<div class="actions">'
        '<button class="btn" id="themeToggle" type="button" aria-label="Toggle color theme">◐ <span>Theme</span></button>'
        '<button class="btn" id="printReport" type="button">⌘ <span>Print</span></button>'
        "</div>"
        "</div>"
        f'<nav class="topnav" aria-label="Report sections">{links}</nav>'
        "</header>"
    )


def _hero(result: AnalysisResult) -> str:
    risk = result.risk.level
    return (
        '<section class="hero" id="overview">'
        '<div class="hero-top">'
        "<div>"
        '<div class="hero-kicker">Repository intelligence · zero dependencies · offline</div>'
        f'<h1>{_esc(result.repository_name or "Git repository")}</h1>'
        f'<p class="hero-sub">{_esc(result.summary or "No commit history is available for the selected range.")}</p>'
        '<div class="pill-row">'
        f'<span class="pill">Range <strong>{_esc(result.revision_range or "HEAD")}</strong></span>'
        f'<span class="pill">Branch <strong>{_esc(result.branch or "unknown")}</strong></span>'
        f'<span class="pill">HEAD <strong>{_esc(_short_hash(result.head))}</strong></span>'
        f'<span class="pill">Generated <strong>{_esc(_display_date(result.generated_at))}</strong></span>'
        "</div>"
        "</div>"
        f'<div class="pill">{_risk_badge(risk)} <span class="muted">potential impact</span></div>'
        "</div>"
        '<div class="grid-kpi">'
        f'{_kpi("Commits", result.commit_count, f"{result.merge_commit_count} merge(s)")}'
        f'{_kpi("Contributors", len(result.contributors), "unique authors")}'
        f'{_kpi("Files changed", result.total_files_changed, "substantive touches")}'
        f'{_kpi("Net lines", f"{result.net_lines:+d}" if result.net_lines else "0", f"+{result.total_insertions} / -{result.total_deletions}")}'
        f'{_kpi("Churn", result.total_insertions + result.total_deletions, "added + deleted")}'
        f'{_kpi("Active days", result.evolution.active_days, f"{result.evolution.span_days} day span")}'
        f'{_kpi("File hotspots", len(result.file_hotspots), f"{len(result.directory_hotspots)} directories")}'
        f'{_kpi("Potential impact", risk, f"confidence: {result.risk.confidence}", _risk_class(risk))}'
        "</div>"
        "</section>"
    )


def _kpi(label: str, value: object, sub: str = "", klass: str = "") -> str:
    return (
        f'<div class="kpi {klass}">'
        f'<div class="kpi-label">{_esc(label)}</div>'
        f'<div class="kpi-value">{_esc(value)}</div>'
        f'<div class="kpi-sub">{_esc(sub)}</div>'
        "</div>"
    )


def _overview(result: AnalysisResult) -> str:
    return (
        '<section class="section" aria-labelledby="overview-heading">'
        '<div class="section-head">'
        "<div><span class=\"tag tag-fact\">Executive overview</span>"
        '<h2 id="overview-heading">What the history shows</h2>'
        '<p class="section-note">Facts first: every number below is derived from Git output. Interpretation is kept in separate sections.</p></div>'
        "</div>"
        '<div class="two-col">'
        f'<div class="card"><div class="card-title">Summary</div><div class="summary-text">{_esc(result.summary)}</div>'
        f'<div class="caveat">Repository path: <code>{_esc(result.repository or "unknown")}</code> · Tool version: {_esc(result.tool_version or "unknown")} · Schema v1</div></div>'
        '<div class="stack">'
        f'<div class="card"><div class="card-title">Potential impact</div>{_risk_summary(result)}</div>'
        f'<div class="card"><div class="card-title">Category mix (detected)</div>{_category_donut(result.categories)}</div>'
        "</div>"
        "</div>"
        "</section>"
    )


def _risk_summary(result: AnalysisResult) -> str:
    color = RISK_COLORS.get(result.risk.level, "#94a3b8")
    reasons = "".join(f'<li>{_esc(reason)}</li>' for reason in result.risk.reasons[:3])
    if not reasons:
        reasons = "<li>No risk reasons were recorded.</li>"
    return (
        f'<div class="risk-score" style="--risk: {color}">'
        f'<div class="label">Potential impact</div><div class="level">{_esc(result.risk.level)}</div>'
        f'<div class="conf">confidence: {_esc(result.risk.confidence)}</div></div>'
        f'<ul class="small" style="margin-top: 10px">{reasons}</ul>'
        '<div class="caveat">Heuristic, explainable assessment. Review recommended; this is not a formal risk certification.</div>'
    )


def _repository_stats(result: AnalysisResult) -> str:
    rows = [
        ("Repository", result.repository or "unknown"),
        ("Commit range", result.revision_range or "HEAD"),
        ("Branch", result.branch or "unknown"),
        ("HEAD commit", _short_hash(result.head) or "unknown"),
        ("First activity", result.evolution.start or "unknown"),
        ("Last activity", result.evolution.end or "unknown"),
        ("Active days", str(result.evolution.active_days)),
        ("Calendar span", f"{result.evolution.span_days} day(s)"),
        ("Commits", str(result.commit_count)),
        ("Merge commits", str(result.merge_commit_count)),
        ("Contributors", str(len(result.contributors))),
        ("Substantive files changed", str(result.total_files_changed)),
        ("Insertions", f"+{result.total_insertions}"),
        ("Deletions", f"-{result.total_deletions}"),
        ("Net lines", f"{result.net_lines:+d}" if result.net_lines else "0"),
        ("Excluded artifacts", str(len(result.excluded_files))),
        ("Generated by", f"{result.tool_version or 'unknown'} · {_display_date(result.generated_at)}"),
    ]
    items = "".join(
        f'<div class="stat-row"><span>{_esc(label)}</span><span>{_esc(value)}</span></div>' for label, value in rows
    )
    return (
        '<section class="section" id="stats" aria-labelledby="stats-heading">'
        '<div class="section-head">'
        '<div><span class="tag tag-fact">Facts</span><h2 id="stats-heading">Repository statistics</h2>'
        '<p class="section-note">Directly observed counts. Generated/build artifacts are excluded from aggregate churn unless enabled explicitly.</p></div>'
        "</div>"
        f'<div class="card"><div class="stat-grid">{items}</div></div>'
        "</section>"
    )


def _activity_section(result: AnalysisResult) -> str:
    if not result.activity:
        content = '<div class="empty">No dated commits were available for an activity timeline.</div>'
    else:
        content = (
            f'<div class="card"><div class="chart-wrap">{_activity_chart(result.activity)}</div>'
            '<div class="legend"><span><i style="background: var(--accent-2)"></i>commits per period</span>'
            '<span class="muted">Hover a bar for period details.</span></div></div>'
            + _activity_table(result.activity)
        )
    return (
        '<section class="section" id="activity" aria-labelledby="activity-heading">'
        '<div class="section-head">'
        '<div><span class="tag tag-fact">Facts</span><h2 id="activity-heading">Commit activity</h2>'
        '<p class="section-note">Commits and analyzed churn grouped by day, week, or month based on the observed history span.</p></div>'
        "</div>" + content + "</section>"
    )


def _activity_chart(activity) -> str:
    width, height = 900, 240
    left, right, top, bottom = 48, 16, 16, 46
    plot_w = width - left - right
    plot_h = height - top - bottom
    max_commits = max((period.commits for period in activity), default=1) or 1
    step = plot_w / max(len(activity), 1)
    bar_width = min(max(step * 0.58, 4), 72)
    grid = []
    for index in range(5):
        value = round(max_commits * index / 4)
        y = top + plot_h - (plot_h * index / 4)
        grid.append(f'<line class="grid-line" x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" />')
        grid.append(f'<text x="{left - 8}" y="{y + 3:.1f}" text-anchor="end">{value}</text>')
    bars = []
    label_step = max(1, math.ceil(len(activity) / 10))
    for index, period in enumerate(activity):
        bar_h = (period.commits / max_commits) * plot_h
        x = left + index * step + (step - bar_width) / 2
        y = top + plot_h - bar_h
        bars.append(
            f'<rect class="bar" x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{max(bar_h, 1):.1f}" rx="4">'
            f"<title>{_esc(period.period)}: {period.commits} commit(s), +{period.insertions}/-{period.deletions}</title></rect>"
        )
        if index % label_step == 0:
            label = period.period
            bars.append(
                f'<text x="{x + bar_width / 2:.1f}" y="{height - 24}" text-anchor="middle">{_esc(label)}</text>'
            )
    return (
        f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" aria-label="Commit activity chart">'
        '<defs><linearGradient id="barGradient" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#7dd3fc" /><stop offset="100%" stop-color="#5eead4" />'
        "</linearGradient></defs>"
        + "".join(grid)
        + "".join(bars)
        + "</svg>"
    )


def _activity_table(activity) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{_esc(period.period)}</td>"
        f'<td class="num">{period.commits}</td>'
        f'<td class="num">{len(period.contributors)}</td>'
        f'<td class="num delta-add">+{period.insertions}</td>'
        f'<td class="num delta-del">-{period.deletions}</td>'
        f'<td class="num">{period.files_changed}</td>'
        "</tr>"
        for period in activity
    )
    return (
        '<div class="table-wrap" style="margin-top: 12px"><table>'
        "<thead><tr><th>Period</th><th class=\"num\">Commits</th><th class=\"num\">Contributors</th>"
        "<th class=\"num\">Additions</th><th class=\"num\">Deletions</th><th class=\"num\">Files</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
    )


def _contributors_section(result: AnalysisResult) -> str:
    if not result.contributor_stats:
        content = '<div class="empty">No contributors were recorded in this range.</div>'
    else:
        max_commits = max((stats.commits for stats in result.contributor_stats), default=1) or 1
        rows = []
        for stats in result.contributor_stats:
            top_area = next(iter(stats.top_areas), "—")
            rows.append(
                f'<tr class="contributor-row" data-name="{_esc(stats.name.lower())}">'
                f'<td><strong>{_esc(stats.name)}</strong><div class="tiny muted">{_esc(stats.email or "no email")}</div></td>'
                f'<td class="num"><span class="share-track"><span class="share-fill" style="width: {_pct(stats.commits, max_commits):.1f}%"></span></span>{stats.commits}'
                f'<div class="tiny muted">{stats.commit_share:.1f}%</div></td>'
                f'<td class="num"><span class="delta-add">+{stats.insertions}</span> / <span class="delta-del">-{stats.deletions}</span>'
                f'<div class="tiny muted">{stats.line_share:.1f}% of churn</div></td>'
                f'<td class="num">{stats.files_changed}</td>'
                f'<td>{_esc(top_area)}</td>'
                f'<td>{_esc(stats.first_commit or "—")}<div class="tiny muted">to {_esc(stats.last_commit or "—")}</div></td>'
                f'<td class="num">{stats.merge_commits}</td>'
                "</tr>"
            )
        content = (
            '<div class="table-wrap"><table id="contributorsTable">'
            '<thead><tr><th>Contributor</th><th class="num">Commits</th><th class="num">Lines</th>'
            '<th class="num">Files</th><th>Top area</th><th>Active</th><th class="num">Merges</th></tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table></div>"
        )
    return (
        '<section class="section" id="contributors" aria-labelledby="contributors-heading">'
        '<div class="section-head"><div><span class="tag tag-fact">Facts</span>'
        '<h2 id="contributors-heading">Contributor insights</h2>'
        '<p class="section-note">Commit and line contribution totals per author identity (name + email). Merge churn is counted once on the merged branch.</p>'
        "</div></div>" + content + "</section>"
    )


def _categories_section(result: AnalysisResult) -> str:
    if not result.categories:
        content = '<div class="empty">No commits were available for classification.</div>'
    else:
        total = sum(result.categories.values())
        rows = "".join(
            f"<tr><td>{_category_badge(category)}</td><td class=\"num\">{count}</td><td class=\"num\">{_pct(count, total):.1f}%</td></tr>"
            for category, count in sorted(result.categories.items(), key=lambda item: (-item[1], item[0]))
        )
        content = (
            '<div class="two-col">'
            f'<div class="card"><div class="card-title">Distribution</div>{_category_donut(result.categories)}</div>'
            '<div class="card"><div class="card-title">Counts</div><div class="table-wrap"><table>'
            '<thead><tr><th>Category</th><th class="num">Commits</th><th class="num">Share</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div></div>"
            "</div>"
        )
    return (
        '<section class="section" id="categories" aria-labelledby="categories-heading">'
        '<div class="section-head"><div><span class="tag tag-detected">Detected changes</span>'
        '<h2 id="categories-heading">Commit categories</h2>'
        '<p class="section-note">Pattern-based classification from conventional prefixes, changed paths, and message evidence. Treat it as a strong hint, not an authoritative label.</p>'
        "</div></div>" + content + "</section>"
    )


def _category_donut(categories: dict[str, int]) -> str:
    if not categories:
        return '<div class="empty">No category data.</div>'
    total = sum(categories.values())
    ordered = sorted(categories.items(), key=lambda item: (-item[1], item[0]))
    radius = 58
    circumference = 2 * math.pi * radius
    offset = 0.0
    segments = []
    legend = []
    for category, count in ordered:
        color = _category_color(category)
        length = (count / total) * circumference if total else 0
        gap = max(circumference - length, 0.001)
        segments.append(
            f'<circle cx="80" cy="80" r="{radius}" fill="none" stroke="{color}" stroke-width="20" '
            f'stroke-dasharray="{length:.3f} {gap:.3f}" '
            f'stroke-dashoffset="{-offset:.3f}" transform="rotate(-90 80 80)">'
            f"<title>{_esc(category)}: {count}</title></circle>"
        )
        offset += length
        legend.append(
            f'<div class="legend-row"><i style="background: {color}"></i><span>{_esc(category)}</span>'
            f"<span>{count} · {_pct(count, total):.0f}%</span></div>"
        )
    return (
        '<div class="donut-wrap">'
        '<svg class="donut" viewBox="0 0 160 160" role="img" aria-label="Commit category distribution">'
        f'<circle cx="80" cy="80" r="{radius}" fill="none" stroke="var(--border)" stroke-width="20" opacity="0.5" />'
        + "".join(segments)
        + f'<text class="donut-total" x="80" y="78">{total}</text>'
        '<text class="donut-label" x="80" y="95">commits</text></svg>'
        f'<div class="donut-legend">{"".join(legend)}</div>'
        "</div>"
    )


def _domains_section(result: AnalysisResult) -> str:
    if not result.domain_findings:
        content = '<div class="empty">No engineering domains were confidently detected from paths or commit messages.</div>'
    else:
        cards = []
        for finding in result.domain_findings:
            evidence = "".join(f"<li>{_esc(item)}</li>" for item in finding.evidence) or "<li>No evidence recorded.</li>"
            cards.append(
                '<div class="domain-card">'
                f'<div class="domain-head"><span class="domain-name">{_esc(finding.domain)}</span>'
                f'<span class="badge {"badge-ok" if finding.confidence == "High" else "badge-warn"}">{_esc(finding.confidence)}</span></div>'
                f'<ul class="evidence">{evidence}</ul>'
                "</div>"
            )
        content = f'<div class="domain-grid">{"".join(cards)}</div>'
    return (
        '<section class="section" id="domains" aria-labelledby="domains-heading">'
        '<div class="section-head"><div><span class="tag tag-heuristic">Heuristic interpretation</span>'
        '<h2 id="domains-heading">Engineering domains potentially affected</h2>'
        '<p class="section-note">Inferred from path and commit-message patterns. Path evidence is higher confidence than message wording. This answers “what part of the system may be involved”, not “what files changed”.</p>'
        "</div></div>" + content + "</section>"
    )


def _hotspots_section(result: AnalysisResult) -> str:
    if not result.file_hotspots:
        content = '<div class="empty">No substantive file changes were detected in this range.</div>'
    else:
        max_churn = max((hotspot.churn for hotspot in result.file_hotspots), default=1) or 1
        areas = sorted({_area_for_path(hotspot.path) for hotspot in result.file_hotspots})
        rows = []
        for hotspot in result.file_hotspots:
            area = _area_for_path(hotspot.path)
            renamed = (
                f'<div class="tiny muted">from {_esc(", ".join(hotspot.renamed_from))}</div>'
                if hotspot.renamed_from
                else ""
            )
            binary = ' <span class="badge badge-muted">binary</span>' if hotspot.is_binary else ""
            rows.append(
                f'<tr class="hotspot-row" data-search="{_esc((hotspot.path + " " + " ".join(hotspot.authors)).lower())}" '
                f'data-area="{_esc(area)}" data-path="{_esc(hotspot.path.lower())}" '
                f'data-touches="{hotspot.touches}" data-churn="{hotspot.churn}" data-authors="{len(hotspot.authors)}">'
                f'<td><code>{_esc(hotspot.path)}</code>{binary}{renamed}</td>'
                f"<td>{_esc(area)}</td>"
                f'<td class="num">{hotspot.touches}</td>'
                f'<td class="num"><span class="share-track"><span class="share-fill" style="width: {_pct(hotspot.churn, max_churn):.1f}%"></span></span>'
                f'<span class="delta-add">+{hotspot.insertions}</span> / <span class="delta-del">-{hotspot.deletions}</span></td>'
                f'<td class="num">{len(hotspot.authors)}</td>'
                f'<td>{_esc(hotspot.last_commit or "—")}</td>'
                "</tr>"
            )
        options = "".join(f'<option value="{_esc(area)}">{_esc(area)}</option>' for area in areas)
        content = (
            '<div class="filters">'
            '<div class="field"><label for="hotspotSearch">Search files</label>'
            '<input id="hotspotSearch" type="search" placeholder="path or author…" autocomplete="off" /></div>'
            f'<div class="field"><label for="hotspotArea">Area</label><select id="hotspotArea"><option value="">All areas</option>{options}</select></div>'
            '<span class="filter-count" id="hotspotCount"></span>'
            "</div>"
            '<div class="table-wrap"><table id="hotspotsTable">'
            '<thead><tr><th><button class="sort" data-key="path" data-type="text">File</button></th><th>Area</th>'
            '<th class="num"><button class="sort" data-key="touches" data-type="number">Touches</button></th>'
            '<th class="num"><button class="sort" data-key="churn" data-type="number">Churn</button></th>'
            '<th class="num"><button class="sort" data-key="authors" data-type="number">Authors</button></th><th>Last touch</th></tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table></div>"
        )
    return (
        '<section class="section" id="hotspots" aria-labelledby="hotspots-heading">'
        '<div class="section-head"><div><span class="tag tag-fact">Facts</span>'
        '<h2 id="hotspots-heading">File hotspots</h2>'
        '<p class="section-note">Destination paths counted once per commit. Rename sources are shown as detail; they are not counted as a second live hotspot. Merge commits are excluded from churn.</p>'
        "</div></div>" + content + "</section>"
    )


def _directories_section(result: AnalysisResult) -> str:
    if not result.directory_hotspots:
        content = '<div class="empty">No directory hotspots were available.</div>'
    else:
        rows = "".join(
            "<tr>"
            f"<td><code>{_esc(hotspot.path)}</code></td>"
            f'<td class="num">{hotspot.touches}</td>'
            f'<td class="num">{hotspot.files}</td>'
            f'<td class="num"><span class="delta-add">+{hotspot.insertions}</span> / <span class="delta-del">-{hotspot.deletions}</span></td>'
            f'<td class="num">{len(hotspot.authors)}</td>'
            "</tr>"
            for hotspot in result.directory_hotspots
        )
        content = (
            '<div class="table-wrap"><table>'
            '<thead><tr><th>Directory</th><th class="num">Touches</th><th class="num">Files</th><th class="num">Churn</th><th class="num">Authors</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>"
        )
    return (
        '<section class="section" id="directories" aria-labelledby="directories-heading">'
        '<div class="section-head"><div><span class="tag tag-fact">Facts</span>'
        '<h2 id="directories-heading">Directory hotspots</h2>'
        '<p class="section-note">Nested directories aggregate the files beneath them. A file touch contributes to each ancestor directory.</p>'
        "</div></div>" + content + "</section>"
    )


def _evolution_section(result: AnalysisResult) -> str:
    evolution = result.evolution
    if not evolution.commits:
        content = '<div class="empty">No dated commits were available for an evolution view.</div>'
    else:
        phases = "".join(
            '<div class="phase">'
            f'<div class="phase-label">{_esc(phase.label)}</div>'
            f'<div class="phase-date">{_esc(phase.start or "—")} → {_esc(phase.end or "—")}</div>'
            '<div class="phase-stats">'
            f'<div><span>Commits</span><strong>{phase.commits}</strong></div>'
            f'<div><span>Churn</span><strong>+{phase.insertions}/-{phase.deletions}</strong></div>'
            f'<div><span>Top area</span><strong>{_esc(phase.top_area or "—")}</strong></div>'
            f'<div><span>Dominant</span><strong>{_esc(phase.dominant_category or "—")}</strong></div>'
            "</div></div>"
            for phase in evolution.phases
        )
        chart = _evolution_chart(result.activity) if result.activity else ""
        content = (
            '<div class="phase-grid">' + phases + "</div>"
            f'<div class="card" style="margin-top: 12px"><div class="card-title">Cumulative churn</div>'
            f'<div class="chart-wrap">{chart}</div>'
            '<div class="legend"><span><i style="background: var(--accent)"></i>cumulative additions</span>'
            '<span><i style="background: var(--danger)"></i>cumulative deletions</span></div></div>'
        )
    return (
        '<section class="section" id="evolution" aria-labelledby="evolution-heading">'
        '<div class="section-head"><div><span class="tag tag-fact">Facts</span>'
        '<h2 id="evolution-heading">Project evolution</h2>'
        '<p class="section-note">Chronological phases derived from equal commit slices, plus cumulative churn across activity periods.</p>'
        "</div></div>" + content + "</section>"
    )


def _evolution_chart(activity) -> str:
    width, height = 900, 250
    left, right, top, bottom = 52, 18, 18, 44
    plot_w = width - left - right
    plot_h = height - top - bottom
    max_value = max(
        max((period.cumulative_insertions for period in activity), default=1),
        max((period.cumulative_deletions for period in activity), default=1),
        1,
    )
    step = plot_w / max(len(activity) - 1, 1)
    add_points = []
    del_points = []
    dots = []
    for index, period in enumerate(activity):
        x = left + (index * step if len(activity) > 1 else plot_w / 2)
        y_add = top + plot_h - (period.cumulative_insertions / max_value) * plot_h
        y_del = top + plot_h - (period.cumulative_deletions / max_value) * plot_h
        add_points.append(f"{x:.1f},{y_add:.1f}")
        del_points.append(f"{x:.1f},{y_del:.1f}")
        dots.append(
            f'<circle class="dot-add" cx="{x:.1f}" cy="{y_add:.1f}" r="3"><title>{_esc(period.period)}: +{period.cumulative_insertions}</title></circle>'
        )
        dots.append(
            f'<circle class="dot-del" cx="{x:.1f}" cy="{y_del:.1f}" r="3"><title>{_esc(period.period)}: -{period.cumulative_deletions}</title></circle>'
        )
    grid = []
    for index in range(5):
        value = round(max_value * index / 4)
        y = top + plot_h - (plot_h * index / 4)
        grid.append(f'<line class="grid-line" x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" />')
        grid.append(f'<text x="{left - 8}" y="{y + 3:.1f}" text-anchor="end">{value}</text>')
    labels = []
    label_step = max(1, math.ceil(len(activity) / 8))
    for index, period in enumerate(activity):
        if index % label_step == 0 or index == len(activity) - 1:
            x = left + (index * step if len(activity) > 1 else plot_w / 2)
            labels.append(f'<text x="{x:.1f}" y="{height - 22}" text-anchor="middle">{_esc(period.period)}</text>')
    return (
        f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" aria-label="Cumulative churn chart">'
        + "".join(grid)
        + f'<polyline class="line-add" points="{" ".join(add_points)}" />'
        + f'<polyline class="line-del" points="{" ".join(del_points)}" />'
        + "".join(dots)
        + "".join(labels)
        + "</svg>"
    )


def _impact_section(result: AnalysisResult) -> str:
    color = RISK_COLORS.get(result.risk.level, "#94a3b8")
    reasons = "".join(f'<li class="risk-reason">{_esc(reason)}</li>' for reason in result.risk.reasons)
    if not reasons:
        reasons = '<div class="empty">Insufficient evidence to infer potential impact.</div>'
    return (
        '<section class="section" id="impact" aria-labelledby="impact-heading">'
        '<div class="section-head"><div><span class="tag tag-impact">Potential impact</span>'
        '<h2 id="impact-heading">Why it matters</h2>'
        '<p class="section-note">A qualitative, explainable rating. The formula is documented below and never reduces to an opaque numeric score.</p>'
        "</div></div>"
        f'<div class="card"><div class="risk-panel">'
        f'<div class="risk-score" style="--risk: {color}"><div class="label">Rating</div><div class="level">{_esc(result.risk.level)}</div>'
        f'<div class="conf">confidence: {_esc(result.risk.confidence)}</div></div>'
        f'<div><ul class="risk-reasons">{reasons}</ul>'
        '<div class="formula"><strong>Formula:</strong> High = a high-risk domain (Authentication/Database) with path-based High confidence '
        "and a large (&gt;200 lines) or broad (&ge;5 files) commit. Medium = any high-risk domain, a large/broad commit, or three or more domains. "
        "Low = none of the above. Merge churn and generated artifacts are not counted. Review recommended.</div>"
        "</div></div></div></section>"
    )


def _commits_section(result: AnalysisResult) -> str:
    if not result.commits:
        content = '<div class="empty">No commits were available in the selected range.</div>'
    else:
        categories = sorted(result.categories)
        category_options = "".join(f'<option value="{_esc(category)}">{_esc(category)}</option>' for category in categories)
        author_options = "".join(f'<option value="{_esc(author)}">{_esc(author)}</option>' for author in result.contributors)
        rows = []
        for index, commit in enumerate(result.commits):
            hidden = " hidden" if index >= 100 else ""
            path_text = " ".join(
                (change.path or change.old_path or "") for change in commit.changes
            )
            rows.append(
                f'<tr class="commit-row{hidden}" data-hash="{_esc(commit.hash)}" data-category="{_esc(commit.category)}" '
                f'data-author="{_esc(commit.author)}" data-merge="{"true" if commit.is_merge else "false"}" '
                f'data-files="{commit.files_changed}" data-lines="{commit.insertions + commit.deletions}" '
                f'data-date="{_esc(commit.date)}" '
                f'data-search="{_esc((commit.hash + " " + commit.message + " " + commit.author + " " + commit.author_email + " " + commit.category + " " + path_text).lower())}">'
                f'<td><code class="hash">{_esc(commit.hash[:10])}</code> '
                f'<button class="btn tiny" type="button" data-copy="{_esc(commit.hash)}" title="Copy full hash">copy</button></td>'
                f"<td>{_category_badge(commit.category)}{_merge_badge(commit)}</td>"
                f'<td class="message-cell">{_esc(commit.message)}</td>'
                f'<td>{_esc(commit.author)}<div class="tiny muted">{_esc(commit.author_email)}</div></td>'
                f'<td class="nowrap">{_esc(_display_date(commit.date))}</td>'
                f'<td class="num">{commit.files_changed}</td>'
                f'<td class="num"><span class="delta-add">+{commit.insertions}</span> / <span class="delta-del">-{commit.deletions}</span></td>'
                f'<td><button class="btn expand-commit" type="button" aria-expanded="false" aria-controls="detail-{_esc(commit.hash)}">Details</button></td>'
                "</tr>"
            )
            detail_hidden = " hidden" if index >= 100 else ""
            rows.append(
                f'<tr class="commit-detail" id="detail-{_esc(commit.hash)}" data-detail-for="{_esc(commit.hash)}"{detail_hidden}>'
                f'<td colspan="8"><div class="detail-note">{"Merge commit — detail is its first-parent diff; aggregate churn excludes it." if commit.is_merge else "Changed files in this commit."}</div>'
                f"{_commit_files_table(commit)}</td></tr>"
            )
        content = (
            '<div class="filters">'
            '<div class="field"><label for="commitSearch">Search commits</label>'
            '<input id="commitSearch" type="search" placeholder="message, author, hash, path…" autocomplete="off" /></div>'
            f'<div class="field"><label for="commitCategory">Category</label><select id="commitCategory"><option value="">All categories</option>{category_options}</select></div>'
            f'<div class="field"><label for="commitAuthor">Author</label><select id="commitAuthor"><option value="">All authors</option>{author_options}</select></div>'
            '<label class="check"><input id="commitMerges" type="checkbox" /> Merges only</label>'
            '<span class="filter-count" id="commitCount"></span>'
            f'<button class="btn" id="commitShowAll" type="button"{" hidden" if len(result.commits) <= 100 else ""}>Show all {len(result.commits)} commits</button>'
            "</div>"
            '<div class="table-wrap"><table id="commitsTable">'
            '<thead><tr><th><button class="sort" data-key="hash" data-type="text">Hash</button></th>'
            '<th>Category</th>'
            '<th><button class="sort" data-key="message" data-type="text">Message</button></th>'
            '<th><button class="sort" data-key="author" data-type="text">Author</button></th>'
            '<th><button class="sort" data-key="date" data-type="text">Date</button></th>'
            '<th class="num"><button class="sort" data-key="files" data-type="number">Files</button></th>'
            '<th class="num"><button class="sort" data-key="lines" data-type="number">Lines</button></th><th></th></tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table></div>"
            '<div class="empty" id="commitEmpty" hidden>No commits match the current filters.</div>'
        )
    return (
        '<section class="section" id="commits" aria-labelledby="commits-heading">'
        '<div class="section-head"><div><span class="tag tag-fact">Facts</span>'
        '<h2 id="commits-heading">Detailed commit history</h2>'
        '<p class="section-note">Every analyzed commit in chronological order. Expand a row for file-level status, churn, rename sources, and generated-artifact markers. Commit-level files/lines are raw diff facts; aggregate KPIs apply the generated-artifact and merge policy described above.</p>'
        "</div></div>" + content + "</section>"
    )


def _merge_badge(commit: Commit) -> str:
    return ' <span class="badge badge-muted">merge</span>' if commit.is_merge else ""


def _commit_files_table(commit: Commit) -> str:
    if not commit.changes:
        return '<div class="empty">No file changes were recorded for this commit.</div>'
    rows = []
    for change in commit.changes:
        old = f'<div class="tiny muted">from {_esc(change.old_path)}</div>' if change.old_path else ""
        markers = []
        if change.is_binary:
            markers.append('<span class="badge badge-muted">binary</span>')
        if change.is_generated:
            markers.append(f'<span class="badge badge-warn">generated · {_esc(change.exclude_pattern or "pattern")}</span>')
        rows.append(
            "<tr>"
            f'<td><span class="status">{_esc(change.status)}</span></td>'
            f"<td><code>{_esc(change.path)}</code>{old} {' '.join(markers)}</td>"
            f'<td class="num delta-add">{("+%d" % change.additions) if change.additions >= 0 else "—"}</td>'
            f'<td class="num delta-del">{("-%d" % change.deletions) if change.deletions >= 0 else "—"}</td>'
            "</tr>"
        )
    return (
        '<div class="detail-files"><div class="table-wrap"><table>'
        '<thead><tr><th>Status</th><th>Path</th><th class="num">Additions</th><th class="num">Deletions</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div></div>"
    )


def _excluded_section(result: AnalysisResult) -> str:
    if not result.excluded_files:
        content = '<div class="empty">No generated/build artifacts were detected in this range.</div>'
    else:
        items = "".join(
            f'<li data-search="{_esc((excluded.path + " " + excluded.pattern).lower())}">'
            f'<code>{_esc(excluded.path)}</code> — matched <code>{_esc(excluded.pattern)}</code>'
            f' <span class="badge {"badge-warn" if excluded.included_in_analysis else "badge-muted"}">'
            f'{"included" if excluded.included_in_analysis else "excluded"}</span></li>'
            for excluded in result.excluded_files
        )
        content = (
            '<div class="filters"><div class="field"><label for="excludedSearch">Search artifacts</label>'
            '<input id="excludedSearch" type="search" placeholder="path or pattern…" autocomplete="off" /></div></div>'
            f'<div class="card"><ul id="excludedList">{items}</ul></div>'
        )
    note = (
        "Generated/build artifacts are detected transparently. They are excluded from aggregate churn by default; "
        "with <code>--include-generated</code> they are counted but still listed here."
    )
    return (
        '<section class="section" id="excluded" aria-labelledby="excluded-heading">'
        '<div class="section-head"><div><span class="tag tag-fact">Facts</span>'
        '<h2 id="excluded-heading">Generated and build artifacts</h2>'
        f'<p class="section-note">{note}</p></div></div>' + content + "</section>"
    )


def _footer(result: AnalysisResult) -> str:
    return (
        '<footer class="footer">'
        f"<span>GitLens Zero {_esc(result.tool_version or "")} · schema v1 · {_esc(len(result.commits))} commits analyzed</span>"
        f"<span>Generated {_esc(_display_date(result.generated_at))} · self-contained offline report · no network requests</span>"
        "</footer>"
    )


def _comparison_hero(comparison: BranchComparison) -> str:
    base = comparison.merge_base[:12] if comparison.merge_base else "none"
    note = (
        "The histories are unrelated; full histories were analyzed and no merge-base file delta is available."
        if comparison.unrelated
        else "Both sides are analyzed from their common merge base, so each side reflects only the work unique to that branch."
    )
    return (
        '<section class="hero" id="overview">'
        '<div class="hero-top"><div>'
        '<div class="hero-kicker">Branch comparison · merge-base analysis · offline</div>'
        f'<h1>{_esc(comparison.left)} <span class="muted">vs</span> {_esc(comparison.right)}</h1>'
        f'<p class="hero-sub">{_esc(note)}</p>'
        '<div class="pill-row">'
        f'<span class="pill">Left tip <strong>{_esc(comparison.left_tip[:12])}</strong></span>'
        f'<span class="pill">Right tip <strong>{_esc(comparison.right_tip[:12])}</strong></span>'
        f'<span class="pill">Merge base <strong>{_esc(base)}</strong></span>'
        f'<span class="pill">Generated <strong>{_esc(_display_date(comparison.generated_at))}</strong></span>'
        "</div></div></div>"
        '<div class="grid-kpi">'
        f'{_kpi("Left-only commits", comparison.left_only_count, comparison.left)}'
        f'{_kpi("Right-only commits", comparison.right_only_count, comparison.right)}'
        f'{_kpi("Files only left", len(comparison.left_only_files), "net diff from base")}'
        f'{_kpi("Files only right", len(comparison.right_only_files), "net diff from base")}'
        f'{_kpi("Shared changed files", len(comparison.shared_files), "both sides")}'
        "</div></section>"
    )


def _comparison_sides(comparison: BranchComparison) -> str:
    return (
        '<section class="section" id="left" aria-labelledby="left-heading">'
        f'<div class="section-head"><div><span class="tag tag-fact">Facts</span><h2 id="left-heading">{_esc(comparison.left)}</h2>'
        '<p class="section-note">Work unique to the left side, measured from the merge base.</p></div></div>'
        + _comparison_side(comparison.left, comparison.left_analysis)
        + "</section>"
        '<section class="section" id="right" aria-labelledby="right-heading">'
        f'<div class="section-head"><div><span class="tag tag-fact">Facts</span><h2 id="right-heading">{_esc(comparison.right)}</h2>'
        '<p class="section-note">Work unique to the right side, measured from the merge base.</p></div></div>'
        + _comparison_side(comparison.right, comparison.right_analysis)
        + "</section>"
    )


def _comparison_side(label: str, analysis: AnalysisResult | None) -> str:
    if analysis is None:
        return '<div class="empty">No analysis available.</div>'
    kpis = (
        '<div class="grid-kpi" style="margin-bottom: 12px">'
        f'{_kpi("Commits", analysis.commit_count, f"{analysis.merge_commit_count} merge(s)")}'
        f'{_kpi("Contributors", len(analysis.contributors), "unique authors")}'
        f'{_kpi("Files changed", analysis.total_files_changed, "substantive")}'
        f'{_kpi("Net lines", f"{analysis.net_lines:+d}" if analysis.net_lines else "0", f"+{analysis.total_insertions}/-{analysis.total_deletions}")}'
        f'{_kpi("Potential impact", analysis.risk.level, f"confidence: {analysis.risk.confidence}", _risk_class(analysis.risk.level))}'
        "</div>"
    )
    top_files = "".join(
        f'<div class="stat-row"><span><code>{_esc(hotspot.path)}</code></span><span>{hotspot.touches} touch(es) · +{hotspot.insertions}/-{hotspot.deletions}</span></div>'
        for hotspot in analysis.file_hotspots[:6]
    ) or '<div class="empty">No file hotspots.</div>'
    domains = "".join(
        f'<li><strong>{_esc(finding.domain)}</strong> <span class="confidence">confidence: {_esc(finding.confidence)}</span><br>'
        f'<span class="muted small">{_esc("; ".join(finding.evidence))}</span></li>'
        for finding in analysis.domain_findings
    ) or "<li>No engineering domains detected.</li>"
    return (
        kpis
        + '<div class="two-col">'
        + f'<div class="card"><div class="card-title">Summary</div><div class="summary-text">{_esc(analysis.summary)}</div>'
        + f'<div class="caveat">Categories: {_esc(_format_counts(analysis.categories))}</div></div>'
        + '<div class="stack">'
        + f'<div class="card"><div class="card-title">Top file hotspots</div>{top_files}</div>'
        + f'<div class="card"><div class="card-title">Heuristic domains</div><ul class="small">{domains}</ul></div>'
        + "</div></div>"
    )


def _comparison_commits(comparison: BranchComparison) -> str:
    left = _compact_commits(comparison.left, comparison.left_analysis)
    right = _compact_commits(comparison.right, comparison.right_analysis)
    return (
        '<section class="section" id="commits" aria-labelledby="comparison-commits-heading">'
        '<div class="section-head"><div><span class="tag tag-fact">Facts</span>'
        '<h2 id="comparison-commits-heading">Unique commits</h2>'
        '<p class="section-note">Commits reachable from each tip but not from the merge base.</p></div></div>'
        f'<div class="split"><div class="card"><div class="card-title">{_esc(comparison.left)}</div>{left}</div>'
        f'<div class="card"><div class="card-title">{_esc(comparison.right)}</div>{right}</div></div>'
        "</section>"
    )


def _compact_commits(label: str, analysis: AnalysisResult | None) -> str:
    if analysis is None or not analysis.commits:
        return '<div class="empty">No unique commits.</div>'
    rows = "".join(
        "<tr>"
        f'<td><code class="hash">{_esc(commit.hash[:10])}</code></td>'
        f"<td>{_category_badge(commit.category)}</td>"
        f'<td class="message-cell">{_esc(commit.message)}</td>'
        f"<td>{_esc(commit.author)}</td>"
        f'<td class="nowrap">{_esc(display_date_short(commit.date))}</td></tr>'
        for commit in analysis.commits
    )
    return (
        '<div class="table-wrap"><table>'
        '<thead><tr><th>Hash</th><th>Category</th><th>Message</th><th>Author</th><th>Date</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
    )


def display_date_short(value: str) -> str:
    return _display_date(value)[:10]


def _comparison_files(comparison: BranchComparison) -> str:
    left = _delta_table(comparison.left_only_files, comparison.left, comparison.right, left_only=True)
    right = _delta_table(comparison.right_only_files, comparison.left, comparison.right, right_only=True)
    shared = _delta_table(comparison.shared_files, comparison.left, comparison.right, shared=True)
    return (
        '<section class="section" id="files" aria-labelledby="files-heading">'
        '<div class="section-head"><div><span class="tag tag-fact">Facts</span>'
        '<h2 id="files-heading">File impact</h2>'
        '<p class="section-note">Net file changes from the merge base to each tip. Shared files were touched on both sides.</p></div></div>'
        f'<div class="card"><div class="card-title">Only on {_esc(comparison.left)}</div>{left}</div>'
        f'<div class="card"><div class="card-title">Only on {_esc(comparison.right)}</div>{right}</div>'
        f'<div class="card"><div class="card-title">Changed on both sides</div>{shared}</div>'
        "</section>"
    )


def _delta_table(deltas: list[FileDelta], left: str, right: str, left_only: bool = False, right_only: bool = False, shared: bool = False) -> str:
    if not deltas:
        return '<div class="empty">No files in this category.</div>'
    rows = []
    for delta in deltas:
        left_value = f"+{delta.left_additions}/-{delta.left_deletions}" if not right_only else "—"
        right_value = f"+{delta.right_additions}/-{delta.right_deletions}" if not left_only else "—"
        rows.append(
            "<tr>"
            f"<td><code>{_esc(delta.path)}</code></td>"
            f'<td class="num">{_esc(left_value)}</td>'
            f'<td class="num">{_esc(right_value)}</td>'
            "</tr>"
        )
    return (
        '<div class="table-wrap"><table>'
        f'<thead><tr><th>File</th><th class="num">{_esc(left)}</th><th class="num">{_esc(right)}</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _comparison_footer(comparison: BranchComparison) -> str:
    return (
        '<footer class="footer">'
        f"<span>GitLens Zero {_esc(comparison.tool_version or '')} · schema v1 · branch comparison</span>"
        f"<span>Generated {_esc(_display_date(comparison.generated_at))} · self-contained offline report · no network requests</span>"
        "</footer>"
    )


def _format_counts(counts: dict[str, int]) -> str:
    if not counts:
        return "None"
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return ", ".join(f"{name}: {count}" for name, count in ordered)


def _area_for_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    parts = [part for part in normalized.split("/") if part]
    if len(parts) <= 1:
        return "(root)"
    return parts[0]
