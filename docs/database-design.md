# Desain Database TelMatch

Database: PostgreSQL. ORM: SQLAlchemy 2 async (`asyncpg`). Migrasi: Alembic. Semua waktu disimpan sebagai timestamp timezone-aware (`TIMESTAMP WITH TIME ZONE`).

## Entity

### 1. `users`

Akun dan metadata autentikasi. Bukan bagian dari field profil yang ditampilkan.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key internal. |
| `telegram_id` | BIGINT UNIQUE NOT NULL | Identitas akun Telegram; tidak ditampilkan ke pengguna lain. |
| `telegram_username` | VARCHAR(32) NULL | Username Telegram lower-case, disinkronkan dari profil Telegram; ditampilkan dengan tautan chat saat match aktif. |
| `email` | VARCHAR(320) UNIQUE NULL | Kolom legacy; tidak lagi dikumpulkan atau dipakai fitur. |
| `email_verified` | BOOLEAN NOT NULL DEFAULT false | Kolom legacy; tidak lagi dipakai fitur baru. |
| `account_status` | VARCHAR(16) NOT NULL | `active`, `suspended`, atau `banned`. |
| `discovery_enabled` | BOOLEAN NOT NULL DEFAULT true | Visibilitas profil di discovery. |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Constraint: check status akun pada nilai yang diizinkan.

### 2. `profiles`

Tepat tujuh field yang dilihat pengguna, ditambah metadata teknis. Deskripsi boleh kosong (`NULL`) dan tidak wajib diisi.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `user_id` | INTEGER UNIQUE NOT NULL FK -> `users.id` ON DELETE CASCADE | Relasi satu-ke-satu. |
| `photo_file_id` | VARCHAR(255) NOT NULL | Referensi `file_id` foto Telegram. |
| `gender` | VARCHAR(1) NOT NULL | Hanya `M` atau `F`. |
| `name` | VARCHAR(50) NOT NULL | Nama tampilan. |
| `academic_year` | INTEGER NOT NULL | Tahun angkatan, divalidasi terhadap daftar/rentang terkonfigurasi. |
| `faculty` | VARCHAR(120) NOT NULL | Nama fakultas dari daftar terkonfigurasi. |
| `description` | VARCHAR(500) NULL | Deskripsi singkat opsional dengan batas panjang. |
| `preference` | VARCHAR(20) NOT NULL | `dating`, `just_friend`, atau `study_buddy`. |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Constraint: check `gender` (`M`/`F`) dan `preference`. Tujuh field pengguna bersifat final; kolom lain hanya metadata teknis dan relasi.

### 3. `campus_outfit_verifications`

Riwayat pengajuan verifikasi Campus Outfit. Evidence tidak disimpan di database.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `user_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Pemilik pengajuan. |
| `status` | VARCHAR(16) NOT NULL DEFAULT `PENDING_REVIEW` | `PENDING_REVIEW`, `APPROVED`, atau `REJECTED`. |
| `storage_key` | VARCHAR(128) NULL | Kunci opaque file evidence di private storage; dikosongkan setelah file terhapus. |
| `consent_at` | TIMESTAMPTZ NULL | Waktu persetujuan eksplisit pengumpulan evidence. |
| `submitted_at` | TIMESTAMPTZ NOT NULL | Waktu pengajuan. |
| `decided_at` | TIMESTAMPTZ NULL | Waktu keputusan admin atau auto-reject expiry. |
| `reviewed_by_admin_telegram_id` | BIGINT NULL | Telegram ID admin peninjau (bukan Telegram ID pengguna). |
| `rejection_reason` | VARCHAR(500) NULL | Alasan singkat bila ditolak/kedaluwarsa. |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Constraint: check status verifikasi. Keputusan di-commit dengan row lock sebelum evidence dihapus; `storage_key` dikosongkan pada transaksi kedua setelah penghapusan berhasil dan dipertahankan bila gagal untuk retry. Index `(user_id, submitted_at)` untuk mengambil status terbaru dan `(status, submitted_at)` untuk antrean review/expiry. Evidence disimpan di private filesystem dengan permission `0700` direktori dan `0600` file, nama file acak 32 hex; `file_id` Telegram evidence tidak pernah disimpan.

### 4. `discovery_filters`

Filter pencarian partner yang tersimpan per pengguna. Array kosong berarti "Semua" untuk dimensi tersebut.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `user_id` | INTEGER UNIQUE NOT NULL FK -> `users.id` ON DELETE CASCADE | Pemilik filter. |
| `faculties` | VARCHAR(120)[] NOT NULL DEFAULT `{}` | Daftar fakultas terpilih. |
| `academic_years` | INTEGER[] NOT NULL DEFAULT `{}` | Daftar angkatan terpilih. |
| `genders` | VARCHAR(1)[] NOT NULL DEFAULT `{}` | Daftar gender terpilih (`M`/`F`). |
| `preferences` | VARCHAR(20)[] NOT NULL DEFAULT `{}` | Daftar preferensi terpilih. |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Tidak adanya baris untuk pengguna berarti default: semua fakultas, semua angkatan, semua gender, preferensi sama dengan profil viewer. Nilai filter divalidasi terhadap metadata kampus/konstanta sebelum disimpan.

### 5. `likes`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `sender_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Pemberi like. |
| `receiver_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Penerima like. |
| `note` | VARCHAR(200) NULL | Catatan pengantar Love + Note yang dipersist; ditampilkan ke penerima setelah match aktif. |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu like. |

Constraint: `sender_id <> receiver_id`; check panjang `note` maksimal 200 karakter; unique `(sender_id, receiver_id)` (prefix `sender_id` mendukung hitungan rate limit), ditambah index pada `receiver_id` untuk pengecekan mutual dan discovery.

### 6. `passes`

Menyimpan profil yang sudah di-pass agar tidak muncul berulang dalam discovery normal.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `sender_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Yang melakukan pass. |
| `receiver_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Yang di-pass. |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu pass. |

Constraint: `sender_id <> receiver_id`; unique `(sender_id, receiver_id)`; index pada `receiver_id`.

### 7. `matches`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `user_one_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | ID lebih kecil dari pasangan. |
| `user_two_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | ID lebih besar dari pasangan. |
| `status` | VARCHAR(16) NOT NULL | `active` atau `unmatched`. |
| `matched_at` | TIMESTAMPTZ NOT NULL | Waktu match dibuat. |
| `updated_at` | TIMESTAMPTZ NOT NULL | Waktu perubahan terakhir. |

Constraint: `user_one_id < user_two_id`; unique `(user_one_id, user_two_id)`. Pasangan terkanonisasi mencegah match duplikat dalam dua arah. Index pada `user_two_id`; pencarian pasangan pihak pertama memakai prefix unique index. Kolom consent lama dihapus oleh migrasi `f6a7b8c9d0e1`; username/chat URL dan catatan hanya dibaca untuk match berstatus `active`.

### 8. `blocks`

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `blocker_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Pemblokir. |
| `blocked_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Yang diblokir. |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu blokir. |

Constraint: `blocker_id <> blocked_id`; unique `(blocker_id, blocked_id)`. Index pada kolom lawan untuk exclusion discovery.

### 9. `reports`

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

### 10. `admin_audit_logs`

Riwayat keputusan dan aksi admin dari Admin Bot. Tidak menyimpan token, password, isi evidence, atau data sensitif lain.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `admin_telegram_id` | BIGINT NOT NULL | Telegram ID admin yang melakukan aksi. |
| `action` | VARCHAR(64) NOT NULL | Misalnya `campus_outfit.approve`, `campus_outfit.reject`, `report.suspend`, `report.ban`, `report.dismiss`, `user.suspend`, `user.ban`, `user.restore`. |
| `target_type` | VARCHAR(32) NOT NULL | Jenis target, misalnya `campus_outfit_verification`, `report`, atau `user`. |
| `target_id` | BIGINT NULL | ID target bila tersedia. |
| `details` | JSONB NOT NULL DEFAULT `{}` | Metadata aman untuk audit (misalnya status sebelum/sesudah, user_id, status evidence terhapus). |
| `created_at` | TIMESTAMPTZ NOT NULL | Waktu aksi. |

Index pada `created_at` dan `admin_telegram_id` untuk daftar aktivitas terbaru/admin. Audit untuk review laporan dan moderasi pengguna ditulis dalam transaksi yang sama dengan perubahan status; audit keputusan Campus Outfit ditulis setelah keputusan commit dan kegagalan audit tidak membatalkan keputusan.

### 11. `shutdown_announcements`

Satu baris per operasi pengumuman shutdown atau pemulihan otomatis. Tidak menyimpan token, salinan data pengguna, atau isi pesan per penerima.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `announcement_type` | VARCHAR(32) NOT NULL | `maintenance`, `offline_mode`, atau `recovery`. |
| `title` | VARCHAR(255) NOT NULL | Judul internal pengumuman. |
| `content` | TEXT NOT NULL | Isi pesan HTML yang dikirim. |
| `status` | VARCHAR(32) NOT NULL DEFAULT `pending` | Status pengumuman awal: `pending`, `in_progress`, `completed`, atau `failed`. |
| `total_targets` | INTEGER NOT NULL DEFAULT 0 | Jumlah target pada pengumuman awal. |
| `successful`, `failed` | INTEGER NOT NULL DEFAULT 0 | Hasil pengiriman awal. |
| `started_at`, `completed_at` | TIMESTAMPTZ NULL | Waktu mulai/selesai pengiriman awal. |
| `recovery_status` | VARCHAR(32) NOT NULL DEFAULT `none` | Status pemulihan: `none`, `pending`, `in_progress`, `completed`, atau `failed`. |
| `recovery_total`, `recovery_successful`, `recovery_failed` | INTEGER NOT NULL DEFAULT 0 | Hasil pengiriman pemulihan kumulatif. |
| `recovery_started_at`, `recovery_completed_at` | TIMESTAMPTZ NULL | Waktu mulai/selesai pemulihan. |
| `admin_telegram_id` | BIGINT NOT NULL | Admin yang membuat pengumuman. |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Constraint: check `announcement_type`, `status`, dan `recovery_status`. Index pada `recovery_status`, `(status, created_at)`, dan `admin_telegram_id`. Pengumuman awal yang selesai mengubah `recovery_status` menjadi `pending`; startup berikutnya mengklaim baris dengan `FOR UPDATE SKIP LOCKED` dan advisory lock PostgreSQL.

### 12. `broadcast_delivery_status`

Status pengiriman per penerima per jenis pengiriman (`initial` atau `recovery`). Penerima tidak diduplikasi ke tabel kontak; hanya `users.telegram_id` yang dirujuk secara logis tanpa foreign key agar riwayat pengiriman tetap tersimpan saat akun dihapus atau dibuat ulang.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key. |
| `announcement_id` | INTEGER NOT NULL FK -> `shutdown_announcements.id` ON DELETE CASCADE | Pengumuman terkait. |
| `telegram_id` | BIGINT NOT NULL | ID Telegram penerima saat pengiriman. |
| `delivery_type` | VARCHAR(16) NOT NULL | `initial` atau `recovery`. |
| `status` | VARCHAR(32) NOT NULL DEFAULT `pending` | `pending`, `sent`, atau `failed`. |
| `error_reason` | TEXT NULL | Jenis error singkat bila gagal. |
| `sent_at` | TIMESTAMPTZ NULL | Waktu sukses kirim. |
| `created_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Constraint: check `delivery_type` dan `status`; unique `(announcement_id, telegram_id, delivery_type)`; index `(announcement_id, delivery_type, status)` dan `telegram_id`. Penerima yang sudah `sent` untuk tipe yang sama dilewati saat resume; status `failed` tidak dianggap terkirim.

### 13. `user_feedbacks`

Laporan bug, kendala penggunaan, saran, dan pertanyaan pengguna dari menu Public Bot **8. Hubungi Admin**. Terpisah sepenuhnya dari tabel `reports` (fitur Report User / moderasi).

| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | Primary key internal. |
| `user_id` | INTEGER NOT NULL FK -> `users.id` ON DELETE CASCADE | Pengirim laporan. |
| `category` | VARCHAR(32) NOT NULL | `bug`, `issue`, `suggestion`, atau `other`. |
| `message` | TEXT NOT NULL | Isi laporan (1–2000 karakter). |
| `status` | VARCHAR(16) NOT NULL DEFAULT `pending` | `pending`, `reviewed`, atau `resolved`. |
| `notification_delivered` | BOOLEAN NOT NULL DEFAULT false | Menandai apakah notifikasi Admin Bot berhasil terkirim. |
| `notification_error` | VARCHAR(128) NULL | Jenis error aman saat notifikasi gagal (tanpa kredensial/isi pesan). |
| `reviewed_by_admin_telegram_id` | BIGINT NULL | Telegram ID admin terakhir yang meninjau. |
| `reviewed_at`, `resolved_at` | TIMESTAMPTZ NULL | Waktu perubahan status. |
| `created_at`, `updated_at` | TIMESTAMPTZ NOT NULL | Metadata teknis. |

Constraint: check `category`, `status`, dan `char_length(message) BETWEEN 1 AND 2000`. Index `(user_id, created_at)`, `(status, created_at)`, dan `notification_delivered`. Perubahan status oleh admin dicatat ke `admin_audit_logs` dengan aksi `feedback.reviewed` / `feedback.resolved`.

## Relasi

```text
users 1---0..1 profiles
users 1---* campus_outfit_verifications
users 1---0..1 discovery_filters
users 1---* likes (sender_id / receiver_id)
users 1---* passes (sender_id / receiver_id)
users *---* users melalui matches (user_one_id, user_two_id)
users *---* users melalui blocks (blocker_id, blocked_id)
users 1---* reports (reporter_id / reported_user_id)
admin (Telegram ID) 1---* admin_audit_logs
shutdown_announcements 1---* broadcast_delivery_status (announcement_id FK ON DELETE CASCADE)
users.telegram_id 1---* broadcast_delivery_status (logis, tanpa FK)
```

Semua foreign key memakai `ON DELETE CASCADE` sesuai kebijakan penghapusan akun saat ini. Penghapusan akun pengguna menghapus data terkait; evidence file di private storage dihapus melalui service sebelum baris akun dihapus.

## Index dan Integritas

- Unique constraint: `users.telegram_id`, `users.email` (legacy), `profiles.user_id`, `discovery_filters.user_id`, pasangan like, pasangan pass, pasangan match, pasangan block, serta `(announcement_id, telegram_id, delivery_type)` pada `broadcast_delivery_status`.
- Migrasi `f6a7b8c9d0e1_love_note_contact_reveal.py` menambahkan `likes.note` beserta check panjang maksimal 200 karakter dan menghapus kolom consent dari `matches`; downgrade mengembalikan kolom consent dan menghapus `likes.note`.
- Migrasi `a1b2c3d4e5f6_shutdown_announcement_broadcast.py` membuat `shutdown_announcements` dan `broadcast_delivery_status` beserta check, unique, foreign key cascade, dan index; downgrade menghapus keduanya.
- Index tambahan: penerima like/pass, pasangan match per pengguna, blokir per pengguna, laporan berdasarkan status dan pengguna terlapor, verifikasi Campus Outfit berdasarkan pengguna/waktu dan status/waktu, serta index unik filter per pengguna.
- Constraint check di database melengkapi validasi aplikasi untuk nilai enum penting dan larangan self-like/self-pass/self-match/self-block/self-report.
- Operasi kritis (mutual matching) memakai transaksi dan row lock pada baris pengguna untuk menghindari race condition like timbal balik.

## Migrasi

- Semua perubahan schema dilakukan melalui Alembic. Migrasi awal: `833bf355bc3a_initial_schema.py`.
- Migrasi Phase 1 sebelumnya (`b7f3c2a1d4e5_phase1_ktm_filters_contact.py`) menambahkan kolom username, consent match, `discovery_filters`, membuat `ktm_verifications`, mengubah `profiles.description` menjadi nullable, dan menghapus `email_verifications`.
- Migrasi `c1d2e3f4a5b6_campus_outfit_verification.py` membuat tabel `campus_outfit_verifications` dan menghapus tabel `ktm_verifications` beserta index-nya. Tidak ada backfill status: akun lama wajib melakukan verifikasi Campus Outfit baru.
- Migrasi Phase 2 `e5f6a7b8c9d0_admin_audit_logs.py` (revises `d4e5f6a7b8c9`) membuat tabel `admin_audit_logs` beserta index `created_at` dan `admin_telegram_id`; downgrade menghapus index dan tabel tersebut tanpa mengubah data inti.
- Downgrade migrasi Campus Outfit membuat ulang tabel `ktm_verifications` kosong dan menghapus `campus_outfit_verifications`. Keputusan Campus Outfit yang sudah tercatat tidak dapat dikembalikan dan tidak di-backfill ke KTM.
- Migrasi `a1b2c3d4e5f6_shutdown_announcement_broadcast.py` (revises `f6a7b8c9d0e1`) membuat tabel `shutdown_announcements` dan `broadcast_delivery_status`; tidak ada backfill data pengguna.
- Migrasi `b2c3d4e5f6a7_user_feedbacks.py` (revises `a1b2c3d4e5f6`) membuat tabel `user_feedbacks` beserta check constraint, foreign key cascade ke `users.id`, dan index; downgrade menghapus index dan tabel tersebut tanpa menyentuh `reports`.
- `alembic/env.py` memakai `DATABASE_URL` dari environment/`.env` melalui `load_database_url()`.
- Menjalankan migrasi: `alembic upgrade head` (lokal) atau melalui service bot Docker Compose.
- Jangan mengubah schema production secara manual. Fixture tes mereset schema database tes lalu menjalankan `alembic upgrade head`, sehingga migrasi ikut teruji.
