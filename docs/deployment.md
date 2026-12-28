# Deployment TelMatch

## Target Hosting

Aplikasi dirancang untuk berjalan di VM cloud free-tier dengan Docker Compose (subject to ketersediaan, eligibility, dan kuota penyedia; free-tier tidak dijamin permanen). Bot berjalan mandiri di server dan tidak bergantung pada laptop developer.

## Arsitektur Deployment

```text
Telegram Bot API
      ^                         ^
      | long polling (outbound) | long polling (outbound)
      |                         |
  [bot container]         [admin_bot container]
  Public Bot              @TMADMN_bot
      |                         |
      | private network         |
      +------------+------------+
                   |
                   |--> volume campus_outfit_private (evidence sementara)
                   v
             [db container: PostgreSQL]
                   |
                   v
             volume postgres_data (persisten)
```

- Dua service bot mengakses Telegram dengan token berbeda: `bot` memakai `BOT_TOKEN` untuk Public Bot dan notifikasi pengguna, serta `ADMIN_BOT_TOKEN` (bila tersedia di `.env`) untuk mengirim notifikasi pengajuan Campus Outfit baru ke admin tanpa polling; `admin_bot` memakai `ADMIN_BOT_TOKEN` untuk polling update admin. Keduanya berbagi database dan private evidence volume.
- Admin Bot memakai token Public Bot hanya untuk mengirim notifikasi hasil keputusan/moderasi; notifikasi gagal tidak membatalkan keputusan yang sudah committed. Notifikasi pengajuan baru dari proses Public Bot hanya memuat ID pengajuan, Telegram ID, waktu, dan tombol tinjau/antrean (tanpa foto/`file_id`); admin harus sudah memulai chat pribadi dengan Admin Bot, dan kegagalan satu pengiriman tidak memengaruhi pengajuan atau admin lain.
- PostgreSQL tidak mempublikasikan port ke host; hanya dapat diakses melalui network internal Compose.
- Konfigurasi sensitif diberikan melalui `.env`, bukan di dalam image.
- Volume `postgres_data` menyimpan data PostgreSQL.
- Volume `campus_outfit_private` menyimpan evidence Campus Outfit sementara dan tidak ikut backup database. Evidence dihapus setelah keputusan/expiry secara event-driven: saat startup bot, pemeriksaan status, pengajuan baru, dan pembukaan daftar review admin. Tidak ada scheduler berkala; evidence sisa yang belum terhapus dibersihkan pada pemicu berikutnya atau oleh operator.

## Prasyarat

- VM Linux dengan Docker Engine dan Docker Compose plugin.
- Dua bot token dari `@BotFather`: `BOT_TOKEN` untuk Public Bot dan `ADMIN_BOT_TOKEN` untuk Admin Bot `@TMADMN_bot`.
- Daftar `ADMIN_TELEGRAM_IDS` yang tidak kosong untuk Admin Bot.
- Hash password Argon2id `ADMIN_BOT_PASSWORD_HASH` untuk login Admin Bot, dibuat interaktif dengan `python -m app.admin_bot.password_hash`.
- PostgreSQL 16 (image Compose) dan penyimpanan volume yang cukup.
- Akses keluar HTTPS ke Telegram API (long polling).
- Tidak ada kebutuhan SMTP/email atau `SECRET_KEY`.

## File Deployment

- `deployment/Dockerfile`: image Python 3.12 slim, pengguna non-root `app`, membuat direktori private `/srv/telmatch/var/private/campus_outfit` dengan owner `app`; default command `python -m app.main`, sedangkan service Admin Bot menjalankan `python -m app.admin_bot.main`.
- `deployment/docker-compose.yml`: service `db`, `bot` (Public Bot), dan `admin_bot` (`@TMADMN_bot`), healthcheck `pg_isready` dan healthcheck proses `bot`, restart `unless-stopped`, volume `postgres_data` dan `campus_outfit_private`, network internal `backend`. `admin_bot` menunggu `db` sehat dan `bot` sehat agar migrasi selesai sebelum polling.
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
   BOT_TOKEN=<token Public Bot asli>
   ADMIN_BOT_TOKEN=<token Admin Bot @TMADMN_bot asli>
   ADMIN_BOT_PASSWORD_HASH=<hash Argon2id dari python -m app.admin_bot.password_hash>
   POSTGRES_USER=telmatch
   POSTGRES_PASSWORD=<password kuat>
   POSTGRES_DB=telmatch
   ADMIN_TELEGRAM_IDS=<telegram id admin, dipisahkan koma>
   ```

   Opsional yang umum diatur:

   ```env
   ADMIN_BOT_SESSION_TTL_MINUTES=15
   ADMIN_BOT_MAX_LOGIN_ATTEMPTS=5
   ADMIN_BOT_LOCKOUT_MINUTES=15
   CAMPUS_OUTFIT_PENDING_TTL_HOURS=72
   CAMPUS_OUTFIT_MAX_PHOTO_BYTES=5242880
   ACADEMIC_YEAR_MIN=2018
   ACADEMIC_YEAR_MAX=2026
   FACULTIES=Fakultas Teknik Elektro,Fakultas Informatika,Fakultas Rekayasa Industri,Fakultas Ekonomi dan Bisnis,Fakultas Komunikasi dan Ilmu Sosial,Fakultas Ilmu Terapan,Fakultas Industri Kreatif
   ```

   Compose selalu memakai path container `CAMPUS_OUTFIT_PRIVATE_DIR=/srv/telmatch/var/private/campus_outfit` yang terpasang ke volume `campus_outfit_private`; nilai `CAMPUS_OUTFIT_PRIVATE_DIR` di `.env` tidak mengubah mount container.

5. Jalankan:

   ```bash
   docker compose --env-file .env -f deployment/docker-compose.yml up --build -d
   ```

   Container `bot` menjalankan `alembic upgrade head` lalu `python -m app.main`; container `admin_bot` menunggu `bot` sehat lalu menjalankan `python -m app.admin_bot.main`. Jika `ADMIN_BOT_TOKEN` tersedia, proses Public Bot juga memakainya untuk mengirim notifikasi pengajuan Campus Outfit baru ke chat pribadi admin; tanpa token tersebut Public Bot tetap berjalan tetapi notifikasi pengajuan baru ke admin nonaktif. Jika `ADMIN_BOT_TOKEN` hilang, `ADMIN_TELEGRAM_IDS` kosong, atau `ADMIN_BOT_PASSWORD_HASH` kosong/tidak valid, Admin Bot gagal start dengan pesan jelas tanpa menghentikan Public Bot.

6. Periksa status dan log:

   ```bash
   docker compose --env-file .env -f deployment/docker-compose.yml ps
   docker compose --env-file .env -f deployment/docker-compose.yml logs -f bot admin_bot
   ```

7. Pastikan volume `campus_outfit_private` dapat ditulis oleh user `app` di container bot dan admin_bot. Jangan mengubah permission menjadi world-readable dan jangan mengekspos direktori evidence melalui web server.

## Migrasi Database

Bot menjalankan migrasi otomatis saat start. Untuk menjalankan manual:

```bash
docker compose --env-file .env -f deployment/docker-compose.yml run --rm bot alembic upgrade head
```

Jangan mengubah schema production secara manual. Perubahan schema harus melalui file migrasi Alembic dan diuji terlebih dahulu. Migrasi Phase 1 sebelumnya membuat tabel `ktm_verifications` dan menghapus `email_verifications`; `c1d2e3f4a5b6_campus_outfit_verification.py` membuat `campus_outfit_verifications` dan menghapus `ktm_verifications` tanpa backfill, sehingga semua akun lama wajib verifikasi Campus Outfit baru. Migrasi Phase 2 `e5f6a7b8c9d0_admin_audit_logs.py` menambahkan tabel `admin_audit_logs` untuk riwayat keputusan dan moderasi admin. Migrasi `f6a7b8c9d0e1_love_note_contact_reveal.py` menambahkan `likes.note` dengan batas 200 karakter dan menghapus kolom consent kontak dari `matches`. Migrasi `a1b2c3d4e5f6_shutdown_announcement_broadcast.py` membuat tabel `shutdown_announcements` dan `broadcast_delivery_status` untuk pengumuman shutdown dan pemulihan otomatis; downgrade menghapus kedua tabel tersebut.

## Review Campus Outfit dan Operasi Admin Bot

Admin membuka chat pribadi dengan `@TMADMN_bot`, mengirim `/start` atau `/login`, lalu memasukkan password admin sebagai pesan teks. Bot meminta password dengan ReplyKeyboard `Batal Login` dan menghapus pesan password setelah verifikasi; password diverifikasi sebagai Argon2id terhadap `ADMIN_BOT_PASSWORD_HASH`, sesi berlaku sesuai `ADMIN_BOT_SESSION_TTL_MINUTES`, dan percobaan gagal dibatasi `ADMIN_BOT_MAX_LOGIN_ATTEMPTS` dengan lockout `ADMIN_BOT_LOCKOUT_MINUTES`. Setelah login, `/menu` atau `/admin` menampilkan menu ReplyKeyboard deskriptif: `Verifikasi`, `Laporan`, `Cari User`, `Dashboard`, `Pengumuman Shutdown`, `Aktivitas`, `Logout`.

Pilih **Verifikasi** untuk membuka antrean `PENDING_REVIEW` bernomor dengan paging; admin membuka detail beserta foto evidence, lalu memilih **Setujui** atau **Tolak** dengan alasan melalui ReplyKeyboard. Keputusan memakai `AdministrationService`/`VerificationService`: status di-commit dengan row lock sebelum evidence dihapus, `storage_key` dikosongkan setelah penghapusan berhasil, dan kegagalan hapus dipertahankan untuk retry. Pengguna menerima notifikasi melalui token Public Bot; kegagalan notifikasi tidak membatalkan keputusan. Pengajuan yang melewati `CAMPUS_OUTFIT_PENDING_TTL_HOURS` otomatis ditolak dan evidence dihapus.

Setelah pengajuan baru berhasil di-commit, proses Public Bot mengirim notifikasi ke tiap admin melalui token Admin Bot jika `ADMIN_BOT_TOKEN` tersedia. Admin harus sudah memulai chat pribadi dengan `@TMADMN_bot` agar notifikasi dapat dikirim. Notifikasi berisi ID pengajuan, Telegram ID, waktu, dan tombol ReplyKeyboard `Tinjau Pengajuan #{id}` / `Verifikasi`, tanpa foto, `storage_key`, atau `file_id`; kegagalan satu pengiriman dicatat dan tidak memengaruhi pengajuan atau admin lain.

Menu Admin Bot lainnya: **Dashboard** (statistik), **Laporan** (filter terbuka/ditindak/ditolak, detail, suspend/ban/tolak), **Cari User** (cari via Telegram ID/nama profil, detail, suspend/ban/restore), **Pengumuman Shutdown** (broadcast pengumuman maintenance/offline dan pemulihan otomatis), dan **Aktivitas** (riwayat `admin_audit_logs`). Semua akses dibatasi ke chat pribadi `ADMIN_TELEGRAM_IDS` dan sesi login yang masih berlaku, dengan pengecekan ulang di service. Aksi yang sudah tersimpan tidak boleh dianggap gagal hanya karena notifikasi Telegram gagal. `/logout` atau tombol `Logout` (alias lama `Logout Admin`) mengakhiri sesi admin saat ini tanpa memengaruhi sesi admin lain; restart proses Admin Bot juga menghapus semua sesi di memori sehingga admin perlu login ulang.

## Pengumuman Shutdown dan Pemulihan Otomatis

Fitur ini tidak memerlukan environment variable tambahan. Alurnya:

1. Login ke Admin Bot `@TMADMN_bot`, tekan `Pengumuman Shutdown`.
2. Pilih `Maintenance` atau `Offline Mode`.
3. Periksa pratinjau pesan, lalu tekan `Ya, Kirim Pengumuman` untuk mengirim atau `Batal` untuk membatalkan tanpa mengirim apa pun. Teks atau pilihan lain yang tidak dikenal ditolak dan state tetap menunggu pilihan valid.
4. Pengumuman awal dikirim ke seluruh pengguna terdaftar berdasarkan `users.telegram_id` (unik, terurut) melalui token Public Bot; ID bot sendiri dilewati. Status pengiriman tiap penerima (`sent`/`failed`, alasan error, waktu) disimpan di `broadcast_delivery_status` per `announcement_id` dan `delivery_type`. Error satu penerima tidak menghentikan pengiriman ke penerima lain.
5. Admin menerima laporan total target, berhasil, dan gagal. Pengumuman **tidak** mematikan server; operator tetap menghentikan layanan secara manual setelah laporan diterima.
6. Setelah pengumuman awal selesai, status pemulihan menjadi `pending`. Saat Public Bot atau Admin Bot dijalankan kembali, sebelum polling dimulai proses startup menjalankan expiry/cleanup Campus Outfit lalu `broadcast_service.recover_pending_startups()`; pengumuman pemulihan dikirim otomatis ke seluruh pengguna terdaftar saat itu. Tidak ada scheduler atau aksi manual tambahan untuk memicu recovery.
7. Advisory lock PostgreSQL dan `FOR UPDATE SKIP LOCKED` mencegah Public Bot dan Admin Bot memproses recovery yang sama secara bersamaan. Bila proses terputus saat recovery, status `in_progress` diambil alih saat startup berikutnya dan penerima yang sudah tercatat `sent` untuk tipe `recovery` dilewati. Laporan recovery memakai hitungan kumulatif.
8. Kegagalan recovery dibungkus try/except dan dicatat tanpa menghentikan bot untuk polling.

Batasan Telegram: pengiriman bersifat at-least-once. Jika proses crash setelah Telegram menerima pesan tetapi sebelum status `sent` ter-commit, penerima tersebut dapat menerima pesan yang sama lagi saat resume. Jangan menjalankan beberapa replika proses dengan token bot yang sama.

## Operasional

### Restart layanan

```bash
docker compose --env-file .env -f deployment/docker-compose.yml restart bot
docker compose --env-file .env -f deployment/docker-compose.yml restart admin_bot
# atau seluruh layanan
docker compose --env-file .env -f deployment/docker-compose.yml restart
```

### Melihat log

```bash
docker compose --env-file .env -f deployment/docker-compose.yml logs --tail=200 bot admin_bot
```

Log berbentuk JSON terstruktur. Jangan menyalin log yang memuat rahasia atau data sensitif ke tempat publik. Isi foto Campus Outfit dan `file_id` evidence tidak dicatat; `storage_key` hanya dicatat saat cleanup gagal.

### Update aplikasi

```bash
# setelah menarik perubahan kode
docker compose --env-file .env -f deployment/docker-compose.yml up --build -d bot admin_bot
```

Migrasi dijalankan lagi sebelum bot start; migrasi Alembic yang sudah diterapkan bersifat idempotent untuk versi yang sama.

### Menghentikan layanan

Untuk penghentian terjadwal, kirim pengumuman `Maintenance` atau `Offline Mode` melalui menu **Pengumuman Shutdown** di Admin Bot, tunggu laporan pengiriman, lalu hentikan layanan secara manual:

```bash
docker compose --env-file .env -f deployment/docker-compose.yml down
```

Saat layanan dinyalakan kembali, pengumuman pemulihan dikirim otomatis sebelum polling. Jangan gunakan `down -v` kecuali benar-benar ingin menghapus volume data PostgreSQL dan evidence Campus Outfit.

## Backup

Script `scripts/backup_database.sh` menjalankan `pg_dump --format=custom` di dalam container `db`:

```bash
./scripts/backup_database.sh backups
```

Script membaca `POSTGRES_USER` dan `POSTGRES_DB` dari environment container `db`, sehingga tetap mengikuti kredensial Compose yang dikonfigurasi di `.env`. Script menulis ke file sementara, memverifikasi arsip dengan `pg_restore --list`, lalu memindahkan hasil final dengan permission `600`. Simpan file backup di luar server/volume utama bila memungkinkan, batasi akses, dan terapkan retensi berkala. Kredensial backup tidak boleh disimpan di source control.

Backup hanya mencakup database. Evidence Campus Outfit di volume `campus_outfit_private` tidak dibackup karena bersifat sementara dan sensitif; jangan menyalin volume tersebut ke backup publik. Jika evidence gagal dihapus karena kegagalan storage, operator perlu menangani file yatim sesuai prosedur keamanan.

Contoh jadwal cron harian di server (sesuaikan path):

```cron
15 2 * * * cd /opt/telmatch && ./scripts/backup_database.sh /var/backups/telmatch >> /var/log/telmatch-backup.log 2>&1
```

### Verifikasi Integritas Backup

```bash
docker compose --env-file .env -f deployment/docker-compose.yml exec -T db \
  pg_restore --list < backups/telmatch_YYYYMMDDTHHMMSSZ.dump | head -20
```

Backup belum dianggap lengkap sebelum prosedur restore pernah diuji.

## Restore

Script restore menolak berjalan tanpa konfirmasi eksplisit, memverifikasi arsip lebih dulu, menghentikan bot, menjalankan restore dalam satu transaksi, dan menyalakan bot kembali hanya jika restore sukses:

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

Jika database target kosong, `--clean --if-exists` tetap aman. Jika restore gagal, bot tetap berhenti dan transaksi dibatalkan. Setelah restore, login ke Admin Bot `@TMADMN_bot` dan buka **Dashboard** untuk memverifikasi jumlah pengguna/profil/Campus Outfit, lalu uji alur bot. Uji restore ini secara berkala di environment terpisah, bukan langsung ke production.

## Keamanan Deployment

- Jangan pernah meng-commit `.env`, evidence Campus Outfit, atau backup berisi data pribadi.
- Batasi akses SSH dan file `.env` (misalnya permission `600`).
- Jangan mempublikasikan port PostgreSQL 5432 ke internet.
- Gunakan password database yang kuat.
- Batasi `ADMIN_TELEGRAM_IDS` hanya ke admin tepercaya; jangan bagikan `ADMIN_BOT_TOKEN`, `BOT_TOKEN`, atau password Admin Bot ke pihak lain.
- Admin Bot hanya melayani chat pribadi admin dan mewajibkan login password Argon2id dengan sesi/lockout. Jangan menambahkan handler admin ke Public Bot atau mengandalkan penyembunyian tombol saja. Jangan pernah menyimpan password plaintext di `.env`, kode, database, atau log; hanya `ADMIN_BOT_PASSWORD_HASH` yang diizinkan.
- Pastikan `APP_ENV=production` dan volume `campus_outfit_private` hanya dapat diakses container bot/operator.
- Terapkan `CAMPUS_OUTFIT_PENDING_TTL_HOURS` yang wajar dan pastikan evidence dihapus setelah keputusan/expiry.
- Log production tidak boleh memuat isi foto Campus Outfit, `file_id` evidence, token bot, password admin, atau kredensial. `storage_key` hanya boleh muncul pada log kegagalan cleanup untuk keperluan operator. Admin Bot tidak mencatat isi evidence, password, atau token saat mengirim foto/notifikasi.

## Keterbatasan Verifikasi Lingkungan Pengembangan

Docker tidak tersedia di lingkungan pengembangan tempat kode ini dibuat, sehingga image dan Compose belum dijalankan di sana. Verifikasi lokal yang telah dilakukan: siklus migrasi Alembic (upgrade/downgrade/upgrade) dan seluruh test suite (unit, integration, functional), termasuk cleanup evidence serta alur Admin Bot (login password Argon2id, sesi/lockout, dan navigasi bernomor). Script backup/restore berbasis Docker belum dijalankan di lingkungan ini. Verifikasi Docker build, Compose, dan script backup/restore berbasis Docker perlu dilakukan di host yang memiliki Docker sebelum go-live.

Sesi login Admin Bot disimpan di memori proses. Jangan menjalankan lebih dari satu replika proses Admin Bot dengan token yang sama; restart akan menghapus sesi sehingga admin perlu login ulang.
