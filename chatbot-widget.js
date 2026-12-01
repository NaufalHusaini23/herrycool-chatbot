/*
 * Widget Chat Herry Cool (satu file, tanpa library lain)
 *
 * Cara pasang (satu baris, taruh sebelum </body>):
 *   <script src="chatbot-widget.js" data-api-base="/api/chatbot" defer></script>
 *
 * Widget ini TIDAK membawa kunci rahasia apa pun. Ia mengirim POST {api-base}/chat
 * ke server website (back-end), dan back-end yang meneruskannya ke API chatbot
 * dengan header X-API-Key. Lihat KONTRAK_API.md.
 *
 * Tampilannya diisolasi dengan Shadow DOM: CSS website tidak bisa merusak widget,
 * dan CSS widget tidak bisa merusak website.
 *
 * Pengaturan lewat atribut data-* pada tag <script>:
 *   data-api-base     alamat dasar API. Kosong = server yang sama dengan halaman
 *   data-chat-path    jalur kirim pesan (bawaan: /chat)
 *   data-title        judul di kepala jendela (bawaan: Herry Cool)
 *   data-subtitle     subjudul (bawaan: Asisten virtual)
 *   data-greeting     teks sambutan
 *   data-placeholder  teks petunjuk di kolom ketik
 *   data-color        warna utama, misalnya #0b6e80
 *   data-product-id   ID produk pada halaman ini (opsional)
 *   data-warmup-url   alamat yang dipanggil saat jendela pertama dibuka untuk
 *                     membangunkan server yang tidur (opsional, misalnya .../health)
 *   data-timeout      batas tunggu jawaban dalam detik (bawaan: 90)
 *
 * Kendali lewat JavaScript:
 *   HerryCoolChat.open()   HerryCoolChat.close()   HerryCoolChat.setProductId("KMP-001")
 */
(function () {
  "use strict";
  if (window.HerryCoolChat) return; // jangan terpasang dua kali

  var script = document.currentScript;
  var ds = (script && script.dataset) || {};
  var cfg = {
    apiBase: ds.apiBase || "",
    chatPath: ds.chatPath || "/chat",
    title: ds.title || "Herry Cool",
    subtitle: ds.subtitle || "Asisten virtual",
    greeting:
      ds.greeting ||
      "Selamat datang di Herry Cool! Kami menjual freon, kabel NYM, dan pipa AC. Saya asisten virtual yang siap membantu Anda mengenal produk kami. Ada yang bisa saya bantu?",
    placeholder: ds.placeholder || "Tulis pertanyaan Anda",
    color: ds.color || "#0b6e80",
    productId: ds.productId || null,
    warmupUrl: ds.warmupUrl || "",
    timeoutSec: parseInt(ds.timeout, 10) || 90,
  };
  // Alternatif untuk pemuatan async: window.HerryCoolChatConfig = { ... } sebelum memuat skrip.
  if (window.HerryCoolChatConfig) {
    for (var k in window.HerryCoolChatConfig) cfg[k] = window.HerryCoolChatConfig[k];
  }
  var MAKS_RIWAYAT = 12;
  var LAMBAT_DETIK = 10; // setelah ini, beri tahu pelanggan bahwa server sedang disiapkan

  var CSS = [
    ":host{all:initial!important}",
    "*{box-sizing:border-box}",
    // all:initial lebih dulu: memutus SEMUA sifat yang diwarisi dari halaman (jarak huruf, huruf kapital, rata teks, dll.)
    ".w{all:initial;display:block;--p:" + safeColor(cfg.color) + ";--ink:#12262f;--muted:#5a6f78;--line:#d3dee3;--bot:#e4ecef;",
    "font-family:'Segoe UI',system-ui,-apple-system,'Helvetica Neue',Arial,sans-serif;font-size:15px;line-height:1.5;color:var(--ink)}",
    "button,input{font:inherit}",
    ":focus-visible{outline:3px solid #f2a93b;outline-offset:2px}",
    ".fab{position:fixed;right:24px;bottom:calc(24px + env(safe-area-inset-bottom,0px));width:60px;height:60px;border-radius:50%;border:0;",
    "background:var(--p);color:#fff;cursor:pointer;display:grid;place-items:center;box-shadow:0 6px 18px rgba(0,0,0,.28);",
    "z-index:2147483000;transition:filter .15s,transform .15s}",
    ".fab:hover{filter:brightness(.9)}.fab:active{transform:scale(.95)}.fab svg{width:28px;height:28px}",
    ".panel{position:fixed;right:24px;bottom:calc(96px + env(safe-area-inset-bottom,0px));width:380px;max-width:calc(100vw - 32px);",
    "height:560px;max-height:calc(100vh - 120px);background:#fff;border-radius:16px;border:1px solid var(--line);",
    "box-shadow:0 18px 48px rgba(18,38,47,.22);display:flex;flex-direction:column;overflow:hidden;z-index:2147483000}",
    ".panel[hidden]{display:none}",
    ".panel.op{animation:buka .18s ease-out}",
    "@keyframes buka{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}",
    ".head{background:var(--p);color:#fff;padding:14px 16px;display:flex;align-items:center;gap:12px}",
    ".ttl{flex:1;min-width:0}.ttl b{display:block;font-size:16px;line-height:1.2}.ttl small{opacity:.88;font-size:13px}",
    ".x{background:transparent;border:0;color:#fff;cursor:pointer;font-size:26px;line-height:1;padding:2px 8px;border-radius:8px}",
    ".x:hover{background:rgba(255,255,255,.18)}",
    ".body{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:10px;background:#f8fafb}",
    ".m{max-width:86%;padding:10px 13px;border-radius:14px;overflow-wrap:anywhere}",
    ".m p{margin:0 0 8px}.m p:last-child,.m ul:last-child{margin-bottom:0}.m ul{margin:0 0 8px;padding-left:20px}",
    ".m.b{align-self:flex-start;background:var(--bot);border-bottom-left-radius:4px}",
    ".m.u{align-self:flex-end;background:var(--p);color:#fff;border-bottom-right-radius:4px;white-space:pre-wrap}",
    ".n{align-self:stretch;background:#fbf1de;color:#7a4a0d;border-radius:10px;padding:9px 12px;font-size:14px}",
    ".src{align-self:flex-start;max-width:92%;font-size:12.5px;line-height:1.45;color:var(--muted)}",
    ".src div{margin-top:2px}.src a{color:var(--p);text-decoration:underline;overflow-wrap:anywhere}",
    ".chips{align-self:flex-start;max-width:92%;display:flex;flex-direction:column;gap:6px}",
    ".chip{background:#fff;border:1px solid var(--line);border-radius:10px;padding:7px 10px;font-size:13px}",
    ".chip b{display:block;font-weight:600}.chip span{color:var(--muted)}.chip .h{color:#a33a2a}",
    ".t{align-self:flex-start;background:var(--bot);border-radius:14px;border-bottom-left-radius:4px;padding:13px 14px;display:flex;gap:5px}",
    ".t i{width:7px;height:7px;border-radius:50%;background:var(--muted);animation:kedip 1.1s infinite ease-in-out}",
    ".t i:nth-child(2){animation-delay:.15s}.t i:nth-child(3){animation-delay:.3s}",
    "@keyframes kedip{0%,80%,100%{opacity:.25}40%{opacity:1}}",
    "form{display:flex;gap:8px;padding:12px;border-top:1px solid var(--line);background:#fff}",
    "input{flex:1;min-width:0;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:#fff;color:var(--ink)}",
    ".s{font-weight:600;background:var(--p);color:#fff;border:0;border-radius:10px;padding:0 16px;cursor:pointer}",
    ".s:hover:not(:disabled){filter:brightness(.9)}",
    ".s:disabled,input:disabled{opacity:.55;cursor:not-allowed}",
    "@media (max-width:480px){.panel{inset:0;width:100%;max-width:none;height:100%;max-height:none;border-radius:0;border:0}",
    ".fab{right:16px;bottom:calc(16px + env(safe-area-inset-bottom,0px))}}",
    "@media (prefers-reduced-motion:reduce){.panel.op,.t i{animation:none}.fab{transition:none}}",
  ].join("");

  var HTML =
    '<div class="w">' +
    '<button class="fab" type="button" aria-label="Buka chat" aria-expanded="false" aria-controls="panel">' +
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 8.8 8.8 0 0 1-3.6-.8L3 21l1.9-5.1A8.4 8.4 0 0 1 3 11.5 8.5 8.5 0 0 1 12 3a8.5 8.5 0 0 1 9 8.5z"/></svg></button>' +
    '<section class="panel" id="panel" role="dialog" hidden>' +
    '<div class="head"><div class="ttl"><b></b><small></small></div>' +
    '<button class="x" type="button" aria-label="Tutup chat">&times;</button></div>' +
    '<div class="body" aria-live="polite"></div>' +
    '<form autocomplete="off"><input type="text" maxlength="500">' +
    '<button class="s" type="submit">Kirim</button></form></section></div>';

  // Hanya warna heksadesimal atau nama warna sederhana yang diterima, mencegah suntikan CSS dari pengaturan.
  function safeColor(c) {
    return /^#[0-9a-fA-F]{3,8}$|^[a-zA-Z]{3,20}$/.test(c) ? c : "#0b6e80";
  }

  var root, fab, panel, body, form, input, sendBtn;
  var state = { history: [], busy: false, greeted: false, warmed: false };

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  // Escape HTML lebih dulu, baru ubah **tebal** dan daftar berpoin. Aman dari suntikan HTML.
  function renderTeks(teks) {
    var html = "", dalamDaftar = false;
    esc(teks).split("\n").forEach(function (baris) {
      var tebal = baris.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
      var poin = tebal.match(/^\s*[*\-]\s+(.*)$/);
      if (poin) {
        if (!dalamDaftar) { html += "<ul>"; dalamDaftar = true; }
        html += "<li>" + poin[1] + "</li>";
      } else {
        if (dalamDaftar) { html += "</ul>"; dalamDaftar = false; }
        if (tebal.trim()) html += "<p>" + tebal + "</p>";
      }
    });
    return dalamDaftar ? html + "</ul>" : html;
  }
  function rupiah(n) { return "Rp" + Number(n).toLocaleString("id-ID"); }
  function buat(tag, kelas, teks) {
    var el = document.createElement(tag);
    el.className = kelas;
    if (teks !== undefined) el.textContent = teks;
    return el;
  }
  function tambah(el) { body.appendChild(el); body.scrollTop = body.scrollHeight; return el; }

  function angka(n) { return Number(n).toLocaleString("id-ID", { maximumFractionDigits: 2 }); }
  function infoStok(p) {
    if (p.stock_status === "Habis" || !(p.stock > 0)) return "stok habis";
    return "stok " + angka(p.stock) + (p.stock_unit ? " " + p.stock_unit : "");
  }

  function tampilBot(teks, produk, sumber) {
    var el = buat("div", "m b");
    el.innerHTML = renderTeks(teks);
    tambah(el);
    if (sumber && sumber.length) {
      var src = buat("div", "src");
      src.appendChild(buat("div", "", "Sumber:"));
      sumber.forEach(function (x) {
        var baris = buat("div", "");
        baris.appendChild(document.createTextNode("[" + x.n + "] "));
        if (/^https?:\/\//i.test(x.url || "")) {   // hanya tautan http(s) yang dijadikan link
          var a = document.createElement("a");
          a.href = x.url; a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = x.label;
          baris.appendChild(a);
        } else {
          baris.appendChild(document.createTextNode(x.label));
        }
        if (x.level === "B") baris.appendChild(document.createTextNode(" (sumber sekunder)"));
        src.appendChild(baris);
      });
      tambah(src);
    }
    if (produk && produk.length) {
      var chips = buat("div", "chips");
      produk.slice(0, 2).forEach(function (p) {
        var chip = buat("div", "chip");
        var habis = p.stock_status === "Habis" || !(p.stock > 0);
        chip.appendChild(buat("b", "", p.name));
        chip.appendChild(buat("span", habis ? "h" : "",
          rupiah(p.price_rp) + (p.price_unit ? " " + p.price_unit : "") + " | " + infoStok(p)));
        chips.appendChild(chip);
      });
      tambah(chips);
    }
  }
  function tampilUser(teks) { tambah(buat("div", "m u", teks)); }
  function tampilNotice(teks) { return tambah(buat("div", "n", teks)); }
  function tampilTyping() {
    var el = buat("div", "t");
    el.setAttribute("aria-label", "Bot sedang mengetik");
    el.innerHTML = "<i></i><i></i><i></i>";
    return tambah(el);
  }
  function atur(sibuk) { state.busy = sibuk; input.disabled = sibuk; sendBtn.disabled = sibuk; }

  function buka() {
    panel.hidden = false;
    panel.classList.add("op");
    fab.setAttribute("aria-expanded", "true");
    fab.setAttribute("aria-label", "Tutup chat");
    if (!state.greeted) {
      state.greeted = true;
      tampilBot(cfg.greeting); // langsung tampil, tidak menunggu jaringan
    }
    if (!state.warmed && cfg.warmupUrl) {
      state.warmed = true; // bangunkan server yang tidur selagi pelanggan mengetik
      try { fetch(cfg.warmupUrl, { mode: "no-cors" }).catch(function () {}); } catch (e) {}
    }
    input.focus();
  }
  function tutup() {
    panel.hidden = true;
    panel.classList.remove("op");
    fab.setAttribute("aria-expanded", "false");
    fab.setAttribute("aria-label", "Buka chat");
    fab.focus();
  }

  function kirim(teks) {
    atur(true);
    tampilUser(teks);
    var typing = tampilTyping();
    var lambat = setTimeout(function () {
      state.notice = tampilNotice("Mohon tunggu sebentar, server sedang disiapkan...");
    }, LAMBAT_DETIK * 1000);
    var ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var batas = setTimeout(function () { if (ctrl) ctrl.abort(); }, cfg.timeoutSec * 1000);
    var url = String(cfg.apiBase).replace(/\/+$/, "") + cfg.chatPath;
    var payload = { message: teks, history: state.history };
    if (cfg.productId) payload.product_id = cfg.productId;

    function bersihkan() {
      clearTimeout(lambat); clearTimeout(batas);
      typing.remove();
      if (state.notice) { state.notice.remove(); state.notice = null; }
    }

    fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: ctrl ? ctrl.signal : undefined,
    })
      .then(function (res) {
        bersihkan();
        if (res.status === 429) {
          return res.json().then(function (d) { tampilNotice(d.detail || "Terlalu banyak pesan. Silakan tunggu sebentar."); });
        }
        if (!res.ok) { tampilNotice("Pesan tidak bisa diproses. Silakan coba lagi."); return; }
        return res.json().then(function (d) {
          tampilBot(d.answer, d.status === "ok" ? d.related_products : [], d.status === "ok" ? d.sources : []);
          if (d.status === "ok") { // gangguan layanan tidak dimasukkan ke riwayat
            state.history.push({ role: "user", content: teks }, { role: "assistant", content: d.answer });
            state.history = state.history.slice(-MAKS_RIWAYAT);
          }
        });
      })
      .catch(function (e) {
        bersihkan();
        tampilNotice(e && e.name === "AbortError"
          ? "Server terlalu lama merespons. Silakan coba lagi."
          : "Tidak bisa terhubung ke server. Silakan coba lagi.");
      })
      .then(function () { atur(false); input.focus(); });
  }

  function pasang() {
    var host = document.createElement("div");
    host.id = "herrycool-chat";
    // Style inline dengan !important mengalahkan CSS halaman, sehingga pembungkus tidak memakan tempat
    // dan tidak terkena margin, padding, atau warisan gaya dari website.
    host.style.cssText =
      "all:initial!important;display:block!important;position:fixed!important;width:0!important;height:0!important;overflow:visible!important;";
    document.body.appendChild(host);
    root = host.attachShadow({ mode: "open" });
    var style = document.createElement("style");
    style.textContent = CSS;
    root.appendChild(style);
    var wrap = document.createElement("div");
    wrap.innerHTML = HTML;
    root.appendChild(wrap.firstChild);

    fab = root.querySelector(".fab");
    panel = root.querySelector(".panel");
    body = root.querySelector(".body");
    form = root.querySelector("form");
    input = root.querySelector("input");
    sendBtn = root.querySelector(".s");
    root.querySelector(".ttl b").textContent = cfg.title;
    root.querySelector(".ttl small").textContent = cfg.subtitle;
    input.placeholder = cfg.placeholder;
    input.setAttribute("aria-label", "Pesan Anda");
    panel.setAttribute("aria-label", "Chat dengan " + cfg.title);

    fab.addEventListener("click", function () { panel.hidden ? buka() : tutup(); });
    root.querySelector(".x").addEventListener("click", tutup);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) tutup(); });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var teks = input.value.trim();
      if (!teks || state.busy) return;
      input.value = "";
      kirim(teks);
    });
  }

  window.HerryCoolChat = {
    version: "1.0.0",
    open: function () { if (panel && panel.hidden) buka(); },
    close: function () { if (panel && !panel.hidden) tutup(); },
    setProductId: function (id) { cfg.productId = id || null; },
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", pasang);
  else pasang();
})();
