import asyncio
import json
import logging
import os
import aio_pika
import cache
from database import create_pool

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("worker")


async def process(pool, trx_id):
    status = await pool.fetchval(
        "UPDATE transactions SET status='processing' WHERE id=$1 AND status IN ('pending','processing') RETURNING status", trx_id)
    if not status:
        return  # idempoten: sudah selesai atau tidak ada
    await asyncio.sleep(3)  # simulasi proses
    async with pool.acquire() as db, db.transaction():  # BEGIN ... COMMIT
        # Kunci baris transaksi agar pesan ganda tidak mengurangi stok dua kali
        t = await db.fetchrow("SELECT * FROM transactions WHERE id=$1 FOR UPDATE", trx_id)
        if not t or t["status"] != "processing":
            return
        # Pembaruan bersyarat: stok tidak mungkin negatif
        harga = await db.fetchval(
            "UPDATE books SET stok=stok-$2 WHERE id=$1 AND stok>=$2 RETURNING harga", t["book_id"], t["jumlah"])
        await db.execute("UPDATE transactions SET status=$2, total_harga=$3 WHERE id=$1",
                         trx_id, "completed" if harga else "failed", (harga or 0) * t["jumlah"])
    await cache.invalidate(t["book_id"])
    log.info("Transaksi %s selesai", trx_id)


async def main():
    pool = await create_pool()
    conn = await aio_pika.connect_robust(os.environ["RABBITMQ_URL"])
    channel = await conn.channel()
    await channel.set_qos(prefetch_count=10)
    await channel.declare_queue("transaksi.dlq", durable=True)
    queue = await channel.declare_queue("transaksi", durable=True, arguments={
        "x-dead-letter-exchange": "", "x-dead-letter-routing-key": "transaksi.dlq"})

    async def handle(msg):
        retry = int((msg.headers or {}).get("x-retry", 0))
        try:
            await process(pool, json.loads(msg.body)["id"])
            await msg.ack()  # ack hanya setelah basis data berhasil
        except Exception:
            log.exception("Gagal memproses (retry %s)", retry)
            if retry >= 3:
                await msg.reject(requeue=False)  # masuk transaksi.dlq
                return
            await asyncio.sleep(2 ** retry)
            await channel.default_exchange.publish(aio_pika.Message(
                msg.body, headers={"x-retry": retry + 1},
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT), routing_key="transaksi")
            await msg.ack()

    await queue.consume(handle)
    await asyncio.Future()


asyncio.run(main())
