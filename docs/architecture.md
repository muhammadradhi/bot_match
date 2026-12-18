# Arsitektur TelMatch

## Ringkasan

TelMatch adalah modular monolith Python yang melayani pengguna sepenuhnya melalui Telegram Bot API. Semua modul aplikasi berjalan dalam satu proses bot; PostgreSQL adalah satu-satunya penyimpanan data bisnis. Tidak ada frontend web, microservice, message broker, atau cache eksternal.

```text
Pengguna Telegram
       |
       v
Telegram Bot API (long polling)
       |
       v
Proses Bot (aiogram 3 + modular monolith)
       |
       +--> modul bisnis (authentication, profiles, discovery, likes, matching,
       |                  moderation, administration)
       |
       +--> adapter email (console untuk development, SMTP untuk production)
       |
       v
PostgreSQL (private network pada deployment Docker)
```

## Gaya Arsitektur

Modular monolith dengan pemisahan tanggung jawab berlapis:

### Presentation Layer (`app/bot/`)

- Handler Telegram: command, callback query, dan state FSM.
- Inline keyboard dan format pesan HTML yang di-escape.
- Middleware yang memuat pengguna dari database untuk setiap update.
- State wizard (`app/bot/states/registration.py`) hanya menyimpan input sementara; database tetap sumber kebenaran untuk data bisnis.

### Application Layer (`app/modules/*/service.py`)

- Use case dan orkestrasi alur bisnis.
- Batas transaksi database.
- Validasi kepemilikan dan otorisasi (misalnya admin, pemilik profil, pasangan match).
- Mengembalikan hasil/exception domain ke handler.

### Domain Layer (`app/core/constants.py`, `schemas.py`, aturan di service)

- Enum terkontrol untuk gender, preferensi, status akun, status match, status laporan, kategori laporan.
- Aturan validasi input (nama, deskripsi, angkatan, fakultas, email, OTP).
- Aturan matching mutual, idempotensi like/pass, pemblokiran, dan visibilitas discovery.
- Domain tidak bergantung pada aiogram.

### Infrastructure Layer

- `app/core/database.py`: engine async SQLAlchemy dan session factory.
- `app/database/models/`: model ORM dan constraint database.
- `app/modules/*/repository.py`: query database terpusat.
- `app/integrations/email/`: antarmuka `EmailSender`, adapter SMTP (STARTTLS/implicit TLS), adapter console untuk development, dan factory.
- `app/core/security.py`: pembuatan dan hashing OTP.

## Modul

| Modul | Tanggung Jawab |
|---|---|
| `authentication` | Membuat/mengenali pengguna Telegram, OTP email, verifikasi, menghapus akun. |
| `profiles` | Validasi tujuh field profil, membuat/mengubah profil, toggle visibilitas discovery. |
| `discovery` | Query kandidat yang memenuhi syarat dan menampilkan profil berikutnya. |
| `likes` | Like, pass, rate limit, dan deteksi mutual like di dalam transaksi. |
| `matching` | Daftar/detail match, unmatch, data notifikasi. |
| `moderation` | Block dan report. |
| `administration` | Statistik admin, daftar laporan, review laporan, suspend/ban/restore. |

## Alur Utama

### 1. Registrasi dan Verifikasi

1. Pengguna mengirim `/start`.
2. Middleware memuat atau membuat baris `users` berdasarkan `telegram_id`.
3. Jika belum terverifikasi, handler meminta email institusional.
4. Service memvalidasi format dan domain terhadap allowlist, menerapkan cooldown dan batas permintaan OTP per jam, membuat OTP enam digit acak kriptografis, menyimpan hash HMAC-nya, dan meminta adapter email mengirim OTP.
5. Jika pengiriman email gagal, OTP dibatalkan dan handler tidak melaporkan pengiriman sukses.
6. Pengguna mengirim OTP; service memeriksa hash, masa berlaku, batas percobaan, status sekali pakai, lalu menandai email terverifikasi.
7. Status `email_verified` tersimpan di baris `users` dan tetap berlaku selama akun ada. Pengguna terverifikasi yang kembali melalui `/start`, sesi baru, atau fitur lain langsung diarahkan ke wizard profil/menu utama tanpa OTP baru; permintaan OTP dari handler/callback ditolak.
8. Pengguna masuk ke wizard profil tujuh field.

### 2. Wizard Profil

Urutan langkah: foto (dikirim sebagai foto Telegram), gender, nama, angkatan, fakultas, deskripsi, preferensi. Pengguna dapat kembali ke langkah sebelumnya. Sebelum disimpan, bot menampilkan preview profil; konfirmasi menyimpan profil dalam satu transaksi. Mengubah profil tidak membuat akun baru.

### 3. Discovery dan Like

1. Handler meminta kandidat berikutnya untuk pengguna yang profilnya lengkap dan akunnya aktif.
2. Kandidat harus terverifikasi, profil lengkap, aktif, `discovery_enabled=true`, tidak diblokir/diblokir oleh viewer, belum di-like/di-pass oleh viewer, dan memiliki preferensi yang sama. Viewer yang menonaktifkan discovery tetap dapat melihat kandidat dan mengirim like, tetapi tidak muncul ke pengguna lain dan tidak menerima like baru.
3. Like hanya diterima bila kedua pengguna memiliki preferensi yang sama, lalu disimpan dengan unique constraint pasangan pengirim-penerima. Callback berulang tidak membuat record atau notifikasi ganda.
4. Di dalam transaksi yang sama, service mengunci kedua baris pengguna dalam urutan ID untuk menserialisasi like timbal balik. Jika like balik sudah ada, dibuat satu match dengan pasangan terkanonisasi (`user_one_id < user_two_id`) dan unique constraint pasangan match.
5. Setelah transaksi commit, notifikasi dikirim ke kedua pengguna. Kegagalan notifikasi dicatat dan tidak membatalkan match yang sudah tersimpan.

### 4. Block, Report, dan Moderasi

- Block menyimpan relasi unik, menandai match aktif sebagai `unmatched`, dan mencegah discovery/like/pass/match baru di kedua arah.
- Report menyimpan pelapor, terlapor, kategori, deskripsi opsional, status, dan waktu.
- Admin memakai Telegram ID dari `ADMIN_TELEGRAM_IDS`. Setiap aksi moderasi memeriksa otorisasi di service, bukan hanya menyembunyikan tombol, dan dicatat melalui structured logging.

### 5. Penghapusan Akun

Penghapusan akun menghapus baris pengguna beserta status verifikasinya; foreign key `ON DELETE CASCADE` menghapus profil, verifikasi email, like, pass, match, block, dan report terkait. Match dan laporan pihak lain yang terkait juga terhapus sesuai kebijakan retensi saat ini. Jika `telegram_id` yang sama mendaftar kembali setelah penghapusan, middleware membuat baris pengguna baru yang belum terverifikasi dan pengguna wajib menjalani OTP dari awal.

## Error Handling dan Logging

- Exception domain di `app/core/exceptions.py` diterjemahkan menjadi pesan pengguna yang aman.
- Handler error global menangkap error tak terduga, mencatat detail tanpa membocorkan token/kredensial/OTP ke pengguna, dan mengirim pesan umum.
- Logging terstruktur JSON melalui `app/core/logging.py`.
- Nilai OTP plaintext tidak dicatat pada production; adapter console hanya untuk development.

## Deployment

Deployment Docker Compose terdiri atas service `db` (PostgreSQL dengan volume persisten) dan `bot` (image aplikasi). Database hanya berada di network internal `backend`; portnya tidak dipublikasikan ke host. Service bot menjalankan migrasi Alembic lalu `python -m app.main` dengan restart policy `unless-stopped`. Detail di `docs/deployment.md`.

## Keputusan yang Sengaja Ditunda

- Aturan kompatibilitas gender: belum ditetapkan pemilik produk, sehingga tidak diimplementasikan.
- Berbagi kontak atau chat anonim: belum diaktifkan.
- Web admin dashboard: belum ada; administrasi melalui command Telegram.
