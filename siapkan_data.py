"""
Mengubah paket data tim DS (dataset_herrycool) menjadi data untuk chatbot.

Jalankan (dari folder ini):
    python siapkan_data.py "C:\\path\\ke\\dataset_herrycool"

Hasil:
    products.json  22 produk toko (dari POS) beserta stok dan produk pengganti
    facts.json     fakta terverifikasi beserta sumbernya

Aturan dari tim DS (README_AE.md) yang diikuti skrip ini:
  - Data sintetis TIDAK boleh tampil sebagai fakta. Jadi kolom rincian katalog toko
    (spesifikasi_teknis, material_utama, pemakaian_umum, skor_*, kelebihan, kekurangan,
    cocok_untuk, kelas_harga) sengaja TIDAK dibawa ke chatbot, dan baris pembanding
    (seluruhnya sintetis) juga tidak dipakai.
  - Ukuran kemasan hanya dipakai kalau berasal dari pemilik toko. Ukuran isi can,
    kaleng, dan tabung adalah asumsi tim, jadi tidak dibawa.
  - Baris fakta bertingkat C (listing marketplace, klaim penjual) tidak dipakai.

Jalankan ulang skrip ini kalau tim DS memperbarui datanya.
"""

import json
import sys
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).parent


def main(folder):
    ds = Path(folder)
    katalog = pd.read_csv(ds / "model_2_pembanding" / "katalog_toko.csv")
    stok = pd.read_csv(ds / "pendukung" / "stok_toko.csv")
    pengganti = pd.read_csv(ds / "pendukung" / "pengganti_stok_habis.csv")
    tabel = pd.read_csv(ds / "pendukung" / "tabel_perbandingan.csv")

    # ---------------- produk ----------------
    stok = stok.set_index("id_produk")
    daftar_pengganti = {}
    for _, r in pengganti.iterrows():
        daftar_pengganti.setdefault(r["id_habis"], []).append(r["id_pengganti"])

    produk = []
    for _, r in katalog.iterrows():
        pid = r["id_produk"]
        # Ukuran hanya kalau dari pemilik (bukan asumsi tim)
        ukuran = r["ukuran_kemasan"] if r["ukuran_asal"] == "pemilik" else None
        s = stok.loc[pid]
        produk.append(
            {
                "id": pid,
                "nama": r["nama_standar"],
                "jenis": r["jenis_produk"],
                "merek": r["merek"],
                "kategori": r["kategori_baku"],
                "kemasan": r["kemasan"],
                "satuan_harga": r["satuan_harga"],      # per kg, per can, per meter, ...
                "harga_rp": int(r["harga_jual_rp"]),
                "stok": float(s["stok"]),
                "status_stok": s["status_stok"],        # Normal / Rendah / Habis
                "ukuran": ukuran,
                "pengganti": daftar_pengganti.get(pid, []),
                "sumber": "POS Herry Cool (dibersihkan tim Data Science)",
            }
        )

    # ---------------- fakta terverifikasi ----------------
    tabel = tabel.dropna(subset=["nilai"])
    tabel = tabel[~tabel["tingkat_sumber"].str.startswith("C")]   # buang klaim marketplace
    fakta = []
    for i, r in enumerate(tabel.itertuples(index=False), start=1):
        nilai = str(r.nilai)
        if isinstance(r.satuan, str) and r.satuan.strip() not in ("", "-"):
            nilai = f"{nilai} {r.satuan}"
        fakta.append(
            {
                "id": f"F{i:03d}",
                "jenis": r.nama_produk,
                "merek": r.merek,                          # "Semua merek" = sifat jenis produk
                "atribut": r.atribut,
                "nilai": nilai,
                "sumber": r.sumber,
                "url": r.url if isinstance(r.url, str) else "",
                "tingkat": r.tingkat_sumber.split(":")[0].strip(),   # A atau B
            }
        )

    # ---------------- pemeriksaan sederhana ----------------
    ids = {p["id"] for p in produk}
    for p in produk:
        for x in p["pengganti"]:
            assert x in ids, f"pengganti {x} tidak ada di katalog"
    jenis_produk = {p["jenis"] for p in produk}
    jenis_fakta = {f["jenis"] for f in fakta}
    assert jenis_produk <= jenis_fakta, f"jenis tanpa fakta: {jenis_produk - jenis_fakta}"

    with open(BASE_DIR / "products.json", "w", encoding="utf-8") as f:
        json.dump(produk, f, ensure_ascii=False, indent=2)
    with open(BASE_DIR / "facts.json", "w", encoding="utf-8") as f:
        json.dump(fakta, f, ensure_ascii=False, indent=2)

    print(f"products.json: {len(produk)} produk")
    print(f"facts.json   : {len(fakta)} fakta (tingkat A: {sum(1 for x in fakta if x['tingkat']=='A')}, "
          f"B: {sum(1 for x in fakta if x['tingkat']=='B')}); baris marketplace dibuang: {len(pd.read_csv(ds / 'pendukung' / 'tabel_perbandingan.csv')) - len(fakta)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit('Cara pakai: python siapkan_data.py "C:\\path\\ke\\dataset_herrycool"')
    main(sys.argv[1])
