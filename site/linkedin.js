/* PFE Radar — liens de recherche LinkedIn pré-remplis.
   Aucun accès automatisé à LinkedIn (ses conditions l'interdisent et son API d'offres est réservée à des partenaires) :
   ce sont de simples liens qui ouvrent la recherche d'offres dans TON navigateur, avec TON compte. Rien n'est envoyé ni lu. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.PFELinkedIn = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const SEARCHES = [
    { label: "Systèmes embarqués", q: "stage PFE systèmes embarqués" },
    { label: "Firmware", q: "stage fin d'études firmware" },
    { label: "FPGA / hardware", q: "stage PFE FPGA" },
    { label: "Électronique", q: "stage PFE électronique embarquée" },
    { label: "IoT", q: "stage PFE IoT" },
    { label: "Robotique", q: "stage PFE robotique embarquée" },
    { label: "IA embarquée", q: "stage PFE edge AI" },
  ];
  const PERIODS = [
    { label: "dernières 24 h", value: "r86400" },
    { label: "7 derniers jours", value: "r604800" },
    { label: "30 derniers jours", value: "r2592000" },
  ];

  function url(query, period) {
    const p = new URLSearchParams({ keywords: query, location: "France", f_TPR: period || PERIODS[1].value, sortBy: "DD" });
    return "https://www.linkedin.com/jobs/search/?" + p.toString();
  }

  function render(host) {
    const doc = host.ownerDocument;
    const make = (tag, props, ...kids) => {
      const n = doc.createElement(tag);
      for (const [k, v] of Object.entries(props || {})) {
        if (k === "text") n.textContent = v;
        else if (k === "class") n.className = v;
        else n.setAttribute(k, v);
      }
      for (const kid of kids) if (kid) n.append(kid);
      return n;
    };
    const select = make("select", { id: "liPeriod", "aria-label": "Période de publication" });
    PERIODS.forEach((p, i) => { const o = make("option", { value: p.value, text: p.label }); if (i === 1) o.selected = true; select.append(o); });
    const row = make("div", { class: "bank-actions" });
    const links = SEARCHES.map((s) => make("a", { class: "btn", target: "_blank", rel: "noopener noreferrer", text: s.label, href: url(s.q, select.value) }));
    const refresh = () => links.forEach((a, i) => { a.href = url(SEARCHES[i].q, select.value); });
    select.addEventListener("change", refresh);
    links.forEach((a) => row.append(a));
    host.replaceChildren(
      make("p", { class: "note", text: "Ces liens ouvrent la recherche LinkedIn (France, plus récentes d'abord) dans ton navigateur, avec ton compte : le moniteur ne lit jamais LinkedIn. Ajoute le nom d'une entreprise dans la barre de recherche LinkedIn pour affiner." }),
      make("label", { class: "field" }, make("span", { text: "Publiées sur" }), select),
      row);
  }

  if (typeof document !== "undefined") {
    const start = () => { const host = document.getElementById("linkedBody"); if (host) render(host); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
  }
  return { SEARCHES, PERIODS, url, render };
});
