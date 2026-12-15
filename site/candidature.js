/* PFE Radar — module « Candidature » (interface).
   Ta banque de CV / projets est importée UNE FOIS depuis un fichier JSON et stockée dans ce navigateur
   (localStorage). Elle n'est jamais envoyée à un serveur, jamais écrite dans GitHub. Seul le bouton
   « Ouvrir dans Overleaf » envoie un document à overleaf.com, et seulement quand tu cliques dessus.
   Tout texte venant des offres ou de la banque est affiché avec textContent (aucune injection HTML). */
(() => {
  "use strict";
  const E = window.PFEEngine;
  if (!E) return;
  const KEY = "pfe-radar:bank:v1";
  const MAX_BYTES = 1024 * 1024;
  let bank = null;
  let cur = null; // état de la fenêtre ouverte
  let lastError = ""; // dernier message d'erreur d'import, réaffiché après le rendu

  try { const raw = localStorage.getItem(KEY); if (raw) { const b = JSON.parse(raw); if (!E.validerBanque(b).length) bank = b; } } catch (e) { bank = null; }

  const el = (tag, props = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "class") n.className = v;
      else if (k === "text") n.textContent = v;
      else if (k === "value") n.value = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null) n.append(kid.nodeType ? kid : document.createTextNode(kid));
    return n;
  };
  const $ = (id) => document.getElementById(id);

  // ------------------------------------------------------------------ banque : import / retrait
  async function importer(file, onDone) {
    const msg = [];
    try {
      if (file.size > MAX_BYTES) throw new Error("Fichier trop gros (> 1 Mo).");
      const b = JSON.parse(await file.text());
      const errs = E.validerBanque(b);
      if (errs.length) throw new Error(errs.slice(0, 4).join(" "));
      try { localStorage.setItem(KEY, JSON.stringify(b)); } catch (e) { throw new Error("Stockage du navigateur indisponible ou plein."); }
      bank = b;
    } catch (e) { msg.push(String(e.message || e)); }
    lastError = msg.join(" ");
    onDone(msg);
  }
  function retirer() { try { localStorage.removeItem(KEY); } catch (e) { /* ignore */ } bank = null; }

  function bankStatus() {
    if (!bank) return "Aucune banque importée";
    const nb = Object.keys(bank.profils).length, ne = Object.keys(bank.experiences).length;
    const projets = Object.values(bank.projets), nd = projets.filter((p) => p.draft).length;
    return `${nb} CV · ${ne} expériences · ${projets.length} projets${nd ? ` (dont ${nd} brouillon${nd > 1 ? "s" : ""})` : ""}`;
  }

  function importControls(onChange) {
    const note = el("p", { class: "note warn", role: "status", text: lastError });
    const input = el("input", { type: "file", accept: "application/json,.json", class: "visually-hidden", id: "bankFile",
      onchange: (ev) => { const f = ev.target.files && ev.target.files[0]; if (f) importer(f, (m) => { note.textContent = m.join(" "); onChange(); }); ev.target.value = ""; } });
    return el("div", { class: "bank-actions" },
      input,
      el("label", { class: "btn primary", for: "bankFile", text: bank ? "Remplacer ma banque (.json)" : "Importer ma banque (.json)" }),
      bank ? el("button", { class: "btn", type: "button", text: "Retirer ma banque de ce navigateur", onclick: () => { retirer(); onChange(); } }) : null,
      note);
  }

  // ------------------------------------------------------------------ panneau « Ma candidature »
  function renderPanel() {
    const body = $("bankBody"), sum = $("bankSummary");
    if (!body || !sum) return;
    sum.textContent = bankStatus();
    body.replaceChildren(
      el("p", { class: "note" }, "Ta banque contient ton téléphone, ton e-mail et le texte de tes CV : elle reste dans ce navigateur (aucun serveur, aucun dépôt GitHub). ",
        "À refaire sur chaque appareil. Le bouton « Candidature » de chaque offre conseille le CV et les projets à mettre en avant, puis génère le CV et une trame de lettre en .tex."),
      importControls(() => { renderPanel(); if (cur) fermer(); }));
  }

  // ------------------------------------------------------------------ fenêtre d'une offre
  function dialog() {
    let d = $("candDialog");
    if (!d) {
      d = el("dialog", { id: "candDialog", class: "cand", "aria-labelledby": "candTitle" });
      d.addEventListener("close", () => { cur = null; });
      d.addEventListener("click", (ev) => { if (ev.target === d) d.close(); });
      document.body.append(d);
    }
    return d;
  }
  function fermer() { const d = $("candDialog"); if (d && d.open) d.close(); cur = null; }

  function slug(s) { return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40) || "x"; }

  function open(offer) {
    const d = dialog();
    const a = bank ? E.analyser(bank, offer) : null;
    cur = { offer, a, profil: null, xp: new Set(), projets: new Set(), taille: null, espace: null,
      entreprise: offer.company || "", poste: E.cleanTitle(offer.title), ref: "" };
    if (a) choisirProfil(a.recommande);
    render();
    if (!d.open) { if (typeof d.showModal === "function") d.showModal(); else d.setAttribute("open", ""); }
  }

  function choisirProfil(nom) {
    const p = bank.profils[nom];
    const pre = E.preselection(bank, cur.a, nom);
    cur.profil = nom; cur.xp = new Set(pre.xp); cur.projets = new Set(pre.projets);
    cur.taille = p.taille != null ? p.taille : 9.5; cur.espace = p.espace != null ? p.espace : 1.0;
  }

  function chips(list, max = 8) { return el("span", { class: "kws" }, list.slice(0, max).map((k) => el("span", { class: "tag", text: k }))); }

  function selection() {
    const p = bank.profils[cur.profil];
    const ordre = (ids, listeProfil, rank) => ids.slice().sort((x, y) => {
      const ix = listeProfil.indexOf(x), iy = listeProfil.indexOf(y);
      if (ix >= 0 || iy >= 0) return (ix < 0 ? 99 : ix) - (iy < 0 ? 99 : iy);
      return (rank[y] || 0) - (rank[x] || 0);
    });
    const rk = (arr) => Object.fromEntries(arr.map((x) => [x.id, x.score]));
    const xp = ordre([...cur.xp], p.xp, rk(cur.a.exp));
    const projets = ordre([...cur.projets], p.projets, rk(cur.a.prj));
    const comp = E.competencesPour(bank, cur.profil, cur.a.texte);
    return { profil: cur.profil, xp, projets, taille: cur.taille, espace: cur.espace, competences: comp.lignes, ajoutees: comp.ajoutees };
  }

  function phrases(sel) {
    const items = [
      ...sel.xp.map((id) => ({ id, g: bank.experiences[id], s: (cur.a.exp.find((x) => x.id === id) || {}).score || 0, e: 1 })),
      ...sel.projets.map((id) => ({ id, g: bank.projets[id], s: (cur.a.prj.find((x) => x.id === id) || {}).score || 0, e: 0 })),
    ].filter((x) => x.g && x.g.phrase);
    items.sort((x, y) => y.s - x.s || y.e - x.e);
    return items.slice(0, 3).map((x) => x.g.phrase);
  }

  function telecharger(nom, texte) {
    const url = URL.createObjectURL(new Blob([texte], { type: "application/x-tex;charset=utf-8" }));
    const a = el("a", { href: url, download: nom });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }
  function overleaf(nom, texte) {
    const f = el("form", { action: "https://www.overleaf.com/docs", method: "post", target: "_blank", rel: "noopener" },
      el("input", { type: "hidden", name: "snip", value: texte }),
      el("input", { type: "hidden", name: "snip_name", value: nom }),
      el("input", { type: "hidden", name: "engine", value: "pdflatex" }));
    f.style.display = "none"; document.body.append(f); f.submit(); f.remove();
  }

  function render() {
    const d = $("candDialog");
    if (!d || !cur) return;
    const o = cur.offer;
    const head = el("div", { class: "cand-head" },
      el("div", {}, el("h2", { id: "candTitle", text: "Candidature : " + E.cleanTitle(o.title) }), el("p", { class: "meta", text: o.company + (o.location ? " · " + o.location : "") })),
      el("button", { class: "btn", type: "button", "aria-label": "Fermer", text: "Fermer", onclick: fermer }));

    if (!bank) {
      d.replaceChildren(...[head,
        el("p", {}, "Importe d'abord ta banque de candidature (fichier .json que Claude t'a remis). Elle reste dans ce navigateur."),
        importControls(() => { if (cur) open(cur.offer); renderPanel(); })].filter(Boolean));
      return;
    }

    const a = cur.a, p = bank.profils[cur.profil], sel = selection();
    const top = a.profils[0] ? a.profils[0].score : 0, max = Math.max(1, top);
    const faible = a.aucunSignal || top < 4 || (a.profils[1] && top - a.profils[1].score < 2);

    // 1) CV
    const cvRows = a.profils.map((x) => el("label", { class: "cand-row" + (x.nom === cur.profil ? " on" : "") },
      el("input", { type: "radio", name: "candProfil", checked: x.nom === cur.profil, onchange: () => { choisirProfil(x.nom); render(); } }),
      el("span", { class: "cand-main" },
        el("b", { text: "CV " + x.nom }), x.nom === a.recommande && !a.aucunSignal ? el("span", { class: "badge new", text: "Conseillé" }) : null,
        el("span", { class: "bar", "aria-hidden": "true" }, el("i", { style: `width:${Math.round((x.score / max) * 100)}%` })),
        el("span", { class: "sc", text: x.score + " pts" }), chips(x.trouves))));

    // 2) expériences / projets
    const ligne = (type, x, group) => {
      const set = type === "xp" ? cur.xp : cur.projets;
      return el("label", { class: "cand-row" + (set.has(x.id) ? " on" : "") },
        el("input", { type: "checkbox", checked: set.has(x.id), onchange: (ev) => { ev.target.checked ? set.add(x.id) : set.delete(x.id); render(); } }),
        el("span", { class: "cand-main" },
          el("b", { text: x.nom }), x.draft ? el("span", { class: "badge def2", text: "brouillon à valider" }) : null,
          x.score ? el("span", { class: "sc", text: "+" + x.score }) : null, chips(x.trouves, 5)));
    };
    const prjs = a.prj.slice().sort((x, y) => (x.draft - y.draft) || (y.score - x.score));

    // 3) lettre
    const champ = (label, key, ph) => el("label", { class: "field" }, el("span", { text: label }),
      el("input", { type: "text", value: cur[key], placeholder: ph || "", maxlength: "160", oninput: (ev) => { cur[key] = ev.target.value; } }));
    const num = (label, key, min, max_, step) => el("label", { class: "field" }, el("span", { text: label }),
      el("input", { type: "number", value: String(cur[key]), min, max: max_, step, oninput: (ev) => { const v = parseFloat(ev.target.value); if (!Number.isNaN(v)) cur[key] = v; } }));

    const nomFichier = (kind) => `${kind}_${slug(bank.identite.nom)}_${kind === "CV" ? cur.profil + "_" : ""}${slug(cur.entreprise)}.tex`;
    const gen = {
      cv: () => E.renderCV(bank, { profil: sel.profil, xp: sel.xp, projets: sel.projets, taille: cur.taille, espace: cur.espace, competences: sel.competences }),
      lettre: () => E.renderLettre(bank, { entreprise: cur.entreprise.trim(), poste: cur.poste.trim(), ref: cur.ref.trim(), phrases: phrases(sel) }),
    };
    const copie = el("span", { class: "note", role: "status" });

    d.replaceChildren(...[head,
      el("h3", { text: "1. CV conseillé" }),
      faible ? el("p", { class: "note warn", text: "Signal faible : le texte de l'offre contient peu de mots-clés de tes CV. Vérifie le choix à la main." }) : null,
      el("div", { class: "cand-list", role: "radiogroup", "aria-label": "CV" }, cvRows),
      el("h3", { text: "2. Expériences et projets mis en avant" }),
      el("div", { class: "cand-list" }, a.exp.map((x) => ligne("xp", x)), prjs.map((x) => ligne("prj", x))),
      sel.projets.some((id) => bank.projets[id] && bank.projets[id].draft) || false
        ? el("p", { class: "note warn", text: "Un projet « brouillon » est coché : relis ses puces dans le .tex avant d'envoyer, elles n'ont pas encore été validées." }) : null,
      el("p", { class: "note", text: sel.ajoutees.length ? `Compétences ajoutées pour cette offre : ${sel.ajoutees.join(", ")}.` : "Aucune compétence ajoutée pour cette offre." }),
      el("h3", { text: "3. Mise en page" }),
      el("div", { class: "filters" }, num("Taille de police (pt)", "taille", "9", "11", "0.05"), num("Espacement (×)", "espace", "1", "3", "0.1")),
      el("p", { class: "note", text: "Ces réglages tiennent sur 1 page pour le contenu par défaut du CV choisi. Si tu ajoutes ou retires des projets, vérifie le PDF et ajuste." }),
      el("h3", { text: "4. Trame de lettre" }),
      el("div", { class: "filters" }, champ("Entreprise", "entreprise"), champ("Poste", "poste"), champ("Référence (facultatif)", "ref", "ex. 597230")),
      el("h3", { text: "5. Fichiers" }),
      el("div", { class: "actions" },
        el("button", { class: "btn primary", type: "button", text: "Télécharger le CV (.tex)", onclick: () => telecharger(nomFichier("CV"), gen.cv()) }),
        el("button", { class: "btn", type: "button", text: "Ouvrir le CV dans Overleaf", onclick: () => overleaf(nomFichier("CV"), gen.cv()) }),
        el("button", { class: "btn primary", type: "button", text: "Télécharger la lettre (.tex)", onclick: () => telecharger(nomFichier("Lettre"), gen.lettre()) }),
        el("button", { class: "btn", type: "button", text: "Ouvrir la lettre dans Overleaf", onclick: () => overleaf(nomFichier("Lettre"), gen.lettre()) }),
        el("button", { class: "btn", type: "button", text: "Copier le .tex du CV", onclick: async () => {
          try { await navigator.clipboard.writeText(gen.cv()); copie.textContent = "Copié."; } catch (e) { copie.textContent = "Copie impossible dans ce navigateur."; } } }),
        copie),
      el("p", { class: "note", text: "« Ouvrir dans Overleaf » envoie le document à overleaf.com (compte Overleaf requis) ; les téléchargements restent locaux. Pour la lettre, dépose ton fichier signature.png à côté du .tex. Les blocs rouges [À COMPLÉTER] se rédigent à la main." })].filter(Boolean));
  }

  window.PFECandidature = { open, hasBank: () => !!bank };
  document.addEventListener("DOMContentLoaded", renderPanel);
  if (document.readyState !== "loading") renderPanel();
})();
