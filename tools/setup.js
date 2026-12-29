/* The setup page. desk.py puts this file into desk.html, before the desk's own script, and only on this computer. */
const PLAIN = "Personal, non-commercial family history research";
const USES = [PLAIN, "Research for a local historical society or library", "Teaching family history in a classroom"];
const REPO = "https://github.com/starl3xx/ethical-genealogy-agent-kit";
const AREA = Object.fromEntries((data.setup?.facts.places || []).map(([id, label, group]) => [id, { label, group }]));
/* What the person types here stays in this browser. A key stays only in memory, until it is saved in .env. */
const U = { now: data.setup?.now, me: null, secret: {}, open: {}, said: {}, busy: {}, turn: 0, sent: 0, wait: Promise.resolve() };

const words = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const days = (iso) => Math.floor((Date.now() - new Date(iso)) / 86400000);
const mine = (areas) => !areas.length || areas.some((a) => U.now.areas.includes(a));
const web = (href, text, cls = "") => h("a" + cls, { href, target: "_blank", rel: "noopener noreferrer" }, text, cls ? h("span", { "aria-hidden": "true" }, "↗") : null);
const goodMail = () => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(U.me.email || "");
function fill(text) {
  const me = U.me, name = [me.first, me.last].filter(Boolean).join(" ");
  const use = me.use || PLAIN;
  return text.replace(/\{(\w+)\}/g, (_, key) => ({ first: me.first, last: me.last, name, email: me.email, use }[key] || "")).replace(/ +$/gm, "").trim();
}

/* An answer that left before the last click does not know that click yet. */
const clicksAreSaved = () => U.turn === U.sent;
function accept(next) { U.now = clicksAreSaved() ? next : { ...next, areas: U.now.areas }; }

/* ---------- the six steps ---------- */
function steps() {
  const now = U.now, keys = data.setup.facts.keys, left = now.skills.filter(([, there]) => !there).length;
  const forMe = keys.filter((k) => k.areas.length && mine(k.areas)), got = forMe.filter((k) => ["works", "saved"].includes(now.keys[k.id].state)).length;
  return [
    ["places", "Places", now.areas.length > 0, now.areas.length ? words(now.areas.length, "chosen", "chosen") : ""],
    ["skills", "Skills", now.areas.length > 0 && !left, now.areas.length ? (left ? `${left} to add` : "in place") : ""],
    ["open", "Works now", null, ""],
    ["keys", "Free keys", now.areas.length > 0 && got === forMe.length, !now.areas.length ? "" : forMe.length ? `${got} of ${forMe.length}` : "none needed"],
    ["rules", "Rules", now.rules === "kit", { kit: "in place", own: "your own", unread: "one line left", none: "" }[now.rules]],
    ["start", "Start", null, ""],
  ];
}
function showStep(id, slowly) {
  $("s-" + id)?.scrollIntoView({ behavior: slowly && !matchMedia("(prefers-reduced-motion: reduce)").matches ? "smooth" : "auto" });
}
function drawSetup() {
  U.me ??= store.get("me", {});
  const list = steps(), done = list.filter((s) => s[2]).length;
  const link = ([id, label, ok, note]) => h("li", {}, h("a" + (ok ? ".ok" : ""), { href: "#/setup/" + id, onclick: () => showStep(id, true) },
    h("i" + (ok === null ? ".any" : ""), { "aria-hidden": "true" }, ok ? "✓" : ok === null ? "•" : ""), label, note ? h("span.soft.small", {}, note) : null));
  return h("div.split.setup", {},
    h("aside.panel", { "aria-label": "Steps" }, h("ol.steps", {}, list.map(link)),
      h("div.meter", { role: "img", "aria-label": `${done} of 4 steps are done` }, h("i", { style: `width:${done * 25}%` }))),
    h("div.cards", {}, U.now.demo ? h("div.notice", { style: "margin:0" }, h("p", {}, "This is the demo, so nothing here is saved. Your own page opens with ", h("code", {}, "python3 tools/setup.py open")), copyButton("python3 tools/setup.py open", "Copy the command")) : null,
      U.now.problem ? h("p.doubt", { role: "alert" }, U.now.problem) : null,
      U.now.low && !U.open.storage ? h("div.notice", { style: "margin:0" }, h("p", {}, "This disk is nearly full. Old copies and downloads of your agents may be the reason."), h("button.ghost.tiny", { type: "button", onclick: () => { U.open.storage = true; loadStorage(); showStep("storage", true); } }, "Show what takes space")) : null,
      placesStep(), skillsStep(), openStep(), keysStep(), rulesStep(), startStep(), storagePart()));
}
const step = (id, number, title, lead, ...kids) => h("section.panel.step", { id: "s-" + id }, h("h2", {}, h("span.no", { "aria-hidden": "true" }, number), title), lead ? h("p.soft", {}, lead) : null, ...kids);

/* Every request that changes something answers with the new state of the whole page. */
async function ask(path, body, name) {
  if (name) { U.busy[name] = true; draw(); }
  try { return await post("/setup/" + path, body || {}); }
  catch (err) { toast(err.message); return null; }
  finally { if (name) delete U.busy[name]; draw(); }
}

/* ---------- 1 ---------- */
function toggle(id) {
  const has = U.now.areas.includes(id), next = has ? U.now.areas.filter((a) => a !== id) : [...U.now.areas, id], turn = ++U.turn;
  U.now = { ...U.now, areas: next }; draw();
  U.wait = U.wait.then(async () => { // one after the other, and only the last click counts
    if (turn === U.turn && !await ask("choose", { areas: next })) U.now.rev = ""; // not saved: the next look at the server puts it right
    if (turn === U.turn) U.sent = turn;
  });
}
function placesStep() {
  const groups = [...new Set(data.setup.facts.places.map((p) => p[2]))];
  const chip = ([id, label]) => h("button.chip", { type: "button", id: "a-" + id, "aria-pressed": String(U.now.areas.includes(id)), onclick: () => toggle(id) }, label);
  const set = (group) => { const list = data.setup.facts.places.filter((p) => p[2] === group); return h("div.group", { role: "group", "aria-label": group }, h("h3", {}, group), h("div.chips", {}, list.map(chip))); };
  const far = ["Latin America", "Peoples in many countries", "Middle East and Africa", "Asia and the Pacific"], isFar = (g) => far.includes(g);
  const count = far.reduce((n, g) => n + data.setup.facts.places.filter((p) => p[2] === g && U.now.areas.includes(p[0])).length, 0);
  return step("places", 1, "Where did your family live?", "Choose every place that you want to work on now, and the subjects that you like. You can change this at any time.",
    groups.filter((g) => !isFar(g) && g !== "Subjects").map(set),
    h("details", { open: U.open.far ?? count > 0, ontoggle: (e) => { U.open.far = e.target.open; } }, h("summary", {}, "More places", count ? h("b", {}, ` · ${count} chosen`) : null), groups.filter(isFar).map(set)),
    set("Subjects"));
}

/* ---------- 2 ---------- */
function skillsStep() {
  const now = U.now, all = data.setup.facts.skills, left = now.skills.filter(([, there]) => !there), job = now.job;
  const row = ([name, there]) => { const s = all[name], why = s.always ? "for every family" : "for " + s.for.filter((a) => now.areas.includes(a)).map((a) => AREA[a].label).join(", ");
    return h("li", {}, h("i" + (there ? ".ok" : ""), { title: there ? "In place" : "Not in place yet", role: "img", "aria-label": there ? "In place" : "Not in place yet" }, there ? "✓" : ""), h("div", {}, h("b", {}, s.title), " ", h("span.soft", {}, s.text), h("small", {}, why, " · ", web(s.link, "Read it")), s.note ? h("small.warn", {}, "The kit adds a rule for your agents: what they may not do with it.") : null)); };
  const lead = "A skill is a guide that your agents read: which archives a country has, and how to use them.";
  if (!now.areas.length) return step("skills", 2, "Skills for those places", lead, h("p", {}, "Choose a place first."));
  return step("skills", 2, "Skills for those places", lead,
    job.running ? h("div.said.wait", { role: "status" }, h("p", {}, h("b", {}, `Adding ${Math.min(job.done + 1, job.of)} of ${job.of}`), job.now ? h("span.soft", {}, ` · ${job.now} is in place`) : null), h("div.meter", {}, h("i", { style: `width:${Math.max(4, job.done / job.of * 100)}%` })))
      : left.length ? h("div.acts", {}, h("button.btn", { type: "button", id: "get-skills", disabled: U.busy.skills, onclick: () => ask("skills", {}, "skills") }, `Add or update ${words(left.length, "skill", "skills")}${U.now.folder ? ` to “${U.now.folder}”` : ""}`), copyButton("Run “python3 tools/setup.py skills” and tell me when the skills are in place.", "Or let your agent do it"))
        : h("p.said", {}, h("b", {}, "All skills are in place."), " An agent that is open now may need a new chat to see them."),
    job.problems.length ? h("div.doubt", {}, h("p", {}, "This did not work:"), job.problems.map((p) => h("p.small", {}, p))) : null,
    now.skills.length > 16 ? h("p.doubt.small", {}, "This is a lot to read for an agent. It works better with only the places that you work on now.") : null,
    h("ul.skills", {}, now.skills.map(row)),
    treePart(),
    h("details", {}, h("summary", {}, "Who wrote these skills?"), h("p.small.soft", {}, "Other people did, and they share them for free: ", data.setup.facts.sources.map((s, i) => [i ? ", " : "", web(`https://github.com/${s.repo}`, s.repo), ` (${s.license})`]), ". The kit takes one fixed version of each, and compares every file with its fingerprint before an agent can read it.")));
}

/* ---------- 3 ---------- */
function openStep() {
  const doors = data.setup.facts.doors.filter((d) => mine(d.areas));
  return step("open", 3, "What works now, without a key", "Copy a sentence into the chat with your agent, and change the names.",
    h("ul.more", {}, doors.map((d) => h("li", {}, h("div", {}, h("b", {}, d.name), " ", h("span.soft", {}, d.text), h("p.quote.small", {}, `“${d.try}”`)), copyButton(d.try, "Copy")))));
}

/* ---------- 4 ---------- */
const STATE = { works: ["Works", ".ok"], saved: ["Saved", ".ok"], refused: ["Not accepted", ".warn"], asked: ["Waiting", ".wait"], none: ["", ""] };
function meBox() {
  const input = (key, label, extra = {}) => { const el = h("input", { type: "text", id: "me-" + key, autocomplete: extra.fill, inputmode: extra.mode, placeholder: extra.hint, oninput: (e) => { U.me[key] = e.target.value.trim(); store.set("me", U.me); clearTimeout(U.soon); U.soon = setTimeout(draw, 400); } }); el.value = U.me[key] || ""; return h("label.field", {}, h("b", {}, label), el); };
  return h("div.me", {}, h("div.pair", {}, input("first", "First name", { fill: "given-name" }), input("last", "Last name", { fill: "family-name" })),
    h("div.pair", {}, input("email", "Email", { fill: "email", mode: "email", hint: "you@example.com" }),
      h("label.field", {}, h("b", {}, "What do you use it for?"), h("select", { id: "me-use", onchange: (e) => { U.me.use = e.target.value; store.set("me", U.me); draw(); } }, USES.map((u) => h("option", { value: u, selected: (U.me.use || PLAIN) === u }, u))))),
    h("p.small.soft", {}, "The emails and answers below use this. It stays in this browser: your agents cannot see it, and nothing is sent before you press a button."));
}
function askPart(k) {
  const url = k.how === "post" ? k.url + encodeURIComponent(U.me.email || "").replace(/'/g, "%27") : k.url, ready = goodMail();
  const need = () => { toast("Write your email address first"); $("me-email")?.focus(); };
  const waits = U.now.keys[k.id].state === "asked";
  const did = h("button.ghost.tiny", { type: "button", onclick: () => ask("asked", { id: k.id, yes: !waits }) }, waits ? "I did not ask for it" : "I asked for it, now I wait");
  if (k.how === "post") return [
    h("div.acts", {}, ready ? h("form", { method: "post", action: url, target: "_blank", rel: "noopener noreferrer" }, h("button.btn", {}, k.button, h("span", { "aria-hidden": "true" }, "↗"))) : h("button.btn", { type: "button", onclick: need }, k.button), did),
    h("p.small.soft", {}, k.after),
    ready ? h("details", {}, h("summary", {}, "The page shows an error?"), h("p.small", {}, "Paste this line in a terminal. It asks for the same key."), h("code.query", {}, `curl -X POST "${url}"`), h("div.acts", { style: "margin-top:8px" }, copyButton(`curl -X POST "${url}"`, "Copy the line"))) : null];
  if (k.how === "mail") {
    const body = fill(k.body), mail = `mailto:${k.to}?subject=${encodeURIComponent(k.subject)}&body=${encodeURIComponent(body)}`;
    return [
      h("div.acts", {}, ready ? h("a.btn", { href: mail }, "Open the email") : h("button.btn", { type: "button", onclick: need }, "Open the email"), k.other ? web(k.other[1], k.other[0], ".ghost") : null, did),
      h("p.small.soft", {}, "It opens in your mail program, and you send it yourself. ", k.after),
      h("details", { open: U.open["mail-" + k.id], ontoggle: (e) => { U.open["mail-" + k.id] = e.target.open; } }, h("summary", {}, "See or copy the email"), formFields([["To", k.to], ["Subject", k.subject]]), h("p.quote.letter", {}, body), copyButton(body, "Copy the text"))];
  }
  const all = k.fields.map(([name, text]) => [name, fill(text)]).filter(([, value]) => value);
  return [
    h("div.acts", {}, web(k.url, k.button, ".btn"), k.other ? web(k.other[1], k.other[0], ".ghost") : null, did),
    k.fields.length ? h("dl.form", {}, k.fields.map(([name, text, tip]) => { const value = fill(text); return h("div", {}, h("dt", {}, name), h("dd" + (value ? "" : ".soft"), {}, value || tip || "Write it above first"), value ? copyButton(value) : h("span")); })) : null,
    all.length > 1 ? copyButton(all.map((pair) => pair.join(": ")).join("\n"), "Copy all answers") : null,
    h("p.small.soft", {}, k.after)];
}
function keyCard(k) {
  const now = U.now.keys[k.id], [label, cls] = STATE[now.state], has = ["works", "saved", "refused"].includes(now.state), said = U.said[k.id];
  const save = async () => {
    const value = U.secret[k.id] || "";
    if (!value.trim()) { toast("Paste the key first"); return $("k-" + k.id)?.focus(); }
    const out = await ask("key", { id: k.id, value }, k.id);
    if (!out) return;
    delete U.secret[k.id]; U.said[k.id] = out.doubt ? [null, out.doubt] : null; U.open["key-" + k.id] = true; draw();
    if (!out.doubt) tryIt();
  };
  const tryIt = async () => { const out = await ask("check", { id: k.id }, k.id); if (out) { U.said[k.id] = [out.works, out.words]; draw(); } };
  const show = !!U.open["see-" + k.id];
  const box = h("input", { type: show ? "text" : "password", id: "k-" + k.id, autocomplete: "off", spellcheck: "false", placeholder: k.looks || "Paste the key", "aria-label": `${k.env}`, oninput: (e) => { U.secret[k.id] = e.target.value; }, onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); save(); } } });
  box.value = U.secret[k.id] || "";
  const paste = h("div", {}, h("div.secret", {}, box, h("button.ghost", { type: "button", "aria-pressed": String(show), onclick: () => { U.open["see-" + k.id] = !show; draw(); } }, show ? "Hide" : "Show"), h("button.btn", { type: "button", disabled: U.busy[k.id], onclick: save }, U.busy[k.id] ? "One moment" : "Save")),
    h("p.small.soft", { style: "margin-top:6px" }, "It goes into the file .env on this computer. Never paste a key in a chat."));
  const open = U.open["key-" + k.id] ?? (U.now.areas.length > 0 && now.state !== "works" && k.id === firstKey());
  return h("details.key", { id: "key-" + k.id, open, ontoggle: (e) => { U.open["key-" + k.id] = e.target.open; } },
    h("summary", {}, h("b", {}, k.name), label ? h("span.pill" + cls, {}, label, now.state === "asked" ? (days(now.at) ? ` for ${words(days(now.at), "day", "days")}` : " since today") : "") : null, h("span.gives", {}, k.gives, now.state === "none" ? h("u", {}, "Get the key") : null)),
    said ? h("p" + (said[0] ? ".said" : ".doubt"), { role: "status" }, said[1]) : null,
    has ? h("div.acts", {}, h("button.ghost.tiny", { type: "button", disabled: U.busy[k.id], onclick: tryIt }, U.busy[k.id] ? "One moment" : now.state === "works" ? "Try it again" : "Try the key"), h("button.ghost.tiny", { type: "button", onclick: () => { U.open["new-" + k.id] = !U.open["new-" + k.id]; draw(); } }, "Use another key")) : null,
    has && !U.open["new-" + k.id] ? null : [h("h3", {}, has ? "Ask for a new key" : "1. Ask for it", h("span.soft.small", {}, ` · ${k.time}`)), askPart(k), h("h3", {}, has ? "Paste it here" : "2. Paste it here"), paste],
    h("p.small.soft", {}, web(k.home, "What the archive says about it"), " · your agents know it as ", h("code", {}, k.env)));
}
const firstKey = () => data.setup.facts.keys.find((k) => k.areas.length && mine(k.areas) && ["none", "refused"].includes(U.now.keys[k.id].state))?.id;
function keysStep() {
  const all = data.setup.facts.keys, good = U.now.areas.length ? all.filter((k) => k.areas.length && mine(k.areas)) : all.filter((k) => k.areas.length), rest = all.filter((k) => !good.includes(k));
  return step("keys", 4, "Free keys for more archives", good.length ? "With a key, an archive lets your agents search more. Every key here is free, and you can do them one at a time." : "None of these archives is about the places that you chose. You can skip this step.",
    meBox(), good.map(keyCard),
    rest.length ? h("details", { open: U.open.rest, ontoggle: (e) => { if (e.target === e.currentTarget) U.open.rest = e.target.open; } }, h("summary", {}, `Other keys (${rest.length})`), h("div.sites", { style: "margin-top:8px" }, rest.map(keyCard))) : null,
    h("p.small.soft", {}, "There is no key for FamilySearch and many other archives, because they are for people only. Your agents put those searches on ", h("a", { href: "#/searches" }, "your desk"), ", ready to open."));
}

/* ---------- 5 and 6 ---------- */
function rulesStep() {
  const sentence = "Add the rules from AGENTS.template.md of the Ethical Genealogy Agent Kit to my AGENTS.md. Keep the rules that I have, and show me the difference first.";
  return step("rules", 5, "Rules that protect your family", "Your agents read the file AGENTS.md at the start of every chat. The rules of the kit: living people stay private, no guessed words, no program on a site that does not permit it, and a source for every fact.",
    U.now.rules === "unread" ? [h("p", {}, "The rules are in AGENTS.md. But Claude reads CLAUDE.md, and yours does not name that file."), h("div.acts", {}, h("button.btn", { type: "button", disabled: U.busy.rules, onclick: () => ask("rules", {}, "rules") }, "Add the line @AGENTS.md to CLAUDE.md"))]
      : U.now.rules === "kit" ? h("p.said", {}, h("b", {}, "The rules are in place."), " You can change them: they are in AGENTS.md.")
      : U.now.rules === "own" ? [h("p", {}, "This folder has its own AGENTS.md, so this page does not touch it. Your agent can add the rules to it."), copyButton(sentence, "Copy a sentence for the chat", "ghost")]
        : h("div.acts", {}, h("button.btn", { type: "button", disabled: U.busy.rules, onclick: () => ask("rules", {}, "rules") }, U.now.folder ? `Put the rules in “${U.now.folder}”` : "Put the rules in my folder"), web(REPO + "/blob/main/AGENTS.template.md", "Read them first", ".ghost")),
    guardPart());
}
/* A program, not a skill: open-genealogy-kit, which tools/tree_file.py runs without network. */
function treePart() {
  const state = U.now.tree, ready = state === "ready", say = "Check my family tree file with “python3 tools/tree_file.py”, and tell me the most important mistakes first. Do not change the file. Ask me where it is.";
  return h("div.guard", {}, h("h3", {}, "Do you have a family tree file?"),
    h("p.small.soft", {}, "Ancestry, MyHeritage, and most genealogy programs can export your tree as a GEDCOM file (.ged). With this small program your agents find mistakes in it, see where a line stops, compare it with the tree of a cousin, and make a copy without living people that you can share. Living people stay hidden from them, and your file is never changed."),
    ready ? h("p.said", { role: "status" }, h("b", {}, "The program is in place."), " Your tree file can stay where it is.") : null,
    state === "python" ? h("p.doubt.small", {}, "It needs Python 3.11 or newer, and this page runs with an older one.") : null,
    h("div.acts", {}, ready || state === "python" ? null : h("button.btn", { type: "button", disabled: U.busy.tree, onclick: () => ask("tree", {}, "tree") }, U.busy.tree ? "Getting it…" : state === "old" ? "Update the program" : "Add the program"),
      ready ? copyButton(say, "Copy a sentence for the chat", "ghost") : null, web("https://github.com/ParaProServices/open-genealogy-kit", "By ParaProServices (MIT)", ".ghost")));
}
/* A hook of Claude Code. Other agents have no such hook, so the text says for whom it is. */
function guardPart() {
  const on = U.now.guard === "on";
  return h("div.guard", {}, h("h3", {}, "A guard for Claude Code"),
    h("p.small.soft", {}, "The rules ask your agent to leave an archive alone if it is for people only. The guard also checks: it looks at each web request of Claude Code in this folder and stops one that goes to such an archive. It sends nothing anywhere."),
    on ? h("p.said", { role: "status" }, h("b", {}, "The guard is on."), " It works in new sessions of Claude Code.") : null,
    h("div.acts", {}, h("button" + (on ? ".ghost" : ".btn"), { type: "button", disabled: U.busy.guard, onclick: () => ask("guard", { on: !on }, "guard") }, on ? "Switch the guard off" : "Switch the guard on")));
}
function startStep() {
  const first = [
    ["Begin with what you know", "Interview me about my family, one question at a time. Write down what I know and how I know it, before you search anything. Leave living people out of every search."],
    ["Begin with one question", "Run “python3 tools/setup.py status” to see what you can use. Then help me to answer one question about my family. Ask me which one."],
    ["Bring a family tree", "I have a GEDCOM file. Read it, tell me which link between a parent and a child has the weakest proof, and what record could settle it."]];
  const again = [["In the chat", "Open my setup page."], ["In a terminal", "python3 tools/setup.py open"], ["In Claude Code or Grok Build", "/setup"], ["A tour with pictures", "https://starl3xx.fun/genealogy"]];
  const later = () => { if (!store.get("star", false)) setTimeout(() => { $("star").hidden = false; }, 900); };
  return step("start", 6, "Start", "Copy one of these into the chat with your agent.",
    h("ul.more", {}, first.map(([name, text]) => h("li", {}, h("div", {}, h("b", {}, name), h("p.quote.small", {}, `“${text}”`)), copyButton(text, "Copy", "btn tiny", later)))),
    h("details", { open: U.open.agents, ontoggle: (e) => { U.open.agents = e.target.open; } }, h("summary", {}, "What your agents see of this page"), h("p.small.soft", {}, "This is all of it. They never see a key, your name or your email address."), h("pre.query", {}, U.now.agents), h("div.acts", { style: "margin-top:8px" }, copyButton(U.now.agents, "Copy the text"))),
    h("p", {}, "Found something? The kit also has ", web(REPO + "#show-the-family-you-found", "optional pieces to show it"), ": a fan chart, a map with journeys, and old maps to compare with today."),
    h("h3", {}, "To come back to this page"), h("dl.form", {}, again.map(([name, text]) => h("div", {}, h("dt", {}, name), h("dd", {}, isWeb(text) ? web(text, hostOf(text) + new URL(text).pathname) : text), copyButton(text)))),
    h("p.small.soft", {}, web(REPO, "The kit on GitHub"), " · ", h("a", { href: "#/searches" }, "Your human desk")));
}

/* ---------- storage, only if somebody opens it. It looks, and it has no button that deletes. ---------- */
const gib = (bytes) => `${Math.round(bytes / 1024 ** 3)} GiB`;
const big = (bytes) => bytes < 1e6 ? `${Math.round(bytes / 1e3)} KB` : bytes < 1e9 ? `${Math.round(bytes / 1e6)} MB` : `${(bytes / 1e9).toFixed(1)} GB`;
const TREE = { primary: ["Main copy", ""], dirty: ["Not committed", ".warn"], unmerged: ["Not merged", ".warn"], merged: ["Merged", ".ok"], missing: ["Not there", ".warn"] };
async function loadStorage() {
  if (U.busy.storage) return;
  U.busy.storage = true; U.storageProblem = ""; draw();
  try {
    const res = await fetch("/storage");
    if (!res.ok) throw new Error(await res.text());
    U.storage = (await res.json()).storage; U.storageAt = Date.now();
    clearTimeout(U.storageOld); U.storageOld = setTimeout(draw, 5 * 60000 + 500); // an old list must not offer commands
  } catch (err) { U.storageProblem = err.message; }
  delete U.busy.storage; draw();
}
function storagePart() {
  const found = U.storage, old = Date.now() - U.storageAt > 5 * 60000;
  const row = (r) => h("li", { style: "display:block" }, h("p", {}, h("b", {}, r.name), " ", h("span.pill" + TREE[r.kind][1], {}, TREE[r.kind][0]), h("span.soft.small", {}, " ", r.branch)),
    r.keep.length ? h("p.small.soft", {}, h("b", {}, "Keep. "), r.keep.join(" ")) : null,
    r.caches.map((c) => h("p.small.soft.num", {}, `${c.name}: ${big(c.bytes)}.`, c.free ? "" : ` ${c.why}`)),
    old ? null : r.commands.map((c) => h("div", { style: "margin-top:6px" }, h("p.small", {}, c.does), h("dl.form", { style: "margin-top:6px" }, [["Look first", c.look], ["Then", c.run]].map(([name, text]) => h("div", {}, h("dt", {}, name), h("dd", {}, h("code", {}, text)), copyButton(text)))))));
  return h("details.panel.step", { id: "s-storage", open: !!U.open.storage, ontoggle: (e) => { if (e.target !== e.currentTarget) return; U.open.storage = e.target.open; if (e.target.open && (!U.storage || Date.now() - U.storageAt > 30000)) loadStorage(); } },
    h("summary", {}, h("b", {}, "Storage and worktrees"), h("span.soft.small", {}, " · optional")),
    h("p.soft", {}, "Each agent works in a copy of your project, a worktree. Old copies take space. This list only looks: it deletes nothing. If something may go, copy the command and run it yourself."),
    U.busy.storage ? h("p", { role: "status" }, "Looking…") : null, U.storageProblem ? [h("p.doubt", {}, U.storageProblem), h("button.ghost.tiny", { type: "button", onclick: loadStorage }, "Look again")] : null,
    found && old && !U.busy.storage ? h("p.doubt", {}, "This list is more than 5 minutes old, and an agent may have started work since. Look again to see the commands.") : null,
    found ? [h("p" + (found.disk.low ? ".doubt" : ""), {}, `${gib(found.disk.free)} of ${gib(found.disk.total)} are free.`, found.can_go ? ` About ${big(found.can_go)} of build files may go.` : ""),
      found.worktrees.length ? h("ul.more", {}, found.worktrees.map(row)) : h("p", {}, "This folder has no worktrees."),
      h("div.acts", {}, h("button.ghost.tiny", { type: "button", onclick: loadStorage }, "Look again"), copyButton("python3 tools/coord.py disk --scratch FOLDER", "Copy the command for a folder of downloads"), h("span.soft.small", {}, "Looked ", when(new Date(U.storageAt).toISOString())))] : null);
}
