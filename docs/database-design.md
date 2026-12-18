# Desain Database TelMatch

Database: PostgreSQL. ORM: SQLAlchemy 2 async (`asyncpg`). Migrasi: Alembic. Semua waktu disimpan sebagai timestamp timezone-aware (`TIMESTAMP WITH TIME ZONE`).

## Entity

### 1. `users`

Akun dan metadata autentikasi. Bukan bagian dari field profil yang ditampilkan.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key internal. |
| `telegram_id` | BIGINT UNIQUE NOT NULL | Identitas akun Telegram; tidak ditampilkan ke pengguna lain. |
| `email` | VARCHAR(320) UNIQUE NULL | Email institusional ter-normalisasi (lowercase); terisi setelah verifikasi. |
| `email_verified` | BOOLEAN NOT NULL DEFAULT false | Status verifikasi OTP. |
| `account_status` | VARCHAR(16) NOT NULL | `active`, `suspended`, atau `banned`. |
| `discovery_enabled` | BOOLEAN NOT NULL DEFAULT true | Visibilitas profil di discovery. |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Constraint: check status akun pada nilai yang diizinkan.

### 2. `profiles`

Tepat tujuh field yang dilihat pengguna, ditambah metadata teknis.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `user_id` | INTEGER UNIQUE NOT NULL FK -> `users.id` ON DELETE CASCADE | Relasi satu-ke-satu. |
| `photo_file_id` | VARCHAR(255) NOT NULL | Referensi `file_id` foto Telegram. |
| `gender` | VARCHAR(1) NOT NULL | Hanya `M` atau `F`. |
| `name` | VARCHAR(50) NOT NULL | Nama tampilan. |
| `academic_year` | INTEGER NOT NULL | Tahun angkatan, divalidasi terhadap daftar/rentang terkonfigurasi. |
| `faculty` | VARCHAR(120) NOT NULL | Nama fakultas dari daftar terkonfigurasi. |
| `description` | VARCHAR(500) NOT NULL | Deskripsi singkat dengan batas panjang. |
| `preference` | VARCHAR(20) NOT NULL | `dating`, `just_friend`, atau `study_buddy`. |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Constraint: check `gender` (`M`/`F`) dan `preference`. Tujuh field pengguna bersifat final; kolom lain hanya metadata teknis dan relasi.

### 3. `email_verifications`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `user_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Pemilik OTP. |
| `email` | VARCHAR(320) NOT NULL | Email yang diverifikasi. |
| `otp_hash` | VARCHAR(64) NOT NULL | HMAC-SHA256 dari OTP, bukan plaintext. |
| `expires_at` | TIMESTAMPTZ NOT NULL | Batas berlaku (default 300 detik). |
| `attempts` | INTEGER NOT NULL DEFAULT 0 | Jumlah percobaan salah. |
| `consumed_at` | TIMESTAMPTZ NULL | Terisi setelah OTP berhasil dipakai. |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu pembuatan. |

Aturan service: OTP baru menginvalidasi OTP lama yang belum dikonsumsi; OTP tidak dapat dipakai ulang; cooldown kirim ulang, batas permintaan per jam, dan batas percobaan ditegakkan; pengiriman gagal membatalkan OTP.

### 4. `likes`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `sender_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Pemberi like. |
| `receiver_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Penerima like. |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu like. |

Constraint: `sender_id <> receiver_id`; unique `(sender_id, receiver_id)` (prefix `sender_id` mendukung hitungan rate limit), ditambah index pada `receiver_id` untuk pengecekan mutual dan discovery.

### 5. `passes`

Menyimpan profil yang sudah di-pass agar tidak muncul berulang dalam discovery normal.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `sender_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Yang melakukan pass. |
| `receiver_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Yang di-pass. |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu pass. |

Constraint: `sender_id <> receiver_id`; unique `(sender_id, receiver_id)`.

### 6. `matches`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `user_one_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | ID lebih kecil dari pasangan. |
| `user_two_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | ID lebih besar dari pasangan. |
| `status` | VARCHAR(16) NOT NULL | `active` atau `unmatched`. |
| `matched_at` | TIMESTAMPTZ NOT NULL | Waktu match dibuat. |
| `updated_at` | TIMESTAMPTZ NOT NULL | Waktu perubahan terakhir. |

Constraint: `user_one_id < user_two_id`; unique `(user_one_id, user_two_id)`. Pasangan terkanonisasi mencegah match duplikat dalam dua arah. Index pada masing-masing kolom pengguna untuk daftar match.

### 7. `blocks`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `blocker_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Pemblokir. |
| `blocked_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Yang diblokir. |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu blokir. |

Constraint: `blocker_id <> blocked_id`; unique `(blocker_id, blocked_id)`. Index pada kolom lawan untuk exclusion discovery.

### 8. `reports`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `reporter_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Pelapor. |
| `reported_user_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Terlapor. |
| `category` | VARCHAR(32) NOT NULL | `spam`, `harassment`, `inappropriate_content`, `fake_profile`, `other`. |
| `description` | VARCHAR(500) NULL | Penjelasan opsional (maksimal 500 karakter). |
| `status` | VARCHAR(16) NOT NULL DEFAULT `open` | `open`, `dismissed`, `actioned`. |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu laporan. |
| `reviewed_at` | TIMESTAMPTZ NULL | Waktu review admin. |

Constraint: `reporter_id <> reported_user_id`; check kategori dan status. Service menolak laporan terbuka duplikat untuk pasangan pelapor-terlapor yang sama dan menerapkan rate limit laporan.

## Relasi

```text
users 1---0..1 profiles
users 1---* email_verifications
users 1---* likes (sender_id / receiver_id)
users 1---* passes (sender_id / receiver_id)
users *---* users melalui matches (user_one_id, user_two_id)
users *---* users melalui blocks (blocker_id, blocked_id)
users 1---* reports (reporter_id / reported_user_id)
```

Semua foreign key memakai `ON DELETE CASCADE` sesuai kebijakan penghapusan akun saat ini. Penghapusan akun pengguna akan menghapus data terkait, termasuk laporan yang melibatkan pengguna tersebut.

## Index dan Integritas

- Unique constraint: `users.telegram_id`, `users.email`, `profiles.user_id`, pasangan like, pasangan pass, pasangan match, pasangan block.
- Index tambahan: penerima like/pass, pasangan match per pengguna, blokir per pengguna, laporan berdasarkan status dan pengguna terlapor, verifikasi berdasarkan pengguna dan waktu.
- Constraint check di database melengkapi validasi aplikasi untuk nilai enum penting dan larangan self-like/self-match/self-block/self-report.
- Operasi kritis (mutual matching) memakai transaksi dan row lock pada baris pengguna untuk menghindari race condition like timbal balik.

## Strategi Migrasi

- Semua perubahan schema dilakukan melalui Alembic; migrasi awal berada di `alembic/versions/`.
- `alembic/env.py` memakai `DATABASE_URL` dari environment/`.env` melalui `load_database_url()`.
- Menjalankan migrasi: `alembic upgrade head` (lokal) atau melalui service bot Docker Compose.
- Jangan mengubah schema production secara manual.
- Tes mereset schema database tes lalu menjalankan `alembic upgrade head`, sehingga migrasi ikut teruji.
