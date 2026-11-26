# Chatbot Product Knowledge Herry Cool: Versi 2

Chatbot gaya toko online: ada sambutan otomatis, pelanggan langsung bertanya tanpa memilih produk dulu, dan bot mencari sendiri produk yang dimaksud dari katalog. Memakai Gemini API.
Datanya masih **DUMMY (merek fiktif)** dan harus diganti dengan data stok asli Herry Cool.

## Isi folder

| File | Fungsi |
|---|---|
| `products.json` | Data produk contoh (8 produk) |
| `api.py` | API FastAPI agar chatbot bisa dipanggil dari website |
| `demo.html` | Halaman contoh dengan ikon chat, jendela chat, dan sambutan (dibuka di `/demo`) |
| `KONTRAK_API.md` | Kontrak API untuk tim Full-Stack |
| `cek_model.py` | Alat diagnosis: model mana yang tersedia dan tercepat untuk key Anda |
| `chatbot.py` | Program utama (sudah diberi komentar penjelasan) |
| `requirements.txt` | Daftar library yang perlu di-install |
| `.env.example` | Contoh file rahasia untuk API key |
| `.gitignore` | Mencegah `.env` ikut ter-upload ke GitHub |

## Cara menjalankan

**1. Pastikan Python terpasang** (versi 3.10 ke atas). Cek dengan `python --version`.

**2. Buka terminal di folder ini, lalu install library:**
```
pip install -r requirements.txt
```

**3. Coba dulu tanpa API key (mode dry-run).** Mode ini tidak memanggil Gemini, hanya menampilkan pesan yang *akan* dikirim. Cocok untuk memahami cara kerjanya.
```
python chatbot.py --dry-run
```

**4. Ambil API key:** buka Google AI Studio, login dengan akun Google, lalu buat API key.

**5. Buat file `.env`:** salin `.env.example` menjadi `.env`, lalu isi `GEMINI_API_KEY` dengan key Anda. Nama model di `GEMINI_MODEL` bisa berubah, jadi cek nama model terbaru di Google AI Studio kalau muncul error "model not found".

**6. Jalankan chatbot sungguhan:**
```
python chatbot.py
```

Bot menyapa otomatis, lalu langsung ketik pertanyaan. Contoh percobaan:

| Ketik | Hasil yang benar |
|---|---|
| "ada kompresor 1 PK?" | Menyebut CoolMax CM-100 dengan harga dan stok |
| "bandingkan CM-100 dengan FT-150" | Membandingkan keduanya dari data, jujur soal kelebihan dan keterbatasan |
| "stoknya ada?" (setelah pertanyaan di atas) | Nyambung ke produk yang tadi dibahas |
| "ada selang buat buang air AC?" | Menyebut selang drain yang ada di katalog |
| "ada merek Panasonic?" | Jujur bahwa produk itu tidak ada di toko |
| "berapa beratnya?" | "Informasi belum tersedia", tidak mengarang |
| "siapa presiden Indonesia?" | Menolak sopan dan kembali ke topik produk |

## Menjalankan sebagai API dan melihat demonya
1. Pastikan library terpasang: `pip install -r requirements.txt`
2. Jalankan server:
```
python -m uvicorn api:app --reload
```
3. Buka di browser:
   - `http://127.0.0.1:8000/demo` untuk halaman contoh (klik ikon pesan di pojok kanan bawah)
   - `http://127.0.0.1:8000/docs` untuk dokumentasi API yang bisa dicoba langsung

Mau melihat tampilan tanpa memakai Gemini (tanpa API key dan tanpa kuota)? Jalankan dengan mode contoh:
- Windows (CMD): `set MOCK_MODE=1 && python -m uvicorn api:app --reload`
- Mac/Linux: `MOCK_MODE=1 python -m uvicorn api:app --reload`

## Alternatif: Google Colab
Kalau Python di laptop merepotkan:

1. Buka colab.research.google.com, buat notebook baru.
2. Upload `chatbot.py` dan `products.json` lewat ikon folder di sisi kiri.
3. Simpan API key lewat ikon kunci (Secrets) di sisi kiri dengan nama `GEMINI_API_KEY`, lalu aktifkan akses notebook. Jangan menulis key langsung di sel.
4. Jalankan sel berikut:

```python
!pip install -q google-genai python-dotenv

import os
from google.colab import userdata
os.environ["GEMINI_API_KEY"] = userdata.get("GEMINI_API_KEY")

%run chatbot.py
```

Gunakan `%run`, bukan `!python`, karena hanya `%run` yang bisa menerima ketikan Anda di kolom input.

## Cara kerjanya
1. `load_products()` membaca seluruh katalog dari `products.json`.
2. `cari_produk()` mencari produk yang paling mungkin dimaksud dari kata-kata pelanggan (pencarian kata kunci sederhana, cikal bakal RAG). Pertanyaan sebelumnya ikut dihitung agar pertanyaan lanjutan tetap nyambung.
3. `build_prompt()` menggabungkan daftar ringkas seluruh produk, detail produk yang cocok, riwayat chat, dan pertanyaan.
4. `SYSTEM_INSTRUCTION` berisi aturan untuk Gemini: jawab hanya dari data, jujur kalau tidak tahu, netral, tolak topik di luar toko.
5. `ask_gemini()` mengirim pesan dengan streaming, coba ulang, dan pindah ke model cadangan kalau gagal. Kalau semua gagal, tampil pesan sopan.

## Keamanan
- API key hanya disimpan di `.env`, **tidak boleh** ditulis di kode atau di-upload ke GitHub.
- Hanya `.env.example` (tanpa isi rahasia) yang boleh masuk repository.

## Rencana berikutnya
- [ ] Ganti data dummy dengan data stok asli dan datasheet dari tim Data Science
- [ ] Bungkus dengan FastAPI (`POST /chat`) agar bisa dipanggil back-end web
- [ ] Naik ke RAG (embedding dan vector database)
- [ ] Uji 10 pertanyaan di luar konteks dan catat hasilnya di README
- [ ] Sepakati kontrak API (format request dan response) dengan tim Full-Stack
