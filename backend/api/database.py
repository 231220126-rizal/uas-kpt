import os
import asyncpg

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
  id SERIAL PRIMARY KEY, judul TEXT NOT NULL, penulis TEXT NOT NULL,
  penerbit TEXT NOT NULL, harga INTEGER NOT NULL CHECK (harga > 0),
  stok INTEGER NOT NULL CHECK (stok >= 0));
CREATE TABLE IF NOT EXISTS transactions (
  id SERIAL PRIMARY KEY, book_id INTEGER REFERENCES books(id) ON DELETE SET NULL,
  jumlah INTEGER NOT NULL CHECK (jumlah > 0), total_harga BIGINT NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS idx_trx_status ON transactions(status);
"""


async def create_pool():
    # Pool asinkron: koneksi dipakai ulang antar-coroutine (min 2, maks 10 per proses)
    pool = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=2, max_size=10,
                                     command_timeout=10)
    async with pool.acquire() as db, db.transaction():
        # Advisory lock agar beberapa proses tidak membuat tabel bersamaan
        await db.execute("SELECT pg_advisory_xact_lock(1)")
        await db.execute(SCHEMA)
    return pool
