"""
Alat diagnosis: model Gemini apa saja yang tersedia untuk API key Anda,
dan mana yang paling cepat menjawab saat ini.

Jalankan:  python cek_model.py
Tidak perlu mengubah apa pun. Semua model diuji BERSAMAAN (paralel),
jadi tidak perlu menunggu satu per satu. Batas tunggu per model: 30 detik.

Hasilnya diurutkan dari yang tercepat. Pakai yang paling atas sebagai
GEMINI_MODEL di file .env.
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE_DIR = Path(__file__).parent
BATAS_DETIK = int(sys.argv[1]) if len(sys.argv) > 1 else 30
# Kata yang menandakan model bukan untuk teks biasa (gambar, suara, dll.)
BUKAN_TEKS = ("image", "tts", "omni", "banana", "live", "audio", "embedding")


def daftar_model(client):
    """Ambil nama model Gemini yang bisa menghasilkan teks, untuk key ini."""
    nama_nama = []
    for m in client.models.list():
        nama = m.name.replace("models/", "")
        aksi = m.supported_actions or []
        if "gemini" in nama and "generateContent" in aksi:
            nama_nama.append(nama)
    return sorted(nama_nama)


def ukur(client, model):
    """
    Ukur satu model: berapa detik sampai kata pertama dan sampai selesai.
    Mengembalikan dict hasil. Tidak melempar error, supaya aman dijalankan paralel.
    """
    from google.genai import types

    # Coba dengan thinking rendah dulu. Kalau model menolak (400), coba tanpa pengaturan.
    for level in ("low", None):
        config = types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=level) if level else None
        )
        t0 = time.time()
        pertama = None
        try:
            for chunk in client.models.generate_content_stream(
                model=model,
                contents="Sebutkan satu manfaat freon pada AC dalam satu kalimat.",
                config=config,
            ):
                if chunk.text and pertama is None:
                    pertama = time.time() - t0
            return {"model": model, "ok": True, "pertama": pertama or 0.0,
                    "total": time.time() - t0, "thinking": level or "tanpa"}
        except Exception as e:
            kode = getattr(e, "code", None)
            if kode == 400 and level:
                continue  # coba lagi tanpa pengaturan thinking
            return {"model": model, "ok": False, "kode": kode,
                    "galat": type(e).__name__, "total": time.time() - t0}


def main():
    from dotenv import load_dotenv
    from google import genai
    from google.genai import types

    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or "isi_api_key" in api_key:
        raise SystemExit("API key belum diisi di .env")

    client = genai.Client(
        api_key=api_key, http_options=types.HttpOptions(timeout=BATAS_DETIK * 1000)
    )

    print("=== MODEL TEKS YANG TERSEDIA UNTUK KEY ANDA ===")
    try:
        semua = daftar_model(client)
    except Exception as e:
        raise SystemExit(f"Gagal mengambil daftar model: {type(e).__name__}: {e}")
    kandidat = [m for m in semua if "flash" in m and not any(k in m for k in BUKAN_TEKS)]
    for m in kandidat:
        print(" -", m)

    print(f"\nMenguji {len(kandidat)} model bersamaan (maks {BATAS_DETIK} detik)...")
    with ThreadPoolExecutor(max_workers=len(kandidat)) as pool:
        hasil = list(pool.map(lambda m: ukur(client, m), kandidat))

    berhasil = sorted([h for h in hasil if h["ok"]], key=lambda h: h["pertama"])
    gagal = [h for h in hasil if not h["ok"]]

    print("\n=== BERHASIL (tercepat di atas) ===")
    if not berhasil:
        print("(tidak ada)")
    for h in berhasil:
        print(f"  {h['model']:<28} kata pertama {h['pertama']:5.1f} dtk | selesai {h['total']:5.1f} dtk | thinking={h['thinking']}")

    print("\n=== GAGAL ===")
    if not gagal:
        print("(tidak ada)")
    for h in gagal:
        alasan = "timeout (tidak ada balasan)" if h["kode"] is None else f"kode {h['kode']}"
        print(f"  {h['model']:<28} {alasan} setelah {h['total']:.1f} dtk")

    if berhasil:
        print(f"\nSARAN: coba  GEMINI_MODEL={berhasil[0]['model']}  di file .env")
        if len(berhasil) > 1:
            print(f"       cadangan  GEMINI_FALLBACK_MODEL={berhasil[1]['model']}")


if __name__ == "__main__":
    main()