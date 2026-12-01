# Kontrak API Chatbot Herry Cool

Dokumen ini untuk tim Full-Stack. Dokumentasi interaktif (bisa dicoba langsung) ada di `/docs` setelah server dijalankan.

**Prinsip:** server **tidak menyimpan percakapan**. Website yang menyimpan riwayat chat dan mengirimkannya lagi di setiap permintaan. API key Gemini hanya ada di server, jangan pernah dipanggil langsung dari browser.

**Alamat saat pengembangan:** `http://127.0.0.1:8000`. Alamat setelah deploy diberikan oleh tim Gen AI (lihat `PANDUAN_DEPLOY.md`).

**Autentikasi:** setelah online, `POST /chat` wajib membawa header `X-API-Key: <kunci rahasia>`. Kunci diberikan oleh tim Gen AI dan hanya boleh disimpan di sisi server (back-end), jangan di kode browser. `/health` dan `/greeting` tidak memerlukan kunci.

**Mau mulai membangun tampilan sebelum API key siap?** Jalankan server dengan `MOCK_MODE=1`. Semua endpoint tetap bekerja, tetapi jawabannya palsu dan tidak memanggil Gemini.

## 1. Cek layanan: `GET /health`
```json
{ "status": "ok", "mode": "live", "product_count": 22, "fact_count": 124 }
```
`mode` bernilai `live` atau `mock`.

## 2. Sambutan: `GET /greeting`
Panggil saat jendela chat dibuka pertama kali, lalu tampilkan sebagai pesan bot pertama.
```json
{ "greeting": "Selamat datang di Herry Cool, toko suku cadang AC! ..." }
```

## 3. Kirim pesan: `POST /chat`

**Request**
```json
{
  "message": "stoknya ada?",
  "history": [
    { "role": "user", "content": "ada freon R32 ecer?" },
    { "role": "assistant", "content": "Ada, Freon R32 Ecer 1 ..." }
  ],
  "product_id": null
}
```

| Field | Wajib | Keterangan |
|---|---|---|
| `message` | ya | Pesan terbaru pelanggan. 1 sampai 500 karakter, tidak boleh kosong |
| `history` | tidak | Percakapan sebelumnya, urut dari yang paling lama. Maksimal 20 pesan. `role` hanya `user` atau `assistant` |
| `product_id` | tidak | ID produk yang sedang dibuka pelanggan, agar bot langsung tahu konteksnya. ID yang tidak dikenal diabaikan |

Saran untuk `history`: kirim 10 sampai 12 pesan terakhir saja. Pesan sambutan boleh ikut atau tidak.

**Response 200**
```json
{
  "answer": "GWP R32 sekitar 675 menurut A-Gas [1]. Freon R32 Ecer 1 saat ini Rp195.000 per kg, stok 3,5 kg.",
  "status": "ok",
  "related_products": [
    { "id": "P020", "name": "Freon R32 Ecer 1", "price_rp": 195000, "price_unit": "per kg",
      "stock": 3.5, "stock_unit": "kg", "stock_status": "Normal" }
  ],
  "sources": [
    { "n": 1, "label": "A-Gas Kanada, R32", "url": "https://www.agas.com/ca/products-services/refrigerant-products/r32/", "level": "A" }
  ]
}
```

| Field | Keterangan |
|---|---|
| `answer` | Teks jawaban. Bisa berisi `**tebal**`, daftar berpoin (`* item`), dan penanda sumber `[1]`. Perlu dirender, dan **harus di-escape** sebelum masuk HTML |
| `status` | `ok` = berhasil. `unavailable` = layanan AI sedang gangguan, `answer` berisi pesan untuk pelanggan |
| `related_products` | Produk yang kemungkinan dimaksud, urut dari paling relevan. Bisa dipakai untuk kartu produk. Tampilkan maksimal 2 sampai 3. Sifatnya perkiraan, bukan jaminan |
| `related_products[].price_rp` dan `price_unit` | Harga untuk **satu satuan**, misalnya `195000` dan `per kg`. Tampilkan keduanya, jangan hanya angkanya |
| `related_products[].stock`, `stock_unit`, `stock_status` | Stok bisa **pecahan** (misalnya `9.6` kg). `stock_status` bernilai `Normal`, `Rendah`, atau `Habis` |
| `sources` | Sumber untuk penanda `[n]` di dalam `answer`. Kosong kalau jawaban tidak mengutip fakta. `level` `A` = sumber resmi, `B` = sumber sekunder (sebaiknya diberi tanda). Tautan `url` hanya dibuat link kalau diawali `http://` atau `https://` |

Jika `status` = `unavailable`, jangan masukkan pertukaran pesan itu ke `history`.

**Kode error**

| Kode | Arti | Tindakan di web |
|---|---|---|
| 401 | Header `X-API-Key` tidak ada atau salah | Periksa konfigurasi kunci di back-end |
| 422 | Isi permintaan tidak valid (pesan kosong atau terlalu panjang, `role` salah) | Cegah di sisi input. Detail ada di `detail` |
| 429 | Terlalu banyak pesan dari satu alamat IP dalam semenit. Karena back-end memanggil API ini, batas berlaku untuk **seluruh pengunjung sekaligus** | Tampilkan isi `detail` ke pelanggan, dan lakukan pembatasan per pengguna di sisi back-end |
| Gagal terhubung | Server mati atau jaringan putus | Tampilkan pesan ramah dan izinkan coba lagi |

## Waktu respons
Jawaban biasanya 2 sampai 10 detik, dan bisa lebih lama saat layanan Gemini padat. Tampilkan indikator "sedang mengetik", **kunci tombol kirim selama menunggu**, dan beri batas tunggu sekitar 60 detik di sisi web.

**Server tidur:** API di layanan hosting gratis bisa tertidur saat sepi, dan permintaan pertama sesudahnya bisa memakan sekitar 1 menit. Beri batas tunggu lebih panjang (sekitar 90 detik) untuk permintaan pertama, atau panggil `GET /health` lebih dulu untuk membangunkan server (misalnya saat halaman chat dibuka).

## Contoh pemanggilan (JavaScript)
```js
// Dijalankan di BACK-END, bukan di browser, karena membawa kunci rahasia.
const res = await fetch(API_URL + "/chat", {
  method: "POST",
  headers: { "Content-Type": "application/json", "X-API-Key": process.env.CHATBOT_API_KEY },
  body: JSON.stringify({ message, history })
});
const data = await res.json();
if (data.status === "ok") history.push(
  { role: "user", content: message },
  { role: "assistant", content: data.answer }
);
```
## Memasang widget chat (opsional, siap pakai)

Kalau tim web tidak ingin membuat tampilan chat sendiri, tersedia **`chatbot-widget.js`**: satu file JavaScript tanpa library lain yang menampilkan ikon pesan di pojok kanan bawah, jendela chat, sambutan otomatis, indikator mengetik, dan kartu produk. Tampilannya diisolasi dengan Shadow DOM, jadi **CSS website tidak merusak widget dan CSS widget tidak merusak website**. Sudah diuji di halaman yang CSS-nya sengaja dibuat merusak.

**Cara pasang**, satu baris sebelum `</body>`:
```html
<script src="/chatbot-widget.js" data-api-base="/api/chatbot" defer></script>
```
File `chatbot-widget.js` bisa disalin ke folder aset website, atau diambil dari alamat API (`GET /chatbot-widget.js`).

**Aturan keamanan yang penting:** widget berjalan di browser, jadi **tidak boleh membawa kunci rahasia**. Widget memanggil `POST {data-api-base}/chat` ke **back-end website**, dan back-end yang meneruskannya ke API chatbot sambil menambahkan header `X-API-Key`. Jadi back-end perlu menyediakan satu jalur penerus (proxy), misalnya `POST /api/chatbot/chat`, yang isi permintaan dan jawabannya **persis sama dengan kontrak di atas**. Contoh penerus (Node.js, Express):
```js
app.post("/api/chatbot/chat", async (req, res) => {
  const r = await fetch(process.env.CHATBOT_API_URL + "/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-API-Key": process.env.CHATBOT_API_KEY },
    body: JSON.stringify(req.body),
  });
  res.status(r.status).json(await r.json());
});
```
Di sini juga tempat yang tepat untuk membatasi pesan per pengguna dan menambah timeout yang cukup panjang (lihat "Server tidur").

**Pengaturan lewat atribut `data-*` pada tag script:**

| Atribut | Fungsi | Bawaan |
|---|---|---|
| `data-api-base` | Alamat dasar API. Kosong = server yang sama dengan halaman | kosong |
| `data-chat-path` | Jalur kirim pesan | `/chat` |
| `data-title` | Judul di kepala jendela | Herry Cool |
| `data-subtitle` | Subjudul | Asisten virtual |
| `data-greeting` | Teks sambutan (tampil langsung, tidak menunggu server) | sambutan toko |
| `data-placeholder` | Teks petunjuk di kolom ketik | Tulis pertanyaan Anda |
| `data-color` | Warna utama, misalnya `#0b6e80` | `#0b6e80` |
| `data-product-id` | ID produk pada halaman ini, ikut dikirim sebagai `product_id` | tidak ada |
| `data-warmup-url` | Alamat yang dipanggil saat jendela pertama dibuka untuk membangunkan server yang tidur, misalnya `.../health` | tidak ada |
| `data-timeout` | Batas tunggu jawaban (detik) | 90 |

**Kendali lewat JavaScript:** `HerryCoolChat.open()`, `HerryCoolChat.close()`, dan `HerryCoolChat.setProductId("P020")` (berguna kalau halaman produk berganti tanpa memuat ulang).

**Perilaku bawaan:** riwayat percakapan hanya disimpan di memori halaman (hilang saat halaman dimuat ulang). Setelah 10 detik tanpa jawaban, widget menampilkan pesan bahwa server sedang disiapkan. Pesan gangguan (`status: unavailable`) tidak dimasukkan ke riwayat. Jawaban dirender dengan aman (HTML apa pun di dalamnya ditampilkan sebagai teks).

`demo.html` adalah halaman kosong yang hanya memuat widget, untuk menguji tampilan di komputer sendiri (`/demo`). Halaman itu memanggil API langsung tanpa kunci, jadi hanya untuk pengembangan lokal.

## Hal yang perlu disepakati
1. **Sumber data produk dan stok.** Saat ini katalog dan stok dibaca dari `products.json`, yang dibuat dari paket data tim Data Science (22 produk, snapshot dari POS). Stok akan basi seiring waktu. Apakah nanti harga dan stok diambil langsung dari database toko, atau diperbarui berkala dari file POS?
2. **Format `product_id`.** Harus sama dengan ID di data kita (misalnya `P020`), atau diberi pemetaan.
3. **Alamat website** untuk pengaturan CORS (`ALLOWED_ORIGINS`) saat deploy.
4. **Tempat deploy** API ini, dan siapa yang memegang `.env` berisi API key (jangan masuk repo).
5. **Streaming jawaban** (teks muncul sambil diketik) belum ada. Bisa ditambahkan kalau tim web membutuhkannya.
