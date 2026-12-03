from web_form_recaptcha import __version__

app_name = "web_form_recaptcha"
app_title = "Web Form Recaptcha"
app_publisher = "PlanEat"
app_description = "Google reCAPTCHA v2 on public Frappe Web Forms"
app_email = "189634959+team-obi-wan@users.noreply.github.com"
app_license = "mit"

# webform_include_js only reaches standard Web Forms, not the ones made from the UI.
web_include_js = [f"/assets/web_form_recaptcha/js/web_form_recaptcha.js?v={__version__}"]
update_website_context = ["web_form_recaptcha.recaptcha.add_site_key"]

# Not override_whitelisted_methods: it matches the dotted path, and `accept` is also reachable through the modules
# that import it (frappe.website.doctype.web_form.test_web_form.accept). These run whatever path was called.
# before_insert is the earliest event of an insert; a save has only before_validate.
doc_events = {
    "*": {
        "before_insert": "web_form_recaptcha.recaptcha.verify_web_form",
        "before_validate": "web_form_recaptcha.recaptcha.verify_web_form",
    }
}
