"use strict";
const data = JSON.parse(document.getElementById("report-data").textContent);
const benchmark = data.benchmark;
const byId = id => document.getElementById(id);
const number = (value, digits = 3) => value === null || value === undefined ? "Unknown" : Number(value).toFixed(digits);

function cell(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function table(id, headings, rows) {
  const target = byId(id);
  target.querySelectorAll("thead,tbody").forEach(element => element.remove());
  const head = document.createElement("thead"), body = document.createElement("tbody");
  const header = document.createElement("tr");
  headings.forEach(text => header.append(cell("th", text)));
  head.append(header);
  rows.forEach(values => {
    const row = document.createElement("tr");
    values.forEach(value => row.append(cell("td", value)));
    body.append(row);
  });
  target.append(head, body);
}

function svgElement(name, attributes = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", name);
  Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
  return element;
}

function bars(id, values, unit) {
  const container = byId(id);
  container.replaceChildren();
  if (!values.length) { container.append(cell("p", "No measured samples.")); return; }
  const width = 1050, left = 335, rowHeight = 38;
  const svg = svgElement("svg", {viewBox: `0 0 ${width} ${values.length * rowHeight + 20}`, role: "img", "aria-label": `Measured ${unit}`});
  const max = Math.max(...values.map(row => row.value), 0.000001);
  values.forEach((row, index) => {
    const y = index * rowHeight + 5;
    const label = svgElement("text", {x: 0, y: y + 18}); label.textContent = row.name;
    const rect = svgElement("rect", {x: left, y, width: row.value / max * 570, height: 25, fill: "#476b77", rx: 2});
    const title = svgElement("title"); title.textContent = `${row.name}: ${number(row.value)} ${unit}`; rect.append(title);
    const value = svgElement("text", {x: left + row.value / max * 570 + 12, y: y + 18, class: "value"}); value.textContent = `${number(row.value)} ${unit}`;
    svg.append(label, rect, value);
  });
  container.append(svg);
}

function renderBuilds() {
  const rows = benchmark.summary.filter(row => row.scenario === byId("scenario").value);
  bars("build-chart", rows.filter(row => row.median_seconds !== null).map(row => ({name: row.configuration, value: row.median_seconds})), "s");
  table("build-table", ["Configuration", "Samples", "Median s", "Min–max s", "Cache hits %", "Failures"], rows.map(row => [row.configuration, row.samples, number(row.median_seconds), `${number(row.min_seconds)}–${number(row.max_seconds)}`, number(row.cache_hit_percent, 1), row.failures]));
}

function renderReplay() {
  const replay = data.replay;
  if (!replay) { byId("replay-note").textContent = "Replay data was not supplied."; return; }
  byId("replay-note").textContent = `${new Set(replay.rows.map(row => row.revision)).size} of ${replay.evaluation_revisions.length} planned Git checkouts recorded. Plan trained at ${replay.training_revision.slice(0,12)} using ${replay.training_commits} earlier non-merge commits. Priming builds are excluded.`;
  bars("replay-chart", replay.summary.filter(row => row.p95_seconds !== null).map(row => ({name: row.configuration, value: row.p95_seconds})), "s p95");
  table("replay-table", ["Configuration", "Successful commits", "Median s", "P95 s", "Cache hits %", "Failures"], replay.summary.map(row => [row.configuration, row.samples, number(row.median_seconds), number(row.p95_seconds), number(row.cache_hit_percent, 1), row.failures]));
  byId("replay-failures").replaceChildren();
  replay.rows.filter(row => row.status !== "ok").forEach(row => {
    const details = document.createElement("details");
    details.append(cell("summary", `Commit ${row.commit_index} · ${row.configuration} · ${row.revision.slice(0,12)} failed`));
    details.append(cell("pre", row.error || "No error detail was recorded."));
    byId("replay-failures").append(details);
  });
}

function renderHeaders() {
  const churn = data.churn;
  if (!churn) { byId("header-note").textContent = "Header ranking was not supplied."; return; }
  byId("header-note").textContent = `Snapshot ${churn.history.revision.slice(0,12)}. Score = fanout × edits × observed average inclusive parse milliseconds. Header spans overlap; scores are not additive savings.`;
  const query = byId("header-search").value.toLowerCase();
  const rows = churn.headers.filter(row => row.header.toLowerCase().includes(query));
  bars("header-chart", rows.filter(row => row.score_ms !== null).slice(0,10).map(row => ({name: row.header.split("/").pop(), value: row.score_ms})), "score ms");
  table("header-table", ["Header", "Affected objects", "Edits", "Observed parse ms", "Score ms"], rows.map(row => [row.header, row.fanout, row.edit_frequency, number(row.average_parse_ms), number(row.score_ms)]));
}

function renderTimeline() {
  const rows = benchmark.timeline || [];
  if (!rows.length) { byId("timeline-chart").append(cell("p", "No command timeline available.")); return; }
  const start = Math.min(...rows.map(row => row.start_ms)), end = Math.max(...rows.map(row => row.end_ms));
  const lanes = [], placements = [];
  [...rows].sort((a,b) => a.start_ms-b.start_ms).forEach(row => {
    let lane = lanes.findIndex(stop => stop <= row.start_ms);
    if (lane < 0) lane = lanes.length;
    lanes[lane] = row.end_ms; placements.push({row, lane});
  });
  const svg = svgElement("svg", {viewBox: `0 0 1050 ${lanes.length * 38 + 45}`, role: "img", "aria-label": "Elapsed command timeline"});
  placements.forEach(({row, lane}) => {
    const rect = svgElement("rect", {x: (row.start_ms-start)/Math.max(end-start,1)*1030+5, y: lane*38+5, width: Math.max(row.duration_ms/Math.max(end-start,1)*1030,1), height: 28, fill: "#476b77", stroke: "#f6f5f0"});
    const title = svgElement("title"); title.textContent = `${row.output} · ${row.duration_ms} ms`; rect.append(title); svg.append(rect);
  });
  const label = svgElement("text", {x: 5, y: lanes.length*38+25}); label.textContent = `0 → ${number((end-start)/1000)} seconds · ${lanes.length} overlapping lanes`; svg.append(label);
  byId("timeline-chart").append(svg);
}

function renderRaw() {
  const selected = byId("configuration").value;
  const rows = benchmark.rows.filter(row => selected === "all" || row.configuration === selected);
  table("raw-table", ["Configuration", "Trial", "Scenario", "Elapsed s", "Object commands", "Status"], rows.map(row => [row.configuration, row.trial, row.scenario, number(row.seconds), row.compile_jobs, row.status]));
}

function setup() {
  byId("subtitle").textContent = `Target ${benchmark.target} · ${benchmark.revision.slice(0,12)} · ${benchmark.captured_at}`;
  const failures = benchmark.rows.filter(row => row.status !== "ok").length + (data.replay?.rows || []).filter(row => row.status !== "ok").length;
  const complete = benchmark.complete && (!data.replay || data.replay.complete);
  const status = cell("div", `${complete ? "Completed" : "Partial"} measurements · ${failures} failed samples. Read the methodology before comparing configurations.`);
  status.className = `notice${failures || !complete ? " failed" : ""}`; byId("status").append(status);
  [[benchmark.rows.length,"controlled measurements"],[benchmark.repeats,"repeats per configuration"],[data.replay?.evaluation_revisions.length ?? "—","historical checkouts"],[benchmark.jobs,"build jobs"]].forEach(([value,label]) => {
    const fact = cell("div", ""); fact.className = "fact"; fact.append(cell("strong", value),cell("span", label)); byId("facts").append(fact);
  });
  [...new Set(benchmark.summary.map(row => row.scenario))].forEach(value => byId("scenario").append(new Option(value,value)));
  byId("configuration").append(new Option("All configurations","all"));
  [...new Set(benchmark.rows.map(row => row.configuration))].forEach(value => byId("configuration").append(new Option(value,value)));
  [benchmark,data.replay].filter(Boolean).forEach(result => byId("environment").append(cell("pre", JSON.stringify({kind:result.kind,...result.environment},null,2))));
  [...new Set([...(benchmark.warnings || []),...(data.replay?.warnings || []),...(data.churn?.warnings || [])])].forEach(warning => byId("warnings").append(cell("li",warning)));
  byId("scenario").addEventListener("change",renderBuilds); byId("header-search").addEventListener("input",renderHeaders); byId("configuration").addEventListener("change",renderRaw);
  byId("download").addEventListener("click",() => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
    const link = document.createElement("a"); link.href=url; link.download="buildscope-report-data.json"; link.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  renderBuilds(); renderReplay(); renderHeaders(); renderTimeline(); renderRaw();
}
setup();
