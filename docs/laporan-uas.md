# Laporan Proyek UAS: Toko Buku Terdistribusi

| Informasi | Keterangan |
| :--- | :--- |
| **Judul Proyek** | Toko Buku Terdistribusi |
| **Nama** | Muhammad Rizal Assidiq |
| **NIM** | 231220126 |
| **Program Studi** | Teknik Informatika — Fakultas Teknik dan Ilmu Komputer |
| **Universitas** | Universitas Muhammadiyah Pontianak |
| **Mata Kuliah** | Komputasi Paralel dan Terdistribusi |
| **Dosen** | Yulrio Brianorman, S.Si., M.T. |
| **Semester** | Ganjil 2026/2027 |
| **Tautan Video Demo** | *(isi tautan YouTube Unlisted)* |

> Versi PDF siap kumpul tersedia di [`docs/laporan_uas.pdf`](laporan_uas.pdf) (12 halaman).

---

## 1. Deskripsi Aplikasi

**Toko Buku Terdistribusi** adalah pengembangan arsitektur dari proyek UTS (*Toko Buku API* — FastAPI + SQLite + `BackgroundTasks`) menjadi sistem terdistribusi penuh berbasis **7 layanan container** yang diorkestrasi dengan Docker Compose: **Nginx**, **Laravel 12 (PHP-FPM)**, **FastAPI + Uvicorn**, **PostgreSQL 16**, **Redis 7**, **RabbitMQ 3.13**, dan **Python Worker**.

### Fitur Utama
- CRUD lengkap katalog buku dengan paginasi (`?skip=0&limit=10`) dan validasi Pydantic v2.
- Caching *cache-aside* dengan Redis (TTL 60 detik) beserta invalidasi otomatis.
- Rate limiting atomik (`INCR` + `EXPIRE 10 NX`) pada `POST /transactions` (HTTP `429`).
- Transaksi pembelian asinkron via RabbitMQ (`202 Accepted` → `pending → processing → completed / failed`), *publisher confirm*, retry *exponential backoff*, dan *Dead Letter Queue* (`transaksi.dlq`).
- Pencegahan *race condition* lintas worker menggunakan transaksi PostgreSQL, `FOR UPDATE`, dan pembaruan stok bersyarat (`stok >= $2`).
- *Fault tolerance*: fallback ke DB saat Redis mati, rollback baris `pending` + HTTP `503` saat RabbitMQ mati, dan penahanan pesan saat worker berhenti.
- Frontend Laravel 12 (`/`, `/transaksi` dengan polling 2 detik, `/laporan`).

---

## 2. Bagian A – Pemahaman Konsep

### Soal A1 – Arsitektur Terdistribusi (8 Poin)

#### a. Diagram Arsitektur Sistem (Jalur Sinkron HTTP & Asinkron Queue)

```mermaid
flowchart LR
    U["Pengguna / Browser"] -->|"HTTP (Sinkron)"| N["frontend-nginx (:8080)"]
    N -->|"FastCGI :9000 (Sinkron)"| P["frontend-php (Laravel 12)"]
    P -->|"HTTP :8000 (Sinkron)"| A["Layanan API (FastAPI + Uvicorn)"]
    C["Klien API / Swagger / Locust"] -->|"HTTP REST :8000 (Sinkron)"| A
    A -->|"TCP :6379 (Sinkron)"| R["Redis 7 (Cache & Rate Limit)"]
    A -->|"SQL asyncpg :5432 (Sinkron)"| D["PostgreSQL 16"]
    A -.->|"AMQP Publish (Asinkron Queue)"| Q["RabbitMQ 3.13 (transaksi)"]
    Q -.->|"AMQP Consume (Asinkron Queue)"| W["Worker Transaksi"]
    Q -.->|"DLX retry >= 3"| DLQ["transaksi.dlq"]
    W -->|"UPDATE FOR UPDATE (Sinkron)"| D
    W -.->|"invalidate cache"| R
```

- **Jalur Sinkron (`-->`)**: Browser → Nginx (`:8080`) → PHP-FPM (`:9000`) → FastAPI (`:8000`), API ↔ Redis (`:6379`), API ↔ PostgreSQL (`:5432`), dan Worker → PostgreSQL (`:5432`).
- **Jalur Asinkron (`-.->`)**: FastAPI → RabbitMQ (`transaksi`, `AMQP :5672`) → Worker transaksi, serta pengalihan ke `transaksi.dlq` bila retry gagal ≥ 3 kali.

#### b. Alasan Decoupling API & Worker melalui Message Queue, serta Dampak Worker Mati Sesaat

1. **Responsivitas non-blocking**: `POST /transactions` tidak menahan koneksi HTTP selama proses pemotongan stok / simulasi I/O 3 detik, melainkan langsung membalas HTTP `202 Accepted`.
2. **Isolasi kegagalan**: Berbeda dari `BackgroundTasks` in-process pada UTS (hilang saat API crash), pesan disimpan di broker terpisah sehingga gangguan worker tidak menjatuhkan API, katalog, maupun laporan.
3. **Skalabilitas independen & backpressure**: `api` dan `worker` dapat diskalakan terpisah; worker membatasi beban serentak melalui `prefetch_count=10`.
4. **Keandalan pemrosesan**: *Publisher confirm*, retry *exponential backoff*, `ACK` hanya setelah `COMMIT`, serta DLQ `transaksi.dlq`.

**Apa yang terjadi jika Worker transaksi mati sesaat (`docker compose stop worker`)?**
1. API tetap berjalan normal dan membalas HTTP `202 Accepted` dengan baris berstatus `pending` di PostgreSQL.
2. Pesan tidak hilang karena antrean `transaksi` bersifat `durable=True` dan pesan dikirim dengan `DeliveryMode.PERSISTENT` (tertahan pada kolom *Ready* di RabbitMQ `:15672`).
3. Saat worker hidup kembali (manual atau via `restart: unless-stopped`), `aio_pika.connect_robust()` otomatis menyambung ulang, memproses seluruh pesan tertunda hingga `completed`/`failed`, menginvalidasi cache Redis, dan mengirim `ACK`.

#### c. Bagian I/O-bound vs. CPU-bound, Model Async FastAPI, dan Jumlah Worker Uvicorn

- **I/O-bound (dominan saat ini)**: query PostgreSQL (`asyncpg`), operasi Redis (`redis.asyncio`), publish/consume RabbitMQ (`aio-pika`), simulasi `await asyncio.sleep(3)`, dan panggilan HTTP server-side Laravel → FastAPI.
- **Berpotensi CPU-bound**: serialisasi/validasi payload JSON sangat besar, pembuatan laporan PDF/statistik berat, hashing password (`bcrypt`/`argon2`) bila autentikasi ditambahkan, resize/watermark cover buku, dan rekomendasi ML.
- **Model async FastAPI (`asyncio`)**: sangat efektif untuk operasi I/O-bound karena setiap `await` melepas kontrol ke *event loop* sehingga 1 worker melayani banyak request serentak. Sebaliknya, tugas CPU-bound memblokir *event loop* bila dijalankan langsung di coroutine.
- **Jumlah worker Uvicorn (`--workers N`)**: mengatasi keterbatasan Python **GIL** dengan menjalankan `N` proses independen (masing-masing memiliki GIL, *event loop*, dan pool `asyncpg` 2–10 koneksi sendiri). Meningkatkan throughput paralel untuk beban tinggi & CPU-bound, namun menambah konsumsi RAM dan koneksi DB (maks `N × 10`). Inisialisasi skema tetap aman karena `pg_advisory_xact_lock(1)`.

---

### Soal A2 – Konsistensi dan Cache (7 Poin)

#### a. Alur Data Satu Siklus Transaksi Lengkap (`POST /transactions` hingga Terlihat di Frontend)

1. Pengguna menekan **Beli** di `http://localhost:8080/transaksi`; Laravel meneruskan ke `POST http://api:8000/transactions` dengan JSON `{"book_id": ..., "jumlah": ...}`.
2. FastAPI memvalidasi body via Pydantic `TransactionCreate` (gagal → `422`).
3. API mengecek rate limit via `cache.allowed(req.client.host)` di Redis (melebihi `RATE_LIMIT` → `429`).
4. API mengecek stok di PostgreSQL (`404` jika buku tidak ada, `409` jika `stok < jumlah`).
5. Baris baru dimasukkan ke `transactions` dengan status `'pending'` dan `total_harga = 0`.
6. API memublikasikan `{"id": trx_id}` secara persisten ke antrean `transaksi` (publisher confirm, 1 percobaan + 3 retry, timeout 3s, backoff `0.5s, 1s, 2s`).
7. Jika gagal setelah 4 percobaan, baris `pending` dihapus dan API membalas HTTP `503 Antrean tidak tersedia`.
8. Jika sukses, API langsung membalas HTTP `202 Accepted` (`status='pending'`).
9. Worker menerima pesan (`prefetch_count=10`) dan mengubah status menjadi `'processing'` jika status sebelumnya `'pending'`/`'processing'` (idempoten).
10. Worker menjalankan simulasi I/O `await asyncio.sleep(3)`.
11. Dalam transaksi DB (`BEGIN ... COMMIT`), worker mengunci baris transaksi (`SELECT ... FOR UPDATE`) lalu menjalankan pembaruan stok bersyarat `UPDATE books SET stok=stok-$2 WHERE id=$1 AND stok>=$2 RETURNING harga`.
12. Jika berhasil memotong stok → status `'completed'` dan `total_harga = harga × jumlah`; jika tidak → `'failed'` dan `total_harga = 0`.
13. Worker memanggil `cache.invalidate(book_id)` dan mengirim `ACK` ke RabbitMQ.
14. JavaScript pada `app.blade.php` melakukan *polling* `/transaksi/data` setiap **2 detik** hingga status `completed`/`failed` dan total harga tampil di layar.

#### b. Strategi Cache-Aside & Kapan Cache Dihapus (Invalidation)

- **Pola Cache-Aside (`backend/api/cache.py`, `backend/api/routes/books.py`)**: `GET /books` memeriksa kunci `books:{skip}:{limit}` dan `GET /books/{book_id}` memeriksa kunci `book:{book_id}`. Saat *miss*, API mengambil dari PostgreSQL lalu menyimpan ke Redis dengan **`TTL = 60` detik**. Timeout Redis disetel ketat (`0.5s`) agar fallback ke DB berjalan cepat saat Redis mati.
- **Titik Invalidasi Cache**:
  - `POST /books` → hapus `books:*`
  - `PUT /books/{book_id}` → hapus `books:*` dan `book:{book_id}`
  - `DELETE /books/{book_id}` → hapus `books:*` dan `book:{book_id}`
  - `worker.py` setelah transaksi `COMMIT` (memotong stok) → hapus `books:*` dan `book:{book_id}`
- Penghapusan daftar memakai `r.scan_iter("books:*")` (non-blocking) diikuti `r.delete(*keys)`.

#### c. Risiko Stale Cache & Mitigasi melalui Invalidasi dan TTL

- **Risiko Stale Cache**: (1) stok kadaluarsa (*phantom stock*) sehingga pengguna melihat stok tersedia padahal sudah habis dan kena `409`; (2) harga/metadata lama masih tampil setelah admin memperbarui buku via `PUT /books/{id}`; (3) kegagalan invalidasi sementara saat Redis gangguan atau *race window* miss-then-write bersamaan.
- **Tiga Lapisan Mitigasi**:
  1. **Invalidasi eksplisit** setelah setiap *write* di API dan `COMMIT` di Worker menekan jendela ketidaksinkronan mendekati nol pada kondisi normal.
  2. **TTL 60 detik** menjadi jaring pengaman pasif apabila `invalidate()` sempat gagal karena gangguan jaringan sementara.
  3. **Otoritas transaksi tetap di PostgreSQL** — pengecekan stok awal dan pengurangan stok bersyarat (`stok >= $2`) tidak pernah membaca dari cache sehingga *stale cache* tidak dapat menyebabkan *overselling*.

---

## 3. Spesifikasi API, Basis Data & Perbaikan Kode

- **Basis data**: tabel `books` (`harga > 0`, `stok >= 0`) dan `transactions` (`book_id ON DELETE SET NULL`, `jumlah > 0`, indeks `idx_trx_status`), inisialisasi dengan `pg_advisory_xact_lock(1)`, seeding 12 buku (`seed.py`).
- **Endpoint utama**: `GET /`, `GET/POST /books`, `GET/PUT/DELETE /books/{id}`, `POST/GET /transactions`, `GET /transactions/{id}`, `GET /reports/ringkasan`.
- **Perbaikan keandalan yang diterapkan**: guard `channel is None` di `backend/api/routes/transactions.py`, pembacaan `CACHE_ENABLED` *case-insensitive* di `backend/api/cache.py`, dan kondisi berhenti `sent >= TOTAL and not stopping` di `locustfile.py`.
- **Verifikasi statis**: 11 file Python lolos `py_compile`; `docker-compose.yml` lolos `docker compose config --quiet`.

---

## 4. Pengujian (Locust & Fault Tolerance)

> **Catatan Status Pengujian Live:** Pengujian runtime Docker belum dapat dijalankan di mesin ini karena `wsl --status` melaporkan virtualisasi belum aktif (*Virtual Machine Platform* / BIOS virtualization belum menyala). Aktifkan virtualisasi terlebih dahulu (`wsl.exe --install --no-distribution` + restart + Docker Desktop), lalu jalankan perintah di bawah untuk mengisi hasil aktual.

```powershell
# Persiapan
docker compose up -d --build
docker compose exec api python seed.py

# Uji Beban (Locust)
pip install -r requirements.txt
$env:TOTAL=100; locust ReadUser --headless -u 20 -r 20 -H http://localhost:8000
$env:TOTAL=50; locust WriteUser --headless -u 10 -r 10 -H http://localhost:8000  # set RATE_LIMIT=1000 & stok ID 1 >= 50

# Uji Fault Tolerance
docker compose stop redis      # GET /books tetap jalan
docker compose stop rabbitmq   # POST /transactions -> 503
docker compose stop worker     # status tetap pending
docker compose start redis rabbitmq worker
```

| Skenario | `WORKERS` | `CACHE_ENABLED` | Total | Gagal | Avg (ms) | Med (ms) | p95 (ms) | Max (ms) | RPS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ReadUser` | `1` | `false` | 100 | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` |
| `ReadUser` | `1` | `true` | 100 | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` |
| `ReadUser` | `4` | `false` | 100 | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` |
| `ReadUser` | `4` | `true` | 100 | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` |
| `WriteUser` | `1` | `true` | 50 | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` |
| `WriteUser` | `4` | `true` | 50 | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` | `[isi]` |
