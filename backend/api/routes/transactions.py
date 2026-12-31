import asyncio
import json
import logging
import os
import aio_pika
from fastapi import APIRouter, HTTPException, Query, Request
import cache
from models import TransactionCreate

router = APIRouter(prefix="/transactions", tags=["Transactions"])
log = logging.getLogger("uvicorn.error")
conn = channel = None
lock = asyncio.Lock()  # mencegah koneksi ganda saat request serentak


async def send(body: bytes):
    global conn, channel
    async with lock:
        if conn is None or conn.is_closed or channel is None or channel.is_closed:
            if conn and not conn.is_closed:
                try:
                    await conn.close()
                except Exception:
                    pass
            conn = await aio_pika.connect(os.environ["RABBITMQ_URL"], timeout=2)
            channel = await conn.channel()  # publisher confirm aktif
            await channel.declare_queue("transaksi", durable=True, arguments={
                "x-dead-letter-exchange": "", "x-dead-letter-routing-key": "transaksi.dlq"})
        ch = channel
    try:
        await ch.default_exchange.publish(
            aio_pika.Message(body, delivery_mode=aio_pika.DeliveryMode.PERSISTENT),
            routing_key="transaksi", timeout=2)
    except Exception:
        async with lock:
            if channel is ch:
                old_conn = conn
                conn = channel = None
                if old_conn and not old_conn.is_closed:
                    try:
                        await old_conn.close()
                    except Exception:
                        pass
        raise


async def publish(body: bytes) -> bool:
    for attempt in range(4):  # 1 percobaan + 3 retry
        try:
            await asyncio.wait_for(send(body), 3)
            return True
        except Exception as e:
            log.warning("Publish gagal (%s): %r", attempt + 1, e)
            if attempt < 3:
                await asyncio.sleep(0.5 * 2 ** attempt)  # exponential backoff
    return False


def out(row):
    return {**dict(row), "created_at": row["created_at"].isoformat()}


@router.post("", status_code=202)
async def create(t: TransactionCreate, req: Request):
    if not await cache.allowed(req.client.host):
        raise HTTPException(429, "Terlalu banyak request")
    db = req.app.state.db
    stok = await db.fetchval("SELECT stok FROM books WHERE id=$1", t.book_id)
    if stok is None:
        raise HTTPException(404, "Buku tidak ditemukan")
    if stok < t.jumlah:
        raise HTTPException(409, "Stok tidak mencukupi")
    row = await db.fetchrow("INSERT INTO transactions (book_id,jumlah) VALUES ($1,$2) RETURNING *", t.book_id, t.jumlah)
    if not await publish(json.dumps({"id": row["id"]}).encode()):
        await db.execute("DELETE FROM transactions WHERE id=$1", row["id"])  # jangan tinggalkan pending palsu
        raise HTTPException(503, "Antrean tidak tersedia")
    return out(row)


@router.get("")
async def index(req: Request, status: str | None = None, skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)):
    rows = await req.app.state.db.fetch(
        "SELECT * FROM transactions WHERE ($1::text IS NULL OR status=$1) ORDER BY id DESC OFFSET $2 LIMIT $3",
        status, skip, limit)
    return [out(x) for x in rows]


@router.get("/{trx_id}")
async def show(trx_id: int, req: Request):
    row = await req.app.state.db.fetchrow("SELECT * FROM transactions WHERE id=$1", trx_id)
    if not row:
        raise HTTPException(404, "Transaksi tidak ditemukan")
    return out(row)
