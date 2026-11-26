# Kontrak API Chatbot Herry Cool

Dokumen ini untuk tim Full-Stack. Dokumentasi interaktif (bisa dicoba langsung) ada di `/docs` setelah server dijalankan.

**Prinsip:** server **tidak menyimpan percakapan**. Website yang menyimpan riwayat chat dan mengirimkannya lagi di setiap permintaan. API key Gemini hanya ada di server, jangan pernah dipanggil langsung dari browser.

**Alamat saat pengembangan:** `http://127.0.0.1:8000`. Alamat setelah deploy menyusul.

**Mau mulai membangun tampilan sebelum API key siap?** Jalankan server dengan `MOCK_MODE=1`. Semua endpoint tetap bekerja, tetapi jawabannya palsu dan tidak memanggil Gemini.

## 1. Cek layanan: `GET /health`
```json
{ "status": "ok", "mode": "live", "product_count": 8 }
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
    { "role": "user", "content": "ada kompresor 1,5 PK?" },
    { "role": "assistant", "content": "Ada, FrostTech FT-150 ..." }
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
  "answer": "Ya, **FrostTech FT-150** ...",
  "status": "ok",
  "related_products": [
    { "id": "KMP-002", "name": "Kompresor AC Rotary 1,5 PK FrostTech FT-150", "price_rp": 2100000, "stock": 0 }
  ]
}
```

| Field | Keterangan |
|---|---|
| `answer` | Teks jawaban. Bisa berisi `**tebal**` dan daftar berpoin (`* item`). Perlu dirender, dan **harus di-escape** sebelum masuk HTML |
| `status` | `ok` = berhasil. `unavailable` = layanan AI sedang gangguan, `answer` berisi pesan untuk pelanggan |
| `related_products` | Produk yang kemungkinan dimaksud, urut dari paling relevan. Bisa dipakai untuk kartu produk. Tampilkan maksimal 2 sampai 3. Sifatnya perkiraan, bukan jaminan |

Jika `status` = `unavailable`, jangan masukkan pertukaran pesan itu ke `history`.

**Kode error**

| Kode | Arti | Tindakan di web |
|---|---|---|
| 422 | Isi permintaan tidak valid (pesan kosong atau terlalu panjang, `role` salah) | Cegah di sisi input. Detail ada di `detail` |
| 429 | Terlalu banyak pesan dari satu alamat IP (batas bawaan 20 per menit) | Tampilkan isi `detail` ke pelanggan |
| Gagal terhubung | Server mati atau jaringan putus | Tampilkan pesan ramah dan izinkan coba lagi |

## Waktu respons
Jawaban biasanya 2 sampai 10 detik, dan bisa lebih lama saat layanan Gemini padat. Tampilkan indikator "sedang mengetik", **kunci tombol kirim selama menunggu**, dan beri batas tunggu sekitar 60 detik di sisi web.

## Contoh pemanggilan (JavaScript)
```js
const res = await fetch(API_URL + "/chat", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ message, history })
});
const data = await res.json();
if (data.status === "ok") history.push(
  { role: "user", content: message },
  { role: "assistant", content: data.answer }
);
```
Contoh lengkap (ikon chat, jendela, sambutan, kartu produk, penanganan error) ada di `demo.html`, bisa dibuka di `/demo`.

## Hal yang perlu disepakati
1. **Sumber data produk.** Saat ini katalog dibaca dari `products.json` (data dummy). Apakah nanti data diambil dari database toko, atau kita terus memakai file yang disiapkan tim Data Science?
2. **Format `product_id`.** Harus sama dengan ID di data kita, atau diberi pemetaan.
3. **Alamat website** untuk pengaturan CORS (`ALLOWED_ORIGINS`) saat deploy.
4. **Tempat deploy** API ini, dan siapa yang memegang `.env` berisi API key (jangan masuk repo).
5. **Streaming jawaban** (teks muncul sambil diketik) belum ada. Bisa ditambahkan kalau tim web membutuhkannya.
