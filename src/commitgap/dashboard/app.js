"use strict";
const $ = (s) => document.querySelector(s);
const view = $("#view");
const esc = (x) =>
  String(x ?? "—").replace(
    /[&<>"']/g,
    (m) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        m
      ],
  );
const nav = {
  overview: [
    "Overview",
    "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  ],
  new: ["New experiment", "M12 4v16 M4 12h16"],
  live: ["Live run", "M2 12h5l3-8 4 16 3-8h5"],
  history: ["History", "M4 6v5h5 M4 11a8 8 0 1 1 1 6 M12 7v5l4 2"],
  compare: ["Compare", "M5 3v18 M19 3v18 M2 8h6 M16 16h6 M12 4v16"],
  settings: [
    "Integration",
    "M8 3v5 M16 3v5 M5 8h14v3a7 7 0 0 1-14 0z M12 18v4",
  ],
};
$("#nav").innerHTML = Object.entries(nav)
  .map(
    ([id, [label, path]]) =>
      `<a href="#${id}" id="n-${id}"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg>${label}</a>`,
  )
  .join("");
let settings,
  environment,
  rows = [],
  timer,
  route,
  token = 0;
const opt = (list, val) =>
  list
    .map(
      (x) =>
        `<option ${x === val ? "selected" : ""} value="${esc(x)}">${esc(x)}</option>`,
    )
    .join("");
const badge = (s) =>
  `<span class="badge ${s === "PASS" ? "good" : s === "FAIL" ? "bad" : s === "RUNNING" ? "accent" : "warn"}">${esc(s)}</span>`;
const date = (r) =>
  new Date(r.started).toLocaleString([], {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
const title = (t, p) => `<h1>${esc(t)}</h1><p>${esc(p)}</p>`;
const stats = (items) =>
  '<div class="stats">' +
  items
    .map(
      ([label, n, desc, c]) =>
        `<div class="metric"><div class="muted">${esc(label)}</div><b class="${c || ""}">${esc(n)}</b><div class="sub">${esc(desc)}</div></div>`,
    )
    .join("") +
  "</div>";
const detail = (k, v) =>
  `<div class="details"><span class="muted">${esc(k)}</span><span>${esc(v)}</span></div>`;
const duration = (n) => (n == null ? "—" : (n / 1000).toFixed(2) + " s");
const link = (r) =>
  `<a class="accent mono" href="#report/${r.id}">${r.id.slice(0, 9)} ↗</a>`;
const button = (action, label, style = "") =>
  `<button type="button" class="${style}" data-action="${action}">${label}</button>`;
function error(e) {
  $("#notice").textContent = e.message || String(e);
}
async function api(path, data) {
  const response = await fetch(
    "/api/" + path,
    data
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CommitGap": "local",
          },
          body: JSON.stringify(data),
        }
      : {},
  );
  const result = await response.json();
  if (!response.ok)
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : "Check your inputs and try again.",
    );
  return result;
}
function table(data) {
  if (!data.length)
    return '<div class="pad muted">No matching experiments.</div>';
  return (
    '<div class="scroll"><table><thead><tr><th>Verdict</th><th>Run ID</th><th>Consumer</th><th>Scenario</th><th>Rows / expected</th><th>Started</th><th>Report</th></tr></thead><tbody>' +
    data
      .map(
        (r) =>
          `<tr><td>${badge(r.status)}</td><td>${link(r)}</td><td>${esc(r.config.project)}<div class="sub">${esc(r.config.implementation)}</div></td><td>${esc(r.config.scenario)}<div class="sub">${method(r.config)} · ${esc(r.database)} · ${esc(r.queue)}</div></td><td>${r.verification?.actual != null ? r.verification.actual + " / " + r.verification.expected : "—"}</td><td class="muted">${date(r)}</td><td><a class="accent" href="/api/runs/${r.id}?download=true">JSON ↓</a></td></tr>`,
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function method(c) {
  return c.integration === "instrumented"
    ? "Instrumented worker"
    : c.integration === "external"
      ? "External worker"
      : c.adapter === "orders"
        ? "Built-in demo"
        : "Handler adapter";
}
function quick() {
  const profile = Object.values(settings.profiles)[0];
  if (profile.integration !== "adapter")
    return `<div class="panel pad"><small>Registered application</small><h2>${esc(profile.project)} · ${method(profile)}</h2><p>Run the local consumer with its own transaction and acknowledgement logic. Choose a registered implementation and checkpoint.</p><div class="tools"><a class="primary" href="#new">Configure experiment →</a></div></div>`;
  return `<div class="panel pad"><small>Guided test · Orders</small><h2>Can a committed order be written twice?</h2><p>Exit the worker just after SQL commit, then replay the outstanding batch. Compare the same inputs with and without a unique key.</p><div class="tools">${button("vulnerable", "Run vulnerable consumer", "primary")}${button("idempotent", "Run idempotent consumer")}</div></div>`;
}
function overview() {
  const done = rows.filter((r) => ["PASS", "FAIL"].includes(r.status));
  const total = (k) => done.reduce((n, r) => n + (r.verification[k] || 0), 0);
  view.innerHTML =
    title(
      "Overview",
      environment +
        " · " +
        (rows.length
          ? "Local experiment history"
          : "Select a registered application or start the local example."),
    ) +
    stats([
      [
        "Experiments",
        rows.length,
        rows.length - done.length + " without verdict",
      ],
      [
        "Passed",
        done.filter((r) => r.status === "PASS").length,
        "Verified runs",
        "good",
      ],
      [
        "Failed",
        done.filter((r) => r.status === "FAIL").length,
        "Verified runs",
        "bad",
      ],
      [
        "Excess effects",
        total("duplicate_excess"),
        total("missing_effects") + " missing effects",
      ],
    ]) +
    (rows.length
      ? `<div class="panel"><div class="spread"><h2>Recent experiments</h2><a class="accent" href="#history">All history →</a></div>${table(rows.slice(0, 5))}</div>`
      : "") +
    quick();
}
function historyView() {
  view.innerHTML =
    title(
      "Experiment history",
      "Search by project, scenario, implementation or run ID.",
    ) +
    `<div class="tools"><input aria-label="Search" type="search" id="search" placeholder="Find an experiment…"><select id="filter" aria-label="Filter by status">${opt(["All verdicts", ...new Set(rows.map((r) => r.status))])}</select><select id="sort" aria-label="Order">${opt(["Newest first", "Oldest first", "Most excess effects"])}</select></div><div class="panel" id="results"></div>`;
  function apply() {
    const q = $("#search").value.toLowerCase();
    const a = rows.filter(
      (r) =>
        (!$("#filter").selectedIndex || r.status === $("#filter").value) &&
        [r.id, r.config.project, r.config.scenario, r.config.implementation]
          .join(" ")
          .toLowerCase()
          .includes(q),
    );
    if ($("#sort").selectedIndex === 1) a.reverse();
    if ($("#sort").selectedIndex === 2)
      a.sort(
        (a, b) =>
          (b.verification.duplicate_excess || 0) -
          (a.verification.duplicate_excess || 0),
      );
    $("#results").innerHTML = table(a);
  }
  view.oninput = apply;
  apply();
}
const fields = [
  "adapter",
  "implementation",
  "scenario",
  "events",
  "seed",
  "expected_effects",
  "timeout",
  "recovery_timeout",
];
async function launch(config) {
  await api("runs", Object.fromEntries(fields.map((k) => [k, config[k]])));
  if (route === "live") await render();
  else location.hash = "live";
}
function wizard() {
  let step = 0,
    c = { ...Object.values(settings.profiles)[0] };
  const steps = [
    "Application",
    "Consumer",
    "Failure",
    "Workload",
    "Verification",
    "Review",
  ];
  const number = (label, key, min, max) =>
    `<label>${label} · ${min}–${max}<input name="${key}" required type="number" min="${min}" max="${max}" value="${c[key]}"></label>`;
  function draw() {
    const controls = [
      `<label>Application and integration<select name="adapter">${Object.values(
        settings.profiles,
      )
        .map(
          (p) =>
            `<option value="${esc(p.adapter)}" ${p.adapter === c.adapter ? "selected" : ""}>${esc(p.project)} · ${method(p)} · ${esc(p.adapter)}</option>`,
        )
        .join(
          "",
        )}</select></label><p>Register trusted Python adapters at dashboard startup. The browser never accepts executable code.</p>`,
      `<label>Implementation<select name="implementation">${opt(settings.options[c.adapter].implementations, c.implementation)}</select></label><p>${c.adapter === "orders" ? "Vulnerable appends each delivery. Idempotent enforces a unique order key. Inbox first records the ID in a separate table in the same transaction." : "This implementation is registered by the local configuration."}</p>`,
      `<label>Checkpoint<select name="scenario">${opt(
        settings.options[c.adapter].scenarios,
        c.scenario,
      )}</select></label><div class="hint" id="explain">${esc(settings.scenarios[c.scenario])}</div>`,
      `<div class="grid">${number("Unique events", "events", 2, 1000)}${number("Seed", "seed", 0, 2147483647)}${number("Total timeout (seconds)", "timeout", 1, 120)}${number("Recovery limit (seconds)", "recovery_timeout", 1, 120)}</div><p>Use the same seed and size when comparing implementations. The total timeout also caps recovery.</p>`,
      number("Expected effects per event", "expected_effects", 1, 10) +
        detail("SQL table", c.table) +
        detail("Event identity", c.event_key) +
        detail("Value check", c.value_column || "Disabled") +
        "<p>Order consumers should write one row per unique event.</p>",
      detail("Integration", method(c)) +
        detail("Environment", environment) +
        detail("Application", c.project + " / " + c.implementation) +
        detail("Scenario", c.scenario) +
        detail("Workload", c.events + " events · seed " + c.seed) +
        detail("Expected rows", c.events * c.expected_effects) +
        detail(
          "Timeout",
          c.timeout + " s · recovery " + c.recovery_timeout + " s",
        ),
    ];
    view.innerHTML =
      title("New experiment", environment) +
      `<div class="steps">${steps.map((s, i) => `<span class="${i === step ? "now" : ""}">${i + 1} · ${s}</span>`).join("")}</div><form><div class="panel pad"><h2>${steps[step]}</h2>${controls[step]}</div><div class="spread">${step ? button("back", "← Back") : '<a href="#overview">Cancel</a>'}<button class="primary">${step === 5 ? "Run experiment" : "Continue →"}</button></div></form>`;
    if (step)
      $("[data-action=back]").onclick = () => {
        step--;
        draw();
      };
    if (step === 2)
      $("[name=scenario]").onchange = (e) =>
        ($("#explain").textContent = settings.scenarios[e.target.value]);
    $("form").onsubmit = async (e) => {
      e.preventDefault();
      for (const [k, v] of new FormData(e.target)) {
        if (k === "adapter" && c.adapter !== v) c = { ...settings.profiles[v] };
        c[k] = typeof c[k] === "number" ? Number(v) : v;
      }
      if (step === 5) {
        try {
          await launch(c);
        } catch (e) {
          error(e);
        }
      } else {
        step++;
        draw();
      }
    };
  }
  draw();
}
function timeline(r) {
  return (
    '<div class="panel pad"><h2>Failure timeline</h2><p class="sub">Observed checkpoints · ' +
    esc(r.queue) +
    ' · milliseconds from start</p><ol class="timeline">' +
    r.timeline
      .map((e) => {
        const label = Object.entries(e)
          .filter(([k]) => !["step", "ms"].includes(k))
          .map(([k, v]) => k + " " + v)
          .join(" · ");
        return `<li class="${/exit|busy|error/.test(e.step) ? "bad" : /redelivered|replacement/.test(e.step) ? "accent" : "muted"}"><code>+${e.ms}</code><div><b>${esc(e.step)}</b><div class="sub">${esc(label)}</div></div></li>`;
      })
      .join("") +
    "</ol></div>"
  );
}
function evidence(r) {
  return (
    detail("Integration", method(r.config)) +
    detail("Consumer", r.config.project + " / " + r.config.implementation) +
    detail("Checkpoint", r.config.scenario) +
    detail("Environment", r.database + " · " + r.queue) +
    detail(
      "Submitted / published",
      (r.submitted ?? "—") + " / " + (r.published ?? "—"),
    ) +
    detail("Acknowledged", r.acknowledged) +
    detail("Redeliveries", r.redelivered) +
    detail("Effects at interruption", r.effects_at_exit) +
    detail("Duration", duration(r.duration_ms)) +
    detail("Recovery", duration(r.recovery_ms)) +
    detail("Cleanup", r.cleanup)
  );
}
async function live(id) {
  const r = await api("current");
  if (token !== id) return;
  if (!r) {
    view.innerHTML = title("Live run", "No active worker.") + quick();
    return;
  }
  if (r.status !== "RUNNING") {
    if (r.phase === "finished") {
      location.hash = "report/" + r.id;
      return;
    }
    view.innerHTML = title(r.status, r.message);
    return;
  }
  const n = r.config.events + (r.config.scenario === "duplicate" ? 1 : 0);
  const pending =
    r.published == null || r.acknowledged == null
      ? "unknown"
      : Math.max(0, r.published - (r.acknowledged || 0));
  view.innerHTML =
    `<div class="spread"><h1>Live experiment</h1>${button("cancel", "Cancel run")}</div><p>${esc(r.config.scenario)} · ${esc(r.queue || environment)}</p>` +
    stats([
      ["Published", r.published ?? 0, "of " + n],
      ["Effects", r.effects, "Last SQL observation"],
      ["Redelivered", r.redelivered, "Recovery batch"],
      ["Elapsed", duration(r.duration_ms), r.phase],
    ]) +
    `<div class="panel pad"><div class="spread"><strong>ACK progress · ${r.acknowledged ?? "unobserved"} / ${n}</strong>${badge(r.status)}</div><progress aria-label="Messages acknowledged" max="${n}" ${r.acknowledged == null ? "" : 'value="' + r.acknowledged + '"'}></progress></div><div class="grid">${timeline(r)}<div class="panel pad"><h2>Worker · ${esc(r.phase)}</h2>${detail("Outstanding (inferred)", pending)}${evidence(r)}</div></div>`;
  timer = setTimeout(() => live(id).catch(error), 220);
}
function report(r) {
  const v = r.verification,
    c = r.config;
  const compatible =
    settings.profiles[c.adapter] &&
    Object.keys(c).every(
      (k) => fields.includes(k) || settings.profiles[c.adapter][k] === c[k],
    );
  const hint = v?.duplicate_excess
    ? "More rows than expected survived replay. Enforce a unique event key and write the effect in the same transaction."
    : v?.issues.length
      ? "Check missing keys, value mapping and the configured number of effects."
      : r.status === "PASS"
        ? "This workload matched the verification rules. Other failure windows and external side effects remain untested."
        : "No reliable verdict. Check the timeline, deadline and local service connectivity.";
  view.innerHTML =
    `<div class="spread"><div><div class="row"><h1>Experiment report</h1>${badge(r.status)}</div><code class="muted">${esc(r.id)}</code></div><div class="row">${compatible ? button("rerun", "Rerun") : ""}<a class="btn" href="#compare/${r.id}">Compare</a><a class="btn" href="/api/runs/${r.id}?download=true">Export JSON ↓</a></div></div>` +
    (v
      ? stats([
          ["Expected", v.expected, c.events + " unique events"],
          ["Observed", v.actual, v.unique_observed + " distinct IDs"],
          [
            "Excess",
            v.duplicate_excess,
            "Duplicate effects",
            v.duplicate_excess ? "bad" : "",
          ],
          [
            "Missing",
            v.missing_effects,
            v.missing_events + " absent IDs",
            v.missing_effects ? "bad" : "",
          ],
        ])
      : "") +
    `<div class="hint">${esc(r.message)} ${hint}</div><div class="grid">${timeline(r)}<div><div class="panel pad"><h2>Run evidence</h2>${evidence(r)}${detail("Unexpected effects", v?.unexpected_effects)}${detail("Value mismatches", v?.wrong_values)}<details><summary>Configuration &amp; manifest hash</summary><pre>${esc(JSON.stringify(c, null, 2))}</pre><code>${esc(r.workload_sha256)}</code></details></div></div></div>` +
    (v?.issues.length
      ? `<div class="panel pad"><h2>Problem events · ${v.issues.length}</h2>${v.issues.map((x) => `<details><summary><code>${esc(x.id)}</code> · ${x.actual} / ${x.expected} rows</summary>${detail("Expected value", x.expected_value)}${detail("Incorrect values", x.wrong_values.join(", ") || "None")}</details>`).join("")}</div>`
      : "");
  if (compatible)
    $("[data-action=rerun]").onclick = () => launch(c).catch(error);
}
function compare(key) {
  if (rows.length < 2) {
    view.innerHTML =
      title(
        "Compare",
        "Run at least two experiments to inspect their differences.",
      ) + quick();
    return;
  }
  const left = rows.find((r) => r.id === key) || rows[0],
    right =
      rows.find(
        (r) =>
          r.id !== left.id &&
          r.workload_sha256 === left.workload_sha256 &&
          r.config.implementation !== left.config.implementation &&
          r.config.scenario === left.config.scenario,
      ) || rows.find((r) => r !== left);
  const picker = (r, i) =>
    `<label>Run ${i}<select id="run${i}">${rows.map((x) => `<option value="${x.id}" ${x === r ? "selected" : ""}>${x.id.slice(0, 8)} · ${esc(x.config.implementation)} · ${esc(x.config.scenario)}</option>`).join("")}</select></label>`;
  view.innerHTML =
    title(
      "Compare",
      "Check the workload fingerprint before attributing differences to a fix.",
    ) +
    `<div class="grid">${picker(left, "A")}${picker(right, "B")}</div><div id="comparison"></div>`;
  function draw() {
    const [a, b] = ["A", "B"].map((x) =>
      rows.find((r) => r.id === $("#run" + x).value),
    );
    const same =
      a.workload_sha256 &&
      a.workload_sha256 === b.workload_sha256 &&
      Object.keys(a.config).every(
        (k) =>
          ["adapter", "implementation"].includes(k) ||
          a.config[k] === b.config[k],
      );
    $("#comparison").innerHTML =
      `<div class="hint">${a === b ? "Select two different runs." : same ? "Matched workload, scenario and verification settings." : "Inputs differ or could not be verified."}</div><div class="grid">${[a, b].map((r) => `<div class="panel pad"><div class="row">${badge(r.status)}${link(r)}</div>${detail("Expected rows", r.verification.expected)}${detail("Observed rows", r.verification.actual)}${detail("Excess effects", r.verification.duplicate_excess)}${detail("Missing effects", r.verification.missing_effects)}${evidence(r)}</div>`).join("")}</div>`;
  }
  view.onchange = draw;
  draw();
}
async function doctor() {
  const d = await api("doctor");
  $("#status").textContent = d.ok ? "● Checks passed" : "● Check services";
  $("#status").className = d.ok ? "good" : "warn";
  if ($("#checks"))
    $("#checks").innerHTML = ["sqlite", "postgres", "rabbitmq"]
      .map((k) => detail(k, d[k]))
      .join("");
}
function integration() {
  view.innerHTML =
    title(
      "Integration",
      "Register trusted profiles at startup. Credentials stay in the server process.",
    ) +
    `<div class="grid"><div class="panel pad"><h2>Environment</h2><div id="checks">Checking…</div><div class="tools">${button("doctor", "Check connections")}</div></div><div class="panel pad"><h2>Registered applications</h2>${Object.values(
      settings.profiles,
    )
      .map((p) => detail(p.project, method(p) + " · " + p.adapter))
      .join(
        "",
      )}<p>Mode and SQL mapping come from the startup profile. Stop the dashboard before switching profiles.</p></div></div>
 <div class="panel pad"><h2>Application-owned transactions</h2><p>Review scripts locally before registration. Choose a profile in New experiment. The external observer cannot pinpoint commit. The instrumented worker can.</p>
 <pre>commitgap dashboard --config examples/billing/commitgap.yaml --register examples/billing/external.yaml --allow-policy append --allow-policy inbox</pre>
 <pre>from commitgap.external import checkpoint

connection.commit()
checkpoint("after-commit")
channel.basic_ack(tag)</pre></div>
 <div class="panel pad"><h2>Handler integration</h2><p>Wrap your handler in a trusted local adapter. CommitGap owns the transaction and acknowledgement. Run from the repository root to try the inventory example.</p>
 <pre>commitgap run --config examples/inventory.yaml
commitgap dashboard --config examples/inventory.yaml</pre>
 <pre>from commitgap import Event, Transaction

def generate(index, rng):
    return rng.randint(1, 100)

def setup(tx, implementation):
    tx.execute("CREATE TABLE orders (event_id TEXT UNIQUE, cents INTEGER)")

def handle(tx: Transaction, event: Event, implementation: str):
    tx.execute("INSERT INTO orders VALUES (?, ?) ON CONFLICT DO NOTHING",
               (event.id, event.value))</pre>
 <p>Save as consumer.py beside commitgap.yaml. Set adapter to consumer.py. Use constant SQL and integer values. Do not commit or acknowledge in the handler.</p></div>`;
  doctor().catch(error);
}
async function render() {
  const id = ++token;
  clearTimeout(timer);
  const [page, key] = location.hash.slice(1).split("/");
  route = page || "overview";
  $("#notice").textContent = "";
  view.oninput = view.onchange = null;
  $("#crumb").textContent = nav[route]?.[0] || "Report";
  document
    .querySelectorAll("nav a")
    .forEach((a) =>
      a.classList.toggle(
        "active",
        a.id === "n-" + (route === "report" ? "history" : route),
      ),
    );
  window.scrollTo(0, 0);
  if (route === "live") return live(id);
  if (route === "new") return wizard();
  if (route === "settings") return integration();
  if (route === "report") {
    const r = await api("runs/" + key);
    if (id === token) report(r);
    return;
  }
  rows = await api("runs");
  if (id !== token) return;
  if (route === "history") historyView();
  else if (route === "compare") compare(key);
  else overview();
}
document.addEventListener("click", async (e) => {
  const action = e.target.dataset.action;
  try {
    if (["idempotent", "vulnerable"].includes(action))
      await launch({
        ...settings.profiles.orders,
        implementation: action,
        scenario: "crash-after-commit",
        expected_effects: 1,
      });
    if (action === "cancel") await api("cancel", {});
    if (action === "doctor") {
      $("#checks").textContent = "Checking…";
      await doctor();
    }
  } catch (err) {
    error(err);
  }
});
(async () => {
  settings = await api("settings");
  const mode = Object.values(settings.profiles)[0].mode;
  environment = {
    local: "SQLite · modeled delivery",
    postgres: "PostgreSQL · modeled delivery",
    rabbitmq: "PostgreSQL · RabbitMQ",
  }[mode];
  $("#mode").textContent = environment;
  window.onhashchange = () => render().catch(error);
  doctor().catch(error);
  await render();
})().catch(error);
