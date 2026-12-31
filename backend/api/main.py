from contextlib import asynccontextmanager
import asyncpg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from database import create_pool
from routes import books, transactions, reports


@asynccontextmanager
async def lifespan(app):
    app.state.db = await create_pool()
    yield
    await app.state.db.close()


app = FastAPI(title="Toko Buku API", version="2.0.0", lifespan=lifespan)
for m in (books, transactions, reports):
    app.include_router(m.router)


async def unavailable(request, exc):
    return JSONResponse({"detail": "Basis data tidak tersedia"}, status_code=503)


for err in (OSError, TimeoutError, asyncpg.PostgresConnectionError,
            asyncpg.CannotConnectNowError, asyncpg.AdminShutdownError):
    app.add_exception_handler(err, unavailable)


@app.get("/")
async def root():
    return {"message": "Toko Buku API", "docs": "/docs"}
