"use strict";
const AUTH_COPY = {
  en: {
    subtitle: "Healthcare Payment Integrity Platform",
    hero: "Turning Complex Healthcare Data into Trusted Decisions.",
    desc: "Deterministic quarter-aware claims adjudication, policy intelligence, MS-DRG anomaly detection, and auditable human-in-the-loop governance.",
    f1: "Read-only synthetic evaluation workspace protected by server-side sessions",
    f2: "Administrator-gated rule updates, uploads, and live AI provider calls",
    f3: "Zero PHI stored — synthetic demonstration data only",
    team: "VeriNexxa AI · Enterprise Healthcare Payment Integrity Platform",
    card_title: "Authorized Evaluation Access",
    card_sub: "Enter your evaluator password or administrator token to open VeriNexxa AI.",
    pw_label: "Access password",
    pw_placeholder: "Enter evaluator password",
    show: "Show",
    hide: "Hide",
    show_aria: "Show password",
    hide_aria: "Hide password",
    submit: "Secure Access",
    signing_in: "Verifying access…",
    expired: "Your previous session has expired. Please sign in again.",
    empty_pw: "Please enter your access password.",
    invalid_pw: "Invalid access credentials. Please try again.",
    rate_limited: "Too many failed attempts. Please wait and try again.",
    network_err: "Unable to reach the authentication service. Please try again.",
    security_note: "HttpOnly signed session · CSRF & brute-force protected",
    no_signup: "No public registration. Request access from the evaluation coordinator.",
    theme_dark: "Dark",
    theme_light: "Light",
    lang: "Language",
  },
  hi: {
    subtitle: "स्वास्थ्य सेवा भुगतान अखंडता प्लेटफ़ॉर्म",
    hero: "जटिल स्वास्थ्य डेटा को विश्वसनीय निर्णयों में बदलना।",
    desc: "तिमाही-जागरूक दावा मूल्यांकन, पॉलिसी इंटेलिजेंस, MS-DRG विसंगति पहचान और मानव-नियंत्रित ऑडिट प्रक्रिया।",
    f1: "सर्वर-साइड सत्रों से सुरक्षित रीड-ओनली सिंथेटिक मूल्यांकन कार्यस्थल",
    f2: "व्यवस्थापक-सुरक्षित नियम अद्यतन, अपलोड और लाइव AI प्रदाता कॉल",
    f3: "कोई PHI संग्रहीत नहीं — केवल सिंथेटिक डेमो डेटा",
    team: "VeriNexxa AI · एंटरप्राइज़ हेल्थकेयर पेमेंट इंटीग्रिटी प्लेटफ़ॉर्म",
    card_title: "अधिकृत मूल्यांकन प्रवेश",
    card_sub: "VeriNexxa AI खोलने के लिए अपना मूल्यांकन पासवर्ड या व्यवस्थापक टोकन दर्ज करें।",
    pw_label: "प्रवेश पासवर्ड",
    pw_placeholder: "मूल्यांकन पासवर्ड दर्ज करें",
    show: "दिखाएँ",
    hide: "छिपाएँ",
    show_aria: "पासवर्ड दिखाएँ",
    hide_aria: "पासवर्ड छिपाएँ",
    submit: "सुरक्षित प्रवेश",
    signing_in: "सत्यापन हो रहा है…",
    expired: "आपका पिछला सत्र समाप्त हो गया है। कृपया पुनः साइन इन करें।",
    empty_pw: "कृपया अपना प्रवेश पासवर्ड दर्ज करें।",
    invalid_pw: "अमान्य प्रवेश क्रेडेंशियल। कृपया पुनः प्रयास करें।",
    rate_limited: "बहुत अधिक असफल प्रयास। कृपया प्रतीक्षा करें और पुनः प्रयास करें।",
    network_err: "प्रमाणीकरण सेवा से संपर्क नहीं हो सका। कृपया पुनः प्रयास करें।",
    security_note: "HttpOnly हस्ताक्षरित सत्र · CSRF और ब्रूट-फ़ोर्स सुरक्षित",
    no_signup: "सार्वजनिक पंजीकरण उपलब्ध नहीं है। मूल्यांकन समन्वयक से संपर्क करें।",
    theme_dark: "डार्क",
    theme_light: "लाइट",
    lang: "भाषा",
  },
  mr: {
    subtitle: "आरोग्यसेवा देयक अखंडता प्लॅटफॉर्म",
    hero: "गुंतागुंतीच्या आरोग्य डेटाचे विश्वासार्ह निर्णयांमध्ये रूपांतर.",
    desc: "तिमाही-आधारित दावा पडताळणी, धोरण बुद्धिमत्ता, MS-DRG विसंगती शोध आणि मानवी तपासणीसाठी ऑडिट प्रणाली.",
    f1: "सर्व्हर-साइड सत्रांद्वारे सुरक्षित रीड-ओनली कृत्रिम मूल्यांकन कार्यक्षेत्र",
    f2: "प्रशासक-सुरक्षित नियम बदल, अपलोड आणि थेट AI प्रदाता कॉल",
    f3: "कोणताही PHI साठवलेला नाही — केवळ कृत्रिम डेमो डेटा",
    team: "VeriNexxa AI · एंटरप्राइझ हेल्थकेयर पेमेंट अखंडता प्लॅटफॉर्म",
    card_title: "अधिकृत मूल्यांकन प्रवेश",
    card_sub: "VeriNexxa AI उघडण्यासाठी तुमचा मूल्यांकन पासवर्ड किंवा प्रशासक टोकन प्रविष्ट करा.",
    pw_label: "प्रवेश पासवर्ड",
    pw_placeholder: "मूल्यांकन पासवर्ड टाका",
    show: "दाखवा",
    hide: "लपवा",
    show_aria: "पासवर्ड दाखवा",
    hide_aria: "पासवर्ड लपवा",
    submit: "सुरक्षित प्रवेश",
    signing_in: "पडताळणी सुरू आहे…",
    expired: "तुमचे मागील सत्र संपले आहे. कृपया पुन्हा साइन इन करा.",
    empty_pw: "कृपया तुमचा प्रवेश पासवर्ड टाका.",
    invalid_pw: "अवैध प्रवेश माहिती. कृपया पुन्हा प्रयत्न करा.",
    rate_limited: "खूप जास्त चुकीचे प्रयत्न. कृपया थांबा आणि पुन्हा प्रयत्न करा.",
    network_err: "प्रमाणीकरण सेवेशी संपर्क होऊ शकला नाही. कृपया पुन्हा प्रयत्न करा.",
    security_note: "HttpOnly स्वाक्षरीत सत्र · CSRF व ब्रूट-फोर्स सुरक्षित",
    no_signup: "सार्वजनिक नोंदणी नाही. मूल्यांकन समन्वयकांशी संपर्क साधा.",
    theme_dark: "डार्क",
    theme_light: "लाईट",
    lang: "भाषा",
  },
  es: {
    subtitle: "Plataforma de Integridad de Pagos Sanitarios",
    hero: "Transformando datos complejos en decisiones confiables.",
    desc: "Adjudicación determinista por trimestre, inteligencia de pólizas, detección de anomalías MS-DRG y gobernanza auditable con revisión humana.",
    f1: "Espacio de evaluación sintético de solo lectura protegido con sesiones de servidor",
    f2: "Actualizaciones de reglas, cargas y llamadas de IA restringidas a administradores",
    f3: "Sin datos PHI almacenados — únicamente datos sintéticos de demostración",
    team: "VeriNexxa AI · Plataforma Empresarial de Integridad de Pagos Sanitarios",
    card_title: "Acceso Autorizado de Evaluación",
    card_sub: "Ingrese su contraseña de evaluador o token de administrador para abrir VeriNexxa AI.",
    pw_label: "Contraseña de acceso",
    pw_placeholder: "Ingrese la contraseña",
    show: "Mostrar",
    hide: "Ocultar",
    show_aria: "Mostrar contraseña",
    hide_aria: "Ocultar contraseña",
    submit: "Acceso Seguro",
    signing_in: "Verificando acceso…",
    expired: "Su sesión anterior ha expirado. Por favor, inicie sesión nuevamente.",
    empty_pw: "Por favor, ingrese su contraseña de acceso.",
    invalid_pw: "Credenciales de acceso no válidas. Inténtelo de nuevo.",
    rate_limited: "Demasiados intentos fallidos. Espere e inténtelo nuevamente.",
    network_err: "No se pudo conectar con el servicio de autenticación.",
    security_note: "Sesión firmada HttpOnly · Protección CSRF y fuerza bruta",
    no_signup: "Sin registro público. Solicite acceso al coordinador de evaluación.",
    theme_dark: "Oscuro",
    theme_light: "Claro",
    lang: "Idioma",
  },
};

let lang = AUTH_COPY[localStorage.getItem("vn_lang")] ? localStorage.getItem("vn_lang") : "en";
let theme = localStorage.getItem("vn_theme") || "light";

const c = k => (AUTH_COPY[lang] && AUTH_COPY[lang][k]) || AUTH_COPY.en[k] || k;
const pwInput = document.getElementById("login-password");
const togglePwBtn = document.getElementById("toggle-pw");
const form = document.getElementById("login-form");
const submitBtn = document.getElementById("login-submit");
const submitText = document.getElementById("login-submit-text");
const errBox = document.getElementById("login-error");
const expiredBox = document.getElementById("login-expired");
const langSelect = document.getElementById("login-lang");
const themeBtn = document.getElementById("login-theme");

function applyLang() {
  document.documentElement.lang = lang;
  langSelect.value = lang;
  for (const el of document.querySelectorAll("[data-auth-label]")) {
    el.textContent = c(el.dataset.authLabel);
  }
  pwInput.placeholder = c("pw_placeholder");
  const visible = pwInput.type === "text";
  togglePwBtn.textContent = c(visible ? "hide" : "show");
  togglePwBtn.setAttribute("aria-label", c(visible ? "hide_aria" : "show_aria"));
  themeBtn.textContent = c(theme === "dark" ? "theme_light" : "theme_dark");
}

function applyTheme() {
  document.documentElement.dataset.theme = theme;
  themeBtn.textContent = c(theme === "dark" ? "theme_light" : "theme_dark");
}

function showError(msg) {
  errBox.textContent = msg;
  errBox.hidden = false;
}

function clearError() {
  errBox.textContent = "";
  errBox.hidden = true;
}

langSelect.addEventListener("change", () => {
  lang = langSelect.value;
  localStorage.setItem("vn_lang", lang);
  applyLang();
});

themeBtn.addEventListener("click", () => {
  theme = theme === "dark" ? "light" : "dark";
  localStorage.setItem("vn_theme", theme);
  applyTheme();
});

togglePwBtn.addEventListener("click", () => {
  const show = pwInput.type === "password";
  pwInput.type = show ? "text" : "password";
  togglePwBtn.setAttribute("aria-pressed", show ? "true" : "false");
  togglePwBtn.textContent = c(show ? "hide" : "show");
  togglePwBtn.setAttribute("aria-label", c(show ? "hide_aria" : "show_aria"));
  pwInput.focus();
});

if (new URLSearchParams(location.search).get("expired") === "1") {
  expiredBox.hidden = false;
}

applyTheme();
applyLang();

// Redirect immediately if already authenticated
fetch("/api/auth/session", { credentials: "same-origin" })
  .then(r => r.ok ? r.json() : null)
  .then(d => {
    if (d && d.authenticated) location.replace("/");
  })
  .catch(() => {});

form.addEventListener("submit", async ev => {
  ev.preventDefault();
  clearError();
  expiredBox.hidden = true;
  const password = pwInput.value;
  if (!password) {
    showError(c("empty_pw"));
    pwInput.focus();
    return;
  }
  submitBtn.disabled = true;
  submitText.textContent = c("signing_in");
  try {
    const resp = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ password }),
    });
    const data = await resp.json().catch(() => ({}));
    if (resp.ok && data.authenticated) {
      pwInput.value = "";
      location.replace("/");
      return;
    }
    if (resp.status === 429) {
      showError(data.error || c("rate_limited"));
    } else if (resp.status === 401) {
      showError(c("invalid_pw"));
    } else {
      showError(data.error || c("network_err"));
    }
    pwInput.select();
  } catch {
    showError(c("network_err"));
  } finally {
    submitBtn.disabled = false;
    submitText.textContent = c("submit");
  }
});
