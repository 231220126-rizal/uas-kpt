from fastapi import APIRouter, Request

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/ringkasan")
async def summary(req: Request):
    rows = await req.app.state.db.fetch(
        "SELECT status, COUNT(*) AS jumlah, COALESCE(SUM(total_harga),0)::bigint AS total_harga "
        "FROM transactions GROUP BY status ORDER BY status")
    return [dict(x) for x in rows]
