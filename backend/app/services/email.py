"""Sends account emails (verify your address, reset your password).

EMAIL_BACKEND=console (default): nothing leaves the server - the email is written to the log, so the
whole flow works locally with no account. EMAIL_BACKEND=resend + RESEND_API_KEY: real delivery through
Resend's API (free tier). Delivery problems are logged, never shown to the person (so the "forgot
password" answer can't reveal whether an address has an account)."""
import html
import logging
from typing import List

import httpx

from app import config

log = logging.getLogger(__name__)
outbox: List[dict] = []  # console backend keeps the last few, for local testing and the test suite


def _layout(title: str, body: str, button: str, link: str) -> str:
    return (
        '<div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:480px;margin:auto;padding:24px;color:#14130f">'
        '<p style="font-size:20px;font-weight:600">{t}</p><p style="font-size:15px;line-height:1.5">{b}</p>'
        '<p><a href="{l}" style="display:inline-block;background:#14130f;color:#fff;padding:12px 22px;border-radius:999px;'
        'text-decoration:none;font-weight:600">{btn}</a></p>'
        '<p style="font-size:12px;color:#77736a">If you did not ask for this, you can ignore this email.</p></div>'
    ).format(t=html.escape(title), b=html.escape(body), l=html.escape(link, quote=True), btn=html.escape(button))


def send(to: str, subject: str, title: str, body: str, button: str, link: str) -> None:
    message = {"to": to, "subject": subject, "link": link}
    if config.EMAIL_BACKEND == "resend" and config.RESEND_API_KEY:
        try:
            r = httpx.post("https://api.resend.com/emails", timeout=10.0,
                           headers={"Authorization": "Bearer " + config.RESEND_API_KEY},
                           json={"from": config.EMAIL_FROM, "to": [to], "subject": subject,
                                 "html": _layout(title, body, button, link), "text": "{}\n\n{}\n{}".format(title, body, link)})
            r.raise_for_status()
        except httpx.HTTPError as e:
            log.error("email to user failed (%s): %s", subject, e.__class__.__name__)
        return
    name, _, domain = to.partition("@")
    log.info("EMAIL (console backend) to=%s subject=%r link=%s", (name[:2] + "***@" + domain), subject, link)
    outbox.append(message)
    del outbox[:-20]


def verify_email(to: str, link: str) -> None:
    send(to, "Confirm your email for Wander", "Confirm your email",
         "Tap below to confirm this is your email. It lets you post and message other travellers.", "Confirm email", link)


def reset_password(to: str, link: str) -> None:
    send(to, "Reset your Wander password", "Reset your password",
         "Someone (hopefully you) asked to reset your Wander password. This link works once, for 30 minutes.", "Choose a new password", link)
