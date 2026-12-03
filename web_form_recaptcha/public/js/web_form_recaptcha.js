// The server puts the key in frappe.boot only on the Web Form pages that need the checkbox (recaptcha.py).
frappe.ready(() => {
	const sitekey = frappe.boot && frappe.boot.recaptcha_site_key;
	const actions = document.querySelector(".web-form-footer");
	if (!sitekey || !actions || !document.querySelector(".web-form-footer .submit-btn")) return;

	const box = document.createElement("div");
	box.style.margin = "1rem 0";
	// Stays until the checkbox is drawn: Google's scripts can be slow, or blocked without an error event.
	box.textContent =
		"La casella anti-spam si sta caricando. Se non compare, copia il testo che hai scritto, controlla la connessione o il blocco delle pubblicità e ricarica la pagina.";
	actions.before(box);

	// Web Form posts frappe.web_form.doc as it is: the token travels with it.
	const set_token = (token) => (frappe.web_form.doc.g_recaptcha_response = token);

	window.web_form_recaptcha_loaded = () => {
		box.textContent = "";
		const widget = grecaptcha.render(box, {
			sitekey,
			callback: set_token,
			"expired-callback": () => set_token(""),
			"error-callback": () => set_token(""),
		});
		// A token works once: after any submit, a refused one included, ask again and keep the text.
		$(document).on("ajaxComplete", (event, xhr, settings) => {
			if (!(settings.url || "").includes("web_form.web_form.accept")) return;
			set_token("");
			grecaptcha.reset(widget);
		});
	};

	const script = document.createElement("script");
	script.src =
		"https://www.google.com/recaptcha/api.js?onload=web_form_recaptcha_loaded&render=explicit&hl=it";
	script.async = true;
	document.head.append(script);
});
