from fastapi import APIRouter, HTTPException, Query, Request
import cache
from models import BookCreate, BookUpdate

router = APIRouter(prefix="/books", tags=["Books"])
MISSING = HTTPException(404, "Buku tidak ditemukan")


@router.get("")
async def list_books(req: Request, skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)):
    key = f"books:{skip}:{limit}"
    data = await cache.get(key)  # cache-aside: cek Redis dahulu
    if data is None:
        rows = await req.app.state.db.fetch("SELECT * FROM books ORDER BY id OFFSET $1 LIMIT $2", skip, limit)
        data = [dict(x) for x in rows]
        await cache.put(key, data)
    return data


@router.get("/{book_id}")
async def get_book(book_id: int, req: Request):
    data = await cache.get(f"book:{book_id}")
    if data is None:
        row = await req.app.state.db.fetchrow("SELECT * FROM books WHERE id=$1", book_id)
        if not row:
            raise MISSING
        data = dict(row)
        await cache.put(f"book:{book_id}", data)
    return data


@router.post("", status_code=201)
async def create_book(b: BookCreate, req: Request):
    row = await req.app.state.db.fetchrow(
        "INSERT INTO books (judul,penulis,penerbit,harga,stok) VALUES ($1,$2,$3,$4,$5) RETURNING *",
        b.judul, b.penulis, b.penerbit, b.harga, b.stok)
    await cache.invalidate()
    return dict(row)


@router.put("/{book_id}")
async def update_book(book_id: int, b: BookUpdate, req: Request):
    data = b.model_dump(exclude_none=True)
    if not data:
        raise HTTPException(422, "Tidak ada data yang diperbarui")
    # Nama kolom aman karena berasal dari field model Pydantic
    sets = ",".join(f"{k}=${i}" for i, k in enumerate(data, 2))
    row = await req.app.state.db.fetchrow(f"UPDATE books SET {sets} WHERE id=$1 RETURNING *", book_id, *data.values())
    if not row:
        raise MISSING
    await cache.invalidate(book_id)
    return dict(row)


@router.delete("/{book_id}")
async def delete_book(book_id: int, req: Request):
    if not await req.app.state.db.fetchval("DELETE FROM books WHERE id=$1 RETURNING id", book_id):
        raise MISSING
    await cache.invalidate(book_id)
    return {"message": "Buku dihapus"}
