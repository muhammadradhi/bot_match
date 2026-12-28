# TelMatch

TelMatch adalah bot Telegram untuk student dating dan social discovery khusus mahasiswa Telkom University. Pengguna memverifikasi diri melalui pengajuan foto Campus Outfit untuk ditinjau manual, membuat profil dengan tepat tujuh field, lalu menemukan kandidat berdasarkan filter pencarian yang tersimpan.

## Fitur Utama

- Verifikasi manual melalui persetujuan eksplisit dan foto Campus Outfit (seragam merah/putih Telkom University, pose peace, tulisan Telkom University terlihat; wajah boleh terlihat atau ditutup); evidence disimpan sementara di private filesystem, bukan di database, dan dihapus setelah keputusan atau kedaluwarsa.
- Status verifikasi `PENDING_REVIEW`, `APPROVED`, dan `REJECTED`; hanya akun `APPROVED` yang dapat membuat profil, melakukan discovery, atau memakai fitur utama lain.
- Profil dengan tepat tujuh field: Foto, Gender (`M`/`F`), Nama, Angkatan, Fakultas, Deskripsi (opsional), Preferensi (`dating`, `just_friend`, `study_buddy`).
- Wizard profil dan edit profil memakai ReplyKeyboard untuk pilihan nilai, termasuk melewati atau menghapus deskripsi.
- Discovery satu profil per tampilan dengan tiga aksi utama: `💗 Love`, `👎 Pass`, dan `💌 Love + Note`; block dan report tersedia sebagai aksi keselamatan.
- Love + Note menyertakan pesan singkat (maksimal 200 karakter) yang dipratinjau dan dapat diedit/dibatalkan sebelum dikirim; catatan tersimpan pada like dan baru ditampilkan ke penerima setelah match aktif.
- Filter pencarian per pengguna yang tersimpan di PostgreSQL: Fakultas, Angkatan, Gender, dan Preferensi. Multi-select; pilihan kosong berarti semua; tanpa baris filter, default-nya preferensi sama dengan profil viewer.
- Notifikasi like masuk yang netral ke penerima dengan tombol `💗 Mau lihat` dan `🙈 Ngga dulu`; `Ngga dulu` tidak membuat Pass atau Match, tidak menghapus like, dan penerima tetap dapat membuka profil serta memilih Love kemudian.
- Menu **Likes You** menampilkan antrean like masuk pending secara FIFO dan berhalaman, hanya untuk like yang masih valid (pengirim aktif/approved/berusername, belum di-Pass, belum match, dan tanpa blokir). Love Back melalui Likes You adalah penerimaan eksplisit dan membuat match meskipun preferensi relasi berbeda, tanpa mengubah filter discovery atau mengabaikan blokir/kelayakan akun. Like duplikat atau callback berulang tidak mengirim notifikasi ganda.
- Mutual like membuat satu match unik dan mengirim notifikasi ke kedua pengguna; notifikasi gagal tidak membatalkan match.
- Username Telegram wajib dimiliki sebelum profil, discovery, like, atau Likes You dapat dipakai; bot menampilkan gate `Cek Username Lagi` bila username belum ada.
- Username Telegram pengguna disinkronkan dari profil Telegram dan otomatis ditampilkan kepada kedua pihak saat match aktif. Detail match selalu memakai username terbaru saat dibuka, termasuk tautan `https://t.me/<username>` bila tersedia, tanpa alur consent terpisah.
- Daftar match, detail match dengan catatan masuk, konfirmasi Unmatch, serta Block dengan konfirmasi terpisah; Unmatch mengakhiri match, sedangkan Block mengakhiri match dan mencegah interaksi baru.
- Daftar Blokir berhalaman dengan detail profil aman dan konfirmasi Unblock; Unblock hanya dapat dilakukan oleh pihak yang memblokir dan tidak mengembalikan match, kontak, atau catatan lama.
- Semua aksi interaktif Public Bot dan Admin Bot memakai ReplyKeyboard kontekstual, termasuk menu utama 1-8 (1 Cari Profil, 2 Filter Pencarian, 3 Profil Saya, 4 Match Saya, 5 Likes You, 6 Daftar Blokir, 7 Pengaturan, 8 Hubungi Admin), discovery, Love + Note, Likes You, profil liker, match/chat, blokir, pengaturan, verifikasi, Hubungi Admin, serta seluruh alur Admin Bot. Hanya ada dua InlineKeyboard yang diizinkan: tombol URL chat pada notifikasi Match berhasil, dan prompt chat di detail Match (tombol URL chat + `Bukan chat dengan @username`). Callback inline lama tetap didukung sebagai kompatibilitas aman untuk pesan lama.
- Menu **8. Hubungi Admin** memungkinkan pengguna mengirim laporan bug, kendala penggunaan, saran & masukan, atau pertanyaan lainnya (maksimal 2000 karakter) menggunakan ReplyKeyboard. Laporan disimpan terpisah dari fitur **Report User** di tabel `user_feedbacks` dan diteruskan ke admin allowlist melalui token Admin Bot (`ADMIN_BOT_TOKEN`). Admin meninjau dan mengubah status (`pending`, `reviewed`, `resolved`) lewat menu **User Feedback** di Admin Bot. Kegagalan notifikasi tidak menghapus laporan yang sudah tersimpan.
- Pengaturan visibilitas discovery dan penghapusan akun permanen beserta evidence Campus Outfit terkait. Setelah penghapusan berhasil, bot menawarkan pilihan `Buat Akun Baru` dan `Nanti Saja`; `Nanti Saja` tidak membuat akun baru, sedangkan `Buat Akun Baru` atau `/start` kapan saja memulai onboarding sebagai akun baru tanpa mewarisi data akun yang dihapus.
- Block dan report tersedia bagi pengguna melalui Public Bot; fitur admin tidak tersedia di Public Bot.
- Admin Bot terpisah `@TMADMN_bot` (`python -m app.admin_bot.main`): hanya chat pribadi `ADMIN_TELEGRAM_IDS`, login password Argon2id (`ADMIN_BOT_PASSWORD_HASH`) dengan sesi dan lockout, dashboard statistik, antrean review Campus Outfit dengan foto evidence, approve/reject beralasan, notifikasi pengguna lewat Public Bot, tombol `Logout` (alias lama `Logout Admin` tetap dikenali) untuk mengakhiri sesi admin saat ini, manajemen laporan, pencarian/detail pengguna, suspend/ban/restore, serta riwayat audit admin. Proses Public Bot juga mengirim notifikasi pengajuan Campus Outfit baru ke tiap admin melalui token Admin Bot bila `ADMIN_BOT_TOKEN` tersedia; notifikasi memuat ID pengajuan, Telegram ID, dan waktu pengajuan tanpa foto atau `file_id`, dengan tombol ReplyKeyboard `Tinjau Pengajuan #{id}` / `Verifikasi`, dan kegagalannya tidak memengaruhi pengajuan.
- Audit admin disimpan di tabel `admin_audit_logs` untuk keputusan Campus Outfit, review laporan, dan moderasi pengguna.
- Pengumuman shutdown dari Admin Bot melalui menu **Pengumuman Shutdown**: pilih `Maintenance` atau `Offline Mode`, lihat pratinjau, lalu konfirmasi `Ya, Kirim Pengumuman` atau `Batal`. Pengumuman dikirim ke seluruh pengguna terdaftar (`users.telegram_id`) memakai token Public Bot, dengan status pengiriman per penerima dan laporan total/berhasil/gagal. Setelah pengumuman awal selesai, proses startup berikutnya dari Public Bot atau Admin Bot mengirim pengumuman pemulihan secara otomatis sebelum polling, melanjutkan sisa penerima bila proses sebelumnya terputus, dan memakai advisory lock PostgreSQL agar tidak berjalan ganda. Fitur ini tidak mematikan server secara otomatis dan tidak memerlukan konfigurasi tambahan.
- Tidak ada registrasi email atau OTP. Kolom email lama dipertahankan di database untuk kompatibilitas data, tetapi tidak dipakai alur registrasi.

## Teknologi

| Layer | Teknologi |
|---|---|
| Bahasa | Python 3.12+ |
| Telegram framework | aiogram 3 |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2 (async) |
| Migrasi | Alembic |
| Validasi | Pydantic / Pydantic Settings |
| Penyimpanan evidence | Private filesystem dengan permission ketat |
| Testing | Pytest, pytest-asyncio |
| Lint/format | Ruff |
| Deployment | Docker, Docker Compose |

## Struktur Proyek

```text
app/
  core/                 konfigurasi, database, logging, constants, exceptions
  database/models/      model SQLAlchemy (users, profiles, campus_outfit_verifications, discovery_filters, likes, passes, matches, blocks, reports, user_feedbacks, admin_audit_logs, shutdown_announcements, broadcast_delivery_status)
  integrations/storage/ private file storage untuk evidence Campus Outfit
  modules/              authentication, verification, profiles, discovery, likes,
                        matching, moderation, administration, broadcast, feedback
  bot/                  presentation layer Public Bot: dispatcher, middlewares, states, keyboards, utils, handlers
  admin_bot/            presentation layer Admin Bot @TMADMN_bot: auth, middleware admin, keyboards, FSM, handlers (termasuk shutdown)
  main.py               entry point Public Bot
  admin_bot/main.py     entry point Admin Bot
alembic/                lingkungan dan versi migrasi
tests/                  unit, integration, functional
scripts/                seed data demo, backup, dan restore database
deployment/             Dockerfile dan docker-compose.yml
docs/                   arsitektur, desain database, requirement, privasi, deployment
```

## Kebutuhan

- Python 3.12 atau lebih baru, atau Docker + Docker Compose.
- PostgreSQL.
- Dua bot token Telegram dari `@BotFather`: Public Bot (`BOT_TOKEN`) dan Admin Bot `@TMADMN_bot` (`ADMIN_BOT_TOKEN`).
- `ADMIN_TELEGRAM_IDS` berisi Telegram ID admin yang berwenang atas Admin Bot.
- `ADMIN_BOT_PASSWORD_HASH` berisi hash Argon2id password login Admin Bot; tidak pernah berupa password plaintext.
- Penyimpanan lokal yang persisten dan hanya dapat diakses proses bot untuk evidence Campus Outfit sementara (di Docker Compose memakai volume `campus_outfit_private`).

## Setup Telegram Bot melalui BotFather

1. Buka `@BotFather` di Telegram.
2. Jalankan `/newbot`, lalu ikuti instruksi untuk menentukan nama tampilan dan username bot.
3. Username bot belum ditentukan oleh proyek ini dan harus dipilih serta dipastikan ketersediaannya melalui BotFather.
4. Salin token bot publik dari BotFather ke variabel `BOT_TOKEN` di `.env`.
5. Buat bot kedua khusus admin melalui `/newbot` dengan username `@TMADMN_bot`, lalu salin tokennya ke `ADMIN_BOT_TOKEN` di `.env`.
6. Opsional, atur daftar perintah Public Bot dengan `/setcommands`:

   ```text
   start - Mulai atau lanjutkan pendaftaran
   status - Cek status verifikasi Campus Outfit
   ```

7. Opsional, atur daftar perintah Admin Bot `@TMADMN_bot` dengan `/setcommands`:

   ```text
   menu - Buka panel admin
   admin - Buka panel admin
   login - Login admin
   logout - Akhiri sesi admin
   cancel - Batalkan input yang sedang berjalan
   ```

8. Jalankan kedua bot dengan long polling; tidak diperlukan webhook publik.

## Konfigurasi Environment

Salin `.env.example` menjadi `.env`, lalu isi variabel berikut:

| Variabel | Wajib | Keterangan |
|---|---|---|
| `BOT_TOKEN` | Ya | Token Public Bot Telegram dari `@BotFather`; dipakai juga untuk notifikasi pengguna dari Admin Bot. |
| `ADMIN_BOT_TOKEN` | Ya untuk Admin Bot | Token bot terpisah `@TMADMN_bot` dari `@BotFather`. Dipakai Admin Bot untuk polling dan oleh proses Public Bot untuk mengirim notifikasi pengajuan Campus Outfit baru ke admin. Public Bot tetap berjalan tanpa token ini, tetapi notifikasi pengajuan baru ke admin tidak dikirim. |
| `ADMIN_BOT_PASSWORD_HASH` | Ya untuk Admin Bot | Hash Argon2id password admin. Buat interaktif dengan `python -m app.admin_bot.password_hash`; jangan simpan password plaintext. Admin Bot menolak start jika kosong atau bukan hash Argon2. |
| `ADMIN_BOT_SESSION_TTL_MINUTES`, `ADMIN_BOT_MAX_LOGIN_ATTEMPTS`, `ADMIN_BOT_LOCKOUT_MINUTES` | Tidak | Masa berlaku sesi login (default 15 menit), batas percobaan gagal (default 5), dan durasi lockout (default 15 menit). |
| `DATABASE_URL` | Ya | Connection string async SQLAlchemy, contoh `postgresql+asyncpg://user:pass@host:5432/telmatch`. |
| `ADMIN_TELEGRAM_IDS` | Ya untuk Admin Bot | Daftar Telegram ID admin dipisahkan koma; Admin Bot menolak start jika kosong. |
| `CAMPUS_OUTFIT_PENDING_TTL_HOURS` | Tidak | Batas waktu pengajuan Campus Outfit menunggu review (default 72 jam); lewat batas otomatis ditolak dan evidence dihapus. |
| `CAMPUS_OUTFIT_PRIVATE_DIR` | Tidak | Direktori evidence Campus Outfit sementara (default `var/private/campus_outfit`). Jangan taruh di web root atau backup publik. |
| `CAMPUS_OUTFIT_MAX_PHOTO_BYTES` | Tidak | Ukuran maksimum foto Campus Outfit yang diterima (default 5 MiB). |
| `ACADEMIC_YEARS`, `ACADEMIC_YEAR_MIN`, `ACADEMIC_YEAR_MAX` | Tidak | Metadata angkatan; daftar eksplisit atau rentang tahun. |
| `FACULTIES` | Tidak | Daftar fakultas dipisahkan koma. Tidak boleh kosong. |
| `DISCOVERY_PAGE_SIZE` | Tidak | Jumlah kandidat per tampilan (MVP default 1). |
| `LIKE_MAX_PER_MINUTE`, `REPORT_MAX_PER_HOUR`, `FEEDBACK_MAX_PER_HOUR` | Tidak | Rate limit like per menit (default 30), report per jam (default 10), dan feedback Hubungi Admin per jam (default 10). |
| `POSTGRES_PASSWORD` | Ya (Compose) | Password database untuk Docker Compose; tidak boleh memakai default. |

Aplikasi memvalidasi konfigurasi saat startup dan gagal dengan jelas jika nilai wajib kosong. Jangan pernah meng-commit file `.env` atau kredensial asli.

## Verifikasi Campus Outfit

1. Pengguna baru mengirim `/start`, membaca penjelasan tujuan, syarat foto, akses, penyimpanan, dan penghapusan, lalu memilih **Saya Setuju**.
2. Persyaratan foto: seragam Telkom University berwarna merah atau putih, pose peace ✌️, tulisan "Telkom University" pada seragam terlihat, dan wajah boleh terlihat atau ditutup. Pemeriksaan dilakukan manual oleh admin; tidak ada face recognition atau validasi otomatis pose/seragam/tulisan.
3. Pengguna mengirim foto Campus Outfit sebagai foto Telegram. Bot memvalidasi ukuran/tipe, mengunduh file, dan menyimpannya sementara di private storage; `file_id` dan isi foto tidak disimpan di database dan tidak dicatat ke log.
4. Status menjadi `PENDING_REVIEW`. Pengguna dapat mengecek melalui `/status` atau tombol **Cek Status**.
5. Setelah pengajuan berhasil di-commit, proses Public Bot mengirim notifikasi ke tiap admin melalui token Admin Bot jika `ADMIN_BOT_TOKEN` tersedia. Notifikasi berisi ID pengajuan, Telegram ID, waktu pengajuan, serta tombol ReplyKeyboard `Tinjau Pengajuan #{id}` / `Verifikasi` untuk membuka detail/antrean; foto, `storage_key`, dan `file_id` tidak dicantumkan. Notifikasi hanya dapat diterima admin yang sudah memulai chat pribadi dengan Admin Bot; kegagalan pengiriman untuk satu admin tidak memengaruhi pengajuan atau pengiriman ke admin lain. Review manual dilakukan admin melalui Admin Bot `@TMADMN_bot` (menu **Verifikasi**): daftar pengajuan menunggu dengan ReplyKeyboard nomor, detail dengan foto evidence, lalu **Setujui** atau **Tolak** dengan alasan. Keputusan memakai `AdministrationService` yang sama dengan backend; pengguna menerima notifikasi hasil melalui token Public Bot, dan kegagalan notifikasi tidak membatalkan keputusan.
6. Keputusan `APPROVED` membuka wizard profil. `REJECTED` menyimpan alasan singkat dan pengguna dapat mengajukan ulang.
7. Keputusan di-commit sebelum evidence dihapus; setelah berhasil dihapus, `storage_key` dikosongkan dalam transaksi kedua. Jika penghapusan gagal, referensi tetap disimpan agar cleanup retry dapat mencoba lagi. Pengajuan kedaluwarsa mengikuti urutan yang sama. Expiry dan cleanup evidence bersifat event-driven (startup bot, cek status, pengajuan baru, pembukaan daftar review admin), bukan scheduler berkala.
8. Akun lama wajib melakukan verifikasi Campus Outfit baru; status KTM lama atau `email_verified=true` tidak di-backfill menjadi `APPROVED`.
9. Admin Bot hanya merespons chat pribadi dari `ADMIN_TELEGRAM_IDS`; otorisasi juga diperiksa di service. Semua keputusan dan moderasi tercatat di `admin_audit_logs`.

## Setup PostgreSQL

### Opsi A: Docker Compose

Compose menyediakan service `db` dengan volume persisten `postgres_data`, serta volume `campus_outfit_private` untuk evidence Campus Outfit sementara. Database dan evidence tidak dipublikasikan ke host; bot terhubung melalui network internal `backend`. Isi `POSTGRES_PASSWORD` yang kuat di `.env` sebelum menjalankan Compose.

### Opsi B: PostgreSQL lokal

1. Pasang PostgreSQL lalu buat database dan pengguna aplikasi, misalnya:

   ```sql
   CREATE USER telmatch WITH PASSWORD 'ganti-password-ini';
   CREATE DATABASE telmatch OWNER telmatch;
   ```

2. Isi `DATABASE_URL=postgresql+asyncpg://telmatch:ganti-password-ini@127.0.0.1:5432/telmatch` di `.env`.
3. Jalankan migrasi seperti pada bagian pengembangan lokal.

## Menjalankan dengan Docker Compose

```bash
cp .env.example .env
# Edit .env: isi BOT_TOKEN, ADMIN_BOT_TOKEN, ADMIN_BOT_PASSWORD_HASH,
# DATABASE_URL, POSTGRES_PASSWORD, ADMIN_TELEGRAM_IDS, serta nilai
# Campus Outfit/fakultas jika perlu.
docker compose --env-file .env -f deployment/docker-compose.yml up --build -d
```

Catatan: Compose menjalankan dua service bot, `bot` (Public Bot) dan `admin_bot` (`@TMADMN_bot`), yang berbagi database dan volume evidence. Compose menolak start jika `POSTGRES_PASSWORD` kosong dan memakai `CAMPUS_OUTFIT_PRIVATE_DIR=/srv/telmatch/var/private/campus_outfit` di dalam container yang terpasang ke volume `campus_outfit_private`. Service `bot` menjalankan `alembic upgrade head` sebelum start; `admin_bot` menunggu `bot` sehat agar migrasi selesai lebih dulu. Untuk migrasi manual:

```bash
docker compose --env-file .env -f deployment/docker-compose.yml run --rm bot alembic upgrade head
```

Melihat log dan menghentikan layanan:

```bash
docker compose --env-file .env -f deployment/docker-compose.yml logs -f bot admin_bot
docker compose --env-file .env -f deployment/docker-compose.yml down
```

Gunakan `down` tanpa `-v` agar volume PostgreSQL dan evidence tidak terhapus. Detail deployment, backup, dan restore ada di [docs/deployment.md](docs/deployment.md).

## Pengembangan Lokal (Tanpa Docker)

1. Siapkan Python 3.12+ dan PostgreSQL yang berjalan.
2. Buat virtualenv dan pasang dependensi:

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
   ```

3. Salin `.env.example` menjadi `.env`, lalu isi minimal `BOT_TOKEN`, `DATABASE_URL`, serta `ADMIN_BOT_TOKEN`, `ADMIN_BOT_PASSWORD_HASH`, dan `ADMIN_TELEGRAM_IDS` bila menjalankan Admin Bot. Buat hash password dengan `python -m app.admin_bot.password_hash` (input interaktif, tanpa argumen shell).
4. Pastikan database PostgreSQL sudah dibuat dan dapat diakses dengan `DATABASE_URL`.
5. Jalankan migrasi:

   ```bash
   alembic upgrade head
   ```

   Bot lokal menjalankan `python -m app.main` tanpa migrasi otomatis, jadi ulangi langkah ini setiap kali ada file migrasi baru (termasuk migrasi `user_feedbacks` untuk menu 8 Hubungi Admin). Error generik "Terjadi kesalahan" pada fitur baru bisa berasal dari schema yang belum di-upgrade.

6. Jalankan Public Bot:

   ```bash
   python -m app.main
   ```

7. Di terminal terpisah, jalankan Admin Bot:

   ```bash
   python -m app.admin_bot.main
   ```

Kedua bot memakai Telegram long polling dan berbagi database serta direktori evidence. Hentikan masing-masing dengan `Ctrl+C`. Pastikan `CAMPUS_OUTFIT_PRIVATE_DIR` dapat ditulis oleh proses bot dan tidak dapat dibaca publik.

## Menjalankan Tes

Tes integrasi dan functional membutuhkan database PostgreSQL khusus tes. **Tes menghapus schema `public` database target**, jadi jangan pernah mengarahkan `TEST_DATABASE_URL` ke database production atau data pengembangan yang penting.

```bash
createdb -h 127.0.0.1 -p 55432 -U postgres telmatch_test  # sekali saja
export TEST_DATABASE_URL="postgresql+asyncpg://postgres@127.0.0.1:55432/telmatch_test"
.venv/bin/pytest -q
```

Fixture tes mereset schema lalu menjalankan `alembic upgrade head` secara otomatis. Cakupan tes meliputi:

- Unit: konfigurasi, password hash Admin Bot, sesi/login/lockout admin, validasi profil, filter discovery, normalisasi username.
- Integration: pengajuan dan keputusan Campus Outfit, expiry/cleanup evidence, profil, filter discovery, like/pass, catatan Love + Note, Likes You (FIFO, pagination, filter validitas, Pass/Block/Match/Unmatch), matching mutual dan duplikat, notifikasi like tanpa identitas, reveal username terbaru setelah match aktif, unmatch/block, report, moderasi, administrasi, audit log, pencarian/detail pengguna, notifikasi admin untuk pengajuan baru, dan penghapusan akun.
- Functional: alur Public Bot dari `/start` hingga Love + Note/match/unmatch/block/moderation, menu 8 Hubungi Admin (validasi, penyimpanan `user_feedbacks`, notifikasi Admin Bot, kegagalan notifikasi tidak menghapus laporan, dan schema hasil migrasi), seluruh ReplyKeyboard kontekstual, pilihan `Buat Akun Baru`/`Nanti Saja` setelah penghapusan, serta alur Admin Bot `@TMADMN_bot`: otorisasi admin/chat pribadi, login/logout/password deletion/lockout, dashboard, antrean review Campus Outfit dengan foto, approve/reject beralasan, notifikasi pengguna, tombol `Logout`, laporan, feedback, pencarian/moderasi pengguna, aktivitas audit, pengumuman shutdown beserta laporan dan pemulihan otomatis, dan keyboard kontekstual. Unit `test_keyboard_policy.py` memastikan hanya dua InlineKeyboard yang diizinkan.

Lint:

```bash
.venv/bin/ruff check app scripts tests
```

## Data Demo Lokal (Opsional)

Untuk mencoba discovery tanpa mengajukan verifikasi Campus Outfit:

```bash
python -m scripts.seed_demo
```

Script ini hanya untuk development/testing, memasukkan empat akun demo berstatus Campus Outfit `APPROVED` dengan `photo_file_id` placeholder, dan aman dijalankan ulang. Karena foto placeholder tidak valid di Telegram, bot menampilkan profil dalam bentuk teks.

## Perintah dan Menu Bot

- `/start` memulai atau melanjutkan onboarding berdasarkan status Campus Outfit/profil.
- `/status` mengecek status verifikasi Campus Outfit.
- Menu utama memakai ReplyKeyboard angka 1-7: 1 Cari Profil, 2 Filter Pencarian, 3 Profil Saya, 4 Match Saya, 5 Likes You, 6 Daftar Blokir, 7 Pengaturan. Semua layar publik memakai ReplyKeyboard kontekstual; angka hanya diproses pada state yang sesuai, bukan di tengah input wizard teks. InlineKeyboard hanya muncul pada tombol URL chat notifikasi Match berhasil dan prompt chat detail Match (`Buka chat dengan @username` + `Bukan chat dengan @username`).
- Public Bot tidak memiliki perintah atau callback admin.
- Admin Bot `@TMADMN_bot` (hanya chat pribadi `ADMIN_TELEGRAM_IDS`): `/start` atau `/login` meminta password dengan ReplyKeyboard `Batal Login`, `/logout` mengakhiri sesi. Mengetik password saat login akan menghapus pesan password setelah diverifikasi. Setelah login: `/menu` atau `/admin` membuka ReplyKeyboard `Verifikasi`, `Laporan`, `Cari User`, `Dashboard`, `Pengumuman Shutdown`, `Aktivitas`, `Logout` beserta teks penjelasan fitur. Tombol `Pengumuman Shutdown` membuka pilihan `Maintenance`/`Offline Mode`, pratinjau, lalu `Ya, Kirim Pengumuman` atau `Batal`; setelah pengiriman, admin melihat laporan total target/berhasil/gagal. Pengumuman pemulihan dikirim otomatis pada startup berikutnya. `/cancel` atau tombol `Batal` membatalkan input alasan penolakan, pencarian pengguna, atau pengumuman shutdown.

## Backup Database

Contoh backup untuk deployment Docker Compose:

```bash
./scripts/backup_database.sh backups
```

Script menulis dump custom-format ke `backups/telmatch_<timestamp>.dump`, memverifikasi arsip dengan `pg_restore --list`, dan membatasi permission file. Restore membutuhkan konfirmasi eksplisit:

```bash
./scripts/restore_database.sh backups/telmatch_<timestamp>.dump --yes
```

Script restore menghentikan bot, memverifikasi backup, menjalankan restore dalam satu transaksi, lalu menyalakan bot kembali. Backup database tidak mencakup evidence Campus Outfit sementara di volume `campus_outfit_private`; evidence memang dirancang berumur pendek dan dihapus setelah keputusan/expiry. Jangan menyalin evidence ke backup publik.

## Dokumentasi

- [docs/architecture.md](docs/architecture.md) - arsitektur modular monolith, modul, dan alur data.
- [docs/database-design.md](docs/database-design.md) - entity, relasi, constraint, index, dan migrasi.
- [docs/requirements.md](docs/requirements.md) - requirement fungsional/non-fungsional dan batas MVP.
- [docs/privacy-policy.md](docs/privacy-policy.md) - data yang dikumpulkan, visibilitas, retensi, dan penghapusan.
- [docs/deployment.md](docs/deployment.md) - deployment, konfigurasi, migrasi, backup, dan restore.

## Troubleshooting

- **Startup gagal karena konfigurasi**: periksa pesan validasi Pydantic. Variabel wajib (`BOT_TOKEN`, `DATABASE_URL`) harus terisi; `FACULTIES` tidak boleh kosong.
- **Bot tidak merespons**: pastikan proses berjalan, token benar, dan tidak ada instance lain yang memakai token yang sama dengan long polling.
- **Campus Outfit ditolak/terhapus**: pengguna melihat status dan alasan penolakan melalui `/status`, lalu dapat memilih Ajukan Ulang. Pengajuan yang melewati `CAMPUS_OUTFIT_PENDING_TTL_HOURS` otomatis ditolak.
- **Foto Campus Outfit tidak dapat disimpan**: periksa permission/tulisan direktori `CAMPUS_OUTFIT_PRIVATE_DIR`, kapasitas disk, dan ukuran file terhadap `CAMPUS_OUTFIT_MAX_PHOTO_BYTES`. Jangan pernah menaruh direktori ini di web root.
- **Username Telegram wajib / tidak tampil di match**: pengguna tanpa username diarahkan ke gate `Cek Username Lagi` sebelum memakai fitur utama. Username terbaru otomatis ditampilkan saat match aktif; detail match membaca nilai terbaru, bukan salinan lama. Setelah Unmatch atau Block, username dan tautan disembunyikan.
- **Migrasi gagal**: periksa `DATABASE_URL`, pastikan PostgreSQL berjalan dan user memiliki izin membuat tabel. Jangan mengubah schema production secara manual.
- **Docker Compose gagal start**: pastikan `POSTGRES_PASSWORD` terisi di `.env` dan Docker Engine + Compose plugin tersedia. Port database sengaja tidak dipublikasikan ke host.
- **Test gagal koneksi database**: siapkan PostgreSQL khusus tes, buat database `telmatch_test`, dan set `TEST_DATABASE_URL`. Jangan arahkan ke database production karena fixture mereset schema.
- **Tombol lama tidak merespons**: keyboard dapat kedaluwarsa setelah restart atau perubahan state; ketik `/start` untuk kembali ke menu utama.

## Batasan Implementasi Saat Ini

- Verifikasi Campus Outfit manual membuktikan pengajuan foto Campus Outfit telah ditinjau admin; ini bukan integrasi SSO atau verifikasi otomatis status mahasiswa aktif.
- Admin Bot memakai FSM in-memory untuk input alasan penolakan/pencarian dan menyimpan sesi login di memori proses; restart proses menghapus state dan sesi yang belum selesai sehingga admin perlu login ulang, tetapi keputusan yang sudah tersimpan tetap ada di PostgreSQL.
- Login Admin Bot memakai password Argon2id yang diverifikasi di luar event loop dengan sesi berbatas waktu dan lockout percobaan gagal. Sesi disimpan di memori proses terpisah dan tidak dibagikan antar-replika proses Admin Bot.
- Filter discovery mencakup fakultas, angkatan, gender, dan preferensi yang dipilih pengguna; tidak ada aturan kompatibilitas gender lain di luar filter tersebut.
- Chat anonim/relay belum diimplementasikan; username wajib dimiliki dan match aktif membuka username terbaru beserta tautan chat Telegram secara otomatis.
- FSM disimpan di memori proses. Restart bot menghapus state percakapan yang sedang berjalan, tetapi data bisnis dan evidence yang sudah tersimpan tetap ada di PostgreSQL/private storage; pengguna dapat mengulang langkah melalui `/start`.
- Pengumuman shutdown tidak mematikan server secara otomatis; operator tetap menghentikan layanan secara manual setelah laporan pengiriman. Pengiriman Telegram bersifat at-least-once: bila proses crash setelah Telegram menerima pesan tetapi sebelum status `sent` tersimpan, penerima tersebut dapat menerima pesan ulang saat resume. Status per penerima dan advisory lock meminimalkan duplikasi, bukan menjamin exactly-once.
- Belum ada antarmuka web atau aplikasi mobile terpisah.
