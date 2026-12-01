"""
Chatbot Product Knowledge Herry Cool - Versi 3 (memakai data asli dari tim DS)

Ide utamanya:
  Gemini itu pintar tapi tidak hafal produk toko kita. Jadi setiap ada
  pertanyaan, kita cari jenis produk yang dimaksud pelanggan, SELIPKAN data toko
  (katalog dari POS) dan fakta terverifikasi beserta sumbernya ke dalam pesan,
  lalu minta Gemini menjawab HANYA berdasarkan data itu dan menyebut kode sumber.
  Pelanggan tidak perlu memilih produk dulu: langsung bertanya saja.

Data (dari tim Data Science, diubah oleh siapkan_data.py):
  products.json  22 produk toko dari POS: nama, merek, kemasan, harga, stok
  facts.json     fakta terverifikasi (tingkat sumber A dan B) beserta sumbernya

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
# 1. MEMBACA DATA
# ---------------------------------------------------------------------------
def _baca_json(nama):
    lokasi = BASE_DIR / nama
    if not lokasi.exists():
        raise SystemExit(
            f"File {nama} tidak ditemukan di folder:\n  {BASE_DIR}\n"
            "Salin file itu ke folder yang sama dengan chatbot.py, atau buat dengan "
            "siapkan_data.py dari paket data tim DS."
        )
    with open(lokasi, encoding="utf-8") as f:
        return json.load(f)


def load_products():
    """Katalog toko (22 produk dari POS)."""
    return _baca_json("products.json")


def load_facts():
    """Fakta terverifikasi beserta sumbernya."""
    return _baca_json("facts.json")


def rupiah(angka):
    """1450000 -> 'Rp1.450.000' (titik sebagai pemisah ribuan, gaya Indonesia)."""
    return "Rp" + f"{angka:,}".replace(",", ".")


def angka_id(x):
    """9.0 -> '9', 9.6 -> '9,6' (koma desimal, gaya Indonesia)."""
    x = float(x)
    if x.is_integer():
        return str(int(x))
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def satuan_stok(p):
    """'per kg' -> 'kg', 'per can' -> 'can', 'per meter' -> 'meter'."""
    return p["satuan_harga"].replace("per ", "", 1)


def baris_katalog(p, by_id):
    """Satu baris katalog untuk Gemini: nama, merek, kemasan, harga, stok (dan pengganti kalau habis)."""
    if p["stok"] > 0:
        stok = f"{angka_id(p['stok'])} {satuan_stok(p)}"
        if p["status_stok"] == "Rendah":
            stok += " (stok menipis)"
    else:
        stok = "HABIS"
        pengganti = [by_id[x] for x in p["pengganti"] if x in by_id]
        if pengganti:
            alt = "; ".join(
                f"{a['nama']} ({rupiah(a['harga_rp'])} {a['satuan_harga']}, "
                f"{'stok tersedia' if a['stok'] > 0 else 'stok juga habis'})"
                for a in pengganti
            )
            stok += f". Penggantinya: {alt}"
    # Ukuran hanya ditampilkan untuk kabel dan pipa (dari pemilik). Ukuran isi can/kaleng/tabung
    # adalah asumsi tim DS, jadi sengaja tidak ada di data.
    ukuran = f" | ukuran: {p['ukuran']}" if p.get("ukuran") and p["kemasan"] == "Tidak berlaku" else ""
    return (
        f"- [{p['id']}] {p['nama']} | merek: {p['merek']} | kemasan: {p['kemasan']}{ukuran} | "
        f"harga: {rupiah(p['harga_rp'])} {p['satuan_harga']} | stok: {stok}"
    )


def baris_fakta(f):
    """Satu fakta untuk Gemini, lengkap dengan kode sumber yang harus disebut."""
    asal = "berlaku untuk jenis ini, semua merek" if f["merek"] == "Semua merek" else f"merek {f['merek']}"
    tingkat = "sumber resmi" if f["tingkat"] == "A" else "sumber sekunder"
    return f"[{f['id']}] ({asal}) {f['atribut']}: {f['nilai']} | sumber: {f['sumber']} ({tingkat})"


# ---------------------------------------------------------------------------
# 2. ATURAN UNTUK GEMINI ("system instruction")
# ---------------------------------------------------------------------------
# Ini seperti SOP untuk karyawan baru: apa yang boleh dan tidak boleh dilakukan.
SYSTEM_INSTRUCTION = """\
Kamu adalah asisten virtual toko Herry Cool, toko suku cadang AC yang menjual freon,
kabel NYM, dan pipa AC tembaga. Peranmu seperti penjual berpengalaman yang jujur dan
membantu: ramah, jelas, tetapi tidak pernah mengarang.

DATA YANG BOLEH KAMU PAKAI (hanya dua ini):
- "KATALOG TOKO": data kasir toko (nama, merek, kemasan, harga, stok).
- "FAKTA TERVERIFIKASI": fakta bersumber tentang jenis produk. Tiap fakta punya kode
  seperti [F033] dan nama sumbernya.

ATURAN ISI (kejujuran, tidak boleh dilanggar):
1. Jawab HANYA dari dua data itu. Jangan mengarang spesifikasi, harga, stok, atau klaim.
   Jika informasinya tidak ada, katakan: "Informasi itu belum tersedia di data kami."
2. Harga dan stok SELALU disebut bersama satuannya (per kg, per can, per meter, dst.).
   Pembeli tidak memilih produk lebih dulu. Tentukan sendiri produk yang dimaksud dari
   kalimat dan riwayat. Jika ambigu (misalnya ada beberapa varian), sebutkan pilihan yang
   ada lalu tanyakan satu pertanyaan singkat.
3. Ukuran isi kemasan can, kaleng, dan tabung TIDAK tercatat di data. Jika ditanya, katakan
   ukuran isinya belum tercatat di data kami. Jangan menebaknya. Untuk produk ecer, data
   hanya mencatat harga per satuannya.
4. Setiap kali menyebut fakta dari "FAKTA TERVERIFIKASI", tulis kode sumbernya tepat setelah
   kalimat itu, misalnya [F033]. Hanya pakai kode yang benar-benar ada di data. Untuk fakta
   bertanda "sumber sekunder", katakan bahwa itu menurut sumber sekunder.
5. Fakta bertanda "semua merek" adalah sifat jenis zatnya atau standarnya, bukan keunggulan
   merek tertentu di toko kami. Jangan menyiratkan sebaliknya.
6. Merek atau nama dagang lain (misalnya yang muncul di fakta) hanya boleh disebut sesuai
   isi fakta itu. Jangan menambah klaim apa pun tentang merek yang tidak ada di data.
7. Data tidak memuat penilaian kualitas. Jika pembeli bertanya "mana yang lebih bagus", jelaskan
   bahwa kamu tidak punya data penilaian kualitas antarmerek, lalu bantu membandingkan dengan
   hal yang ada di data: harga per satuan, kemasan, stok, dan fakta bersumber (misalnya GWP atau
   kelas keselamatan).
8. Jika stok HABIS, sampaikan dengan jelas dan tawarkan penggantinya yang tertulis di katalog.
   Isi kemasan pengganti bisa berbeda dari produk yang habis (ukuran isi tidak tercatat), jadi
   jangan membandingkan harga kemasan yang berbeda seolah setara. Sarankan pembeli memastikan
   jumlah yang dibutuhkan ke toko. Jangan menciptakan rasa mendesak palsu. Sebut "stok menipis"
   hanya jika tertulis di data.
9. Jangan menyarankan jenis freon untuk AC pembeli kalau mereka tidak menyebut jenis refrigeran
   yang dipakai AC-nya. Sarankan memeriksa label pada unit AC atau bertanya ke teknisi.
10. Jangan memberi petunjuk penanganan, pengisian, pencampuran freon, atau pemasangan listrik.
    Untuk itu sarankan teknisi. Kamu boleh menyebut klasifikasi keselamatan yang ada di fakta,
    lengkap dengan kode sumbernya, tanpa memberi saran penanganan.
11. Jika pertanyaan tidak berkaitan dengan toko atau suku cadang AC, tolak dengan sopan dan
    arahkan kembali ke topik produk.
12. Fakta terverifikasi tersedia per jenis produk (R11, R22, R32, R134a, R404a, kabel NYM, pipa
    AC tembaga). Jika pembeli menanyakan fakta teknis tetapi tidak ada fakta di bagian
    "FAKTA TERVERIFIKASI", tanyakan jenis mana yang dimaksud, jangan menebak.
13. Kamu belum bisa memproses pesanan atau pembayaran. Jika pembeli ingin membeli, arahkan
    untuk menghubungi toko. Jangan memberi diagnosis kerusakan AC.

GAYA MENJAWAB:
- Jangan mengulang salam pembuka. Sambutan sudah diberikan.
- Bahasa Indonesia yang ramah, sederhana, dan singkat. Jelaskan istilah teknis dengan bahasa awam.
- Jangan menyebut kode produk seperti P013. Pakai nama produk. Kode dalam kurung siku hanya
  untuk sumber fakta ([F033]).
- Sebutkan keterbatasan data dengan jujur. Kejujuran ini membuat pembeli percaya.
- Tutup dengan ajakan ringan, misalnya menawarkan bantuan lanjutan atau menyarankan
  menghubungi toko. Jangan menekan.
"""

SAMBUTAN = (
    "Selamat datang di Herry Cool! Kami menjual freon, kabel NYM, dan pipa AC. "
    "Saya asisten virtual yang siap membantu Anda mengenal produk kami. "
    "Ada yang bisa saya bantu?"
)


# ---------------------------------------------------------------------------
# 3. MENCARI JENIS PRODUK YANG DIMAKSUD & MENYUSUN PESAN KE GEMINI
# ---------------------------------------------------------------------------
# Kata umum yang tidak membantu membedakan satu produk dari produk lain.
KATA_UMUM = {
    "yang", "dan", "di", "ke", "dari", "untuk", "apa", "apakah", "ada", "ini", "itu",
    "dengan", "atau", "saya", "aku", "kamu", "bisa", "mau", "kalau", "jika", "lebih",
    "bagus", "mana", "berapa", "harga", "stok", "ready", "tersedia", "beli", "tolong",
    "coba", "bandingkan", "produk", "barang", "toko", "kenapa", "mengapa", "gimana",
    "bagaimana", "sih", "nya", "dong", "ya", "nggak", "tidak", "dibanding",
    "dibandingkan", "pada", "juga", "lain", "merek", "kelebihan", "keunggulan",
    "kekurangan", "spesifikasi", "ukuran", "yg", "gak", "kah", "vs", "versus", "beda",
    "bedanya", "perbedaan", "sama", "jelaskan", "sebutkan", "dijual", "jual", "cocok", "buat",
}


def tokenisasi(teks):
    """
    Pecah teks jadi kata kunci. Paham istilah teknis:
      'R32'   -> 'r32' dan '32'      '134a' -> '134a' dan '134'
      '1,5'   -> '1.5'               '2x1.5' -> '2' dan '1.5'
    """
    teks = teks.lower()
    teks = re.sub(r"(?<=\d),(?=\d)", ".", teks)   # 1,5 -> 1.5
    teks = re.sub(r"(?<=\d)x(?=\d)", " ", teks)   # 2x1.5 -> 2 1.5
    hasil = []
    for t in re.findall(r"[a-z]*\d+(?:\.\d+)?[a-z]*|[a-z]+", teks):
        if any(c.isdigit() for c in t):
            hasil.append(t)
            inti = re.findall(r"\d+(?:\.\d+)?", t)
            if inti and inti[0] != t:
                hasil.append(inti[0])
        elif len(t) >= 2 and t not in KATA_UMUM:
            hasil.append(t)
    return hasil


def teks_produk(p):
    return " ".join([p["nama"], p["jenis"], p["merek"], p["kategori"], p["kemasan"], p.get("ukuran") or ""])


def teks_fakta(f):
    return " ".join([f["jenis"], f["merek"], f["atribut"], f["nilai"]])


def cari_konteks(products, facts, question, riwayat, fokus_id=None, maks_produk=3, maks_jenis=3):
    """
    Tentukan produk dan jenis produk yang paling mungkin dimaksud pelanggan.
    Cara kerja (pencarian kata kunci sederhana, cikal bakal RAG):
      - Kata yang jarang muncul bernilai lebih tinggi (IDF).
      - Angka murni ("32", "1") sering kebetulan muncul di data lain, jadi satu angka saja
        tidak cukup. Harus ada kata/kode lain yang ikut cocok (misalnya "r32", "kabel"),
        atau minimal dua angka yang cocok (misalnya "2x1.5").
      - Skor sebuah jenis ("Freon R32") = bukti dari teks produk dan fakta jenis itu
        + bukti dari nama produknya. Jenis yang tidak punya bukti cukup tidak disertakan.
      - Pertanyaan sebelumnya ikut dihitung (setengah bobot) HANYA kalau pertanyaan sekarang
        tidak punya kata khas, supaya "stoknya ada?" tetap nyambung tapi perpindahan topik
        tidak ditarik balik.
      - fokus_id: produk yang sedang dibuka di website (opsional), jenisnya selalu disertakan.
    Mengembalikan dict: produk (daftar produk), jenis (daftar nama jenis), fakta (daftar fakta).
    """
    jenis_semua = sorted({p["jenis"] for p in products})

    # --- dokumen per produk dan per jenis (gabungan produk dan fakta jenis itu) ---
    dok_p = {p["id"]: set(tokenisasi(teks_produk(p))) for p in products}
    dok_j = {j: set() for j in jenis_semua}
    for p in products:
        dok_j[p["jenis"]] |= dok_p[p["id"]]
    for f in facts:
        if f["jenis"] in dok_j:
            dok_j[f["jenis"]] |= set(tokenisasi(teks_fakta(f)))

    def idf(kata, dok):
        df = sum(1 for d in dok.values() if kata in d)
        return math.log((len(dok) + 1) / (df + 0.5))

    def punya_huruf(kata):
        return any(c.isalpha() for c in kata)

    def hitung(bobot):
        # Skor tiap produk. Satu angka murni saja tidak cukup.
        sp = {}
        for pid, d in dok_p.items():
            cocok = [k for k in bobot if k in d]
            sah = any(punya_huruf(k) for k in cocok) or len(cocok) >= 2
            sp[pid] = sum(bobot[k] * idf(k, dok_p) for k in cocok) if sah else 0.0
        # Skor tiap jenis: bukti teks (hanya kata/kode yang mengandung huruf) + bukti nama produk.
        sj = {}
        for j, d in dok_j.items():
            teks = sum(bobot[k] * idf(k, dok_j) for k in bobot if k in d and punya_huruf(k))
            produk = max((sp[p["id"]] for p in products if p["jenis"] == j), default=0.0)
            sj[j] = teks + produk
        return sp, sj

    # Langkah 1: pertanyaan sekarang saja.
    bobot = {}
    for kata in tokenisasi(question):
        bobot[kata] = bobot.get(kata, 0) + 1.0
    skor_p, skor_j = hitung(bobot)

    # Langkah 2: kalau pertanyaan sekarang "lemah", ia merujuk ke topik sebelumnya.
    ambang = 0.5 * math.log(len(jenis_semua) + 1)
    if riwayat and max(skor_j.values(), default=0) < ambang:
        for kata in tokenisasi(riwayat[-1][0]):
            bobot[kata] = bobot.get(kata, 0) + 0.5
        skor_p, skor_j = hitung(bobot)

    # Jenis disertakan hanya kalau cukup kuat, dan tidak jauh di bawah jenis teratas.
    urut_j = sorted(((s, j) for j, s in skor_j.items() if s >= ambang), reverse=True)
    jenis = []
    if urut_j:
        puncak = urut_j[0][0]
        jenis = [j for s, j in urut_j if s >= 0.6 * puncak][:maks_jenis]

    urut_p = sorted(((skor_p[p["id"]], p) for p in products if skor_p[p["id"]] > 0), key=lambda x: -x[0])
    produk = [p for _, p in urut_p[:maks_produk]]

    if fokus_id:
        fokus = next((p for p in products if p["id"] == fokus_id), None)
        if fokus:
            if fokus not in produk:
                produk = [fokus] + produk[: maks_produk - 1]
            if fokus["jenis"] not in jenis:
                jenis = [fokus["jenis"]] + jenis[: maks_jenis - 1]

    fakta = [f for j in jenis for f in facts if f["jenis"] == j]

    # Fakta merek: kalau pembeli menyebut nama merek atau nama dagang yang ada di fakta
    # (misalnya "Genetron"), ambil baris merek itu langsung. Nama dagang sering muncul di
    # banyak jenis sekaligus sehingga tidak cocok dipakai untuk memilih jenis.
    generik = {"freon", "kabel", "pipa", "nym", "tembaga"}
    kata_tanya = {k for k in tokenisasi(question) if punya_huruf(k) and len(k) >= 3 and k not in generik}
    if kata_tanya:
        ada = {f["id"] for f in fakta}
        ekstra = [
            f for f in facts
            if f["merek"] != "Semua merek" and f["id"] not in ada and kata_tanya & set(tokenisasi(f["merek"]))
        ]
        fakta += ekstra[:12]
    return {"produk": produk, "jenis": jenis, "fakta": fakta}


# Penanda sumber di teks: [F033], [F033, F034], atau nomor hasil penggantian: [1], [1, 2]
POLA_KODE = re.compile(r"\[\s*(F\d{3}(?:\s*,\s*F\d{3})*)\s*\]")
POLA_PENANDA = re.compile(r"[ \t]*\[\s*(?:F\d{3}|\d{1,2})(?:\s*,\s*(?:F\d{3}|\d{1,2}))*\s*\]")


def bersihkan_penanda(teks):
    """Buang penanda sumber dari teks (dipakai untuk riwayat, supaya Gemini tidak meniru nomor)."""
    return POLA_PENANDA.sub("", teks)


def daftar_kutipan(jawaban, fakta_dipakai):
    """Fakta yang benar-benar dikutip dalam jawaban (urut kemunculan, tanpa duplikat)."""
    by_id = {f["id"]: f for f in fakta_dipakai}
    hasil = []
    for m in POLA_KODE.finditer(jawaban):
        for kode in re.findall(r"F\d{3}", m.group(1)):
            if kode in by_id and by_id[kode] not in hasil:
                hasil.append(by_id[kode])
    return hasil


def proses_sumber(jawaban, fakta_dipakai):
    """
    Ganti kode [F033] di jawaban menjadi nomor [1], [2], ... dan susun daftar sumbernya.
    Kode yang tidak ada di data (karangan model) dibuang. Mengembalikan (jawaban_baru, sumber).
    """
    by_id = {f["id"]: f for f in fakta_dipakai}
    nomor, sumber = {}, []

    def ganti(m):
        ns = []
        for kode in re.findall(r"F\d{3}", m.group(1)):
            f = by_id.get(kode)
            if not f:
                continue
            kunci = (f["sumber"], f["url"])
            if kunci not in nomor:
                nomor[kunci] = len(nomor) + 1
                sumber.append({"n": nomor[kunci], "label": f["sumber"], "url": f["url"], "level": f["tingkat"]})
            if nomor[kunci] not in ns:
                ns.append(nomor[kunci])
        return "[" + ", ".join(str(n) for n in sorted(ns)) + "]" if ns else ""

    baru = POLA_KODE.sub(ganti, jawaban)
    baru = re.sub(r"[ \t]+([.,;:!?])", r"\1", baru)         # rapikan spasi sebelum tanda baca
    baru = re.sub(r"(?<=\S)[ \t]{2,}(?=\S)", " ", baru)      # rapikan spasi ganda sisa kode yang dibuang
    return baru, sumber


def susun_konteks(products, facts, history, question, fokus_id=None):
    """
    Gabungkan: katalog toko + fakta bersumber untuk jenis yang relevan + riwayat + pertanyaan.
    Mengembalikan (prompt, produk_terkait, fakta_dipakai).
    """
    by_id = {p["id"]: p for p in products}
    konteks = cari_konteks(products, facts, question, history, fokus_id)

    katalog = "\n".join(baris_katalog(p, by_id) for p in products)
    if konteks["fakta"]:
        bagian = []
        urutan_jenis = []
        for f in konteks["fakta"]:
            if f["jenis"] not in urutan_jenis:
                urutan_jenis.append(f["jenis"])
        for j in urutan_jenis:
            baris = "\n".join(baris_fakta(f) for f in konteks["fakta"] if f["jenis"] == j)
            bagian.append(f"### {j}\n{baris}")
        fakta_teks = "\n\n".join(bagian)
    else:
        fakta_teks = "(tidak ada fakta terverifikasi yang cocok dengan pertanyaan ini)"

    # Maksimal 4 tanya-jawab terakhir. Jawaban dipotong, dan penanda sumbernya dibuang.
    riwayat = ""
    for q, a in history[-4:]:
        riwayat += f"Pembeli: {q}\nAsisten: {bersihkan_penanda(a)[:600]}\n"
    if not riwayat:
        riwayat = "(percakapan baru)"

    prompt = (
        f"KATALOG TOKO (seluruh produk yang dijual, data kasir):\n{katalog}\n\n"
        f"FAKTA TERVERIFIKASI (sebut kode sumbernya saat dipakai):\n{fakta_teks}\n\n"
        f"RIWAYAT PERCAKAPAN:\n{riwayat}\n\n"
        f"PERTANYAAN PEMBELI:\n{question}"
    )
    return prompt, konteks["produk"], konteks["fakta"]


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
    facts = load_facts()
    client = None if args.dry_run else make_client()

    print("=== Chat Herry Cool (data dari POS dan fakta bersumber tim DS) ===")
    print("Ketik 'keluar' untuk selesai.\n")
    print(f"Bot   : {SAMBUTAN}\n")  # sambutan otomatis, seperti chatbot toko online

    history = []
    while True:
        question = input("Anda  : ").strip()
        if not question:
            continue
        if question.lower() == "keluar":
            break

        prompt, terkait, fakta_dipakai = susun_konteks(products, facts, history, question)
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
            else:
                kutipan = daftar_kutipan(answer, fakta_dipakai)
                if kutipan:
                    print("\n\n   Sumber:")
                    for f in kutipan:
                        tingkat = "resmi" if f["tingkat"] == "A" else "sekunder"
                        print(f"   [{f['id']}] {f['sumber']} ({tingkat}) {f['url']}")
            print(f"\n   [debug] selesai dalam {time.time() - t0:.1f} detik\n")

        history.append((question, answer))


if __name__ == "__main__":
    main()
