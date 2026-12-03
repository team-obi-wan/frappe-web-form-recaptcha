import json
from unittest.mock import Mock, patch

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.website.doctype.web_form.web_form import accept

from web_form_recaptcha import recaptcha

DOCTYPE = FORM = "Recaptcha Test Request"
ROUTE = "recaptcha-test"
KEYS = {"recaptcha_site_key": "public-key", "recaptcha_secret_key": "very-secret", "recaptcha_hostname": None}


def google(**answer):
    return patch.object(recaptcha.requests, "post", return_value=Mock(json=Mock(return_value=answer)))


def insert_todo(doc, method=None):
    frappe.get_doc({"doctype": "ToDo", "description": "from a hook"}).insert(ignore_permissions=True)


class TestRecaptcha(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = {"fieldname": "subject", "label": "Subject", "fieldtype": "Data"}
        if not frappe.db.exists("DocType", DOCTYPE):
            frappe.get_doc({"doctype": "DocType", "name": DOCTYPE, "module": "Web Form Recaptcha", "custom": 1,
                            "autoname": "hash", "fields": [field],
                            "permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}]}).insert()
        if not frappe.db.exists("Web Form", {"route": ROUTE}):
            frappe.get_doc({"doctype": "Web Form", "title": FORM, "route": ROUTE, "doc_type": DOCTYPE, "published": 1,
                            "module": "Web Form Recaptcha", "allow_multiple": 1, "web_form_fields": [field]}).insert()
        frappe.clear_cache()  # the published routes are cached
        cls.form = frappe.db.get_value("Web Form", {"route": ROUTE})

    def setUp(self):
        self.host = frappe.local.site
        frappe.flags.in_web_form = frappe.flags.recaptcha_verified = None
        recaptcha._warn_missing_keys.cache_clear()
        self.addCleanup(frappe.set_user, "Administrator")
        self.addCleanup(frappe.flags.pop, "in_web_form", None)

    def submit(self, token="token", user="Guest", keys=KEYS):
        """Returns how many documents were saved."""
        before = frappe.db.count(DOCTYPE)
        frappe.set_user(user)
        data = json.dumps({"subject": "Hello", **({"g_recaptcha_response": token} if token else {})})
        frappe.local.form_dict = frappe._dict(data=data, web_form=self.form)
        with patch.dict(frappe.local.conf, keys):
            accept(web_form=self.form, data=data)
        return frappe.db.count(DOCTYPE) - before

    def assert_refused(self, text, **kwargs):
        before = frappe.db.count(DOCTYPE)
        with self.assertRaisesRegex(frappe.ValidationError, text):
            self.submit(**kwargs)
        self.assertEqual(frappe.db.count(DOCTYPE), before)

    def test_valid_token_is_checked_once_even_if_a_hook_saves_more(self):
        hook = patch.dict(frappe.get_doc_hooks(), {DOCTYPE: {"after_insert": [f"{__name__}.insert_todo"]}})
        todos = frappe.db.count("ToDo")
        with google(success=True, hostname=self.host) as post, hook:
            self.assertEqual(self.submit(), 1)
        self.assertEqual(frappe.db.count("ToDo"), todos + 1)
        post.assert_called_once()
        self.assertEqual(post.call_args.kwargs["data"], {"secret": "very-secret", "response": "token"})

    def test_missing_token(self):
        with google(success=True, hostname=self.host) as post:
            self.assert_refused("non essere un robot", token=None)
        post.assert_not_called()

    def test_invalid_or_reused_token_and_wrong_hostname(self):
        for answer in ({"success": False, "error-codes": ["invalid-input-response"]},
                       {"success": False, "error-codes": ["timeout-or-duplicate"]},
                       {"success": True, "hostname": "evil.example"}, {"success": True}):
            with self.subTest(answer), google(**answer), patch.object(recaptcha, "_log") as log:
                self.assert_refused("non è valida o è scaduta")
                self.assertNotIn("very-secret", str(log.call_args))

    def test_google_unreachable_is_refused_without_leaking_the_secret(self):
        broken = Mock(raise_for_status=Mock(side_effect=requests.HTTPError("500")))
        not_json = Mock(json=Mock(side_effect=ValueError))
        for outcome in ({"side_effect": requests.ConnectionError("secret=very-secret")}, {"side_effect": requests.Timeout},
                        {"return_value": broken}, {"return_value": not_json}):
            with self.subTest(outcome), patch.object(recaptcha.requests, "post", **outcome), \
                    patch.object(recaptcha, "_log") as log:
                self.assert_refused("Riprova tra qualche minuto")
                self.assertNotIn("very-secret", str(log.call_args))

    def test_logged_in_users_and_other_inserts_are_not_checked(self):
        with google(success=False) as post:
            self.assertEqual(self.submit(token=None, user="Administrator"), 1)
            frappe.flags.in_web_form = None
            frappe.set_user("Guest")
            with patch.dict(frappe.local.conf, KEYS):
                frappe.get_doc({"doctype": DOCTYPE, "subject": "API"}).insert(ignore_permissions=True)
        post.assert_not_called()

    def test_without_both_keys_forms_work_and_the_log_says_so_once(self):
        for missing in ("recaptcha_site_key", "recaptcha_secret_key"):
            recaptcha._warn_missing_keys.cache_clear()
            with self.subTest(missing), google(success=False) as post, patch.object(recaptcha, "_log") as log:
                for _ in range(2):
                    self.assertEqual(self.submit(token=None, keys={**KEYS, missing: None}), 1)
                post.assert_not_called()
                log.assert_called_once()

    def test_only_guests_and_anonymous_forms_get_the_public_key(self):
        doc = frappe.get_doc("Web Form", self.form)
        with patch.dict(frappe.local.conf, KEYS):
            for user, anonymous, expected in (("Guest", 0, {"recaptcha_site_key": "public-key"}),
                                              ("Administrator", 0, {}),
                                              ("Administrator", 1, {"recaptcha_site_key": "public-key"})):
                with self.subTest(user=user, anonymous=anonymous):
                    frappe.set_user(user)
                    doc.anonymous = anonymous
                    context = frappe._dict(doc=doc, boot={})
                    recaptcha.add_site_key(context)
                    self.assertEqual(context.boot, expected)
            recaptcha.add_site_key(frappe._dict())  # a page that is not a Web Form
