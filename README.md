# TelMatch

TelMatch adalah bot Telegram untuk student dating dan social discovery khusus mahasiswa Telkom University. Pengguna memverifikasi akses ke email institusional melalui OTP, membuat profil dengan tepat tujuh field, lalu menemukan kandidat dengan preferensi yang sama.

## Fitur Utama

- Verifikasi akun melalui OTP email enam digit (hash HMAC, TTL, batas percobaan, cooldown kirim ulang, dan batas permintaan per jam).
- Profil dengan tepat tujuh field: Foto, Gender (`M`/`F`), Nama, Angkatan, Fakultas, Deskripsi, Preferensi (`dating`, `just_friend`, `study_buddy`).
- Wizard pembuatan profil, edit profil, dan preview sebelum konfirmasi.
- Discovery satu profil per tampilan dengan aksi Like, Pass, Block, dan Report.
- Mode discovery dipisahkan: hanya menampilkan kandidat dengan preferensi yang sama. Tidak ada filter kompatibilitas gender karena belum ada keputusan produk untuk itu.
- Mutual like membuat satu match unik dan mengirim notifikasi ke kedua pengguna.
- Daftar match, detail match, dan unmatch.
- Pengaturan visibilitas discovery dan penghapusan akun permanen.
- Block mencegah discovery, like, pass, dan match baru di antara kedua akun.
- Report dengan kategori terkontrol dan penjelasan opsional.
- Panel admin dasar: statistik, daftar laporan terbuka, suspend, ban, tolak laporan, dan restore akun.
- Kontak pribadi tidak dibagikan otomatis saat match; email, Telegram ID, dan username tidak pernah ditampilkan ke pengguna lain.

## Teknologi

| Layer | Teknologi |
|---|---|
| Bahasa | Python 3.12+ |
| Telegram framework | aiogram 3 |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2 (async) |
| Migrasi | Alembic |
| Validasi | Pydantic / Pydantic Settings |
| Email | `aiosmtplib` (SMTP) atau console backend untuk development |
| Testing | Pytest, pytest-asyncio |
| Lint/format | Ruff |
| Deployment | Docker, Docker Compose |

## Struktur Proyek

```text
app/
  core/                 konfigurasi, database, logging, security, constants
  database/models/      model SQLAlchemy
  integrations/email/   adapter email (base, SMTP, console, factory)
  modules/              authentication, profiles, discovery, likes, matching,
                        moderation, administration
  bot/                  dispatcher, middlewares, states, keyboards, utils, handlers
  main.py               entry point bot
alembic/                lingkungan dan versi migrasi
tests/                  unit, integration, functional
scripts/                seed data demo, backup, dan restore database
deployment/             Dockerfile dan docker-compose.yml
docs/                   arsitektur, desain database, requirement, privasi, deployment
```

## Kebutuhan

- Python 3.12 atau lebih baru, atau Docker + Docker Compose.
- PostgreSQL.
- Bot token Telegram dari `@BotFather`.
- Domain email institusional yang diizinkan (diisi melalui environment, tidak di-hardcode).
- Untuk production: kredensial SMTP yang sah.

## Setup Telegram Bot melalui BotFather

1. Buka `@BotFather` di Telegram.
2. Jalankan `/newbot`, lalu ikuti instruksi untuk menentukan nama tampilan dan username bot.
3. Username bot belum ditentukan oleh proyek ini dan harus dipilih serta dipastikan ketersediaannya melalui BotFather; jangan menganggap username tertentu sudah tersedia.
4. Salin token yang diberikan BotFather ke variabel `BOT_TOKEN` di `.env`.
5. Opsional, atur daftar perintah dengan `/setcommands` di BotFather:

   ```text
   start - Mulai atau lanjutkan pendaftaran
   admin - Panel admin (khusus admin)
   reports - Daftar laporan terbuka (khusus admin)
   restore - Pulihkan akun (khusus admin)
   ```

6. Jalankan bot dengan long polling; tidak diperlukan webhook publik.

## Konfigurasi Environment

Salin `.env.example` menjadi `.env`, lalu isi minimal variabel berikut:

| Variabel | Wajib | Keterangan |
|---|---|---|
| `BOT_TOKEN` | Ya | Token bot Telegram dari `@BotFather`. |
| `DATABASE_URL` | Ya | Connection string async SQLAlchemy, contoh `postgresql+asyncpg://user:pass@host:5432/telmatch`. |
| `SECRET_KEY` | Ya | Kunci rahasia untuk hash OTP; minimal 16 karakter. Generate dengan `python -c "import secrets;print(secrets.token_urlsafe(48))"`. |
| `ALLOWED_EMAIL_DOMAINS` | Ya | Daftar domain dipisahkan koma, misalnya `student.telkomuniversity.ac.id`. |
| `EMAIL_BACKEND` | Ya | `console` hanya untuk development; `smtp` wajib untuk production. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME` | Jika `smtp` | Konfigurasi pengiriman email. `SMTP_USERNAME` dan `SMTP_PASSWORD` harus diisi berpasangan. |
| `SMTP_STARTTLS`, `SMTP_USE_TLS` | Tidak | Mode TLS SMTP. Default `STARTTLS` untuk port 587; gunakan `SMTP_USE_TLS=true` dan `SMTP_STARTTLS=false` untuk implicit TLS port 465. Tidak boleh keduanya aktif. |
| `SMTP_TIMEOUT_SECONDS` | Tidak | Timeout koneksi SMTP dalam detik (default 15). |
| `OTP_MAX_REQUESTS_PER_HOUR` | Tidak | Batas permintaan OTP per pengguna per jam (default 10). |
| `LIKE_MAX_PER_MINUTE`, `REPORT_MAX_PER_HOUR` | Tidak | Batas like per menit (default 30) dan report per jam (default 10). |
| `ADMIN_TELEGRAM_IDS` | Tidak | Daftar Telegram ID admin dipisahkan koma. |
| `ACADEMIC_YEARS`, `FACULTIES` | Tidak | Metadata kampus; dapat diubah tanpa mengubah kode. |
| `POSTGRES_PASSWORD` | Ya (Compose) | Password database untuk Docker Compose; tidak boleh memakai default. |

Aplikasi memvalidasi konfigurasi saat startup dan gagal dengan jelas jika nilai wajib kosong. Jangan pernah meng-commit file `.env` atau kredensial asli. Untuk production, gunakan `APP_ENV=production` dan `EMAIL_BACKEND=smtp`.

## Setup Email Provider

OTP dikirim melalui adapter SMTP (`aiosmtplib`) di belakang antarmuka `EmailSender`. Aplikasi tidak terikat pada penyedia tertentu.

1. Gunakan penyedia SMTP yang diizinkan dan sesuai dengan kebijakan kampus. Jangan memakai kredensial email kampus pribadi tanpa otorisasi.
2. Set `EMAIL_BACKEND=smtp`, lalu isi `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, dan `SMTP_FROM_NAME=TelMatch`.
3. Pilih mode TLS sesuai penyedia:
   - Port 587 (STARTTLS): `SMTP_STARTTLS=true`, `SMTP_USE_TLS=false`.
   - Port 465 (implicit TLS): `SMTP_STARTTLS=false`, `SMTP_USE_TLS=true`.
   - Keduanya tidak boleh aktif bersamaan. Di production, minimal satu mode TLS wajib aktif.
4. Untuk development lokal saja, gunakan `EMAIL_BACKEND=console`; OTP akan dicetak ke stdout log lokal. Konfigurasi ini ditolak saat `APP_ENV=production`, sehingga OTP tidak pernah dicetak ke log production.
5. Kegagalan koneksi, autentikasi, atau pengiriman SMTP dilaporkan sebagai `EmailDeliveryError`; OTP dibatalkan dan pengguna tidak menerima pesan sukses palsu.
6. Perhatikan batas pengiriman dan biaya penyedia; jangan menganggap pengiriman email gratis.

### Catatan Outlook / Microsoft 365 Kampus

Domain `student.telkomuniversity.ac.id` biasanya dikelola sebagai Microsoft 365/Outlook institusi. Mengirim OTP melalui mailbox mahasiswa tidak selalu mungkin: admin kampus dapat menonaktifkan SMTP AUTH, mewajibkan MFA, atau melarang App Password. Aplikasi ini hanya mendukung SMTP AUTH username/password (termasuk App Password bila provider mengizinkan), belum mendukung OAuth2/XOAUTH2. Jangan meminta atau menyimpan password email pribadi pengguna; gunakan akun pengirim layanan yang diotorisasi.

Rekomendasi untuk produksi: gunakan penyedia email transaksional (misalnya Brevo, Resend, Postmark, Mailgun, atau AWS SES) dengan domain pengirim terverifikasi (SPF/DKIM), atau akun layanan Microsoft 365 kampus hanya jika admin kampus mengizinkan SMTP AUTH dan memberikan kredensial khusus aplikasi. Untuk Microsoft 365 dengan SMTP AUTH aktif, umumnya `smtp.office365.com` port 587 dengan STARTTLS. Jika provider/library mewajibkan OAuth2, implementasi tambahan harus disetujui terlebih dahulu.

Untuk menguji pengiriman sungguhan setelah `.env` diisi dan bot dijalankan ulang: kirim `/start` ke bot, masukkan email mahasiswa yang valid, lalu pastikan OTP masuk ke Inbox/Spam Outlook. Mock test hanya membuktikan alur adapter, bukan deliverability penyedia.

## Setup PostgreSQL

### Opsi A: Docker Compose

Compose menyediakan service `db` dengan volume persisten `postgres_data` dan network internal `backend`. Port PostgreSQL tidak dipublikasikan ke host. Isi `POSTGRES_PASSWORD` yang kuat di `.env` sebelum menjalankan Compose.

### Opsi B: PostgreSQL lokal

1. Pasang PostgreSQL lalu buat database dan pengguna aplikasi, misalnya:

   ```sql
   CREATE USER telmatch WITH PASSWORD 'ganti-password-ini';
   CREATE DATABASE telmatch OWNER telmatch;
   ```

2. Isi `DATABASE_URL=postgresql+asyncpg://telmatch:ganti-password-ini@127.0.0.1:5432/telmatch` di `.env`.
3. Jalankan migrasi seperti pada bagian pengembangan lokal.

## Menjalankan dengan Docker Compose

Prasyarat: Docker Engine dan Docker Compose plugin. Port PostgreSQL tidak dipublikasikan ke host; bot terhubung melalui network internal Compose.

```bash
cp .env.example .env
# Edit .env: isi BOT_TOKEN, SECRET_KEY, ALLOWED_EMAIL_DOMAINS,
# POSTGRES_PASSWORD, dan admin jika perlu.
docker compose --env-file .env -f deployment/docker-compose.yml up --build -d
```

Catatan: Compose menolak start jika `POSTGRES_PASSWORD` kosong. Untuk production, gunakan juga `APP_ENV=production`, `EMAIL_BACKEND=smtp`, dan kredensial SMTP yang sah.

Bot menjalankan `alembic upgrade head` sebelum start. Untuk migrasi manual:

```bash
docker compose --env-file .env -f deployment/docker-compose.yml run --rm bot alembic upgrade head
```

Melihat log dan menghentikan layanan:

```bash
docker compose --env-file .env -f deployment/docker-compose.yml logs -f bot
docker compose --env-file .env -f deployment/docker-compose.yml down
```

Gunakan `down` tanpa `-v` agar volume PostgreSQL tidak terhapus. Detail deployment, backup, dan restore ada di [docs/deployment.md](docs/deployment.md).

## Pengembangan Lokal (Tanpa Docker)

1. Siapkan Python 3.12+ dan PostgreSQL yang berjalan.
2. Buat virtualenv dan pasang dependensi:

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
   ```

3. Salin `.env.example` menjadi `.env`, lalu isi `BOT_TOKEN`, `DATABASE_URL`, `SECRET_KEY`, dan `ALLOWED_EMAIL_DOMAINS`. Untuk development lokal, `EMAIL_BACKEND=console` mencetak OTP ke log/stdout.
4. Pastikan database PostgreSQL sudah dibuat dan dapat diakses dengan `DATABASE_URL`.
5. Jalankan migrasi:

   ```bash
   alembic upgrade head
   ```

6. Jalankan bot:

   ```bash
   python -m app.main
   ```

Bot memakai Telegram long polling. Hentikan dengan `Ctrl+C`.

## Menjalankan Tes

Tes integrasi dan functional membutuhkan database PostgreSQL khusus tes. **Tes menghapus schema `public` database target**, jadi jangan pernah mengarahkan `TEST_DATABASE_URL` ke database production atau data pengembangan yang penting.

```bash
createdb -h 127.0.0.1 -p 55432 -U postgres telmatch_test  # sekali saja
export TEST_DATABASE_URL="postgresql+asyncpg://postgres@127.0.0.1:55432/telmatch_test"
.venv/bin/pytest -q
```

Fixture tes akan mereset schema lalu menjalankan `alembic upgrade head` secara otomatis. Cakupan tes meliputi:

- Unit: keamanan OTP, konfigurasi, validasi input.
- Integration: autentikasi, profil, discovery, like/pass, matching mutual dan duplikat, blokir, report, moderasi, administrasi.
- Functional: alur bot lengkap dari `/start`, verifikasi, wizard profil, edit profil, pengaturan, discovery, like, match, notifikasi, unmatch, block, report, hingga aksi admin.

Lint dan format:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

## Data Demo Lokal (Opsional)

Untuk mencoba discovery tanpa mendaftarkan akun lewat OTP:

```bash
python -m scripts.seed_demo
```

Script ini hanya untuk development/testing, memasukkan empat akun demo terverifikasi dengan `photo_file_id` placeholder, dan aman dijalankan ulang. Karena foto placeholder tidak valid di Telegram, bot akan menampilkan profil dalam bentuk teks.

## Perintah dan Menu Bot

- `/start` memulai atau melanjutkan pendaftaran.
- Menu utama: Cari Profil, Profil Saya, Match Saya, Pengaturan.
- Panel admin (hanya untuk `ADMIN_TELEGRAM_IDS`): `/admin`, `/reports`, `/restore <telegram_id>`.

## Backup Database

Contoh backup untuk deployment Docker Compose:

```bash
./scripts/backup_database.sh backups
```

Script menulis dump custom-format ke `backups/telmatch_<timestamp>.dump`, memverifikasi arsip dengan `pg_restore --list`, dan membatasi permission file. Restore membutuhkan konfirmasi eksplisit:

```bash
./scripts/restore_database.sh backups/telmatch_<timestamp>.dump --yes
```

Script restore menghentikan bot, memverifikasi backup, menjalankan restore dalam satu transaksi, lalu menyalakan bot kembali. Prosedur lengkap dan peringatan keamanan dijelaskan di [docs/deployment.md](docs/deployment.md). Jangan menjalankan restore ke database production tanpa backup terbaru dan verifikasi berkala di environment terpisah.

## Dokumentasi

- [docs/architecture.md](docs/architecture.md) - arsitektur modular monolith, alur data, dan batasan.
- [docs/database-design.md](docs/database-design.md) - entity, relasi, constraint, index, dan migrasi.
- [docs/requirements.md](docs/requirements.md) - requirement fungsional/non-fungsional dan batas MVP.
- [docs/privacy-policy.md](docs/privacy-policy.md) - data yang dikumpulkan, visibilitas, retensi, dan penghapusan.
- [docs/deployment.md](docs/deployment.md) - deployment, konfigurasi, migrasi, backup, dan restore.

## Troubleshooting

- **Startup gagal karena konfigurasi**: periksa pesan validasi Pydantic. Variabel wajib (`BOT_TOKEN`, `DATABASE_URL`, `SECRET_KEY`, `ALLOWED_EMAIL_DOMAINS`) harus terisi; `EMAIL_BACKEND=console` ditolak di production.
- **Bot tidak merespons**: pastikan proses berjalan, token benar, dan tidak ada instance lain yang memakai token yang sama dengan long polling.
- **OTP tidak terkirim**: periksa log `otp_email_delivery_failed`, kredensial/port SMTP, koneksi keluar, dan batas penyedia. Pengguna dapat meminta ulang setelah cooldown; permintaan per jam dibatasi `OTP_MAX_REQUESTS_PER_HOUR`.
- **Email domain ditolak**: pastikan domain email pengguna ada di `ALLOWED_EMAIL_DOMAINS` tanpa `@`, dipisahkan koma.
- **Migrasi gagal**: periksa `DATABASE_URL`, pastikan PostgreSQL berjalan dan user memiliki izin membuat tabel. Jangan mengubah schema production secara manual.
- **Docker Compose gagal start**: pastikan `POSTGRES_PASSWORD` terisi di `.env` dan Docker Engine + Compose plugin tersedia. Port database sengaja tidak dipublikasikan ke host.
- **Test gagal koneksi database**: siapkan PostgreSQL khusus tes, buat database `telmatch_test`, dan set `TEST_DATABASE_URL`. Jangan arahkan ke database production karena fixture mereset schema.
- **Tombol lama tidak merespons**: tombol inline dapat kedaluwarsa setelah restart atau perubahan state; ketik `/start` untuk kembali ke menu utama.

## Batasan Implementasi Saat Ini

- Verifikasi membuktikan akses ke kotak masuk email, bukan status aktif mahasiswa. Sistem tidak meminta KTM, KTP, NIM, atau kredensial portal kampus.
- Discovery belum memfilter berdasarkan gender karena keputusan produk tersebut belum ditetapkan.
- Chat anonim/relay belum diimplementasikan; match hanya membuka informasi profil yang memang ditampilkan di discovery.
- FSM disimpan di memori proses. Restart bot akan menghapus state percakapan yang sedang berjalan, tetapi data bisnis tetap tersimpan di PostgreSQL; pengguna dapat mengulang langkah melalui `/start` atau menu.
- Belum ada antarmuka web atau aplikasi mobile terpisah.
- Metrik produksi/analytics lanjutan dan microservices sengaja tidak disertakan.
