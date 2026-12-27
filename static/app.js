const $ = id => document.getElementById(id);
let token = sessionStorage.getItem("t"), me;
async function api(url, opt = {}) {
  opt.headers = { ...opt.headers, Authorization: "Bearer " + token };
  const r = await fetch(url, opt);
  if (r.status === 401 && url !== "/api/login") logout();
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(typeof e.detail === "string" ? e.detail : "Error " + r.status); }
  return r;
}
const json = body => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
function logout() { sessionStorage.clear(); location.reload(); }
async function start() {
  me = await (await api("/api/me")).json();
  $("login").hidden = true; $("app").hidden = false; $("out").hidden = false;
  $("who").textContent = `${me.tenant} | ${me.name} (${me.role})`;
  $("up").hidden = me.role !== "admin";
  $("chpw").hidden = false;
  await docs();
  if (me.role === "admin" || me.role === "hr") await dash();
}
async function docs() {
  const list = await (await api("/api/documents")).json();
  $("docs").replaceChildren(...list.map(d => {
    const li = document.createElement("li");
    li.textContent = `${d.filename} [${d.everyone ? "sab" : "selected"}]`;
    if (me.role === "admin") {
      const b = document.createElement("button"); b.textContent = "x";
      b.onclick = async () => { if (!confirm("Delete " + d.filename + "?")) return; await api("/api/documents/" + d.id, { method: "DELETE" }); await docs(); await dash(); };
      li.append(btn(d.everyone ? "Restrict" : "Share all", async () => { await api(`/api/documents/${d.id}/everyone`, { method: "POST" }); await docs(); await dash(); }), b);
    }
    return li;
  }));
}
function bubble(text, cls = "") {
  const d = document.createElement("div"); d.className = "msg " + cls; d.textContent = text;
  $("chat").append(d); d.scrollIntoView(); return d;
}
$("login").onsubmit = async e => {
  e.preventDefault();
  try { token = (await (await api("/api/login", json({ login_id: $("email").value, password: $("pw").value }))).json()).token;
        sessionStorage.setItem("t", token); await start(); }
  catch (x) { $("err").textContent = x.message; }
};
$("out").onclick = logout;
$("up").onsubmit = async e => {
  e.preventDefault();
  const f = new FormData(); f.append("file", $("file").files[0]); f.append("everyone", $("everyone").checked);
  try { const r = await (await api("/api/documents", { method: "POST", body: f })).json();
        $("msg").textContent = `Uploaded (${r.chunks} chunks)`; await docs(); await dash(); }
  catch (x) { $("msg").textContent = x.message; }
};
$("ask").onsubmit = async e => {
  e.preventDefault();
  const q = $("q").value; $("q").value = ""; bubble(q, "me");
  const out = bubble("Searching...");
  try {
    const reader = (await api("/api/chat", json({ question: q }))).body.getReader(), dec = new TextDecoder();
    let buf = "", text = "";
    for (;;) {
      const { value, done } = await reader.read(); if (done) break;
      buf += dec.decode(value, { stream: true });
      const parts = buf.split("\n\n"); buf = parts.pop();
      for (const p of parts) {
        const d = JSON.parse(p.slice(6));
        if (d.token) out.textContent = text += d.token;
        if (d.sources?.length) { const s = document.createElement("small"); s.textContent = "Sources: " + d.sources.join(", ") + (d.cached ? " (cached)" : ""); out.append(s); }
      }
    }
  } catch (x) { out.textContent = x.message; }
};
function btn(text, fn) { const b = document.createElement("button"); b.type = "button"; b.textContent = text; b.onclick = fn; return b; }
function showCred(c) { $("cred").textContent = `Ye sirf abhi dikhega, employee ko de dein:\nLogin ID: ${c.login_id}\nPassword: ${c.password}`; }
let selected;
async function dash() {
  const users = await (await api("/api/users")).json(), files = await (await api("/api/documents")).json();
  $("dash").hidden = false; $("access").hidden = true;
  $("dtitle").textContent = me.role === "admin" ? "Admin dashboard" : "HR dashboard (mere employees)";
  const count = r => users.filter(u => u.role === r).length;
  $("stats").textContent = `Users: ${users.length} | HR: ${count("hr")} | Employee: ${count("employee")} | Staff: ${count("staff")} | Files: ${files.length}`;
  const roles = me.role === "admin" ? ["employee", "staff", "hr"] : ["employee", "staff"];
  $("nrole").replaceChildren(...roles.map(r => new Option(r, r)));
  $("users").replaceChildren(...users.map(u => {
    const tr = document.createElement("tr");
    for (const v of [u.title ? `${u.name} (${u.title})` : u.name, u.login_id, u.role, u.active ? "active" : "blocked"]) tr.insertCell().textContent = v;
    tr.insertCell().append(
      btn("Files", () => {
        selected = u.id; $("access").hidden = false; $("atitle").textContent = "File access: " + u.name;
        $("boxes").replaceChildren(...files.map(f => {
          const l = document.createElement("label"), c = document.createElement("input");
          c.type = "checkbox"; c.value = f.id; c.checked = !!f.everyone || u.doc_ids.includes(f.id); c.disabled = !!f.everyone;
          l.append(c, f.filename + (f.everyone ? " (sabko)" : "")); return l;
        }));
      }),
      btn("Reset password", async () => showCred(await (await api(`/api/users/${u.id}/reset`, { method: "POST" })).json())),
      btn(u.active ? "Block" : "Unblock", async () => { await api(`/api/users/${u.id}/toggle`, { method: "POST" }); await dash(); }));
    return tr;
  }));
}
$("save").onclick = async () => {
  const ids = [...$("boxes").querySelectorAll("input:checked:not(:disabled)")].map(c => Number(c.value));
  await api(`/api/users/${selected}/access`, { ...json({ doc_ids: ids }), method: "PUT" });
  await dash(); $("cred").textContent = "Access save ho gaya.";
};
$("add").onsubmit = async e => {
  e.preventDefault();
  try { const c = await (await api("/api/users", json({ name: $("nname").value, title: $("ntitle").value, role: $("nrole").value }))).json();
        $("add").reset(); await dash(); showCred(c); }
  catch (x) { $("cred").textContent = x.message; }
};
$("forgotLink").onclick = e => { e.preventDefault(); $("login").hidden = true; $("forgot").hidden = false; };
$("forgot").onsubmit = async e => {
  e.preventDefault();
  try { const r = await (await api("/api/forgot", json({ login_id: $("fid").value, recovery_key: $("fkey").value, new_password: $("fpw").value }))).json();
        $("fmsg").textContent = "Password badal gaya. NAYI recovery key likh lein: " + r.recovery_key; }
  catch (x) { $("fmsg").textContent = x.message; }
};
$("chpw").onclick = async () => {
  const old_password = prompt("Purana password"); if (!old_password) return;
  const new_password = prompt("Naya password (min 8)"); if (!new_password) return;
  try { await api("/api/password", json({ old_password, new_password })); alert("Badal gaya, dobara login karein"); logout(); }
  catch (x) { alert(x.message); }
};
if (token) start();
