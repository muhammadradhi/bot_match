# Arsitektur TelMatch

## Ringkasan

TelMatch adalah modular monolith Python yang melayani pengguna sepenuhnya melalui Telegram Bot API. Semua modul aplikasi berjalan dalam satu proses bot; PostgreSQL adalah sumber kebenaran data bisnis. Evidence foto Campus Outfit disimpan sementara di private filesystem dan tidak pernah masuk database atau direktori publik. Tidak ada frontend web, microservice, message broker, atau cache eksternal.

```text
Pengguna Telegram
       |
       v
Telegram Bot API (long polling)
       |
       v
Proses Bot (aiogram 3 + modular monolith)
       |
       +--> modul bisnis (authentication, verification, profiles, discovery,
       |                  likes, matching, moderation, administration, broadcast)
       |
       +--> private file storage (evidence Campus Outfit sementara, 0700/0600)
       |
       v
PostgreSQL (private network pada deployment Docker)
```

## Gaya Arsitektur

### Presentation Layer (`app/bot/`)

- Handler Telegram: command, callback query, dan state FSM.
- ReplyKeyboard untuk seluruh aksi interaktif: pemilihan nilai dan navigasi (wizard/edit profil, filter, discovery, Love + Note, Likes You, profil liker, match/chat, blokir, report, pengaturan, verifikasi, pilihan pasca-penghapusan, serta seluruh alur Admin Bot). Angka menu terkirim sebagai pesan pengguna dan hanya diproses pada state terkait. InlineKeyboard hanya dipakai oleh dua builder terotorisasi di `app/bot/keyboards/discovery.py`: tombol URL chat pada notifikasi Match berhasil dan prompt chat detail Match (`Buka chat dengan @username` + decline `Bukan chat dengan @username`). Callback inline lama dipertahankan sebagai alias kompatibel yang tervalidasi.
- Format pesan HTML dengan escaping konten pengguna.
- Middleware memuat atau membuat pengguna berdasarkan `telegram_id`, menyinkronkan username Telegram ternormalisasi, dan memblokir akun nonaktif. Handler fitur utama memeriksa username valid sebelum melanjutkan dan menampilkan gate `Cek Username Lagi` bila belum ada.
- State wizard (`app/bot/states/registration.py`, `app/admin_bot/states.py`) hanya menyimpan input sementara (termasuk catatan Love + Note dan state menu bernomor); data bisnis tetap di PostgreSQL.
- Public Bot tidak mendaftarkan handler admin. Admin Bot terpisah `app/admin_bot/`: middleware `AdminAuthorizationMiddleware` membatasi update ke chat pribadi dan `ADMIN_TELEGRAM_IDS`, login password Argon2id (`ADMIN_BOT_PASSWORD_HASH`) dengan sesi berbatas waktu dan lockout, dispatcher sendiri, handler auth/menu/dashboard/Campus Outfit/laporan/pengguna/aktivitas/shutdown, FSM, keyboard, dan fallback. Otorisasi tetap diperiksa ulang di service. Token polling admin adalah `ADMIN_BOT_TOKEN`; notifikasi pengguna dan pengumuman shutdown/pemulihan memakai bot terpisah bertoken `BOT_TOKEN`. Proses Public Bot juga membuat klien non-polling opsional dari `ADMIN_BOT_TOKEN` untuk mengirim notifikasi pengajuan Campus Outfit baru ke chat pribadi admin; kegagalannya diisolasi per admin dan tidak memengaruhi pengajuan. Admin Bot memakai ReplyKeyboard kontekstual untuk menu dan seluruh alurnya serta tombol `Logout` (alias lama `Logout Admin` tetap dikenali) untuk mengakhiri sesi admin saat ini saja; input alasan, pencarian, dan login memakai keyboard `Batal`/`Batal Login`.

### Application Layer (`app/modules/*/service.py`)

- Use case dan orkestrasi alur bisnis.
- Batas transaksi database.
- Validasi kepemilikan dan otorisasi (admin, pemilik profil, pasangan match, pemilik filter).
- Mengembalikan exception domain ke handler.

### Domain Layer (`app/core/constants.py`, `schemas.py`, aturan di service)

- Enum terkontrol untuk gender, preferensi, status akun, status match, status verifikasi Campus Outfit, kategori/status laporan.
- Validasi input: nama, deskripsi opsional, angkatan, fakultas, preferensi, batas ukuran/format foto Campus Outfit, normalisasi username.
- Aturan discovery, filter, Love/Pass/Love + Note (panjang catatan maksimal 200 karakter), matching mutual, reveal username otomatis saat match aktif, blokir, dan report.
- Domain tidak bergantung pada aiogram.

### Infrastructure Layer

- `app/core/database.py`: engine async SQLAlchemy dan session factory.
- `app/database/models/`: model ORM dan constraint database.
- `app/modules/*/repository.py`: query database terpusat.
- `app/integrations/storage/`: antarmuka `PrivateStorage` dan implementasi `PrivateFileStorage` dengan nama file acak, permission ketat, dan operasi delete idempoten.

## Modul

| Modul | Tanggung Jawab |
|---|---|
| `authentication` | Mengenali/membuat pengguna Telegram, sinkronisasi username, status akun, menghapus akun. |
| `verification` | Pengajuan Campus Outfit dengan consent, validasi foto, penyimpanan evidence sementara, expiry/cleanup, keputusan admin, pengecekan status approved. |
| `profiles` | Validasi tujuh field profil, membuat/mengubah profil, toggle visibilitas discovery. |
| `discovery` | Filter partner tersimpan dan query kandidat yang memenuhi syarat. |
| `likes` | Like, pass, rate limit, deteksi mutual like dalam transaksi, serta antrean like masuk (Likes You) yang masih pending dengan filter validitas dan urutan FIFO. |
| `matching` | Daftar/detail match dengan catatan masuk dan username/chat URL otomatis untuk match aktif, unmatch, data notifikasi. |
| `moderation` | Block dan report. |
| `administration` | Statistik admin, pencarian/detail pengguna, daftar laporan, review laporan, suspend/ban/restore, antrean dan keputusan Campus Outfit, audit log (`admin_audit_logs`). |
| `broadcast` | Pengumuman shutdown maintenance/offline, status pengiriman per penerima, laporan broadcast, dan pemulihan otomatis saat startup. |

## Alur Utama

### 1. Registrasi dan Verifikasi Campus Outfit

1. Pengguna mengirim `/start` ke Public Bot.
2. Middleware memuat atau membuat baris `users` berdasarkan `telegram_id` dan menyinkronkan `telegram_username` jika berubah.
3. Handler routing memeriksa status verifikasi:
   - Belum ada pengajuan: tampilkan penjelasan pengumpulan foto Campus Outfit dan minta persetujuan eksplisit.
   - `PENDING_REVIEW`: tampilkan status sedang diperiksa.
   - `REJECTED`: tampilkan alasan dan tombol ajukan ulang.
   - `APPROVED`: lanjut ke wizard profil atau menu utama.
4. Setelah consent, pengguna mengirim foto Campus Outfit. Handler mengunduh file Telegram, service memvalidasi ukuran dan magic bytes gambar, menyimpan evidence ke private storage, lalu membuat baris `campus_outfit_verifications` berstatus `PENDING_REVIEW` berisi `storage_key` (bukan `file_id`). Setelah commit, proses Public Bot mengirim notifikasi pengajuan baru ke chat pribadi tiap admin melalui klien opsional bertoken `ADMIN_BOT_TOKEN` bila tersedia; notifikasi hanya memuat ID pengajuan, Telegram ID, waktu, dan tombol tinjau/antrean, tanpa foto, `storage_key`, atau `file_id`. Kegagalan satu pengiriman tidak memengaruhi pengajuan atau admin lain.
5. Pengajuan yang melewati `CAMPUS_OUTFIT_PENDING_TTL_HOURS` ditolak dan evidence dihapus secara event-driven, bukan oleh scheduler berkala. Expiry dipicu saat startup bot, saat pengguna mengecek status (`/status`/tombol status), saat pengguna mengirim pengajuan baru, dan saat admin membuka daftar review. Cleanup evidence yang sudah diputuskan juga dijalankan pada pemicu yang sama.
6. Admin login ke Admin Bot `@TMADMN_bot` dengan password Argon2id, lalu memutuskan melalui menu Verifikasi Campus Outfit yang memanggil `AdministrationService.list_pending_campus_outfit()` dan `decide_campus_outfit()`. Approval membuka fitur; rejection menyimpan alasan dan pengguna dapat mengajukan ulang.
7. Keputusan dicatat dengan row lock dan di-commit terlebih dahulu. Setelah commit, evidence dihapus dari private storage; bila berhasil, `storage_key` dikosongkan dalam transaksi kedua. Bila gagal, `storage_key` dipertahankan agar cleanup retry dapat menghapusnya. Expiry mengikuti urutan yang sama: commit status, lalu hapus evidence. Cleanup bersifat event-driven dan dipicu saat startup, pemeriksaan status, pengajuan baru, serta pembukaan daftar review admin; tidak ada scheduler latar belakang.
8. Pemeriksaan persyaratan foto (seragam merah/putih, pose peace, tulisan Telkom University, wajah boleh terlihat atau ditutup) dilakukan manual oleh admin; tidak ada face recognition atau validasi otomatis.
9. Semua operasi fitur utama memanggil `VerificationService.require_approved()`; status belum `APPROVED` ditolak di lapisan service.

### 2. Wizard Profil

Urutan langkah: foto (foto Telegram), gender (`M`/`F`), nama, angkatan, fakultas, deskripsi (opsional; tombol `Lewati`), preferensi (`Dating`/`Just Friend`/`Study Buddy`). Pengguna dapat kembali atau membatalkan. Sebelum disimpan, bot menampilkan preview; konfirmasi menyimpan profil dalam satu transaksi. Mengedit profil tidak membuat akun baru dan deskripsi dapat dihapus (`Hapus Deskripsi`).

### 3. Filter Pencarian dan Discovery

1. Pengguna mengatur filter per kategori melalui menu Filter Pencarian: Fakultas, Angkatan, Gender, Preferensi.
2. Filter disimpan di `discovery_filters` per pengguna. Array kosong berarti "Semua" untuk dimensi tersebut. Jika baris belum ada, default efektif adalah semua fakultas/angkatan/gender dan preferensi sama dengan profile viewer.
3. Discovery menampilkan satu kandidat per tampilan. Kandidat harus terverifikasi `APPROVED`, profil lengkap, akun aktif, discovery aktif, tidak diblokir/diblokir dua arah, belum di-like/di-pass oleh viewer (like historis dari match `unmatched` tidak menghalangi discovery kembali), dan cocok dengan filter efektif viewer.
4. Pengguna memiliki tiga aksi utama: Love (like), Pass, dan Love + Note (like dengan catatan pengantar singkat maksimal 200 karakter). Catatan dipratinjau, dapat diedit/dibatalkan, lalu disimpan pada like. Pass mencegah profil muncul kembali pada discovery normal. Callback berulang ditangani idempoten dan data callback tidak dipercaya sebagai sumber kebenaran.

### 4. Like dan Matching

1. Like disimpan dengan unique constraint pasangan pengirim-penerima; self-like dan interaksi dengan akun terblokir ditolak.
2. Dalam transaksi yang sama, baris kedua pengguna dikunci dalam urutan ID untuk menserialisasi like timbal balik.
3. Jika like balik ada, dibuat satu match dengan pasangan terkanonisasi (`user_one_id < user_two_id`) dan unique constraint pasangan.
4. Setelah commit, notifikasi dikirim ke kedua pengguna. Kegagalan notifikasi dicatat dan tidak membatalkan match.
5. Detail match dan daftar match tidak pernah membocorkan email atau Telegram ID. Saat match aktif, username Telegram terbaru lawan otomatis ditampilkan dan tautan `https://t.me/<username>` dibentuk dari nilai terbaru saat detail dibuka, bukan dari salinan lama. Catatan like masuk ditampilkan pada detail match aktif. Unmatch dan Block menyembunyikan username, tautan, dan catatan.
6. Unmatch menandai match `unmatched` dan like yang sudah ada tidak dihapus. Like historis tidak menghalangi discovery kembali; like baru dari kedua pihak mengaktifkan kembali match untuk pasangan tersebut. Block menandai match aktif `unmatched` sekaligus mencegah interaksi baru di kedua arah.

### 5. Likes You

1. Setiap like baru (termasuk Love + Note) memicu notifikasi netral ke penerima berisi `💗 Mau lihat` dan `🙈 Ngga dulu`; identitas pengirim tidak dibocorkan di notifikasi. Notifikasi hanya dikirim saat like benar-benar baru sehingga like duplikat atau callback berulang tidak menghasilkan notifikasi ganda.
2. `🙈 Ngga dulu` hanya menutup notifikasi. Tidak ada Pass, tidak ada Match, dan like tetap pending; penerima dapat membuka profil yang sama atau memilih `💗 Love` kapan saja kemudian.
3. `Likes You` menampilkan antrean like masuk pending dengan urutan FIFO (`created_at`, lalu `id`), pagination, dan filter validitas: pengirim harus aktif, `APPROVED`, memiliki username, belum di-Pass penerima, belum saling like, belum match (termasuk match yang sudah `unmatched`), dan tidak ada blokir dua arah.
4. Membuka like masuk menampilkan profil aman tanpa username pengirim. `💗 Love` memanggil alur like dengan konteks penerimaan like masuk eksplisit: hanya validasi kesesuaian preferensi relasi discovery yang dilewati, sedangkan self-like, blokir, kelayakan akun, dan penguncian transaksi tetap berlaku, sehingga mutual match dibuat dan notifikasi match dikirim meskipun preferensi berbeda; `👎 Pass` membuat Pass dan menghapus like dari antrean. Callback divalidasi ulang agar like yang sudah tidak pending dijawab aman.

### 6. Block, Report, dan Moderasi

- Block menyimpan relasi unik, menandai match aktif sebagai `unmatched`, dan mencegah discovery/like/pass/match baru di kedua arah. Pengguna dapat membedakan Unmatch (hanya mengakhiri match) dan Block (dengan konfirmasi terpisah).
- Daftar Blokir menampilkan profil aman pengguna yang diblokir aktor dengan pagination, detail, dan konfirmasi Unblock. Unblock hanya menghapus baris `blocks` dengan `blocker_id` aktor dan `blocked_id` target, tidak mengubah arah blokir lain, serta tidak memulihkan match, kontak, atau catatan.
- Report menyimpan pelapor, terlapor, kategori terkontrol, deskripsi opsional, status, dan waktu.
- Public Bot tidak menyediakan fitur admin. Admin memakai Telegram ID dari `ADMIN_TELEGRAM_IDS` dan login password Argon2id di Admin Bot `@TMADMN_bot` (`app/admin_bot`) yang menyediakan dashboard, antrean review Campus Outfit, laporan, manajemen pengguna, dan aktivitas. Otorisasi diperiksa di middleware dan service, bukan hanya dengan menyembunyikan tombol. Keputusan dan moderasi dicatat di `admin_audit_logs` dan structured logging.

### 7. Penghapusan Akun

Penghapusan akun menghapus baris pengguna; foreign key `ON DELETE CASCADE` menghapus profil, verifikasi Campus Outfit, filter, like, pass, match, block, dan report terkait. Evidence Campus Outfit di private storage dihapus terlebih dahulu; kegagalan penghapusan file tidak menyisakan akun, tetapi dicatat untuk penanganan operator. Setelah penghapusan berhasil, bot menampilkan ReplyKeyboard `Buat Akun Baru` dan `Nanti Saja`. `Nanti Saja` membersihkan state dan menghapus keyboard tanpa membuat akun; middleware melewati pembuatan pengguna untuk pesan tersebut ketika akun sudah tidak ada. `Buat Akun Baru` atau `/start` kapan saja membuat akun baru dan pengguna harus mengajukan verifikasi Campus Outfit serta mengisi profil dari awal. Jika `telegram_id` yang sama mendaftar kembali, data akun yang sudah dihapus tidak diwariskan.

### 8. Shutdown Announcement dan Pemulihan Otomatis

1. Admin membuka menu **Pengumuman Shutdown** di Admin Bot, memilih `Maintenance` atau `Offline Mode`, melihat pratinjau, lalu mengonfirmasi `Ya, Kirim Pengumuman` atau `Batal`. Tidak ada pesan yang dikirim sebelum konfirmasi.
2. `BroadcastService` membuat baris `shutdown_announcements` lalu menjalankan pengiriman awal. Penerima adalah seluruh `users.telegram_id` yang terdaftar (unik dan terurut), tanpa memandang status verifikasi/profil/akun, kecuali ID bot sendiri. Pesan dikirim melalui token Public Bot dengan pacing aman dan error per penerima diisolasi.
3. Setelah setiap percobaan kirim, hasil (`sent`/`failed`, error, waktu) di-upsert ke `broadcast_delivery_status` untuk `delivery_type=initial`. Setelah selesai, laporan total/berhasil/gagal ditampilkan ke admin dan `status=completed`, `recovery_status=pending`.
4. Fitur tidak mematikan server. Operator menghentikan layanan secara manual setelah laporan. Pada startup Public Bot maupun Admin Bot, urutan sebelum polling adalah expiry/cleanup Campus Outfit lalu `recover_pending_startups()`; kegagalan tahap sebelumnya tidak menghentikan recovery, dan kegagalan recovery dicatat tanpa menghentikan polling.
5. Recovery mengklaim pengumuman dengan `FOR UPDATE SKIP LOCKED`, memakai teks pemulihan, dan mencatat hasil dengan `delivery_type=recovery`. Penerima yang sudah `sent` untuk recovery dilewati; recovery yang terputus (`in_progress`) dilanjutkan. Advisory lock PostgreSQL session-level (`pg_try_advisory_lock`) mencegah Public Bot dan Admin Bot menjalankan recovery bersamaan.
6. Laporan initial tidak ditimpa; laporan recovery memakai hitungan kumulatif. Tidak ada scheduler berkala dan tidak ada environment variable tambahan. Pengiriman mengikuti semantik Telegram at-least-once: crash setelah Telegram menerima pesan tetapi sebelum status tersimpan dapat menyebabkan pengiriman ulang saat resume.

## Error Handling dan Logging

- Exception domain di `app/core/exceptions.py` diterjemahkan menjadi pesan pengguna yang aman.
- Handler error global menangkap error tak terduga, mencatat detail tanpa membocorkan token/kredensial/evidence ke pengguna, dan mengirim pesan umum.
- Logging terstruktur JSON melalui `app/core/logging.py`.
- Isi/foto Campus Outfit, `storage_key`, `file_id` evidence, dan data sensitif lain tidak dicatat ke log.

## Batasan Arsitektur Saat Ini

- Chat anonim/relay belum diimplementasikan; username wajib dimiliki dan match aktif membuka username terbaru beserta tautan Telegram secara otomatis.
- FSM memakai `MemoryStorage`; restart proses menghapus state percakapan yang belum selesai, tetapi keputusan admin dan data bisnis tetap tersimpan di PostgreSQL.
- Dua proses bot (Public Bot dan Admin Bot) berbagi PostgreSQL dan private evidence storage. Notifikasi hasil dari Admin Bot dikirim melalui token Public Bot; kegagalan notifikasi tidak membatalkan keputusan yang sudah committed. Notifikasi pengajuan baru ke admin dikirim proses Public Bot melalui token Admin Bot jika `ADMIN_BOT_TOKEN` tersedia; admin harus sudah memulai chat pribadi dengan Admin Bot untuk dapat menerimanya, dan kegagalan pengiriman tidak memengaruhi pengajuan. Sesi login Admin Bot disimpan di memori proses dan hilang saat restart sehingga admin perlu login ulang; tombol `Logout` (alias lama `Logout Admin`) mengakhiri sesi admin yang menekannya tanpa memengaruhi admin lain.
- Pengumuman shutdown/pemulihan dikirim melalui Telegram Bot API yang bersifat at-least-once; status per penerima dan resume meminimalkan pengiriman ganda, tetapi crash tepat setelah pengiriman sebelum commit status dapat menyebabkan penerima menerima pesan yang sama lagi. Fitur tidak menjamin exactly-once dan tidak mematikan server secara otomatis.
