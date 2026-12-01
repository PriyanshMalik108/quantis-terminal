/**
 * Quantis Terminal · site-config.js — SITE OWNER SETTINGS (edit this file directly on GitHub)
 * ─────────────────────────────────────────────────────────────────────────────
 * Google sign-in: paste your Firebase project's web config below (Firebase console →
 * Project settings → Your apps → Web app → "Config"). Once filled in, every visitor sees a
 * "Sign in" button; signing in with Google keeps their watchlists, portfolio, alerts, screens,
 * Home layout and preferences in their own private record, on any device.
 *
 * Is it safe to publish this? Yes. A Firebase web config is an identifier, not a password —
 * Google designs it to be public. Security comes from (1) Firebase Authentication and
 * (2) the Firestore rules in config/firestore.rules (Reference-Source-Code package), which let each signed-in person read
 * and write ONLY their own record. Never put API keys for paid data providers here.
 *
 * Step-by-step guide: docs/GOOGLE-SIGN-IN.md (Reference-Source-Code package)
 * ─────────────────────────────────────────────────────────────────────────────
 */
window.QX_SITE_CONFIG = {
  firebase: {
    // Firebase project "quantis-terminal" (Google sign-in + Firestore, Spark plan). This web config is public by design;
    // access is protected by Google sign-in and config/firestore.rules.
    apiKey: "AIzaSyCV2Si9RKCXbPqkpPGOp4j4NgKzeTJaulc",
    authDomain: "quantis-terminal.firebaseapp.com",
    projectId: "quantis-terminal",
    storageBucket: "quantis-terminal.firebasestorage.app",
    messagingSenderId: "825971066870",
    appId: "1:825971066870:web:bcf6657f8470e7d0b669d7"
  },
  // Alerts with the browser closed (Telegram / email): the address of your deployed alerts server.
  // Set up once — see server/alerts-worker/README.md (Reference-Source-Code package). Example: "https://quantis-alerts.yourname.workers.dev"
  alertsServer: "https://quantis-alerts.priyanshmalik14082005.workers.dev",   // Cloudflare Worker (server/alerts-worker), checks alerts every 5 minutes
  // Built-in data proxy for every visitor (IPO calendars, DRHPs, NSE / SEC documents, logos on reports).
  // Deploy server/data-proxy once (free Cloudflare Worker — see docs/DATA-PROXY.md) and paste its address here,
  // e.g. "https://quantis-data.yourname.workers.dev". Visitors never need to set anything up.
  dataProxy: "https://hello-world-royal-leaf-37c9.priyanshmalik14082005.workers.dev",   // Cloudflare Worker (server/data-proxy/worker.js), free plan
  // Automatic data feed published by the GitHub Action in this repository (.github/workflows/quantis-data.yml).
  // Worked out automatically on GitHub Pages (owner.github.io/repo). Set it only for a custom domain:
  // dataRepo: "your-github-name/your-repo",
  dataRepo: "",
  // Quantis Pro (optional): lock the "PRO" data packs behind a licence key you sell yourself.
  // enabled: true turns the lock on; checkoutUrl: your payment page; keyHashes: SHA-256 of each licence key
  // (in a terminal:  echo -n "THE-KEY" | sha256sum). The check runs in the visitor's browser, so treat it as a
  // courtesy lock, not real protection — anyone determined can bypass it.
  // Ownership & IP notice (js/core/ip-notice.js). Fill in registration numbers ONLY once they are granted:
  // the notice then says "registered" and shows ®. Claiming a trade mark is registered when it is not is an
  // offence in India (Trade Marks Act 1999, s.107), so leave a field empty until you hold the certificate.
  ip: { owner: "Priyansh Malik", product: "Quantis Terminal", since: "2026", city: "New Delhi", contact: "",
        copyrightReg: "", trademarkReg: "", trademarkClasses: "", designReg: "", patentApp: "" },
  pro: {enabled: false, checkoutUrl: "", keyHashes: []},
  // Example (replace null above with your own values):
  // firebase: { apiKey: "AIza…", authDomain: "your-project.firebaseapp.com", projectId: "your-project",
  //             storageBucket: "your-project.appspot.com", messagingSenderId: "1234567890", appId: "1:1234567890:web:abc123" },
};
