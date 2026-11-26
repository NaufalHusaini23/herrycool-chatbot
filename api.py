"""
API Chatbot Herry Cool (FastAPI)

Fungsinya: membungkus chatbot.py supaya bisa dipanggil dari website.
API key Gemini hanya ada di server ini, TIDAK PERNAH dikirim ke browser.

Cara menjalankan (dari folder ini):
    python -m uvicorn api:app --reload

Lalu buka:
    http://127.0.0.1:8000/demo   -> halaman contoh dengan ikon chat
    http://127.0.0.1:8000/docs   -> dokumentasi API otomatis (Swagger)

Mode contoh tanpa Gemini (tidak butuh API key, tidak memakai kuota):
    Windows (CMD)  : set MOCK_MODE=1 && python -m uvicorn api:app --reload
    Mac/Linux      : MOCK_MODE=1 python -m uvicorn api:app --reload
"""

import os
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator

import chatbot

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

# Mode contoh: jawaban palsu tanpa memanggil Gemini. Berguna untuk tim Full-Stack
# yang sedang membangun tampilan dan belum punya API key.
MOCK_MODE = os.getenv("MOCK_MODE", "0") == "1"

# Batas permintaan per alamat IP per menit. Melindungi kuota gratis Gemini.
BATAS_PER_MENIT = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))

PRODUCTS = chatbot.load_products()
_client = None
_client_lock = threading.Lock()


def get_client():
    """Buat koneksi Gemini sekali saja, lalu dipakai ulang."""
    global _client
    with _client_lock:
        if _client is None:
            _client = chatbot.make_client()
        return _client


@asynccontextmanager
async def lifespan(app):
    # Gagal cepat dan jelas saat server dinyalakan kalau API key belum diisi.
    if not MOCK_MODE:
        get_client()
    yield


app = FastAPI(
    title="API Chatbot Herry Cool",
    description=(
        "Chatbot product knowledge untuk toko suku cadang AC Herry Cool. "
        "Pelanggan bertanya bebas, bot menjawab berdasarkan katalog toko."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS: izinkan website memanggil API ini dari browser.
# Saat pengembangan boleh "*". Saat deploy, isi ALLOWED_ORIGINS dengan alamat website
# yang sebenarnya, misalnya: ALLOWED_ORIGINS=https://herrycool.example.com
origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])


# ---------------------------------------------------------------------------
# Bentuk data (kontrak API)
# ---------------------------------------------------------------------------
class Pesan(BaseModel):
    role: Literal["user", "assistant"] = Field(description="Siapa yang menulis pesan ini")
    content: str = Field(max_length=2000, description="Isi pesan")


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500, description="Pesan terbaru dari pelanggan")
    history: list[Pesan] = Field(
        default_factory=list,
        max_length=20,
        description="Percakapan sebelumnya, urut dari yang paling lama. Disimpan oleh website, bukan server.",
    )
    product_id: Optional[str] = Field(
        default=None,
        description="Opsional: ID produk yang sedang dibuka pelanggan. ID yang tidak dikenal diabaikan.",
    )

    @field_validator("message")
    @classmethod
    def tidak_kosong(cls, v):
        if not v.strip():
            raise ValueError("message tidak boleh kosong")
        return v.strip()

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "message": "stoknya ada?",
                    "history": [
                        {"role": "assistant", "content": "Selamat datang di Herry Cool! ..."},
                        {"role": "user", "content": "ada kompresor 1,5 PK?"},
                        {"role": "assistant", "content": "Ada, FrostTech FT-150 ..."},
                    ],
                    "product_id": None,
                }
            ]
        }
    }


class ProdukTerkait(BaseModel):
    id: str
    name: str
    price_rp: int
    stock: int


class ChatResponse(BaseModel):
    answer: str = Field(description="Jawaban bot (boleh berisi **tebal** dan daftar berpoin)")
    status: Literal["ok", "unavailable"] = Field(
        description="ok = berhasil. unavailable = layanan AI sedang gangguan (answer berisi pesan untuk pelanggan)"
    )
    related_products: list[ProdukTerkait] = Field(
        description="Produk yang kemungkinan dimaksud, bisa ditampilkan sebagai kartu produk"
    )


class SambutanResponse(BaseModel):
    greeting: str


# ---------------------------------------------------------------------------
# Pembatas laju sederhana (di memori, per alamat IP)
# ---------------------------------------------------------------------------
_log_permintaan = defaultdict(deque)
_kunci_laju = threading.Lock()


def batasi_laju(request: Request):
    ip = request.client.host if request.client else "tidak-diketahui"
    sekarang = time.time()
    with _kunci_laju:
        antrean = _log_permintaan[ip]
        while antrean and sekarang - antrean[0] > 60:
            antrean.popleft()
        if len(antrean) >= BATAS_PER_MENIT:
            raise HTTPException(
                status_code=429,
                detail="Terlalu banyak pesan dalam waktu singkat. Silakan tunggu sebentar lalu coba lagi.",
            )
        antrean.append(sekarang)


# ---------------------------------------------------------------------------
# Fungsi bantu
# ---------------------------------------------------------------------------
def pasangan_riwayat(history):
    """
    Ubah daftar pesan [{role, content}] menjadi pasangan (pertanyaan, jawaban)
    seperti yang dipakai chatbot.py. Pesan yang tidak berpasangan (misalnya
    sambutan di awal) dilewati.
    """
    pasangan, tanya = [], None
    for m in history:
        if m.role == "user":
            tanya = m.content
        elif tanya is not None:
            pasangan.append((tanya, m.content))
            tanya = None
    return pasangan


def produk_terkait(riwayat, message, product_id):
    return [
        ProdukTerkait(id=p["id"], name=p["nama"], price_rp=p["harga_rp"], stock=p["stok"])
        for p in chatbot.cari_produk(PRODUCTS, message, riwayat, product_id)
    ]


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def beranda():
    return RedirectResponse("/demo")


@app.get("/demo", include_in_schema=False)
def demo():
    return FileResponse(BASE_DIR / "demo.html")


@app.get("/health", summary="Cek apakah layanan hidup")
def health():
    return {"status": "ok", "mode": "mock" if MOCK_MODE else "live", "product_count": len(PRODUCTS)}


@app.get("/greeting", response_model=SambutanResponse, summary="Teks sambutan saat jendela chat dibuka")
def greeting():
    return {"greeting": chatbot.SAMBUTAN}


@app.post("/chat", response_model=ChatResponse, summary="Kirim pesan pelanggan, terima jawaban bot")
def chat(req: ChatRequest, request: Request):
    # Dibuat "def" biasa (bukan async) supaya FastAPI menjalankannya di thread terpisah.
    # Pemanggilan Gemini bisa memakan beberapa detik dan tidak boleh memblokir pengguna lain.
    batasi_laju(request)

    riwayat = pasangan_riwayat(req.history)
    terkait = produk_terkait(riwayat, req.message, req.product_id)

    if MOCK_MODE:
        nama = terkait[0].name if terkait else "(tidak ada produk yang cocok)"
        return ChatResponse(
            answer=f"[MODE CONTOH, Gemini tidak dipanggil] Produk yang paling cocok: {nama}.",
            status="ok",
            related_products=terkait,
        )

    prompt = chatbot.build_prompt(PRODUCTS, riwayat, req.message, req.product_id)
    potongan = []
    jawaban = chatbot.ask_gemini(get_client(), prompt, potongan.append)

    if jawaban is None:
        return ChatResponse(answer=chatbot.PESAN_GAGAL, status="unavailable", related_products=[])

    # chatbot.py menandai jawaban yang putus di tengah lewat on_chunk. Di API, beri tahu
    # pelanggan dengan jelas (teks tanda itu sendiri tidak ikut dikirim).
    if any(chatbot.PENANDA_TERPOTONG in t for t in potongan):
        jawaban += "\n\n(Jawaban terpotong karena gangguan koneksi. Silakan kirim ulang pertanyaan Anda.)"

    return ChatResponse(answer=jawaban, status="ok", related_products=terkait)
