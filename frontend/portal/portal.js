"use strict";
/* Doctor portal. Needs /shared/ui.js (h, fill, errText, makeApi). */
const TOKEN_KEY = "portal_token";
const WHO_KEY = "portal_who";
const app = document.getElementById("app");
const whoEl = document.getElementById("who");
let token = sessionStorage.getItem(TOKEN_KEY);
let timer = null;
const api = makeApi(() => token, () => logout());

/* ---------------- login ---------------- */
function logout() {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(WHO_KEY);
  token = null;
  clearInterval(timer);
  fill(whoEl);
  showLogin();
}

function showLogin(msg) {
  const email = h("input", { type: "email", placeholder: "email", autocomplete: "username" });
  const pw = h("input", { type: "password", placeholder: "password", autocomplete: "current-password" });
  const err = h("p", { class: "err" }, msg || "");
  const go = async () => {
    err.textContent = "";
    const r = await api("/auth/login", { method: "POST", form: { username: email.value, password: pw.value } });
    if (!r.ok) { err.textContent = errText(r); return; }
    token = r.data.access_token;
    const me = await api("/auth/me");
    if (!me.ok || me.data.role !== "doctor") { token = null; err.textContent = "This portal is for doctors only."; return; }
    sessionStorage.setItem(TOKEN_KEY, token);
    sessionStorage.setItem(WHO_KEY, me.data.display_name || me.data.email);
    start();
  };
  pw.addEventListener("keydown", (ev) => { if (ev.key === "Enter") go(); });
  fill(app, h("div", { class: "card narrow" }, h("h2", {}, "Sign in"), email, pw,
    h("button", { onclick: go }, "Sign in"), err));
}

function start() {
  fill(whoEl, sessionStorage.getItem(WHO_KEY) || "", " ", h("button", { class: "link", onclick: logout }, "Sign out"));
  route();
}

/* ---------------- queue ---------------- */
const LEVEL = { urgent: "Urgent", semi_urgent: "Semi-urgent", normal: "Normal" };
const STATUS = { intake: "intake in progress" };     // other statuses are shown as they are
const SPECIALTIES = ["emergency", "cardiology", "respiratory", "neurology", "gastroenterology", "ent",
  "musculoskeletal", "urology", "dermatology", "mental_health", "general_medicine"];

async function showQueue() {
  clearInterval(timer);
  const body = h("tbody");
  const info = h("span", { class: "hint" });
  const sel = h("select", { onchange: () => load() }, h("option", { value: "" }, "All specialties"),
    SPECIALTIES.map((s) => h("option", { value: s }, s)));
  fill(app, h("h2", {}, "Waiting list"),
    h("div", { class: "bar" }, sel, h("button", { class: "secondary", onclick: () => { location.hash = "search"; } }, "Search past cases"), info),
    h("table", {}, h("thead", {}, h("tr", {},
      ["Score", "Level", "Red flag", "Specialty", "Patient", "Waiting", "Status", "Why", ""].map((t) => h("th", {}, t)))), body));

  async function load() {
    const r = await api("/doctor/queue" + (sel.value ? "?specialty=" + encodeURIComponent(sel.value) : ""));
    if (!r.ok) { info.textContent = errText(r); return; }
    info.textContent = r.data.length + " case(s) · refreshed " + new Date().toLocaleTimeString();
    fill(body, r.data.map((c) => h("tr", { class: c.red_flag_level === "hard" ? "hard" : "" },
      h("td", {}, c.triage_score ?? "?"),
      h("td", {}, h("span", { class: "badge " + c.triage_level }, LEVEL[c.triage_level] || "?")),
      h("td", {}, c.red_flag_level ? c.red_flag_level + ": " + (c.red_flag_type || "") : ""),
      h("td", {}, c.specialty || ""),
      h("td", {}, c.patient_name + " (" + c.age + c.sex + ")"),
      h("td", {}, Math.round(c.wait_minutes) + " min"),
      h("td", {}, (STATUS[c.status] || c.status) + (c.assigned_to ? " · " + c.assigned_to : "")),
      h("td", { class: "why", title: c.why.join("\n") }, c.why.slice(0, 2).join(", ")),
      h("td", {}, h("button", { onclick: () => { location.hash = "case/" + c.id; } }, "Open")))));
  }
  await load();
  timer = setInterval(load, 15000);
}

/* ---------------- one case ---------------- */
const SOAP_NAMES = { S: "Subjective", O: "Objective", A: "Assessment", P: "Plan" };
const ROLE = { user: "Patient", assistant: "Bot", system: "System" };

function statsText(meta) {
  return meta && meta.edit_stats ? " · similarity to the AI draft " + Math.round(meta.edit_stats.overall * 100) + "%" : "";
}

async function showCase(id, keep) {
  clearInterval(timer);
  const back = h("button", { class: "link", onclick: () => { location.hash = ""; } }, "← Queue");
  const res = await api("/doctor/encounters/" + id);
  if (!res.ok) { fill(app, back, h("p", { class: "err" }, errText(res))); return; }
  const d = res.data, e = d.encounter, p = d.patient, edit = d.can_edit;
  const url = "/doctor/encounters/" + id;

  const base = d.soap.final || d.soap.draft || {};
  const initial = keep || { S: base.S || "", O: base.O || "", A: base.A || "", P: base.P || "" };
  const area = {};
  const msg = h("p", { class: "msg" });
  const say = (t, bad) => { msg.textContent = t; msg.className = "msg" + (bad ? " err" : ""); };
  const snapshot = () => Object.fromEntries(Object.keys(area).map((k) => [k, area[k].value]));
  // Run an API call; on success reload the page but keep the text the doctor is typing
  const act = async (promise) => {
    const r = await promise;
    if (!r.ok) { say(errText(r), true); return r; }
    showCase(id, snapshot());
    return r;
  };

  const free = (e.status === "waiting" || e.status === "emergency") && !e.assigned_to;
  const actions = h("div", { class: "bar" }, back,
    e.status === "done" ? h("span", { class: "badge clear" }, "Signed") : null,
    free ? h("button", { onclick: () => act(api(url + "/claim", { method: "POST" })) }, "Take this case") : null,
    edit ? h("button", { class: "secondary", onclick: () => act(api(url + "/release", { method: "POST" })) }, "Release") : null,
    e.status === "intake" ? h("span", { class: "hint" }, "Read only: the patient is still answering questions. Reload to see new messages.") : null,
    !edit && !free && e.status !== "done" && e.status !== "intake" ? h("span", { class: "hint" }, "Read only: assigned to " + (e.assigned_to || "another doctor")) : null);

  /* SOAP */
  const soapBox = h("section", {}, h("h3", {}, "SOAP note"),
    h("p", { class: "hint" }, d.soap.final ? "Saved by a clinician" + statsText(d.soap.final.meta)
      : d.soap.draft ? "AI draft · source: " + ((d.soap.draft.meta || {}).source || "?") + " · check it against the transcript"
      : "No draft was generated: write the note."));
  for (const k of ["S", "O", "A", "P"]) {
    area[k] = h("textarea", { rows: k === "S" ? 8 : 5, value: initial[k], disabled: !edit });
    soapBox.append(h("label", {}, k + " · " + SOAP_NAMES[k]), area[k]);
  }
  if (edit) {
    soapBox.append(h("button", { onclick: async () => {
      const r = await api(url + "/soap", { method: "PUT", body: snapshot() });
      say(r.ok ? "Saved. Sections changed from the AI draft: " + (r.data.edit_stats.changed.join(", ") || "none") : errText(r), !r.ok);
    } }, "Save note"));
  }

  /* diagnoses */
  const dxIn = h("input", { placeholder: "Search ICD-10, e.g. otitis media" });
  const dxOut = h("div", { class: "results" });
  const dxFind = async () => {
    const r = await api("/doctor/icd/search?q=" + encodeURIComponent(dxIn.value.trim()));
    fill(dxOut, r.ok
      ? (r.data.length ? r.data.map((c) => h("button", { class: "link",
          onclick: () => act(api(url + "/diagnoses", { method: "POST", body: { code: c.code } })) }, c.code + " · " + c.display))
        : h("span", { class: "hint" }, "No match"))
      : h("span", { class: "err" }, errText(r)));
  };
  const dxBox = h("section", {}, h("h3", {}, "Diagnoses (ICD-10)"),
    h("ul", {}, d.diagnoses.map((x) => h("li", {}, x.code + " · " + x.display + " ",
      edit ? h("button", { class: "x", onclick: () => act(api(url + "/diagnoses/" + x.id, { method: "DELETE" })) }, "×") : null))),
    d.diagnoses.length ? null : h("p", { class: "hint" }, "None yet."),
    edit ? [dxIn, h("button", { class: "secondary", onclick: dxFind }, "Search"), dxOut] : null);

  /* orders */
  const oType = h("select", {}, ["lab", "imaging", "other"].map((t) => h("option", { value: t }, t)));
  const oText = h("input", { placeholder: "e.g. Complete blood count" });
  const orderBox = h("section", {}, h("h3", {}, "Orders"),
    h("ul", {}, d.orders.map((o) => h("li", {}, o.type + ": " + o.detail + " ",
      edit ? h("button", { class: "x", onclick: () => act(api(url + "/orders/" + o.id, { method: "DELETE" })) }, "×") : null))),
    d.orders.length ? null : h("p", { class: "hint" }, "None yet."),
    edit ? [oType, oText, h("button", { onclick: () => act(api(url + "/orders", { method: "POST", body: { type: oType.value, detail: oText.value } })) }, "Add order")] : null);

  /* prescriptions */
  const rxName = h("input", { placeholder: "Drug (search RxNorm, or type free text)" });
  const rxDose = h("input", { placeholder: "Dose" });
  const rxFreq = h("input", { placeholder: "Frequency" });
  const rxDur = h("input", { placeholder: "Duration" });
  const rxOut = h("div", { class: "results" });
  const rxNote = h("span", { class: "hint" });
  const rxWarn = h("div");
  let rxcui = null;
  rxName.addEventListener("input", () => { rxcui = null; rxNote.textContent = ""; });
  const rxFind = async () => {
    const r = await api("/doctor/drugs/search?q=" + encodeURIComponent(rxName.value.trim()));
    fill(rxOut, r.ok
      ? (r.data.length ? r.data.map((c) => h("button", { class: "link", onclick: () => {
          rxName.value = c.display; rxcui = c.code; rxNote.textContent = "RxCUI " + c.code; fill(rxOut);
        } }, c.display + " (" + c.tag + ")"))
        : h("span", { class: "hint" }, "No match. You can type the drug as free text (the allergy check will be limited)."))
      : h("span", { class: "err" }, errText(r)));
  };
  const sendRx = async (override) => {
    const body = { drug: rxName.value.trim(), rxcui, dose: rxDose.value.trim() || null,
      frequency: rxFreq.value.trim() || null, duration: rxDur.value.trim() || null, override_reason: override || null };
    const r = await api(url + "/prescriptions", { method: "POST", body });
    if (r.ok) { showCase(id, snapshot()); return; }
    const det = r.data && r.data.detail;
    if (r.status === 409 && det && det.code === "allergy_conflict") {
      const why = h("textarea", { rows: 2, placeholder: "Reason for prescribing despite the warning (at least 10 characters)" });
      fill(rxWarn, h("div", { class: "alert" }, h("strong", {}, "Possible allergy conflict"),
        h("ul", {}, det.warnings.map((w) => h("li", {}, w.detail))), why,
        h("button", { class: "danger", onclick: () => sendRx(why.value.trim()) }, "Prescribe anyway")));
      return;
    }
    say(errText(r), true);
  };
  const rxBox = h("section", {}, h("h3", {}, "Prescriptions"),
    h("ul", {}, d.prescriptions.map((x) => h("li", {},
      [x.drug, x.dose, x.frequency, x.duration].filter(Boolean).join(" · ") + " ",
      h("span", { class: "badge " + x.allergy_status }, x.allergy_status),
      x.override_reason ? h("div", { class: "hint" }, "Override reason: " + x.override_reason) : null,
      edit ? h("button", { class: "x", onclick: () => act(api(url + "/prescriptions/" + x.id, { method: "DELETE" })) }, "×") : null))),
    d.prescriptions.length ? null : h("p", { class: "hint" }, "None yet."),
    h("p", { class: "hint" }, "The allergy check uses a small demo table and is not a substitute for pharmacist review."),
    edit ? [rxName, h("button", { class: "secondary", onclick: rxFind }, "Search RxNorm"), rxNote, rxOut,
      rxDose, rxFreq, rxDur, h("button", { onclick: () => sendRx(null) }, "Add prescription"), rxWarn] : null);

  /* sign */
  const deferred = h("input", { type: "checkbox" });
  const confirmBox = h("input", { type: "checkbox" });
  const signBox = h("section", {}, h("h3", {}, "Sign and close"),
    h("label", {}, deferred, " Diagnosis deferred (no ICD-10 code yet)"),
    h("label", {}, confirmBox, " I reviewed the note, orders and prescriptions"),
    h("button", { class: "danger", onclick: async () => {
      const r = await api(url + "/sign", { method: "POST", body: { confirm: confirmBox.checked, diagnosis_deferred: deferred.checked } });
      if (r.ok) showCase(id, snapshot()); else say(errText(r), true);
    } }, "Sign and close case"));
  const signed = e.status === "done"
    ? h("section", {}, h("strong", {}, "Signed"), " by " + (d.soap.verified_by_name || "?") + " at " + new Date(d.soap.verified_at).toLocaleString()) : null;

  /* right column */
  const allergyBox = p.allergies.length
    ? h("div", { class: "alert" }, h("strong", {}, "Allergies: "),
        p.allergies.map((a) => a.substance + (a.reaction ? " (" + a.reaction + ")" : "")).join("; "))
    : h("p", { class: "hint" }, "No allergies on the chart: confirm with the patient.");
  const flagBox = e.red_flag_level
    ? h("div", { class: "alert" }, "Red flag (" + e.red_flag_level + "): " + (e.red_flag_type || "") + " via " + (e.red_flag_source || "?")) : null;
  const patientBox = h("section", {}, h("h3", {}, p.name + " · " + p.age + p.sex),
    h("p", {}, h("span", { class: "badge " + e.triage_level }, (LEVEL[e.triage_level] || "?") + " " + (e.triage_score ?? "?") + "/100"),
      " " + (e.specialty || ""), " · ", STATUS[e.status] || e.status, e.assigned_to ? " · " + e.assigned_to : ""),
    flagBox, allergyBox,
    h("h3", {}, "History"),
    p.history.length ? h("ul", {}, p.history.map((x) => h("li", {}, x.type + ": " + x.description + (x.year ? " (" + x.year + ")" : "")))) : h("p", { class: "hint" }, "None recorded."),
    h("h3", {}, "Why this priority"),
    h("ul", {}, e.triage_reasons.filter((r) => r.points).map((r) => h("li", {}, r.factor + " +" + r.points + ": " + r.detail))),
    h("p", { class: "hint" }, "A hint for ordering the queue from what the patient said. It is not a clinical triage."));
  const extractedBox = h("section", {}, h("h3", {}, "Extracted data (verify)"), h("pre", {}, JSON.stringify(d.extracted, null, 2)));
  const transcriptBox = h("section", {}, h("h3", {}, "Transcript"),
    d.transcript.map((t) => h("div", { class: "line " + t.role }, h("b", {}, ROLE[t.role] || t.role), ": ", t.content)));

  fill(app, actions, msg, signed,
    h("div", { class: "grid" },
      h("div", {}, soapBox, dxBox, orderBox, rxBox, edit ? signBox : null),
      h("div", {}, patientBox, extractedBox, transcriptBox)));
}


/* ---------------- search past cases ---------------- */
function ageText(band) {
  if (band === null || band === undefined) return "";
  return band >= 90 ? "age 90+" : "age " + band + "-" + (band + 4);
}

async function showSearch() {
  clearInterval(timer);
  const back = h("button", { class: "link", onclick: () => { location.hash = ""; } }, "← Queue");
  const q = h("input", { placeholder: "e.g. male patients over 50 with an adverse reaction to amoxicillin" });
  const info = h("p", { class: "hint" });
  const out = h("div");
  const hit = (x) => h("section", {},
    h("div", { class: "bar" }, h("span", { class: "badge normal" }, "score " + x.score),
      [ageText(x.age_band), x.sex, x.specialty, (x.icd10 || []).join(", ")].filter(Boolean).join(" · ")),
    h("p", {}, x.snippet || ""),
    h("p", { class: "hint" }, "Drugs: " + ((x.drugs || []).join(", ") || "none")),
    h("button", { onclick: () => { location.hash = "case/" + x.encounter_id; } }, "Open case"));
  const go = async () => {
    const text = q.value.trim();
    if (text.length < 3) { info.textContent = "Type at least 3 characters."; return; }
    info.textContent = "Searching…";
    fill(out);
    const r = await api("/doctor/search?q=" + encodeURIComponent(text) + "&limit=10");
    if (!r.ok) { info.textContent = errText(r); return; }
    const parts = Object.entries(r.data.filters).map(([k, v]) => k + ": " + (Array.isArray(v) ? v.join(", ") : v));
    info.textContent = r.data.results.length + " result(s). Interpreted as: " +
      (parts.length ? parts.join(" · ") : "no filters (meaning only)");
    fill(out, r.data.results.length ? r.data.results.map(hit) : h("p", { class: "hint" }, "No matching signed cases."));
  };
  q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") go(); });
  fill(app, back, h("h2", {}, "Search past cases"), h("div", { class: "bar" }, q, h("button", { onclick: go }, "Search")),
    h("p", { class: "hint" }, "Searches anonymised notes of signed cases. Ages are matched in 5-year bands. Opening a case is logged."),
    info, out);
  q.focus();
}

/* ---------------- routing ---------------- */
function route() {
  if (!token) return showLogin();
  if (location.hash === "#search") return showSearch();
  const mt = location.hash.match(/^#case\/([0-9a-f-]{36})$/i);
  if (mt) showCase(mt[1]); else showQueue();
}
window.addEventListener("hashchange", route);
if (token) start(); else showLogin();
