"""Google reCAPTCHA v2 (checkbox) on every Web Form a Guest can submit.

Site config: recaptcha_site_key, recaptcha_secret_key, and recaptcha_hostname when it is not the site name.
"""
from functools import cache

import frappe
import requests

VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"
TOKEN_FIELD = "g_recaptcha_response"  # set on the submitted doc by web_form_recaptcha.js


def add_site_key(context):
    """update_website_context hook: gives the public key to the pages that need the checkbox."""
    doc = context.get("doc")
    if getattr(doc, "doctype", None) != "Web Form":
        return
    # An anonymous form is saved as Guest even for a logged-in user.
    if (frappe.session.user == "Guest" or doc.anonymous) and _has_keys():
        context.boot["recaptcha_site_key"] = frappe.conf.recaptcha_site_key


def verify_web_form(doc, method=None):
    """doc_events hook: refuses a Guest's Web Form submission before anything is saved."""
    if not frappe.flags.in_web_form or frappe.session.user != "Guest" or frappe.flags.recaptcha_verified:
        return
    if not _has_keys():
        return
    token = frappe.parse_json(frappe.form_dict.get("data") or "{}").get(TOKEN_FIELD)
    if not token:
        _refuse(
            "Spunta la casella «Non sono un robot» e invia di nuovo il modulo. "
            "Se la casella non c'è, aspetta qualche secondo o leggi l'avviso sopra il pulsante di invio."
        )
    result = _ask_google(token)
    if result is None:
        _refuse("Non riusciamo a completare la verifica anti-spam in questo momento. Riprova tra qualche minuto.")
    if not result.get("success") or result.get("hostname") != (frappe.conf.recaptcha_hostname or frappe.local.site):
        # The error codes and the hostname only: neither the secret nor the token.
        _log(f"refused: {result.get('error-codes')} hostname {result.get('hostname')!r}")
        _refuse("La verifica anti-spam non è valida o è scaduta. Ripetila e invia di nuovo il modulo.")
    # A token works once, and the hooks of this document may save others in the same request.
    frappe.flags.recaptcha_verified = True


def _ask_google(token: str) -> dict | None:
    # The secret is never a local variable: Frappe's tracebacks include them.
    try:
        response = requests.post(
            VERIFY_URL, data={"secret": frappe.conf.recaptcha_secret_key, "response": token}, timeout=5
        )
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as e:
        _log(f"Google not reachable: {type(e).__name__}")
        return None


def _has_keys() -> bool:
    if frappe.conf.recaptcha_site_key and frappe.conf.recaptcha_secret_key:
        return True
    _warn_missing_keys(frappe.local.site)
    return False


@cache  # once per site and worker process
def _warn_missing_keys(site: str):
    _log("recaptcha_site_key or recaptcha_secret_key is missing in the site config: Web Forms are not protected")


def _log(message: str):
    frappe.logger("web_form_recaptcha").error(message)  # Frappe drops warnings outside the dev server


def _refuse(message: str):
    frappe.throw(message, title="Verifica anti-spam")
