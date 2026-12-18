# Deployment TelMatch

## Target Hosting

Aplikasi dirancang untuk berjalan di VM cloud free-tier dengan Docker Compose (subject to ketersediaan, eligibility, dan kuota penyedia; free-tier tidak dijamin permanen). Bot berjalan mandiri di server dan tidak bergantung pada laptop developer.

## Arsitektur Deployment

```text
Telegram Bot API
      ^
      | long polling (outbound)
      |
  [bot container] --private network--> [db container: PostgreSQL]
                                             |
                                             v
                                    volume postgres_data (persisten)
```

- Hanya service `bot` yang mengakses Telegram.
- PostgreSQL tidak mempublikasikan port ke host; hanya dapat diakses melalui network internal Compose.
- Konfigurasi sensitif diberikan melalui `.env`, bukan di dalam image.
- Volume persisten menyimpan data PostgreSQL.

## Prasyarat

- VM Linux dengan Docker Engine dan Docker Compose plugin.
- Bot token dari `@BotFather`.
- Kredensial SMTP untuk production (pengiriman OTP).
- Domain email institusional yang diizinkan.
- Untuk production, akses keluar HTTPS ke Telegram API dan koneksi SMTP keluar.

## File Deployment

- `deployment/Dockerfile`: image Python 3.12 slim, pengguna non-root `app`, menjalankan `python -m app.main`.
- `deployment/docker-compose.yml`: service `db` dan `bot`, healthcheck `pg_isready`, restart `unless-stopped`, volume `postgres_data`, network internal `backend`.
- `.env.example`: template konfigurasi. Salin menjadi `.env` di root proyek.

## Langkah Deployment

1. Siapkan server dan pasang Docker + Compose plugin.
2. Salin proyek ke server.
3. Buat konfigurasi:

   ```bash
   cp .env.example .env
   ```

4. Edit `.env` minimal:

   ```env
   APP_ENV=production
   BOT_TOKEN=<token asli>
   SECRET_KEY=<nilai acak panjang>
   ALLOWED_EMAIL_DOMAINS=<domain institusional>
   EMAIL_BACKEND=smtp
   SMTP_HOST=<host smtp>
   SMTP_PORT=587
   SMTP_USERNAME=<user smtp>
   SMTP_PASSWORD=<password smtp>
   SMTP_FROM_EMAIL=<alamat pengirim>
   SMTP_FROM_NAME=TelMatch
   SMTP_STARTTLS=true
   SMTP_USE_TLS=false
   SMTP_TIMEOUT_SECONDS=15
   ADMIN_TELEGRAM_IDS=<telegram id admin, dipisahkan koma>
   ```

   Catatan: `APP_ENV=production` menolak `EMAIL_BACKEND=console` dan mewajibkan minimal satu mode TLS SMTP (`SMTP_STARTTLS` atau `SMTP_USE_TLS`). Gunakan port 587 dengan STARTTLS atau port 465 dengan implicit TLS (`SMTP_STARTTLS=false`, `SMTP_USE_TLS=true`). `SMTP_USERNAME` dan `SMTP_PASSWORD` harus diisi berpasangan. Jangan memakai password email pribadi; gunakan kredensial layanan/penyedia yang diotorisasi. Untuk Outlook/Microsoft 365 kampus, pastikan admin mengizinkan SMTP AUTH atau gunakan penyedia email transaksional dengan domain pengirim terverifikasi.

5. Wajib atur kredensial database Compose melalui `.env`:

   ```env
   POSTGRES_USER=telmatch
   POSTGRES_PASSWORD=<password kuat>
   POSTGRES_DB=telmatch
   ```

   Compose menolak start jika `POSTGRES_PASSWORD` kosong. Compose membentuk `DATABASE_URL` internal untuk container bot dari nilai-nilai ini; nilai `DATABASE_URL` di `.env` dipakai untuk akses dari host (misalnya migrasi manual).

6. Jalankan:

   ```bash
   docker compose --env-file .env -f deployment/docker-compose.yml up --build -d
   ```

   Command container bot menjalankan `alembic upgrade head` lalu `python -m app.main`.

7. Periksa status dan log:

   ```bash
   docker compose --env-file .env -f deployment/docker-compose.yml ps
   docker compose --env-file .env -f deployment/docker-compose.yml logs -f bot
   ```

## Migrasi Database

Bot menjalankan migrasi otomatis saat start. Untuk menjalankan manual:

```bash
docker compose --env-file .env -f deployment/docker-compose.yml run --rm bot alembic upgrade head
```

Jangan mengubah schema production secara manual. Perubahan schema harus melalui file migrasi Alembic dan diuji terlebih dahulu.

## Operasional

### Restart layanan

```bash
docker compose --env-file .env -f deployment/docker-compose.yml restart bot
# atau seluruh layanan
docker compose --env-file .env -f deployment/docker-compose.yml restart
```

### Melihat log

```bash
docker compose --env-file .env -f deployment/docker-compose.yml logs --tail=200 bot
```

Log berbentuk JSON terstruktur. Jangan menyalin log yang memuat OTP development atau rahasia ke tempat publik.

### Update aplikasi

```bash
# setelah menarik perubahan kode
docker compose --env-file .env -f deployment/docker-compose.yml up --build -d bot
```

Migrasi dijalankan lagi sebelum bot start; migrasi Alembic yang sudah diterapkan bersifat idempotent untuk versi yang sama.

### Menghentikan layanan

```bash
docker compose --env-file .env -f deployment/docker-compose.yml down
```

Jangan gunakan `down -v` kecuali benar-benar ingin menghapus volume data PostgreSQL.

## Backup

Script `scripts/backup_database.sh` menjalankan `pg_dump --format=custom` di dalam container `db`:

```bash
./scripts/backup_database.sh backups
```

Script membaca `POSTGRES_USER` dan `POSTGRES_DB` dari environment container `db`, sehingga tetap mengikuti kredensial Compose yang dikonfigurasi di `.env`. Script menulis ke file sementara, memverifikasi arsip dengan `pg_restore --list`, lalu memindahkan hasil final dengan permission `600`. Simpan file backup di luar server/volume utama bila memungkinkan, batasi akses, dan terapkan retensi berkala. Kredensial backup tidak boleh disimpan di source control.

Contoh jadwal cron harian di server (sesuaikan path):

```cron
15 2 * * * cd /opt/telmatch && ./scripts/backup_database.sh /var/backups/telmatch >> /var/log/telmatch-backup.log 2>&1
```

### Verifikasi Integritas Backup

Periksa daftar isi file dump:

```bash
docker compose --env-file .env -f deployment/docker-compose.yml exec -T db \
  pg_restore --list < backups/telmatch_YYYYMMDDTHHMMSSZ.dump | head -20
```

Backup belum dianggap lengkap sebelum prosedur restore pernah diuji.

## Restore

Gunakan script restore yang menolak berjalan tanpa konfirmasi eksplisit, memverifikasi arsip lebih dulu, menghentikan bot, menjalankan restore dalam satu transaksi, dan menyalakan bot kembali hanya jika restore sukses:

```bash
./scripts/restore_database.sh backups/telmatch_YYYYMMDDTHHMMSSZ.dump --yes
```

Setara dengan langkah manual berikut (hentikan bot terlebih dahulu agar tidak menulis saat restore):

```bash
docker compose --env-file .env -f deployment/docker-compose.yml stop bot

docker compose --env-file .env -f deployment/docker-compose.yml exec -T db \
  sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    --clean --if-exists --no-owner --single-transaction --exit-on-error' \
  < backups/telmatch_YYYYMMDDTHHMMSSZ.dump

docker compose --env-file .env -f deployment/docker-compose.yml start bot
```

Jika database target kosong, `--clean --if-exists` tetap aman. Jika restore gagal, bot tetap berhenti dan transaksi dibatalkan. Setelah restore, verifikasi dengan `/admin` (jumlah pengguna/profil) dan uji alur bot. Uji restore ini secara berkala di environment terpisah, bukan langsung ke production.

## Keamanan Deployment

- Jangan pernah meng-commit `.env` atau backup berisi data pribadi.
- Batasi akses SSH dan file `.env` (misalnya permission `600`).
- Jangan mempublikasikan port PostgreSQL 5432 ke internet.
- Gunakan password database yang kuat dan kredensial SMTP khusus.
- Pastikan `APP_ENV=production` dan `EMAIL_BACKEND=smtp` di production, serta mode TLS SMTP aktif.
- Ganti `SECRET_KEY` hanya dengan perencanaan; menggantinya membuat OTP lama tidak valid (pengguna dapat meminta OTP baru).
- Log production tidak boleh memuat OTP plaintext.

## Keterbatasan Lingkungan Pengembangan Saat Ini

Docker tidak tersedia di lingkungan pengembangan tempat kode ini dibuat, sehingga image dan Compose belum dijalankan di sana. Yang telah diverifikasi secara lokal: migrasi Alembic pada PostgreSQL sementara, seluruh test suite (unit, integration, functional), dan prosedur dump/restore PostgreSQL pada database sementara (lihat laporan verifikasi). Verifikasi Docker build, Compose, dan script backup/restore berbasis Docker perlu dilakukan di host yang memiliki Docker sebelum go-live.
