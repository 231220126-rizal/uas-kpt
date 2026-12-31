Video Presentasi UAS: (isi tautan YouTube Unlisted)

# Toko Buku Terdistribusi

## Menjalankan
    cp .env.example .env
    docker compose up -d --build
    docker compose exec api python seed.py

Frontend http://localhost:8080 · Swagger http://localhost:8000/docs · RabbitMQ http://localhost:15672 (guest/guest)

## Uji beban
Ubah `WORKERS` / `CACHE_ENABLED` di `.env`, lalu `docker compose up -d api`.
Untuk skenario Write, set `RATE_LIMIT=1000` agar tidak terkena 429, dan naikkan stok buku ID 1 minimal 50.

    pip install -r requirements.txt
    TOTAL=100 locust ReadUser --headless -u 20 -r 20 -H http://localhost:8000
    TOTAL=50 locust WriteUser --headless -u 10 -r 10 -H http://localhost:8000

(PowerShell: `$env:TOTAL=100` dahulu.)

## Uji fault tolerance
    docker compose stop redis      # GET /books tetap jalan
    docker compose stop rabbitmq   # POST /transactions -> 503
    docker compose stop worker     # status tetap pending
    docker compose start redis rabbitmq worker

## Dokumentasi
- [Laporan Proyek UAS (PDF)](docs/laporan_uas.pdf)
- [Laporan Proyek UAS (Markdown)](docs/laporan-uas.md)
