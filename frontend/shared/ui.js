"use strict";
/* Helpers shared by the doctor portal and the patient chat.
   One rule: data that comes from the server is ONLY ever inserted as text, never as HTML. */

function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k === "value") e.value = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    e.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return e;
}

/* Replace the children of `parent`. Accepts nested arrays and skips null/false, because
   replaceChildren() itself would turn an array or null into the TEXT "[object ...]" / "null". */
function fill(parent, ...kids) {
  parent.replaceChildren(...kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false));
}

function errText(res) {
  const d = res.data && res.data.detail;
  if (!d) return "Error " + res.status;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => x.msg || JSON.stringify(x)).join("; ");
  if (d.problems) return d.problems.join("; ");
  return d.message || JSON.stringify(d);
}

/* Build an api() function bound to a token getter and an "unauthorised" callback. */
function makeApi(getToken, onUnauthorized) {
  return async function api(path, { method = "GET", body, form } = {}) {
    const headers = {};
    const token = getToken();
    if (token) headers.Authorization = "Bearer " + token;
    let payload;
    if (form) payload = new URLSearchParams(form);
    else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
    let r;
    try {
      r = await fetch(path, { method, headers, body: payload });
    } catch (_) {
      return { ok: false, status: 0, data: { detail: "Cannot reach the server. Is it running?" } };
    }
    let data = null;
    try { data = await r.json(); } catch (_) { /* empty body */ }
    if (r.status === 401 && token) onUnauthorized();
    return { ok: r.ok, status: r.status, data };
  };
}
