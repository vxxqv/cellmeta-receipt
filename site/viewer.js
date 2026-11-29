"use strict";

const MAX_BYTES = 32 * 1024 * 1024;
const PAGE_SIZE = 12;
const kinds = {
  kind_changed: "Column type changed",
  category_schema_changed: "Category declaration changed",
  category_policy_mismatch: "Category policy mismatch",
  column_renamed: "Column renamed",
  missing_column: "Column missing",
  added_column: "Column added",
  missing_observation: "Observation ID missing",
  added_observation: "Observation ID added",
  row_reordered: "Observation order changed",
  value_changed: "Value changed",
};
const examples = {
  flat: {
    path: "./examples/receipt.json",
    label: "Flat TSV handoff",
    note: "Four synthetic AnnData observations were exported through a flat TSV, imported with R’s default type inference, and stored in a native assay-free SummarizedExperiment.",
  },
  typed: {
    path: "./examples/typed-control.json",
    label: "Typed control",
    note: "The same synthetic observations were rebuilt with explicit types and levels in an assay-free SummarizedExperiment. Their order was reversed and the policy explicitly allowed reordering.",
  },
};
const count = new Intl.NumberFormat("en");
const el = (id) => document.getElementById(id);
let active;
let pageIndex = 0;
let loadVersion = 0;

function make(tag, value = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

function object(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("A report field is missing or malformed.");
  return value;
}

function quantity(value) {
  if (!Number.isSafeInteger(value) || value < 0) throw new Error("A report count is invalid.");
  return value;
}

function text(value) {
  if (typeof value !== "string" || value.length > 32768) throw new Error("A report text field is invalid.");
  return value;
}

function hash(value, nullable = false) {
  if (nullable && value == null) return null;
  if (typeof value !== "string" || !/^[a-f0-9]{64}$/u.test(value)) throw new Error("A report fingerprint is invalid.");
  return value;
}

function typed(value) {
  const evidence = object(value);
  text(evidence.kind);
  if (Object.hasOwn(evidence, "name")) text(evidence.name);
  if (Object.hasOwn(evidence, "value") && evidence.value !== null &&
      (typeof evidence.value !== "string" && typeof evidence.value !== "boolean")) {
    throw new Error("A scalar value must be typed text, a Boolean, or null.");
  }
  if (Object.hasOwn(evidence, "levels")) {
    if (!Array.isArray(evidence.levels) || typeof evidence.ordered !== "boolean") {
      throw new Error("Category evidence is missing its levels or order.");
    }
    evidence.levels.forEach(text);
  }
  return evidence;
}

function readFinding(value) {
  if (!Object.hasOwn(kinds, value?.kind) || !["expected", "unexpected"].includes(value.status)) {
    throw new Error("A finding has an unsupported type or policy status.");
  }
  const keys = {
    kind_changed: [],
    category_schema_changed: [],
    category_policy_mismatch: [],
    value_changed: ["observation", "column", "destinationColumn"],
    column_renamed: ["sourceColumn", "destinationColumn"],
    row_reordered: ["beforeObservation", "afterObservation"],
    missing_column: ["column", "destinationColumn"],
    added_column: ["column"],
    missing_observation: ["observation"],
    added_observation: ["observation"],
  };
  keys[value.kind].forEach((key) => text(value[key]));
  if (["kind_changed", "category_schema_changed", "category_policy_mismatch", "value_changed"].includes(value.kind)) {
    typed(value.before);
    typed(value.after);
  }
  if (value.required != null) {
    if (!Array.isArray(value.required.levels) || typeof value.required.ordered !== "boolean") {
      throw new Error("The category policy is missing its requested declaration.");
    }
    value.required.levels.forEach(text);
  }
  if (value.kind === "row_reordered") quantity(value.sharedPosition);
  return value;
}

function readReport(payload) {
  let report;
  try {
    report = JSON.parse(payload.replace(/^\uFEFF/u, ""));
  } catch {
    throw new Error("This file is not valid JSON.");
  }
  if (report?.schemaVersion !== 1 || typeof report.compatible !== "boolean") {
    throw new Error("Expected a CellMeta Receipt version 1 report.");
  }
  const statuses = object(report.counts);
  const expected = quantity(statuses.expected);
  const unexpected = quantity(statuses.unexpected);
  const total = expected + unexpected;
  const byKind = Object.entries(object(statuses.byKind)).map(([kind, qty]) => {
    if (!Object.hasOwn(kinds, kind)) throw new Error("A report count has an unsupported change type.");
    return [kind, quantity(qty)];
  });
  const countsOnly = !Object.hasOwn(report, "details");
  const omitted = quantity(report.detailsOmitted);
  if (!countsOnly && !Array.isArray(report.details)) throw new Error("The report details must be a list.");
  const details = countsOnly ? [] : report.details.map(readFinding);
  if (byKind.reduce((sum, [, qty]) => sum + qty, 0) !== total ||
      report.compatible !== (unexpected === 0) || omitted + details.length !== total) {
    throw new Error("The report totals and policy verdict do not agree.");
  }
  const dimensions = object(report.shape);
  const shape = ["before", "after"].map((side) => {
    const { observations, columns } = object(dimensions[side]);
    return `${count.format(quantity(observations))} / ${count.format(quantity(columns))}`;
  });
  const inputs = object(report.inputs);
  const fingerprints = [];
  for (const [key, label] of [["before", "Before"], ["after", "After"]]) {
    const source = object(inputs[key]);
    fingerprints.push([`${label} snapshot`, hash(source.snapshotSHA256, true) ?? "Not recorded"]);
    const native = hash(source.nativeSHA256, true);
    if (native) fingerprints.push([`${label} native file`, native]);
  }
  fingerprints.push(["Policy", hash(inputs.policySHA256, true) ?? "Default strict policy"]);
  return { compatible: report.compatible, expected, unexpected, byKind, shape, omitted, details, countsOnly, fingerprints };
}

function renderSide(label, value) {
  const card = make("div", "", "evidence");
  card.append(make("dt", label));
  const details = make("dd");
  if (typeof value === "string") {
    details.append(make("code", value));
  } else if (value === null) {
    details.append(make("span", "Not present", "missing"));
  } else {
    if (Object.hasOwn(value, "value")) {
      if (value.value === null) {
        details.append(make("span", "Missing (null)", "missing"));
      } else {
        const scalar = typeof value.value === "string" && ["string", "category"].includes(value.kind)
          ? JSON.stringify(value.value)
          : String(value.value);
        details.append(make("code", scalar));
      }
      details.append(make("span", value.kind, "evidence-kind"));
    } else {
      if (Object.hasOwn(value, "name")) details.append(make("code", value.name));
      details.append(make("span", value.kind, "evidence-kind"));
      if (Array.isArray(value.levels)) {
        details.append(make("span", value.ordered ? "Ordered levels" : "Unordered levels"));
        details.append(make("code", JSON.stringify(value.levels)));
      }
    }
  }
  card.append(details);
  return card;
}

function renderFinding(item) {
  const card = make("li", "", "change");
  card.dataset.status = item.status;
  const header = make("header");
  const nullChange = item.kind === "value_changed" && (item.before.value === null || item.after.value === null);
  header.append(make("h4", nullChange ? "Missingness changed" : kinds[item.kind]),
    make("span", item.status === "expected" ? "Expected" : "Unexpected", "change-status"));
  card.append(header);
  let before = item.before;
  let after = item.after;
  if (item.kind === "row_reordered") {
    card.append(make("p", `First mismatch at shared position ${count.format(item.sharedPosition)}`, "change-context"));
    before = item.beforeObservation;
    after = item.afterObservation;
  } else if (item.kind === "column_renamed") {
    before = item.sourceColumn;
    after = item.destinationColumn;
  } else if (item.kind === "value_changed") {
    const column = item.column === item.destinationColumn ? item.column : `${item.column} → ${item.destinationColumn}`;
    card.append(make("p", `Observation ${item.observation} · Column ${column}`, "change-context"));
  } else if (item.kind.startsWith("missing_")) {
    before = item.column ?? item.observation;
    after = null;
  } else if (item.kind.startsWith("added_")) {
    before = null;
    after = item.column ?? item.observation;
  }
  const sides = make("dl", "", "evidence-sides");
  sides.append(renderSide("Before", before), renderSide("After", after));
  card.append(sides);
  if (item.required) {
    const order = item.required.ordered ? "ordered" : "unordered";
    card.append(make("p", `Policy requests ${order} levels ${JSON.stringify(item.required.levels)}`, "policy-required"));
  }
  return card;
}

function renderFindings() {
  if (!active) return;
  const status = el("status-filter").value;
  const kind = el("kind-filter").value;
  const found = active.details.filter((item) =>
    (status === "all" || status === item.status) && (kind === "all" || kind === item.kind));
  const start = pageIndex * PAGE_SIZE;
  const page = found.slice(start, start + PAGE_SIZE);
  el("change-list").replaceChildren(...page.map(renderFinding));
  el("empty-findings").hidden = !active.details.length || found.length > 0;
  el("pagination").hidden = found.length <= PAGE_SIZE;
  el("result-range").textContent = found.length
    ? `Showing ${count.format(start + 1)}–${count.format(start + page.length)} of ${count.format(found.length)} details`
    : "0 matching details";
  el("previous").disabled = pageIndex === 0;
  el("next").disabled = start + PAGE_SIZE >= found.length;
}

function showReport(report, label, example = null) {
  active = report;
  el("receipt-source").textContent = label;
  const note = el("example-note");
  note.hidden = !example;
  note.textContent = example?.note ?? "";
  el("verdict").textContent = report.compatible ? "Compatible" : "Incompatible";
  el("verdict").toggleAttribute("data-unexpected", !report.compatible);
  el("unexpected").textContent = count.format(report.unexpected);
  el("expected").textContent = count.format(report.expected);
  el("shape").textContent = report.shape.join(" → ");
  const recorded = `${count.format(report.details.length)} ${report.details.length === 1 ? "detail" : "details"}`;
  const detailText = report.countsOnly
    ? "Counts-only receipt. Individual fields, values, and observation IDs are omitted."
    : report.omitted > 0
      ? `${recorded} shown, ${count.format(report.omitted)} omitted by the report’s detail limit.`
      : report.details.length ? "All changes in the receipt are shown below." : "The receipt records no changes.";
  el("detail-note").textContent = detailText;
  el("filters").hidden = report.details.length === 0;
  el("status-filter").value = "all";
  const options = (values) => values.map(([id, label]) => {
    const option = make("option", label);
    option.value = id;
    return option;
  });
  el("kind-filter").replaceChildren(...options([
    ["all", "All types"], ...report.byKind.map(([id]) => [id, kinds[id]]),
  ]));
  el("kind-counts").replaceChildren(...report.byKind.map(([id, value]) => {
    const group = make("div");
    group.append(make("dt", kinds[id]), make("dd", count.format(value)));
    return group;
  }));
  el("fingerprints").replaceChildren(...report.fingerprints.flatMap(([key, value]) => [make("dt", key), make("dd", value)]));
  el("provenance").open = false;
  el("report").hidden = false;
  el("empty").hidden = true;
  pageIndex = 0;
  renderFindings();
}

function notice(message = "", error = false) {
  el("notice").textContent = message;
  el("notice").toggleAttribute("data-error", error);
}

el("open-local").addEventListener("click", () => el("receipt-file").click());
el("receipt-file").addEventListener("change", async (event) => {
  const input = event.currentTarget;
  const [file] = input.files;
  input.value = "";
  if (!file) return;
  const request = ++loadVersion;
  notice();
  try {
    if (file.size > MAX_BYTES) throw new Error("Choose a JSON receipt up to 32 MiB.");
    const report = readReport(await file.text());
    if (request === loadVersion) showReport(report, `Local receipt · ${file.name}`);
  } catch (error) {
    if (request === loadVersion) notice(error.message, true);
  }
});

async function loadExample(key, initial = false) {
  const example = examples[key];
  const request = ++loadVersion;
  notice();
  try {
    const response = await fetch(example.path, { credentials: "omit" });
    if (!response.ok) throw new Error("Example unavailable");
    const report = readReport(await response.text());
    if (request === loadVersion) showReport(report, example.label, example);
  } catch {
    if (request === loadVersion && !initial) notice("The worked case could not be opened. Choose a local receipt to continue.", true);
  }
}

el("open-example").addEventListener("change", (event) => {
  const select = event.currentTarget;
  const selected = select.value;
  select.value = "";
  if (Object.hasOwn(examples, selected)) loadExample(selected);
});
for (const selector of ["status-filter", "kind-filter"]) {
  el(selector).addEventListener("change", () => { pageIndex = 0; renderFindings(); });
}
el("previous").addEventListener("click", () => { pageIndex -= 1; renderFindings(); });
el("next").addEventListener("click", () => { pageIndex += 1; renderFindings(); });
if (["http:", "https:"].includes(location.protocol)) loadExample("flat", true);
