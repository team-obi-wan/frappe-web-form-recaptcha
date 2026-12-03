# Web Form Recaptcha

Frappe v16 app: Google reCAPTCHA v2 (checkbox) on every public Web Form, including the ones created later. No setup per form.

Frappe keeps captchas out of core and suggests a plugin via hooks (frappe/frappe#40008, #14728).

## How it works

- `add_site_key` (`update_website_context`) gives the public key to the Web Form pages a Guest can submit, and to anonymous forms.
- `web_form_recaptcha.js` shows the checkbox and puts the token in the submitted data. After each submit it asks again; the text stays.
- `verify_web_form` (`doc_events` on every DocType) acts only inside `web_form.accept` and only for Guest. It asks Google before anything is saved, once per request. A missing, invalid or reused token, a wrong hostname or an unreachable Google refuse the form.

Logged-in users, API calls with a token and any save outside Web Forms are not checked. Frappe's own rate limit on `accept` still applies.

## Site config

| Key | Meaning |
|---|---|
| `recaptcha_site_key` | public key, sent to the browser |
| `recaptcha_secret_key` | secret key, server only |
| `recaptcha_hostname` | expected hostname in Google's answer, if it is not the site name |

Without both keys the app does nothing and writes it once per worker in `web_form_recaptcha.log`. Frappe rereads the site config within a minute.

Do not write the secret with `bench set-config`: bench logs the whole command in `logs/bench.log`.

## Limits

- Anything that posts to `web_form.accept` as Guest without the page (another site, an app) is refused.
- On an anonymous form logged-in users see the checkbox too: Frappe saves it as Guest.
- It relies on `accept` setting `frappe.flags.in_web_form`. If Frappe removes it, forms are saved unchecked: run the tests after a Frappe update.

## Tests

```bash
bench --site <site> set-config -p allow_tests 1
bench --site <site> run-tests --app web_form_recaptcha
```

Google is mocked. For manual trials use Google's [published v2 test keys](https://developers.google.com/recaptcha/docs/faq), with `recaptcha_hostname` set to `testkey.google.com`.
