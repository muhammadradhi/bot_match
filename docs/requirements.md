# Requirement TelMatch (Phase 1 Public Bot + Phase 2 Admin Bot)

## Functional Requirements

### Registrasi dan Verifikasi Campus Outfit

- Pengguna diidentifikasi melalui akun Telegram (`telegram_id` unik). Tidak ada registrasi email atau OTP.
- Username Telegram dinormalisasi dan disinkronkan setiap update masuk. Username wajib dimiliki sebelum pengguna dapat melengkapi profil, membuka discovery, mengirim like, atau memakai Likes You; tanpa username bot menampilkan penjelasan dan tombol `Cek Username Lagi`.
- Username tidak pernah ditampilkan saat discovery. Saat match aktif, username terbaru kedua pihak otomatis ditampilkan dan tautan chat dibentuk dari nilai terbaru, bukan salinan lama yang tersimpan.
- Pengguna baru mengajukan verifikasi manual: bot menjelaskan tujuan, persyaratan, akses, penyimpanan, dan penghapusan foto, meminta persetujuan eksplisit, lalu menerima satu foto Campus Outfit melalui Telegram.
- Syarat foto Campus Outfit: seragam Telkom University merah atau putih, pose peace ✌️, tulisan "Telkom University" pada seragam terlihat, wajah boleh terlihat atau ditutup.
- Foto divalidasi formatnya (ukuran maksimum `CAMPUS_OUTFIT_MAX_PHOTO_BYTES`, magic bytes JPG/PNG/WEBP, file Telegram dapat diunduh) dan disimpan sementara di private filesystem. Database hanya menyimpan metadata review dan `storage_key` opaque, bukan `file_id` atau isi foto.
- Tidak ada face recognition, deteksi biometrik, atau validasi otomatis pose/seragam/tulisan. Pemeriksaan persyaratan dilakukan manual oleh admin.
- Status pengajuan: `PENDING_REVIEW`, `APPROVED`, `REJECTED`. Hanya `APPROVED` yang boleh membuat profil, memakai discovery, atau fitur utama lain; aturan ditegakkan di service.
- Pengajuan menunggu yang lebih lama dari `CAMPUS_OUTFIT_PENDING_TTL_HOURS` ditolak dan evidence dihapus secara event-driven (startup bot, cek status, pengajuan baru, pembukaan daftar review admin), tanpa scheduler berkala.
- Urutan keputusan: keputusan dicatat dan di-commit dengan row lock, setelah commit evidence dihapus, lalu `storage_key` dikosongkan dalam transaksi kedua. Jika penghapusan gagal, `storage_key` dipertahankan agar cleanup retry dapat menghapusnya.
- Pengguna dapat mengecek status (`/status` atau tombol Cek Status). Penolakan menampilkan alasan dan tombol Ajukan Ulang; pengajuan ulang membuat record baru tanpa membuat akun baru.
- Keputusan admin tersedia melalui Admin Bot `@TMADMN_bot` setelah login password Argon2id: antrean `PENDING_REVIEW`, detail dengan foto evidence, approve/reject beralasan, dan notifikasi hasil ke pengguna melalui token Public Bot. Admin Bot hanya melayani chat pribadi `ADMIN_TELEGRAM_IDS`; service tetap memvalidasi otorisasi. Keputusan memakai `AdministrationService`/`VerificationService` dengan urutan commit-before-delete evidence yang sama.
- Setelah pengajuan baru berhasil di-commit, proses Public Bot memberi tahu admin melalui token Admin Bot bila `ADMIN_BOT_TOKEN` tersedia. Notifikasi berisi ID pengajuan, Telegram ID, waktu pengajuan, serta tombol membuka detail/antrean, tanpa foto, `storage_key`, atau `file_id`. Notifikasi hanya menjangkau admin yang sudah memulai chat pribadi dengan Admin Bot; kegagalan pengiriman ke satu admin tidak memengaruhi pengajuan atau admin lain.
- Akun lama (termasuk yang pernah memiliki KTM `APPROVED` atau `email_verified=true`) wajib menjalani Campus Outfit Verification baru. Tidak ada backfill approval.

### Profil

- Pengguna dengan akun `APPROVED` melengkapi tepat tujuh field: Foto, Gender (`M`/`F`), Nama, Angkatan, Fakultas, Deskripsi (opsional), Preferensi (`dating`, `just_friend`, `study_buddy`).
- Deskripsi dapat dilewati saat wizard, tidak ditampilkan bila kosong, dapat dihapus/diubah melalui edit, dan tidak menghalangi completion/discovery.
- Wizard memakai ReplyKeyboard untuk pilihan nilai dan mendukung kembali ke langkah sebelumnya serta preview sebelum konfirmasi.
- Pengguna dapat mengubah semua field tersebut dan mengganti foto melalui alur edit. Mengedit profil tidak membuat akun baru.
- Pengguna dapat menonaktifkan/mengaktifkan visibilitas discovery tanpa menghapus profil; match yang sudah ada tetap tersimpan.

### Filter Pencarian dan Discovery

- Pengguna dapat mengatur filter partner tersimpan per pengguna: Fakultas, Angkatan, Gender, dan Preferensi. Setiap kategori mendukung multi-select; pilihan kosong berarti semua.
- Default tanpa baris filter: semua fakultas, semua angkatan, semua gender, dan preferensi sama dengan profil viewer.
- Discovery menampilkan satu profil kandidat per tampilan dengan field profil yang relevan tanpa membocorkan email, Telegram ID, atau username.
- Kandidat harus terverifikasi `APPROVED`, profil lengkap, akun aktif, discovery aktif, tidak diblokir/diblokir oleh viewer, belum di-like/di-pass oleh viewer (like historis dari match yang sudah di-Unmatch tidak menghalangi discovery kembali), dan cocok dengan filter efektif viewer. Filter preferensi tetap berlaku untuk rekomendasi discovery dan Love dari discovery, tetapi tidak menghalangi Love Back eksplisit melalui Likes You.
- Pengguna memiliki tepat tiga aksi utama discovery: `💗 Love` (like), `👎 Pass`, dan `💌 Love + Note` (like dengan catatan pengantar singkat maksimal 200 karakter). Block dan Report tetap tersedia sebagai aksi keselamatan. Pass mencegah profil muncul kembali pada discovery normal. Callback berulang ditangani idempoten dan data callback tidak dipercaya sebagai sumber kebenaran.
- Love + Note menampilkan pratinjau sebelum dikirim dan mendukung edit, konfirmasi, serta batal. Catatan tersimpan pada like dan ditampilkan kepada penerima sebagai catatan masuk saat match aktif.
- Pengguna yang menonaktifkan discovery tidak muncul di discovery pengguna lain dan tidak menerima like baru, tetapi tetap dapat melihat kandidat dan mengirim like.

### Matching dan Berbagi Kontak

- Mutual like membuat satu match unik dalam transaksi yang aman terhadap like bersamaan; tidak menimbulkan match atau notifikasi ganda.
- Kedua pengguna menerima notifikasi match; kegagalan notifikasi tidak membatalkan match yang sudah tersimpan.
- Pengguna dapat melihat daftar match, detail match, catatan masuk, dan melakukan unmatch dengan konfirmasi.
- Saat match aktif, username Telegram kedua pihak otomatis ditampilkan; tautan `https://t.me/<username>` dibentuk bila pengguna lawan memiliki username. Tidak ada alur consent kontak terpisah.
- Unmatch menandai match `unmatched` dan tidak menghapus like yang sudah ada. Unmatch/block menyembunyikan username, tautan chat, dan catatan. Setelah Unmatch, kedua pengguna dapat ditemukan kembali di discovery dan dapat mengirim Love lagi; match aktif baru terbentuk setelah kedua pihak mengirim like baru. Unmatch tidak membuat Pass atau Block.

### Likes You (Like Masuk)

- Setiap like baru yang dikirim melalui discovery memicu notifikasi ke penerima tanpa membocorkan identitas pengirim: teks netral dengan tombol `💗 Mau lihat` dan `🙈 Ngga dulu`.
- Like baru hanya dinotifikasi sekali; like duplikat, callback berulang, atau like yang sudah menjadi match tidak memicu notifikasi ganda.
- `🙈 Ngga dulu` tidak membuat Pass, tidak membuat Match, dan tidak menghapus like. Like tetap pending dan penerima dapat membuka profil serta memilih `💗 Love` kapan saja kemudian.
- Menu Likes You menampilkan antrean like masuk yang masih pending dengan urutan FIFO (waktu like terlama lebih dulu), pagination, dan hanya like yang masih valid.
- Like masuk disembunyikan bila pengirim tidak aktif/tidak approved/tanpa username, sudah di-Pass penerima, sudah saling like, sudah match (termasuk match yang kemudian di-Unmatch), atau ada blokir dua arah.
- Membuka profil like masuk menampilkan profil aman tanpa username pengirim. `💗 Love` adalah penerimaan eksplisit atas like masuk: like balik membuat mutual match meskipun preferensi relasi kedua pengguna berbeda, tanpa mengubah preferensi profil; self-like, blokir, kelayakan akun, dan pencegahan match ganda tetap berlaku. `👎 Pass` membuat Pass dan menghapus like tersebut dari antrean.
- Callback like masuk divalidasi ulang terhadap kepemilikan dan status pending; callback basi dijawab aman tanpa aksi ganda.

### Keamanan dan Moderasi

- Pengguna dapat memblokir pengguna lain dengan konfirmasi terpisah dari Unmatch; block mencegah discovery, like, pass, dan match baru, serta meng-unmatch match aktif.
- Pengguna dapat melihat Daftar Blokir berhalaman, membuka detail profil yang aman, dan melakukan Unblock dengan konfirmasi. Unblock hanya menghapus blokir milik aktor, tidak mengubah blokir pihak lain, dan tidak mengembalikan match, kontak, atau catatan lama; pengguna yang di-unblock dapat ditemukan kembali sesuai aturan discovery.
- Pengguna dapat melaporkan pengguna lain dengan kategori terkontrol dan penjelasan opsional.
- Public Bot tidak memiliki perintah atau callback admin; fitur admin hanya ada di Admin Bot.
- Admin Bot `@TMADMN_bot` mewajibkan login password Argon2id (`ADMIN_BOT_PASSWORD_HASH`) dengan sesi berbatas waktu, lockout percobaan gagal, dan hanya melayani chat pribadi `ADMIN_TELEGRAM_IDS`. Fitur: dashboard, antrean review Campus Outfit dengan foto, notifikasi pengajuan baru ke admin (ID pengajuan, Telegram ID, waktu, tanpa foto/`file_id`), manajemen laporan (filter status, detail, suspend/ban/tolak), manajemen pengguna (cari Telegram ID/nama, detail, suspend/ban/restore), aktivitas audit, dan tombol ReplyKeyboard `Logout` (alias lama `Logout Admin`) pada menu untuk mengakhiri sesi admin saat ini tanpa memengaruhi admin lain.
- Semua aksi moderasi diotorisasi di service dan dicatat di `admin_audit_logs`; kegagalan notifikasi Telegram tidak membatalkan keputusan yang sudah committed.
- Pengguna dapat menghapus akun permanen melalui Pengaturan dengan konfirmasi; evidence Campus Outfit, profil, verifikasi, filter, like, pass, match, block, dan report terkait dihapus. Setelah penghapusan berhasil, bot menawarkan `Buat Akun Baru` dan `Nanti Saja`. `Nanti Saja` tidak membuat akun dan menghapus keyboard; `Buat Akun Baru` atau `/start` kapan saja membuat akun baru yang wajib mengulang verifikasi Campus Outfit dan wizard profil dari awal tanpa mewarisi data akun lama.

### Pengumuman Shutdown dan Pemulihan Otomatis

- Admin Bot menyediakan menu ReplyKeyboard `Pengumuman Shutdown` hanya untuk admin terautentikasi. Admin memilih `Maintenance` atau `Offline Mode`, melihat pratinjau pesan, lalu mengonfirmasi `Ya, Kirim Pengumuman` atau `Batal`. Pilihan tidak dikenal ditolak; `Batal` tidak membuat atau mengirim pengumuman.
- Pengumuman awal dikirim ke seluruh pengguna terdaftar berdasarkan `users.telegram_id` unik dan terurut melalui token Public Bot, tanpa duplikasi penerima dan tanpa mengirim ke ID bot sendiri. Status setiap penerima (`sent`/`failed`, alasan error, waktu kirim) disimpan per pengumuman dan jenis pengiriman (`initial`/`recovery`). Kegagalan satu penerima tidak menghentikan pengiriman ke penerima lain.
- Setelah pengiriman awal selesai, Admin Bot menampilkan laporan total target, berhasil, dan gagal. Fitur tidak menghentikan server secara otomatis; operator menghentikan layanan secara manual setelah laporan. Tidak ada perubahan status akun atau data pengguna lain akibat pengumuman.
- Setelah pengumuman awal selesai, status pemulihan menjadi `pending`. Pada startup Public Bot atau Admin Bot berikutnya, sebelum polling dimulai, setelah expiry/cleanup Campus Outfit, sistem mengirim pengumuman pemulihan otomatis ke seluruh pengguna terdaftar saat itu dengan teks pemulihan, tanpa scheduler berkala dan tanpa konfigurasi tambahan.
- Recovery menggunakan penguncian baris (`FOR UPDATE SKIP LOCKED`) dan advisory lock PostgreSQL agar Public Bot dan Admin Bot tidak memproses pengumuman yang sama secara bersamaan. Recovery yang terputus (`in_progress`) dilanjutkan saat startup berikutnya; penerima yang sudah `sent` untuk tipe `recovery` dilewati; hitungan laporan recovery bersifat kumulatif; laporan pengumuman awal tidak ditimpa.
- Kegagalan recovery dicatat tanpa menghentikan bot untuk polling. Pengiriman Telegram mengikuti semantik at-least-once: crash setelah Telegram menerima pesan tetapi sebelum status `sent` tersimpan dapat menyebabkan pengiriman ulang saat resume; sistem meminimalkan duplikasi tetapi tidak menjamin exactly-once.

## Non-Functional Requirements

- Keamanan: rahasia hanya dari environment, input divalidasi, output di-escape, evidence Campus Outfit disimpan private dengan permission ketat, callback dan akses service divalidasi, rate limit pada aksi rawan penyalahgunaan.
- Privasi: evidence Campus Outfit tidak masuk database/log dan dihapus setelah keputusan/expiry; username Telegram dan tautan chat hanya tampil saat match aktif; username tidak tampil saat discovery dan Telegram ID tidak tampil ke pengguna lain.
- Keandalan: transaksi database untuk matching dan keputusan verifikasi, keputusan di-commit sebelum file dihapus, error yang diharapkan ditangani eksplisit, error tak terduga dicatat tanpa membocorkan detail internal ke pengguna, delete evidence idempoten, status pengiriman broadcast dipersist per penerima dan recovery lintas proses diamankan advisory lock serta row lock.
- Maintainability: modular monolith, pemisahan handler/service/repository, type hints, dokumentasi sinkron.
- Biaya operasional: dirancang untuk VM free-tier dengan Docker Compose dan PostgreSQL; ketersediaan free-tier tertentu tidak dijamin oleh kode.
- Kompatibilitas Telegram: pengalaman mobile-friendly dengan ReplyKeyboard kontekstual untuk seluruh aksi interaktif dan navigasi (termasuk menu utama 1-7, discovery, Love + Note, Likes You, match/chat, blokir, report, pengaturan, verifikasi, pilihan pasca-penghapusan, pengumuman shutdown, dan seluruh alur Admin Bot). Hanya dua InlineKeyboard yang diizinkan: tombol URL chat pada notifikasi Match berhasil dan prompt chat detail Match (`Buka chat dengan @username` + `Bukan chat dengan @username`); long polling tanpa webhook publik.

## Perjalanan Pengguna

1. Pengguna baru membuka bot, mengirim `/start`, membaca penjelasan Campus Outfit Verification, memberi persetujuan, dan mengirim foto Campus Outfit.
2. Pengguna melihat status `PENDING_REVIEW`; setelah admin menyetujui, `/start` membuka wizard tujuh field.
3. Pengguna mengisi wizard (deskripsi dapat dilewati), melihat preview, lalu konfirmasi.
4. Pengguna mengatur filter pencarian bila perlu, membuka Cari Profil, melihat kandidat, lalu memilih Love, Pass, atau Love + Note (dengan pratinjau/edit/konfirmasi/batal).
5. Penerima like mendapat notifikasi netral dan dapat memilih `💗 Mau lihat` untuk membuka profil, `🙈 Ngga dulu` untuk menunda tanpa Pass/Match, atau membuka menu Likes You kapan saja.
6. Jika terjadi mutual like, kedua pengguna menerima notifikasi match dengan username/chat URL terbaru serta catatan masuk, lalu dapat melihat detail match.
7. Detail match aktif menampilkan username Telegram terbaru dan tautan chat bila tersedia; Unmatch atau Block dengan konfirmasi menyembunyikannya. Unmatch hanya mengakhiri match; Block juga mencegah interaksi baru.
8. Pengguna dapat report, mengelola Daftar Blokir/Unblock, mengubah profil, mengubah filter, mengatur visibilitas, atau menghapus akun.
9. Admin login ke `@TMADMN_bot`, meninjau Campus Outfit, lalu meninjau laporan dan mengambil tindakan suspend/ban/restore serta melihat aktivitas audit.
10. Untuk penghentian terjadwal, admin memilih `Pengumuman Shutdown` (Maintenance/Offline Mode), mengonfirmasi setelah pratinjau, menerima laporan pengiriman, lalu menghentikan layanan secara manual. Saat layanan dinyalakan kembali, pengumuman pemulihan dikirim otomatis sebelum polling.

## Batas Phase 1 + Phase 2

Termasuk: bot Telegram publik tanpa fitur admin dan dengan navigasi ReplyKeyboard bernomor context-aware (menu utama 1-7 serta layar menu utama lain), kewajiban username Telegram dengan gate `Cek Username Lagi`, pilihan `Buat Akun Baru`/`Nanti Saja` setelah penghapusan akun, Admin Bot terpisah `@TMADMN_bot` dengan login password Argon2id, sesi/lockout, autorisasi admin dan chat pribadi, tombol ReplyKeyboard `Logout`, notifikasi pengajuan baru ke admin melalui token Admin Bot, verifikasi Campus Outfit manual dengan private evidence storage dan review UI, profil tujuh field (deskripsi opsional), wizard/edit, filter pencarian tersimpan (fakultas/angkatan/gender/preferensi), discovery dengan Love/Pass/Love + Note, like (termasuk catatan) /pass, Likes You dengan notifikasi like masuk, antrean FIFO, `Mau lihat`/`Ngga dulu`, Love/Pass dari profil like masuk, matching, notifikasi dengan reveal username terbaru otomatis, match list, unmatch, block, report, moderasi admin, audit log admin, pengumuman shutdown maintenance/offline beserta laporan dan pemulihan otomatis, pengaturan visibilitas, penghapusan akun, deployment Docker (Public Bot dan Admin Bot), backup/restore database.

Tidak termasuk: web/app mobile terpisah, pembayaran, AI matching/chatbot, integrasi SSO/portal akademik, verifikasi KTM, OTP email, face recognition/biometrik, relay chat anonim, analytics lanjutan, microservices, Kubernetes, atau perluasan field profil tanpa persetujuan pemilik produk.

## Keputusan Produk yang Belum Ditentukan

- Aturan kompatibilitas gender di luar filter partner yang dipilih pengguna belum ditetapkan; implementasi saat ini memakai filter gender eksplisit pengguna atau semua gender.
- Chat anonim/relay belum diaktifkan; match aktif membuka username/tautan Telegram secara otomatis.
- Password Admin Bot disimpan sebagai hash Argon2id di environment; sesi login disimpan di memori proses Admin Bot dan hilang saat restart.
- Pengumuman shutdown tidak memerlukan konfigurasi tambahan dan tidak mematikan server otomatis. Pengiriman Telegram bersifat at-least-once; duplikasi akibat crash tepat setelah pengiriman sebelum penyimpanan status dapat terjadi saat resume.
- Perubahan kebijakan retensi data, field profil, atau verifikasi memerlukan persetujuan eksplisit pemilik produk.
