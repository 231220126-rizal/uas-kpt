import asyncio
from database import create_pool

SEED_DATA = [
    ("Laskar Pelangi", "Andrea Hirata", "Bentang Pustaka", 89000, 25),
    ("Bumi Manusia", "Pramoedya Ananta Toer", "Hasta Mitra", 95000, 15),
    ("Filosofi Teras", "Henry Manampiring", "Kompas", 78000, 30),
    ("Atomic Habits", "James Clear", "Gramedia Pustaka", 109000, 20),
    ("Sapiens", "Yuval Noah Harari", "Kepustakaan Populer Gramedia", 125000, 10),
    ("Pulang", "Tere Liye", "Republika", 85000, 18),
    ("Laut Bercerita", "Leila S. Chudori", "Kepustakaan Populer Gramedia", 92000, 12),
    ("Cantik Itu Luka", "Eka Kurniawan", "Gramedia Pustaka", 98000, 8),
    ("Hujan", "Tere Liye", "Gramedia Pustaka", 79000, 22),
    ("Negeri 5 Menara", "Ahmad Fuadi", "Gramedia Pustaka", 88000, 14),
    ("Perahu Kertas", "Dee Lestari", "Bentang Pustaka", 82000, 16),
    ("Dilan 1990", "Pidi Baiq", "Pastel Books", 75000, 35),
]


async def seed():
    pool = await create_pool()
    if await pool.fetchval("SELECT COUNT(*) FROM books") == 0:
        await pool.executemany("INSERT INTO books (judul,penulis,penerbit,harga,stok) VALUES ($1,$2,$3,$4,$5)", SEED_DATA)
    print("Seed selesai")
    await pool.close()


asyncio.run(seed())
