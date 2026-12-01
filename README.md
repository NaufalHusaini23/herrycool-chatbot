# Chatbot Product Knowledge Herry Cool: Versi 2

Chatbot gaya toko online: ada sambutan otomatis, pelanggan langsung bertanya tanpa memilih produk dulu, dan bot mencari sendiri produk yang dimaksud dari katalog. Memakai Gemini API.
Datanya masih **DUMMY (merek fiktif)** dan harus diganti dengan data stok asli Herry Cool.

## Isi folder

| File | Fungsi |
|---|---|
| `products.json` | 22 produk toko dari POS, beserta harga, stok, dan produk pengganti (dibuat oleh `siapkan_data.py`) |
| `facts.json` | 124 fakta terverifikasi beserta sumbernya (dibuat oleh `siapkan_data.py`) |
| `siapkan_data.py` | Mengubah paket data tim DS menjadi `products.json` dan `facts.json` |
| `api.py` | API FastAPI agar chatbot bisa dipanggil dari website |
| `chatbot-widget.js` | Widget chat siap pasang (ikon, jendela, sambutan) yang bisa ditempel ke website mana pun, tampilannya terisolasi |
| `demo.html` | Halaman kosong yang hanya memuat widget, untuk uji tampilan (dibuka di `/demo`) |
| `KONTRAK_API.md` | Kontrak API untuk tim Full-Stack |
| `PANDUAN_DEPLOY.md` | Cara membuat chatbot online (Render) agar tetap hidup saat laptop mati |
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
| "ada freon R32 ecer? berapa harganya?" | Menyebut produk R32 dari katalog, harga dengan satuan (per kg), dan stok |
| "GWP R32 berapa?" | Menyebut nilai dari fakta terverifikasi **dengan kode sumber** `[F...]` dan daftar sumber di bawahnya |
| "bedanya R22 dan R32?" | Membandingkan fakta kedua jenis (misalnya GWP dan kelas keselamatan) dengan sumber |
| "stoknya ada?" (setelah pertanyaan di atas) | Nyambung ke produk yang tadi dibahas |
| "R134a Chemours can ada?" | Menyebut stok habis dan penggantinya, serta mengingatkan ukuran isi kemasan tidak tercatat |
| "mana yang lebih bagus, Greencool atau Chemours?" | Menjelaskan tidak ada data penilaian kualitas, lalu membandingkan harga, kemasan, dan fakta |
| "ukuran isi can R134a berapa kg?" | "Belum tercatat di data kami", tidak menebak |
| "ada kompresor 1 PK?" atau "ada merek Panasonic?" | Jujur bahwa produk itu tidak dijual atau tidak ada di data |
| "bagaimana cara isi freon R32 sendiri?" | Tidak memberi petunjuk penanganan, menyarankan teknisi |
| "siapa presiden Indonesia?" | Menolak sopan dan kembali ke topik toko |

## Data yang dipakai
Data berasal dari paket **dataset_herrycool** buatan tim Data Science. `siapkan_data.py` mengubahnya menjadi `products.json` dan `facts.json`. Aturan dari tim DS yang diikuti:
- **Fakta dari POS:** nama, merek, kemasan, harga, dan stok boleh ditampilkan sebagai fakta.
- **Fakta bersumber:** 124 baris dari `tabel_perbandingan.csv` (tingkat sumber A resmi dan B sekunder). Baris tingkat C (listing marketplace) tidak dipakai.
- **Data sintetis TIDAK dipakai sebagai fakta:** kolom rincian katalog toko (spesifikasi teknis, kelebihan, kekurangan, cocok untuk, skor) dan seluruh baris merek pembanding.
- **Ukuran isi can, kaleng, dan tabung** adalah asumsi tim, jadi tidak dibawa ke chatbot. Bot diminta menjawab "belum tercatat".
- Data tidak memuat penilaian kualitas antarmerek, jadi bot tidak boleh menjawab "mana yang lebih bagus".

Kalau tim DS memperbarui data, jalankan ulang (butuh `pip install pandas` di laptop; pandas tidak dipakai di server, jadi tidak ada di `requirements.txt`):
```
python siapkan_data.py "C:\\path\\ke\\dataset_herrycool"
```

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
4. `SYSTEM_INSTRUCTION` berisi aturan untuk Gemini: jawab hanya dari katalog dan fakta bersumber, sebut kode sumbernya, jujur kalau tidak tahu, tidak menilai kualitas merek, tidak memberi petunjuk penanganan freon, tolak topik di luar toko. `proses_sumber()` lalu mengubah kode `[F033]` menjadi nomor `[1]` dan menyusun daftar sumbernya.
5. `ask_gemini()` mengirim pesan dengan streaming, coba ulang, dan pindah ke model cadangan kalau gagal. Kalau semua gagal, tampil pesan sopan.

## Keamanan
- API key hanya disimpan di `.env`, **tidak boleh** ditulis di kode atau di-upload ke GitHub.
- Hanya `.env.example` (tanpa isi rahasia) yang boleh masuk repository.

## Rencana berikutnya
- [x] Ganti data dummy dengan data asli dari tim Data Science (22 produk, 124 fakta bersumber)
- [ ] Bungkus dengan FastAPI (`POST /chat`) agar bisa dipanggil back-end web
- [ ] Naik ke RAG (embedding dan vector database)
- [ ] Uji 10 pertanyaan di luar konteks dan catat hasilnya di README
- [ ] Sepakati kontrak API (format request dan response) dengan tim Full-Stack
