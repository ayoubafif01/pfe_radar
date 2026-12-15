"""Alertes par mail (SMTP). Les identifiants viennent UNIQUEMENT des variables d'environnement
(secrets GitHub en production, fichier .env en local) : jamais dans le dépôt."""
from __future__ import annotations

import html
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid


class Mailer:
    def __init__(self, host: str, port: int, user: str, password: str, to: str, sender: str | None = None):
        self.host, self.port, self.user, self.password = host, port, user, password
        self.to, self.sender = to, sender or user

    @classmethod
    def from_env(cls, env: dict) -> "Mailer | None":
        user, pwd = env.get("SMTP_USER"), env.get("SMTP_PASSWORD")
        if not user or not pwd:
            return None
        return cls(env.get("SMTP_HOST") or "smtp.gmail.com", int(env.get("SMTP_PORT") or 587), user, pwd,
                   env.get("MAIL_TO") or user, env.get("MAIL_FROM") or user)

    def send(self, subject: str, text: str, html_body: str) -> None:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subject, self.sender, self.to
        msg["Date"], msg["Message-ID"] = formatdate(localtime=False), make_msgid()
        msg.set_content(text)
        msg.add_alternative(html_body, subtype="html")
        ctx = ssl.create_default_context()
        if self.port == 465:
            with smtplib.SMTP_SSL(self.host, self.port, context=ctx, timeout=30) as s:
                s.login(self.user, self.password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(self.host, self.port, timeout=30) as s:
                s.starttls(context=ctx)
                s.login(self.user, self.password)
                s.send_message(msg)


def _line(o: dict) -> str:
    bits = [o.get("company", ""), o.get("location", "")]
    return " · ".join(b for b in bits if b)


def build_mail(offers: list[dict], *, prefix: str = "[PFE Radar]", dashboard_url: str = "", initial: bool = False,
               total_open: int | None = None) -> tuple[str, str, str]:
    """Renvoie (sujet, texte, html). Une seule mail par passage, même s'il y a plusieurs offres."""
    n = len(offers)
    if initial:
        subject = f"{prefix} Premier balayage : {n} offre(s) de stage trouvée(s)"
        intro = (f"Première exécution : {n} offre(s) correspondent à tes critères en ce moment. "
                 "Les prochaines alertes ne contiendront que les offres NOUVELLES.")
    elif n == 1:
        o = offers[0]
        subject = f"{prefix} Nouvelle offre : {o['title'][:70]} ({o['company']})"
        intro = "Une nouvelle offre de stage correspond à tes critères."
    else:
        names = ", ".join(sorted({o["company"] for o in offers}))[:80]
        subject = f"{prefix} {n} nouvelles offres : {names}"
        intro = f"{n} nouvelles offres de stage correspondent à tes critères."

    t_lines, h_rows = [intro, ""], []
    for o in offers:
        tags = ", ".join(o.get("tags", []))
        flag = {"yes": " [DÉFENSE]", "unknown": " [défense ?]"}.get(o.get("defense", "no"), "")
        pub = (o.get("published") or "")[:10]
        t_lines += [f"- {o['title']}{flag}", f"  {_line(o)}" + (f" · publiée le {pub}" if pub else ""),
                    f"  Tags : {tags}", f"  {o['url']}", ""]
        badge = {"yes": ' <b style="color:#b3261e">[défense]</b>', "unknown": ' <span style="color:#8a6d00">[défense ?]</span>'}.get(
            o.get("defense", "no"), "")
        h_rows.append(
            "<tr><td style='padding:10px 0;border-bottom:1px solid #e5e5e5'>"
            f"<a href='{html.escape(o['url'])}' style='font-size:16px;font-weight:600;color:#0b57d0;text-decoration:none'>"
            f"{html.escape(o['title'])}</a>{badge}<br>"
            f"<span style='color:#444'>{html.escape(_line(o))}"
            f"{' · publiée le ' + html.escape(pub) if pub else ''}</span><br>"
            f"<span style='color:#666;font-size:12px'>{html.escape(tags)}</span></td></tr>")
    if dashboard_url:
        t_lines.append(f"Dashboard : {dashboard_url}")
    if total_open is not None:
        t_lines.append(f"({total_open} offres ouvertes au total dans le suivi)")
    text = "\n".join(t_lines)
    body = (f"<div style='font-family:Segoe UI,Arial,sans-serif;max-width:640px;margin:auto'>"
            f"<p>{html.escape(intro)}</p><table style='width:100%;border-collapse:collapse'>{''.join(h_rows)}</table>"
            + (f"<p style='margin-top:18px'><a href='{html.escape(dashboard_url)}'>Ouvrir le dashboard</a></p>" if dashboard_url else "")
            + "<p style='color:#888;font-size:12px'>Envoyé automatiquement par PFE Radar. Les offres viennent des pages "
              "carrières publiques des entreprises ; vérifie toujours l'annonce d'origine avant de postuler.</p></div>")
    return subject, text, body
