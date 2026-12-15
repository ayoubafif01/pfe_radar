/* PFE Radar — dashboard statique. Lit data/offers.json et data/health.json (écrits par le moniteur).
   Tout le texte venant des offres est inséré avec textContent : aucune injection HTML possible. */
(() => {
  "use strict";
  const NEW_HOURS = 48;
  const $ = (id) => document.getElementById(id);
  const state = { offers: [], health: null, generatedAt: null, tags: new Set(), status: {} };

  // ---- statuts « postulé / ignoré » : privés, stockés dans ce navigateur seulement
  const KEY = "pfe-radar:status:v1";
  try { state.status = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { state.status = {}; }
  const saveStatus = () => { try { localStorage.setItem(KEY, JSON.stringify(state.status)); } catch (e) { /* stockage indisponible */ } };

  const el = (tag, props = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "class") n.className = v;
      else if (k === "text") n.textContent = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null) n.append(kid.nodeType ? kid : document.createTextNode(kid));
    return n;
  };
  const safeUrl = (u) => { try { const x = new URL(u); return /^https?:$/.test(x.protocol) ? x.href : null; } catch (e) { return null; } };
  const ms = (iso) => (iso ? Date.parse(iso) : NaN);

  function ago(iso) {
    const t = ms(iso);
    if (Number.isNaN(t)) return "";
    const s = Math.max(0, (Date.now() - t) / 1000);
    if (s < 90) return "à l'instant";
    if (s < 3600) return `il y a ${Math.round(s / 60)} min`;
    if (s < 86400) return `il y a ${Math.round(s / 3600)} h`;
    if (s < 86400 * 60) return `il y a ${Math.round(s / 86400)} j`;
    return new Date(t).toLocaleDateString("fr-FR");
  }
  const isNew = (o) => Date.now() - ms(o.first_seen) < NEW_HOURS * 3600 * 1000;
  const sortKey = (o, mode) => {
    if (mode === "seen") return ms(o.first_seen) || 0;
    if (mode === "score") return (o.score || 0) * 1e13 + (ms(o.published) || ms(o.first_seen) || 0);
    return ms(o.published) || ms(o.first_seen) || 0;
  };

  // ---- chargement
  async function load() {
    const bust = `?t=${Date.now()}`;
    try {
      const [o, h] = await Promise.all([
        fetch(`data/offers.json${bust}`, { cache: "no-store" }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`offers.json : HTTP ${r.status}`)))),
        fetch(`data/health.json${bust}`, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      ]);
      state.offers = o.offers || [];
      state.generatedAt = o.generated_at;
      state.health = h;
    } catch (e) {
      $("live").className = "live bad";
      $("live").textContent = "Données illisibles";
      showEmpty(el("p", {}, el("b", { text: "Impossible de charger les données. " }), String(e.message || e)));
      return;
    }
    buildControls();
    renderAll();
  }

  // ---- bandeau « surveillance active »
  function renderLive() {
    const live = $("live");
    const h = state.health;
    if (!h || !h.last_run) {
      live.className = "live";
      live.textContent = "En attente du premier passage du moniteur";
      return;
    }
    const age = (Date.now() - ms(h.last_run)) / 3600000;
    live.className = "live " + (age <= 2 ? "ok" : age <= 6 ? "warn" : "bad");
    live.textContent = age <= 2 ? `Surveillance active · vérifié ${ago(h.last_run)}`
      : `Dernier passage ${ago(h.last_run)} — le workflow GitHub tourne-t-il encore ?`;
  }

  function renderTiles(visibleOpen) {
    const open = state.offers.filter((o) => !o.closed_at);
    const fresh = open.filter(isNew).length;
    const srcs = (state.health && state.health.sources) || [];
    const bad = srcs.filter((s) => s.status === "error").length;
    const okc = srcs.filter((s) => s.status === "ok").length;
    const mail = state.health && state.health.mail;
    const mailTxt = !mail ? "—" : mail.last_error ? "Erreur" : mail.configured ? "Actif" : "Non configuré";
    const tile = (n, label, cls = "") => el("div", { class: `tile ${cls}` }, el("b", { text: String(n) }), el("span", { text: label }));
    $("tiles").replaceChildren(
      tile(open.length, "offres ouvertes suivies"),
      tile(fresh, `nouvelles (< ${NEW_HOURS} h)`),
      tile(srcs.length ? `${okc}/${srcs.length}` : "—", "sources lues sans erreur", bad ? "bad" : ""),
      tile(mailTxt, "alertes mail", mail && (mail.last_error || !mail.configured) ? "warn" : ""),
    );
  }

  // ---- contrôles
  function buildControls() {
    const companies = [...new Set(state.offers.map((o) => o.company))].sort((a, b) => a.localeCompare(b, "fr"));
    const sel = $("company");
    sel.replaceChildren(el("option", { value: "", text: "Toutes" }), ...companies.map((c) => el("option", { value: c, text: c })));
    const tags = [...new Set(state.offers.flatMap((o) => o.tags || []))].sort((a, b) => a.localeCompare(b, "fr"));
    $("tagChips").replaceChildren(...tags.map((t) => el("button", {
      class: "chip", type: "button", "aria-pressed": "false", text: t,
      onclick: (ev) => {
        state.tags.has(t) ? state.tags.delete(t) : state.tags.add(t);
        ev.currentTarget.setAttribute("aria-pressed", state.tags.has(t));
        renderList();
      },
    })));
  }

  function filtered() {
    const q = $("q").value.trim().toLowerCase();
    const company = $("company").value;
    const only48 = $("fNew").checked, only27 = $("f2027").checked;
    const showDef = $("fDefense").checked, showClosed = $("fClosed").checked, showDone = $("fDone").checked;
    const mode = $("sort").value;
    return state.offers
      .filter((o) => {
        if (!showClosed && o.closed_at) return false;
        if (!showDef && o.defense === "yes") return false;
        if (!showDone && ["applied", "ignored"].includes(state.status[o.id])) return false;
        if (company && o.company !== company) return false;
        if (only48 && !isNew(o)) return false;
        if (only27 && !o.y2027) return false;
        if (state.tags.size && !(o.tags || []).some((t) => state.tags.has(t))) return false;
        if (q) {
          const hay = `${o.title} ${o.company} ${o.location} ${(o.tags || []).join(" ")} ${o.snippet || ""}`.toLowerCase();
          if (!q.split(/\s+/).every((w) => hay.includes(w))) return false;
        }
        return true;
      })
      .sort((a, b) => sortKey(b, mode) - sortKey(a, mode));
  }

  // ---- rendu
  function showEmpty(node) { const e = $("empty"); e.hidden = false; e.replaceChildren(node); }

  function card(o) {
    const url = safeUrl(o.url);
    const st = state.status[o.id] || "";
    const badges = [];
    if (o.closed_at) badges.push(el("span", { class: "badge closed", text: "Offre retirée" }));
    else if (isNew(o)) badges.push(el("span", { class: "badge new", text: "NOUVEAU" }));
    if (o.defense === "yes") badges.push(el("span", { class: "badge def", text: "Défense" }));
    if (o.defense === "unknown") badges.push(el("span", { class: "badge def2", text: "Défense ? (détail non lu)" }));
    if (o.y2027) badges.push(el("span", { class: "badge y27", text: "2027" }));
    (o.tags || []).forEach((t) => badges.push(el("span", { class: "tag", text: t })));

    const when = o.published ? `publiée ${ago(o.published)}` : `détectée ${ago(o.first_seen)}`;
    const setStatus = (v) => () => { if (state.status[o.id] === v) delete state.status[o.id]; else state.status[o.id] = v; saveStatus(); renderList(); };
    return el("li", { class: `card${o.closed_at ? " closed" : ""}${st ? " done" : ""}` },
      el("h2", {}, url ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer", text: o.title }) : o.title),
      el("div", { class: "meta" }, el("span", { text: o.company }), o.location ? el("span", { text: o.location }) : null, el("span", { text: when })),
      el("div", { class: "badges" }, badges),
      o.snippet ? el("p", { class: "snippet", text: o.snippet }) : null,
      el("div", { class: "actions" },
        url ? el("a", { class: "btn primary", href: url, target: "_blank", rel: "noopener noreferrer", text: "Voir l'offre" }) : null,
        window.PFECandidature ? el("button", { class: "btn", type: "button", onclick: () => window.PFECandidature.open(o), text: "Candidature" }) : null,
        el("button", { class: "btn", type: "button", "aria-pressed": st === "applied", onclick: setStatus("applied"), text: "J'ai postulé" }),
        el("button", { class: "btn", type: "button", "aria-pressed": st === "ignored", onclick: setStatus("ignored"), text: "Ignorer" })));
  }

  function renderList() {
    const rows = filtered();
    const total = state.offers.filter((o) => !o.closed_at).length;
    $("count").textContent = `${rows.length} offre${rows.length > 1 ? "s" : ""} affichée${rows.length > 1 ? "s" : ""} sur ${total} ouverte${total > 1 ? "s" : ""}`;
    $("list").replaceChildren(...rows.map((o) => card(o)));
    const empty = $("empty");
    if (rows.length) { empty.hidden = true; return; }
    if (!state.generatedAt && !state.offers.length) {
      showEmpty(el("p", {}, el("b", { text: "Aucune offre enregistrée pour l'instant. " }),
        "Le moniteur n'a pas encore tourné, ou aucune source n'a répondu. Ouvre « État des sources » ci-dessous après le premier passage du workflow."));
    } else {
      showEmpty(el("p", {}, el("b", { text: "Aucune offre ne correspond à ces filtres. " }), "Décoche des filtres ou élargis la recherche."));
    }
  }

  function renderSources() {
    const srcs = (state.health && state.health.sources) || [];
    const head = el("tr", {}, ...["Source", "Plateforme", "État", "Lues", "Retenues", "Dernière lecture OK", "Détail"].map((t) => el("th", { text: t })));
    const label = { ok: "OK", error: "Erreur", skipped: "Ignorée" };
    const rows = srcs.map((s) => el("tr", {},
      el("td", { text: s.name }), el("td", { text: s.type }),
      el("td", {}, el("span", { class: `st ${s.status}`, text: label[s.status] || s.status })),
      el("td", { text: String(s.raw ?? "") }), el("td", { text: String(s.kept ?? "") }),
      el("td", { text: s.last_ok ? ago(s.last_ok) : "jamais" }),
      el("td", { text: s.error || s.note || "" })));
    $("sources").replaceChildren(head, ...rows);
    const bad = srcs.filter((s) => s.status === "error").length;
    $("sourcesSummary").textContent = srcs.length ? `${srcs.length - bad}/${srcs.length} sans erreur` : "(aucune donnée)";
    if (bad) $("sourcesBox").open = true;
  }

  function renderAll() { renderLive(); renderTiles(); renderList(); renderSources(); }

  ["q", "company", "sort", "fNew", "f2027", "fDefense", "fClosed", "fDone"].forEach((id) =>
    $(id).addEventListener(id === "q" ? "input" : "change", renderList));
  setInterval(() => { renderLive(); }, 60000);
  load();
})();
