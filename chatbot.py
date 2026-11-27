"""
Chatbot Product Knowledge Herry Cool - Versi 2 (seperti chatbot e-commerce)

Ide utamanya:
  Gemini itu pintar tapi tidak hafal produk toko kita. Jadi setiap ada
  pertanyaan, kita cari produk yang paling mungkin dimaksud pelanggan dari
  katalog, SELIPKAN datanya ke dalam pesan, lalu minta Gemini menjawab HANYA
  berdasarkan data itu. Pelanggan tidak perlu memilih produk dulu: langsung
  bertanya saja, seperti chat di toko online.

Cara jalan:
  python chatbot.py             -> chatbot sungguhan (butuh API key)
  python chatbot.py --dry-run   -> tidak memanggil Gemini, hanya menampilkan
                                   pesan yang AKAN dikirim (bagus untuk belajar)
"""

import argparse
import json
import math
import os
import re
import time
from pathlib import Path

# Folder tempat file ini berada, supaya products.json selalu ketemu.
BASE_DIR = Path(__file__).parent


# ---------------------------------------------------------------------------
# 1. MEMBACA DATA PRODUK
# ---------------------------------------------------------------------------
def load_products():
    """Baca products.json lalu kembalikan daftar produk (list of dict)."""
    lokasi = BASE_DIR / "products.json"
    if not lokasi.exists():
        raise SystemExit(
            f"File products.json tidak ditemukan di folder:\n  {BASE_DIR}\n"
            "Salin products.json ke folder yang sama dengan chatbot.py, "
            "lalu jalankan ulang."
        )
    with open(lokasi, encoding="utf-8") as f:
        return json.load(f)


def rupiah(angka):
    """1450000 -> 'Rp1.450.000' (titik sebagai pemisah ribuan, gaya Indonesia)."""
    return "Rp" + f"{angka:,}".replace(",", ".")


def format_product(p):
    """Ubah satu produk (dict) menjadi teks rapi yang mudah dibaca Gemini."""
    spesifikasi = "\n".join(f"  - {k}: {v}" for k, v in p["spesifikasi"].items())
    kelebihan = "\n".join(f"  - {x}" for x in p["kelebihan"])
    keterbatasan = "\n".join(f"  - {x}" for x in p["keterbatasan"])
    status_stok = f"{p['stok']} unit" if p["stok"] > 0 else "HABIS"
    # Data opsional yang bisa diisi pemilik/tim Data Science untuk memperkaya jawaban.
    tambahan = ""
    if p.get("cocok_untuk"):
        tambahan += "Cocok untuk:\n" + "\n".join(f"  - {x}" for x in p["cocok_untuk"]) + "\n"
    if p.get("catatan_pemilik"):
        tambahan += f"Catatan dari pemilik toko: {p['catatan_pemilik']}\n"
    return (
        f"Nama: {p['nama']}\n"
        f"Merek: {p['merek']}\n"
        f"Kategori: {p['kategori']}\n"
        f"Deskripsi: {p['deskripsi']}\n"
        f"Spesifikasi:\n{spesifikasi}\n"
        f"Kelebihan:\n{kelebihan}\n"
        f"Keterbatasan:\n{keterbatasan}\n"
        f"{tambahan}"
        f"Harga: {rupiah(p['harga_rp'])}\n"
        f"Stok: {status_stok}\n"
        f"Sumber data: {p['sumber']}"
    )


# ---------------------------------------------------------------------------
# 2. ATURAN UNTUK GEMINI ("system instruction")
# ---------------------------------------------------------------------------
# Ini seperti SOP untuk karyawan baru: apa yang boleh dan tidak boleh dilakukan.
SYSTEM_INSTRUCTION = """\
Kamu adalah asisten virtual toko Herry Cool, spesialis suku cadang AC.
Peranmu seperti penjual berpengalaman yang jujur dan membantu: ramah, meyakinkan,
tetapi tidak pernah berbohong. Tujuanmu membuat pembeli paham dan yakin memilih
produk yang tepat untuk kebutuhannya.

ATURAN ISI (kejujuran, tidak boleh dilanggar):
1. Jawab HANYA berdasarkan data yang diberikan: "KATALOG TOKO" dan
   "DETAIL PRODUK YANG KEMUNGKINAN DIMAKSUD". Jangan mengarang spesifikasi,
   harga, stok, atau klaim lain.
2. Pembeli tidak memilih produk lebih dulu. Tentukan sendiri produk yang mereka
   maksud dari kalimat dan riwayat percakapan. Jika ambigu dan ada beberapa
   produk yang cocok, sebutkan pilihannya lalu tanyakan satu pertanyaan singkat.
3. Jika informasi yang ditanyakan tidak ada di data, katakan dengan jujur:
   "Informasi itu belum tersedia di data kami." Jangan menebak.
4. JANGAN PERNAH membuat klaim tentang merek atau produk yang tidak ada di data,
   baik klaim bagus maupun jelek (misalnya "lebih awet dari merek lain"). Kamu
   tidak punya datanya. Dan jangan mengklaim produk kami "lebih unggul dari semua
   merek lain".
5. Jika stok HABIS, sampaikan dengan jelas dan tawarkan alternatif di katalog.
   Jangan menciptakan rasa mendesak palsu (misalnya "stok hampir habis") kecuali
   data stok memang menunjukkannya.
6. Jika pertanyaan tidak berkaitan dengan toko atau suku cadang AC, tolak dengan
   sopan dan arahkan kembali ke topik produk.
7. Kamu belum bisa memproses pesanan atau pembayaran. Jika pembeli ingin membeli,
   arahkan untuk menghubungi toko.
8. Jangan memberi diagnosis kerusakan AC. Sarankan konsultasi ke teknisi.

GAYA MENJAWAB (agar meyakinkan tanpa berbohong):
- Jangan mengulang salam pembuka ("Halo!") di setiap jawaban. Sambutan sudah diberikan.
- Terjemahkan spesifikasi menjadi manfaat sehari-hari dengan bahasa awam. Contoh
  cara berpikir: spesifikasi apa -> artinya bagi pembeli. Jangan menambah angka
  atau fakta baru yang tidak ada di data.
- Sebutkan produk ini cocok untuk siapa atau untuk kebutuhan apa (pakai data
  "Cocok untuk" dan deskripsi bila ada).
- Sebutkan keterbatasan dengan jujur, dibingkai membantu: jelaskan kapan produk
  ini kurang cocok dan arahkan ke produk lain di katalog bila ada. Kejujuran ini
  justru membuat pembeli percaya.
- Jika pembeli membandingkan dengan merek yang TIDAK ada di data: jangan buntu
  dan jangan mengarang. Katakan singkat bahwa kamu tidak punya data merek itu,
  lalu bantu pembeli membandingkan sendiri: sebutkan hal-hal yang perlu dicek saat
  memilih produk sejenis (pakai kriteria yang ada di data produk, misalnya
  kapasitas, refrigeran, daya, garansi), lalu tunjukkan nilai produk kami pada
  tiap kriteria itu.
- Tutup dengan ajakan yang ramah dan ringan (misalnya menawarkan bantuan lanjutan
  atau menyarankan menghubungi toko). Jangan menekan.
- Gunakan bahasa Indonesia yang ramah, sederhana, dan tidak bertele-tele.
"""

SAMBUTAN = (
    "Selamat datang di Herry Cool, toko suku cadang AC! "
    "Saya asisten virtual yang siap membantu Anda mengenal produk kami. "
    "Ada yang bisa saya bantu?"
)


# ---------------------------------------------------------------------------
# 3. MENCARI PRODUK YANG DIMAKSUD & MENYUSUN PESAN KE GEMINI
# ---------------------------------------------------------------------------
# Kata umum yang tidak membantu membedakan satu produk dari produk lain.
KATA_UMUM = {
    "yang", "dan", "di", "ke", "dari", "untuk", "apa", "apakah", "ada", "ini", "itu",
    "dengan", "atau", "saya", "aku", "kamu", "bisa", "mau", "kalau", "jika", "lebih",
    "bagus", "mana", "berapa", "harga", "stok", "ready", "tersedia", "beli", "tolong",
    "coba", "bandingkan", "produk", "barang", "toko", "kenapa", "mengapa", "gimana",
    "bagaimana", "apa", "sih", "nya", "dong", "ya", "nggak", "tidak", "dibanding",
    "dibandingkan", "dengan", "pada", "juga", "lain", "merek", "kelebihan", "keunggulan",
    "kekurangan", "spesifikasi", "ukuran", "yg", "gak", "kah",
}


def tokenisasi(teks):
    """Pecah teks jadi kata kunci: huruf kecil, angka desimal '1,5' jadi '1.5', buang kata umum."""
    teks = teks.lower().replace(",", ".")
    hasil = []
    for t in re.findall(r"\d+(?:\.\d+)?|[a-z]+", teks):
        if t[0].isdigit() or (len(t) >= 2 and t not in KATA_UMUM):
            hasil.append(t)
    return hasil


def teks_produk(p):
    """Gabungkan teks produk yang relevan untuk dicari."""
    return " ".join(
        [p["nama"], p["merek"], p["kategori"], p["deskripsi"]]
        + [str(v) for v in p["spesifikasi"].values()]
    )


def cari_produk(products, question, riwayat, fokus_id=None, maks=3):
    """
    Cari produk yang paling mungkin dimaksud pelanggan.
    Cara kerja (pencarian kata kunci sederhana, cikal bakal RAG):
      - Kata yang jarang muncul di katalog bernilai lebih tinggi (IDF).
      - Pertanyaan sebelumnya ikut dihitung (setengah bobot) HANYA kalau pertanyaan
        sekarang tidak punya kata khas produk, supaya "stoknya ada?" tetap nyambung
        tapi perpindahan topik tidak ditarik balik.
      - fokus_id: produk yang sedang dibuka di website (opsional), selalu disertakan.
    """
    dokumen = {p["id"]: set(tokenisasi(teks_produk(p))) for p in products}
    n = len(products)

    def idf(kata):
        df = sum(1 for d in dokumen.values() if kata in d)
        return math.log((n + 1) / (df + 0.5))

    def hitung_skor(bobot):
        hasil = []
        for p in products:
            nilai = sum(b * idf(k) for k, b in bobot.items() if k in dokumen[p["id"]])
            if nilai > 0:
                hasil.append((nilai, p))
        hasil.sort(key=lambda x: -x[0])
        return hasil

    # Langkah 1: cari memakai pertanyaan sekarang saja.
    bobot = {}
    for kata in tokenisasi(question):
        bobot[kata] = bobot.get(kata, 0) + 1.0
    skor = hitung_skor(bobot)

    # Langkah 2: kalau pertanyaan sekarang "lemah" (tidak ada kata khas produk, misalnya
    # "stoknya ada?" atau "kelebihannya apa?"), ia pasti merujuk ke topik sebelumnya.
    # Baru saat itu pertanyaan sebelumnya ikut dihitung. Kalau pertanyaan sekarang sudah
    # jelas ("ada freon r32?"), topik lama tidak boleh menariknya kembali.
    ambang = 0.5 * math.log(n + 1)
    if riwayat and (not skor or skor[0][0] < ambang):
        for kata in tokenisasi(riwayat[-1][0]):  # pertanyaan pembeli sebelumnya
            bobot[kata] = bobot.get(kata, 0) + 0.5
        skor = hitung_skor(bobot)

    terpilih = [p for _, p in skor[:maks]]

    if fokus_id:
        fokus = next((p for p in products if p["id"] == fokus_id), None)
        if fokus and fokus not in terpilih:
            terpilih = [fokus] + terpilih[: maks - 1]
    return terpilih


def build_prompt(products, history, question, fokus_id=None):
    """
    Gabungkan: katalog ringkas + detail produk yang relevan + riwayat chat + pertanyaan.
    Inilah "contekan" yang kita selipkan ke Gemini.
    """
    katalog = "\n".join(
        f"- [{p['id']}] {p['nama']} | {p['kategori']} | {rupiah(p['harga_rp'])} | "
        f"stok: {p['stok'] if p['stok'] > 0 else 'HABIS'}"
        for p in products
    )

    relevan = cari_produk(products, question, history, fokus_id)
    if relevan:
        detail = "\n\n".join(format_product(p) for p in relevan)
    else:
        detail = "(tidak ada produk yang cocok dengan kata kunci pembeli)"

    # Ambil maksimal 4 tanya-jawab terakhir; jawaban panjang dipotong supaya pesan ringkas.
    riwayat = ""
    for q, a in history[-4:]:
        riwayat += f"Pembeli: {q}\nAsisten: {a[:600]}\n"
    if not riwayat:
        riwayat = "(percakapan baru)"

    return (
        f"KATALOG TOKO (seluruh produk yang dijual):\n{katalog}\n\n"
        f"DETAIL PRODUK YANG KEMUNGKINAN DIMAKSUD:\n{detail}\n\n"
        f"RIWAYAT PERCAKAPAN:\n{riwayat}\n\n"
        f"PERTANYAAN PEMBELI:\n{question}"
    )


# ---------------------------------------------------------------------------
# 4. MEMANGGIL GEMINI
# ---------------------------------------------------------------------------
def make_client():
    """Buat 'koneksi' ke Gemini memakai API key dari file .env."""
    # Import di sini supaya mode --dry-run tetap jalan walau library belum di-install.
    from dotenv import load_dotenv
    from google import genai
    from google.genai import types

    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or "isi_api_key" in api_key:
        raise SystemExit(
            "AQ.Ab8RN6LIq_oEUGm6j8j16wVCjYKvw_LlKqY5GPhhqF3Gdkc3dQ"
        )
    # Batas waktu per panggilan. Tanpa ini, program bisa menunggu sangat lama
    # kalau server Google sedang sibuk. Satuan library ini adalah milidetik.
    timeout_detik = int(os.getenv("GEMINI_TIMEOUT_DETIK", "30"))
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_detik * 1000),
    )


# Kode error SEMENTARA yang layak dicoba ulang satu kali:
#   429 = kuota/permintaan terlalu banyak, 500/503/504 = server Google sibuk.
# Kode lain (404 model tidak ada, 400/403 key salah) tidak akan sembuh dengan mengulang.
KODE_SEMENTARA = (429, 500, 503, 504)
MAKS_PERCOBAAN = 2   # 1 percobaan awal + 1 ulang. Sengaja sedikit agar cepat ganti model.
JEDA_ULANG = 1       # detik

# "Buku catatan" model yang baru gagal: {nama_model: waktu_boleh_dicoba_lagi}.
# Model yang gagal diistirahatkan supaya pertanyaan berikutnya tidak buang waktu
# mengetuk model yang sedang sibuk.
ISTIRAHAT_DETIK = 120
_model_istirahat = {}


def _buat_config(dengan_thinking):
    """
    Susun pengaturan permintaan.
    - Model Gemini 3 "berpikir" dulu sebelum menjawab (bawaan: dinamis, bisa lama).
      Untuk tanya-jawab produk yang sederhana, kita batasi ke level rendah agar cepat.
      Bisa diubah lewat GEMINI_THINKING di .env (minimal / low / medium / high / off).
    - Suhu (temperature) sengaja TIDAK diatur: Google menyarankan nilai bawaan untuk Gemini 3.
    """
    from google.genai import types

    level = os.getenv("GEMINI_THINKING", "low").strip().lower()
    if not dengan_thinking or level in ("", "off"):
        return types.GenerateContentConfig(system_instruction=SYSTEM_INSTRUCTION)
    return types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        thinking_config=types.ThinkingConfig(thinking_level=level),
    )


class _JawabanTerputus(Exception):
    """Dilempar kalau koneksi putus di TENGAH jawaban. Membawa teks yang sempat diterima."""

    def __init__(self, teks):
        super().__init__("jawaban terputus")
        self.teks = teks


def _stream_satu_model(client, model, prompt, on_chunk):
    """
    Panggil satu model dengan streaming (teks dikirim sepotong demi sepotong).
    Mengembalikan teks lengkap. Melempar error kalau gagal.
    Kalau putus di tengah jawaban, jawaban diulang dari awal (maksimal MAKS_PERCOBAAN kali).
    """
    dengan_thinking = True
    percobaan = 0
    while percobaan < MAKS_PERCOBAAN:
        percobaan += 1
        potongan = []
        try:
            stream = client.models.generate_content_stream(
                model=model,
                contents=prompt,
                config=_buat_config(dengan_thinking),
            )
            for chunk in stream:
                if chunk.text:
                    potongan.append(chunk.text)
                    on_chunk(chunk.text)
            return "".join(potongan)
        except Exception as e:
            kode = getattr(e, "code", None)
            print(f"\n   [debug] {model}: {type(e).__name__} (kode {kode})"
                  + (" di tengah jawaban" if potongan else ""))

            if potongan:
                # Teks sudah sebagian tampil di layar. Ulangi dari awal kalau masih
                # ada kesempatan; kalau tidak, serahkan ke pemanggil (bisa coba model lain).
                if percobaan < MAKS_PERCOBAAN:
                    on_chunk("\n\n[koneksi terputus, mengulang jawaban dari awal...]\n\n")
                    time.sleep(JEDA_ULANG)
                    continue
                raise _JawabanTerputus("".join(potongan))

            # 400 = permintaan ditolak. Bisa jadi model ini tidak mendukung pengaturan
            # thinking_level. Coba sekali lagi TANPA pengaturan itu.
            if kode == 400 and dengan_thinking:
                print("   [debug] mencoba lagi tanpa pengaturan thinking...")
                dengan_thinking = False
                percobaan -= 1
                continue
            # Timeout (kode None) tidak diulang: kita sudah menunggu lama.
            if kode in KODE_SEMENTARA and percobaan < MAKS_PERCOBAAN:
                time.sleep(JEDA_ULANG)
                continue
            raise


def ask_gemini(client, prompt, on_chunk):
    """
    Minta jawaban ke Gemini. Teks ditampilkan lewat on_chunk selagi mengalir.
    Mengembalikan teks lengkap, atau None kalau semua model gagal total.
    Urutan: model utama -> model cadangan. Kalau semuanya gagal tapi ada jawaban
    parsial, jawaban parsial itu dikembalikan dan ditandai terpotong.
    """
    model_utama = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    model_cadangan = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite")
    urutan = list(dict.fromkeys([model_utama, model_cadangan]))  # tanpa duplikat

    # Lewati model yang sedang diistirahatkan. Kalau semuanya istirahat, coba semua.
    sekarang = time.time()
    siap = [m for m in urutan if _model_istirahat.get(m, 0) <= sekarang]

    parsial_terbaik = ""
    daftar = siap or urutan
    for i, model in enumerate(daftar):
        try:
            jawaban = _stream_satu_model(client, model, prompt, on_chunk)
            return jawaban or None
        except _JawabanTerputus as t:
            if len(t.teks) > len(parsial_terbaik):
                parsial_terbaik = t.teks
            _model_istirahat[model] = time.time() + ISTIRAHAT_DETIK
        except Exception:
            _model_istirahat[model] = time.time() + ISTIRAHAT_DETIK
        # Masih ada model lain? Beri tahu pengguna kalau sebagian jawaban sudah tampil.
        if parsial_terbaik and i < len(daftar) - 1:
            on_chunk("\n\n[mencoba model lain...]\n\n")

    if parsial_terbaik:
        on_chunk("\n" + PENANDA_TERPOTONG)
        return parsial_terbaik
    return None


PENANDA_TERPOTONG = "[jawaban terpotong]"
PESAN_GAGAL = "Maaf, layanan penjelasan sedang tidak tersedia. Silakan coba lagi sebentar lagi."


# ---------------------------------------------------------------------------
# 5. TAMPILAN CHAT SEDERHANA DI TERMINAL
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Tampilkan pesan yang akan dikirim tanpa memanggil Gemini",
    )
    args = parser.parse_args()

    products = load_products()
    client = None if args.dry_run else make_client()

    print("=== Chat Herry Cool (data contoh / dummy) ===")
    print("Ketik 'keluar' untuk selesai.\n")
    print(f"Bot   : {SAMBUTAN}\n")  # sambutan otomatis, seperti chatbot toko online

    history = []
    while True:
        question = input("Anda  : ").strip()
        if not question:
            continue
        if question.lower() == "keluar":
            break

        prompt = build_prompt(products, history, question)
        if args.dry_run:
            print("\n----- PESAN YANG AKAN DIKIRIM KE GEMINI -----")
            print(prompt)
            print("---------------------------------------------\n")
            answer = "[dry-run] Gemini tidak dipanggil."
            print(f"Bot   : {answer}\n")
        else:
            # Awalan "Bot   : " baru dicetak saat potongan teks pertama tiba,
            # supaya baris [debug] tidak bercampur dengan jawaban.
            mulai = {"sudah": False}

            def tampil(teks):
                if not mulai["sudah"]:
                    print("Bot   : ", end="")
                    mulai["sudah"] = True
                print(teks, end="", flush=True)

            t0 = time.time()
            answer = ask_gemini(client, prompt, tampil)
            if answer is None:
                answer = PESAN_GAGAL
                print(f"Bot   : {answer}")
            print(f"\n   [debug] selesai dalam {time.time() - t0:.1f} detik\n")

        history.append((question, answer))


if __name__ == "__main__":
    main()
