# Kebijakan Privasi TelMatch

Dokumen ini menjelaskan bagaimana TelMatch menangani data pada implementasi Phase 1 (Public Bot) dan Phase 2 (Admin Bot `@TMADMN_bot`). Ini adalah dokumentasi teknis internal, bukan pengganti nasihat hukum.

## Data yang Dikumpulkan

### Data akun/autentikasi

- Telegram ID (untuk mengenali akun dan mengirim pesan bot).
- Username Telegram (dinormalisasi lower-case) yang wajib dimiliki untuk memakai fitur utama. Nilai terbaru dipakai untuk menampilkan username dan membentuk tautan chat kepada kedua pihak saat match aktif, serta untuk notifikasi match.
- Status akun (`active`, `suspended`, `banned`), visibilitas discovery, waktu pembuatan/pembaruan.
- Kolom legacy `email` dan `email_verified` dapat masih ada pada akun lama, tetapi registrasi baru tidak mengumpulkan email dan fitur baru tidak memakai kolom tersebut.

### Data verifikasi Campus Outfit

- Persetujuan eksplisit (`consent_at`).
- Metadata pengajuan: status (`PENDING_REVIEW`, `APPROVED`, `REJECTED`), waktu pengajuan, waktu keputusan, admin peninjau, dan alasan penolakan singkat.
- Foto Campus Outfit yang dikirim pengguna disimpan sementara di private filesystem selama pengajuan menunggu review, dengan nama file acak dan permission ketat. Database hanya menyimpan referensi opaque (`storage_key`), bukan isi foto atau `file_id` Telegram.
- Notifikasi pengajuan baru ke admin dikirim melalui chat pribadi Admin Bot dan memuat ID pengajuan, Telegram ID pengguna, waktu pengajuan, serta tombol untuk membuka detail/antrean. Notifikasi tidak memuat isi foto, `storage_key`, atau `file_id`.
- Isi dan `file_id` foto tidak dicatat ke log. `storage_key` hanya dicatat bila penghapusan file gagal, agar operator dapat melakukan cleanup.

### Data profil yang ditampilkan

Tepat tujuh field: foto (referensi `file_id` Telegram), gender (`M`/`F`), nama tampilan, tahun angkatan, fakultas, deskripsi singkat (opsional), dan preferensi (`Dating`, `Just Friend`, `Study Buddy`).

### Data filter dan interaksi

- Filter pencarian tersimpan: fakultas, angkatan, gender, preferensi.
- Like (termasuk catatan pengantar Love + Note maksimal 200 karakter), status like masuk yang masih pending, dan pass. Memilih `Ngga dulu` pada notifikasi like tidak membuat Pass atau Match dan tidak menghapus like.
- Match (pasangan pengguna, status, waktu). Username terbaru dan tautan chat ditampilkan hanya saat match aktif.
- Blokir.
- Laporan (pelapor, terlapor, kategori, penjelasan opsional, status review, waktu).

### Data audit admin

- `admin_audit_logs` mencatat Telegram ID admin pelaku, jenis aksi, jenis/ID target, metadata status yang diperlukan untuk akuntabilitas moderasi (misalnya status akun sebelum/sesudah dan status penghapusan evidence), serta waktu aksi.
- Audit tidak menyimpan token bot, isi foto, `file_id` Telegram evidence, atau password. Audit keputusan Campus Outfit dapat merujuk `user_id`/Telegram ID target melalui metadata dan ID target; riwayat audit tidak ikut terhapus otomatis saat akun pengguna dihapus agar akuntabilitas moderasi tetap dapat ditelusuri.
- Autentikasi Admin Bot hanya menyimpan hash password Argon2id di environment (`ADMIN_BOT_PASSWORD_HASH`). Password plaintext yang diketik admin sebagai pesan login diproses sementara, tidak disimpan ke database/log, dan pesan password dihapus otomatis setelah diverifikasi. Sesi login hanya disimpan di memori proses Admin Bot dan hilang saat restart.

## Tujuan Penggunaan Data

- Membantu admin memeriksa pengajuan Campus Outfit yang dikirim secara sukarela dengan persetujuan eksplisit melalui Admin Bot `@TMADMN_bot`, termasuk memberi tahu admin bahwa ada pengajuan baru yang perlu ditinjau.
- Menyimpan serta menampilkan profil untuk discovery dan matching.
- Mencocokkan filter pencarian dengan kandidat yang sesuai.
- Memberi tahu penerima adanya like masuk tanpa membocorkan identitas pengirim, lalu menampilkan profil pengirim hanya setelah penerima memilih untuk melihat.
- Menghubungkan pengguna yang saling menyukai dan mengirim notifikasi match.
- Menampilkan username terbaru dan tautan chat Telegram kepada kedua pihak saat match aktif.
- Menegakkan blokir, memproses laporan, dan menjalankan moderasi keamanan.
- Mencegah penyalahgunaan melalui rate limit dan pencatatan operasional.

## Data yang Tidak Dikumpulkan

TelMatch tidak meminta KTM, KTP, NIM, password SSO, kredensial portal akademik, atau screenshot dokumen identitas. Tidak ada field profil tambahan seperti tanggal lahir, usia, status hubungan, nomor telepon, akun media sosial, atau lokasi.

## Visibilitas Data

- Profil yang ditampilkan di discovery hanya memuat tujuh field profil.
- Email, Telegram ID, dan username Telegram tidak ditampilkan saat discovery.
- Notifikasi like masuk bersifat netral dan tidak memuat nama, foto, atau username pengirim. Profil pengirim baru ditampilkan setelah penerima memilih `Mau lihat` atau membuka menu Likes You.
- Username Telegram dan tautan chat hanya terlihat oleh pasangan match aktif dan selalu memakai nilai terbaru; Unmatch atau Block menyembunyikannya. Catatan Love + Note hanya terlihat oleh penerima setelah match aktif.
- Pada laporan dan manajemen pengguna, admin melihat Telegram ID pengguna untuk keperluan moderasi melalui Admin Bot `@TMADMN_bot` yang hanya melayani chat pribadi `ADMIN_TELEGRAM_IDS` setelah login password.
- Foto Campus Outfit tidak ditampilkan ke pengguna lain dan hanya diakses melalui jalur review admin di Admin Bot; bot mengirim foto dari private storage ke chat pribadi admin, bukan URL publik. Notifikasi pengajuan baru ke admin hanya memuat ID pengajuan, Telegram ID, waktu, dan tombol tinjau/antrean, tanpa foto atau `file_id`.

## Verifikasi dan Keterbatasan

Verifikasi Campus Outfit dilakukan manual oleh admin berdasarkan foto yang memenuhi persyaratan (seragam merah atau putih Telkom University, pose peace ✌️, tulisan "Telkom University" terlihat; wajah boleh terlihat atau ditutup). Sistem tidak melakukan face recognition, analisis biometrik, atau validasi otomatis pose, seragam, atau tulisan.

Verifikasi ini bukan bukti definitif status mahasiswa aktif dan bukan integrasi SSO atau portal akademik. Pengguna tidak boleh menganggap verifikasi sebagai jaminan identitas hukum atau status akademik yang lebih kuat dari peninjauan manual tersebut.

Pengajuan foto Campus Outfit berarti memproses foto pribadi. Pengguna memberikan persetujuan eksplisit sebelum mengirim; jika tidak setuju, pengguna tidak dapat memakai fitur utama TelMatch.

## Retensi dan Penghapusan

- Data akun, profil, filter, like (termasuk catatan), pass, match, block, dan laporan disimpan selama akun aktif dan diperlukan untuk operasional layanan.
- Evidence foto Campus Outfit dihapus setelah keputusan admin (`APPROVED`/`REJECTED`) berhasil di-commit, saat pengajuan melewati `CAMPUS_OUTFIT_PENDING_TTL_HOURS` (default 72 jam), atau saat akun dihapus. Jika penghapusan file gagal, referensi dipertahankan agar pembersihan dapat dicoba ulang.
- Penghapusan dari infrastruktur Telegram tidak dijanjikan: Telegram menyimpan riwayat chat di luar kendali aplikasi.
- Pengguna dapat menghapus akun secara permanen melalui menu Pengaturan. Penghapusan menghapus baris pengguna dan, melalui cascade database, profil, verifikasi Campus Outfit, filter, like, pass, match, block, dan laporan terkait. Evidence dihapus dari private storage. Setelah penghapusan berhasil, bot menawarkan pilihan `Buat Akun Baru` dan `Nanti Saja`; `Nanti Saja` tidak membuat akun, sedangkan `Buat Akun Baru` atau `/start` kapan saja dimulai sebagai akun baru. Jika Telegram ID yang sama mendaftar kembali, pengguna harus mengajukan verifikasi Campus Outfit dan mengisi profil dari awal tanpa mewarisi data akun yang sudah dihapus.
- Laporan yang melibatkan pengguna yang dihapus ikut terhapus sesuai skema saat ini.
- `admin_audit_logs` disimpan untuk akuntabilitas moderasi dan dapat merujuk ID pengguna yang sudah dihapus; catatan ini tidak memuat isi evidence atau kredensial.
- Backup database tidak mencakup evidence di volume private. Backup database tetap dapat memuat data pribadi akun; simpan backup terenkripsi/terlindungi dan terapkan retensi berkala.

## Keamanan

- Rahasia (token bot, password database, hash password admin, kredensial deployment) hanya berasal dari environment dan tidak boleh di-commit. Password Admin Bot tidak boleh disimpan sebagai plaintext; hanya hash Argon2id yang diizinkan.
- Evidence Campus Outfit disimpan di private filesystem yang tidak dapat diakses publik, dengan permission `0700`/`0600` dan validasi key.
- Log production tidak boleh memuat isi foto, `file_id` evidence, atau kredensial. `storage_key` hanya dicatat pada kegagalan cleanup.
- Akses review Campus Outfit dan operasi admin dibatasi pada service administrasi yang memeriksa otorisasi admin; Admin Bot juga menolak chat non-pribadi, Telegram ID non-admin, dan sesi yang belum login di middleware.
- Admin Bot mewajibkan password Argon2id dengan sesi berbatas waktu dan lockout percobaan gagal; pesan password dihapus otomatis setelah verifikasi dan tidak dicatat ke log. Public Bot tidak memiliki akses fitur admin.
- Admin Bot memakai `ADMIN_BOT_TOKEN` untuk polling dan token Public Bot (`BOT_TOKEN`) untuk mengirim notifikasi hasil kepada pengguna. Proses Public Bot juga dapat memakai `ADMIN_BOT_TOKEN` untuk mengirim notifikasi pengajuan baru ke admin tanpa melakukan polling; kegagalan notifikasi tidak membatalkan pengajuan, keputusan, atau aksi lain yang sudah tersimpan.

## Perubahan Kebijakan

Perubahan cara pengumpulan data, visibilitas, retensi, atau penghapusan memerlukan persetujuan pemilik produk dan pembaruan dokumen ini sebelum diimplementasikan.
