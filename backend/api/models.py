from typing import Optional
from pydantic import BaseModel, Field


class BookCreate(BaseModel):
    judul: str = Field(min_length=1)
    penulis: str = Field(min_length=1)
    penerbit: str = Field(min_length=1)
    harga: int = Field(gt=0, le=100_000_000)
    stok: int = Field(ge=0, le=1_000_000)


class BookUpdate(BaseModel):
    judul: Optional[str] = Field(None, min_length=1)
    penulis: Optional[str] = Field(None, min_length=1)
    penerbit: Optional[str] = Field(None, min_length=1)
    harga: Optional[int] = Field(None, gt=0, le=100_000_000)
    stok: Optional[int] = Field(None, ge=0, le=1_000_000)


class TransactionCreate(BaseModel):
    book_id: int = Field(gt=0, le=2_147_483_647)
    jumlah: int = Field(gt=0, le=1_000_000)
