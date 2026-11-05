"use strict";
/* Patient intake chat. Needs /shared/ui.js (h, fill, errText, makeApi).
   Flow: sign in -> consent -> safety questions (Yes/No) -> chat -> done or locked. */
const EMERGENCY_NUMBER = "115";   // keep in sync with EMERGENCY_NUMBER in the backend .env
const TOKEN_KEY = "chat_token";
const WHO_KEY = "chat_who";
const app = document.getElementById("app");
const whoEl = document.getElementById("who");
document.getElementById("emergency").textContent = EMERGENCY_NUMBER;
let token = sessionStorage.getItem(TOKEN_KEY);
let encounterId = null;
const api = makeApi(() => token, () => logout("Your session expired. Please sign in again."));

/* ---------------- login ---------------- */
function logout(msg) {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(WHO_KEY);
  token = null;
  encounterId = null;
  fill(whoEl);
  showLogin(msg);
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
    if (!me.ok || me.data.role !== "patient") { token = null; err.textContent = "This page is for patients. Doctors use /portal/."; return; }
    sessionStorage.setItem(TOKEN_KEY, token);
    sessionStorage.setItem(WHO_KEY, me.data.display_name || me.data.email);
    start();
  };
  pw.addEventListener("keydown", (ev) => { if (ev.key === "Enter") go(); });
  fill(app, h("div", { class: "card narrow" }, h("h2", {}, "Sign in"), email, pw,
    h("button", { onclick: go }, "Sign in"), err));
}

function start() {
  fill(whoEl, sessionStorage.getItem(WHO_KEY) || "", " ", h("button", { class: "link", onclick: () => logout() }, "Sign out"));
  showConsent();
}

/* ---------------- consent ---------------- */
function showConsent() {
  const box = h("input", { type: "checkbox" });
  const err = h("p", { class: "err" });
  const go = h("button", { disabled: true }, "Start intake");
  box.addEventListener("change", () => { go.disabled = !box.checked; });
  go.addEventListener("click", async () => {
    err.textContent = "";
    go.disabled = true;
    const r = await api("/encounters", { method: "POST" });
    if (!r.ok) { err.textContent = errText(r); go.disabled = !box.checked; return; }
    encounterId = r.data.encounter_id;
    showScreening();
  });
  fill(app, h("div", { class: "card" }, h("h2", {}, "Before you start"),
    h("ul", {},
      h("li", {}, "This is an automated assistant. It does not diagnose and it is not a doctor."),
      h("li", {}, "It collects information so a doctor can prepare for your visit."),
      h("li", {}, "A doctor will read and check everything you write."),
      h("li", {}, "Do not type your name, phone number or address."),
      h("li", {}, "If you think this is an emergency, call " + EMERGENCY_NUMBER + " now.")),
    h("label", { class: "consent" }, box, h("span", {}, "I understand, and I agree that my answers are shared with the care team.")),
    go, err,
    h("p", { class: "hint" }, "Demo only: a real service needs a legal consent text that is recorded on the server.")));
}

/* ---------------- safety questions ---------------- */
async function showScreening() {
  const r = await api("/encounters/screening");
  if (!r.ok) { fill(app, h("div", { class: "card" }, h("p", { class: "err" }, errText(r)))); return; }
  const qs = r.data.questions;
  const picked = {};
  const submit = h("button", { disabled: true }, "Continue");
  const err = h("p", { class: "err" });
  const rows = qs.map((q) => {
    const choose = (val) => { picked[q.id] = val; submit.disabled = Object.keys(picked).length !== qs.length; };
    return h("div", { class: "q" }, h("div", {}, q.text),
      h("div", { class: "choices" },
        h("label", {}, h("input", { type: "radio", name: "q_" + q.id, onchange: () => choose(true) }), "Yes"),
        h("label", {}, h("input", { type: "radio", name: "q_" + q.id, onchange: () => choose(false) }), "No")));
  });
  submit.addEventListener("click", async () => {
    err.textContent = "";
    submit.disabled = true;
    const s = await api("/encounters/" + encounterId + "/screening", { method: "POST", body: { answers: picked } });
    if (s.status === 423 || (s.ok && s.data.locked)) { showLocked(s.data.message); return; }
    if (s.ok && s.data.screening_done) { showChat(s.data.greeting); return; }
    err.textContent = errText(s);
    submit.disabled = false;
  });
  fill(app, h("div", { class: "card" }, h("h2", {}, "Quick safety check"),
    h("p", { class: "hint" }, "Answer every question."), rows, h("div", { class: "q" }, submit, err)));
}

/* ---------------- the chat ---------------- */
function showChat(greeting) {
  const log = h("div", { class: "log", role: "log", "aria-live": "polite" });
  const input = h("textarea", { rows: 2, maxlength: 2000, placeholder: "Type your answer…" });
  const send = h("button", {}, "Send");
  const typing = h("div", { class: "msg bot typing" }, "The assistant is typing…");
  let busy = false;

  const add = (kind, text) => { log.append(h("div", { class: "msg " + kind }, text)); log.scrollTop = log.scrollHeight; };
  const setBusy = (b) => {
    busy = b; input.disabled = b; send.disabled = b;
    if (b) { log.append(typing); log.scrollTop = log.scrollHeight; } else typing.remove();
  };
  const close = (card) => { input.disabled = true; send.disabled = true; app.append(card); };

  async function submit() {
    const text = input.value.trim();
    if (!text || busy) return;
    add("me", text);
    input.value = "";
    setBusy(true);
    const r = await api("/encounters/" + encounterId + "/messages", { method: "POST", body: { content: text } });
    setBusy(false);

    if (r.status === 423 || (r.ok && r.data.locked)) {            // red flag: the server locked the chat
      add("alert", r.data.message);
      close(h("div", { class: "card" }, h("p", {}, "This chat is closed. Please call " + EMERGENCY_NUMBER + " or go to the nearest emergency room.")));
      return;
    }
    if (r.ok) {
      if (r.data.warning) add("notice", r.data.warning);
      add("bot", r.data.message);
      if (r.data.done) close(h("div", { class: "card" }, h("p", {}, "Your intake is complete. A doctor will see you soon."),
        h("button", { class: "secondary", onclick: showConsent }, "Start a new intake")));
      else input.focus();
      return;
    }
    add("error", errText(r));
    if (r.status === 409) {                                       // nothing more can be sent to this intake
      close(h("div", { class: "card" }, h("button", { class: "secondary", onclick: showConsent }, "Start a new intake")));
      return;
    }
    input.value = text;                                           // 429 / 503 / network: let the patient retry
    input.focus();
  }

  send.addEventListener("click", submit);
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); submit(); } });
  fill(app, h("div", {}, log, h("div", { class: "composer" }, input, send)));
  add("bot", greeting);
}

/* ---------------- locked at the safety questions ---------------- */
function showLocked(message) {
  fill(app, h("div", { class: "card" }, h("div", { class: "msg alert" }, message),
    h("p", {}, "This intake is closed. Please call " + EMERGENCY_NUMBER + " or go to the nearest emergency room."),
    h("button", { class: "secondary", onclick: () => logout() }, "Sign out")));
}

if (token) start(); else showLogin();
