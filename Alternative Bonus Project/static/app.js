"use strict";

const byId = id => document.getElementById(id);
const colors = ["#72ae8a", "#85a9ca", "#e4bd73", "#b698c3", "#73b9b4", "#df9b89",
                "#a2b66c", "#b4a892", "#be9db1", "#8da1a6", "#bfac68", "#96a3ca"];
const amount = new Intl.NumberFormat("ko-KR", {maximumFractionDigits: 0});
const percent = new Intl.NumberFormat("ko-KR", {maximumFractionDigits: 2});
const won = n => amount.format(Math.round(n) || 0) + "원";
const pct = n => percent.format(n) + "%";
let samples = [];
let result = null;
let portfolio = null;
let mode = "buy";
let revision = 0;
let requestId = 0;

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

function statusText(text, error = false) {
  byId("status").textContent = text;
  byId("status").classList.toggle("error", error);
}

function updateTotal() {
  const total = [...document.querySelectorAll(".target-input")].reduce(
    (sum, el) => sum + (Number(el.value) || 0), 0);
  byId("weightSum").textContent = pct(total);
  byId("weightSum").classList.toggle("invalid", Math.abs(total - 100) > 0.000001);
}

function edited() {
  revision++;
  result = null;
  byId("results").hidden = true;
  byId("sample").value = "custom";
  updateTotal();
  statusText("변경한 입력으로 배분을 계산해 주세요.");
}

function amountValue(input) {
  const s = input.value.trim();
  if (/^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(s)) return s.replaceAll(",", "");
  return s;
}

function formatAmount(event) {
  const input = event.target;
  const raw = amountValue(input);
  if (/^\d{1,13}$/.test(raw)) input.value = amount.format(Number(raw));
}

function makeRow(asset) {
  const row = node("div", undefined, "asset-grid asset-row");
  const name = node("input");
  name.value = asset.name;
  name.maxLength = 32;
  name.required = true;
  name.placeholder = "자산명";
  name.setAttribute("aria-label", "자산명");
  const holding = node("input");
  holding.value = amount.format(asset.holding);
  holding.inputMode = "numeric";
  holding.required = true;
  holding.addEventListener("blur", formatAmount);
  holding.setAttribute("aria-label", "보유액 (원)");
  const target = node("input", undefined, "target-input");
  Object.assign(target, {type: "number", min: 0, max: 100, step: 0.01, required: true, value: asset.target});
  target.setAttribute("aria-label", "목표 비중 (%)");
  const remove = node("button", "×");
  remove.type = "button";
  remove.setAttribute("aria-label", "이 자산 삭제");
  remove.addEventListener("click", () => { row.remove(); refreshRowControls(); edited(); });
  row.append(name, holding, target, remove);
  byId("assets").append(row);
  return name;
}

function refreshRowControls() {
  const rows = byId("assets").children;
  byId("add").disabled = rows.length >= 12;
  for (const row of rows) row.querySelector("button").disabled = rows.length <= 1;
}

function readForm() {
  const assets = [...byId("assets").children].map(row => {
    const [name, holding, target] = row.querySelectorAll("input");
    return {name: name.value.trim(), holding: amountValue(holding), target: target.value};
  });
  return {assets, cash: amountValue(byId("cash")), fee_pct: byId("fee").value};
}

function loadSample(index) {
  const s = samples[index];
  revision++;
  result = null;
  byId("results").hidden = true;
  byId("assets").replaceChildren();
  s.assets.forEach(makeRow);
  refreshRowControls();
  byId("cash").value = amount.format(s.cash);
  byId("fee").value = s.fee_pct;
  updateTotal();
  calculate();
}

async function calculate() {
  const snapshot = readForm();
  const version = revision;
  const id = ++requestId;
  statusText("계산 중…");
  try {
    const response = await fetch("/api/analyze", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(snapshot)
    });
    const data = await response.json();
    if (version !== revision || id !== requestId) return;
    if (!response.ok) throw new Error(data.error || "계산에 실패했습니다.");
    portfolio = snapshot;
    result = data;
    statusText("계산이 완료되었습니다.");
    render();
  } catch (error) {
    if (version !== revision || id !== requestId) return;
    result = null;
    byId("results").hidden = true;
    statusText(error.message, true);
  }
}

function orderSide(trade) {
  if (Math.abs(trade) < 0.5) return ["유지", "hold"];
  return trade > 0 ? ["매수", "buy"] : ["매도", "sell"];
}

function render() {
  if (!result) return;
  const plan = result[mode];
  const assets = portfolio.assets;
  byId("results").hidden = false;
  document.querySelectorAll("[data-mode]").forEach(btn =>
    btn.setAttribute("aria-pressed", String(btn.dataset.mode === mode)));
  byId("value").textContent = amount.format(plan.value);
  byId("cost").textContent = won(plan.cost);
  byId("count").textContent = plan.positions.filter(n => n > 0.000001).length;
  const drift = result.drift === null ? "신규" : percent.format(result.drift) + "%p";
  byId("drift").replaceChildren(node("span", drift, "old-drift"), node("span", "→", "arrow"),
    node("strong", percent.format(plan.drift) + "%p"));
  let end = 0;
  const stops = plan.weights.map((w, i) => {
    const start = end;
    end += 100 * w;
    return colors[i] + " " + start + "% " + end + "%";
  });
  byId("ring").style.background = "conic-gradient(" + stops.join(",") + ")";
  byId("ring").setAttribute("aria-label", assets.map((a,i) => a.name + " " + pct(plan.weights[i]*100)).join(", "));
  byId("bars").replaceChildren();
  byId("orders").replaceChildren();
  assets.forEach((asset, i) => {
    const label = node("span", undefined, "asset-name");
    const swatch = node("i", undefined, "swatch");
    swatch.style.background = colors[i];
    label.append(swatch, asset.name);
    const weight = plan.weights[i] * 100;
    const track = node("div", undefined, "track");
    const fill = node("div", undefined, "fill");
    fill.style.width = weight + "%";
    fill.style.background = colors[i];
    const marker = node("i", undefined, "target");
    marker.style.left = asset.target + "%";
    track.append(fill, marker);
    const before = result.before ? pct(result.before[i] * 100) : "신규";
    const numbers = node("div", before + " → " + pct(weight), "bar-pcts");
    numbers.append(node("small", "목표 " + pct(asset.target)));
    const bar = node("div", undefined, "bar-row");
    bar.append(label, track, numbers);
    byId("bars").append(bar);
    const row = node("tr");
    const [side, cls] = orderSide(plan.trades[i]);
    const action = node("td");
    action.append(node("span", side, "action " + cls));
    row.append(node("td", asset.name), action, node("td", won(Math.abs(plan.trades[i]))), node("td", won(plan.positions[i])));
    byId("orders").append(row);
  });
  const minimum = result.minimum;
  let note;
  if (minimum === null) {
    note = result.blocked.join(", ") + "의 목표 비중이 0%이고 보유액이 있어 추가 투자만으로는 목표에 정확히 도달할 수 없습니다.";
  } else if (Number(portfolio.cash) + 0.00001 >= minimum) {
    note = "현재 추가 투자금으로 목표 비중에 도달할 수 있습니다. 필요한 최소 추가금은 약 " + won(minimum) + "입니다.";
  } else {
    note = "현재 보유액 기준 최소 추가금은 약 " + won(minimum) + "입니다. 입력한 투자금에서 약 " + won(minimum - Number(portfolio.cash)) + " 더 필요합니다.";
  }
  byId("threshold").textContent = note;
  byId("comparison").replaceChildren();
  for (const [key, label] of [["buy", "추가금만 투자"], ["full", "매도 허용"]]) {
    const scenario = result[key];
    const turnover = scenario.trades.reduce((sum, trade) => sum + Math.abs(trade), 0);
    const row = node("tr");
    row.append(node("td", label), node("td", won(turnover)), node("td", won(scenario.cost)),
      node("td", percent.format(scenario.drift) + "%p"));
    byId("comparison").append(row);
  }
}

function csvCell(value) {
  const s = String(value);
  return '"' + s.replaceAll('"', '""') + '"';
}

function exportCSV() {
  if (!result) return;
  const plan = result[mode];
  const rows = [["방식", "자산", "현재 보유액(원)", "목표 비중(%)", "거래 구분", "거래 금액(원)", "거래 수수료(원)", "배분 후 보유액(원)", "배분 후 비중(%)"]];
  portfolio.assets.forEach((asset, i) => {
    const trade = Math.abs(plan.trades[i]);
    const safeName = /^[=+@\-\t\r\n]/.test(asset.name) ? "'" + asset.name : asset.name;
    rows.push([mode === "buy" ? "추가금만 투자" : "매도 허용", safeName, asset.holding,
      asset.target, orderSide(plan.trades[i])[0], Math.round(trade),
      Math.round(trade * Number(portfolio.fee_pct) / 100), Math.round(plan.positions[i]),
      (plan.weights[i]*100).toFixed(4)]);
  });
  const blob = new Blob(["\uFEFF", rows.map(row => row.map(csvCell).join(",")).join("\r\n")], {type:"text/csv;charset=utf-8"});
  const url = URL.createObjectURL(blob);
  const link = node("a");
  link.href = url;
  link.download = "weightfolio-" + mode + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

byId("assets").addEventListener("input", edited);
for (const id of ["cash", "fee"]) byId(id).addEventListener("input", edited);
byId("cash").addEventListener("blur", formatAmount);
byId("add").addEventListener("click", () => {
  const input = makeRow({name:"", holding:0, target:0});
  refreshRowControls();
  edited();
  input.focus();
});
byId("editor").addEventListener("submit", e => { e.preventDefault(); calculate(); });
byId("sample").addEventListener("change", e => loadSample(Number(e.target.value)));
document.querySelectorAll("[data-mode]").forEach(btn => btn.addEventListener("click", () => {
  mode = btn.dataset.mode;
  render();
}));
byId("download").addEventListener("click", exportCSV);
byId("openGuide").addEventListener("click", () => byId("guide").showModal());
byId("closeGuide").addEventListener("click", () => byId("guide").close());

async function initialize() {
  try {
    const response = await fetch("/api/samples");
    if (!response.ok) throw new Error();
    samples = await response.json();
    const select = byId("sample");
    samples.forEach((s, i) => select.add(new Option(s.title, String(i))));
    const custom = new Option("직접 입력", "custom");
    custom.disabled = true;
    select.add(custom);
    select.disabled = false;
    byId("run").disabled = false;
    loadSample(0);
  } catch {
    statusText("예시 데이터를 불러올 수 없습니다. 서버 실행 상태를 확인하고 새로고침해 주세요.", true);
  }
}
initialize();
