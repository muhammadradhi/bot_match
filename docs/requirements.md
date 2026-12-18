# Requirement TelMatch (MVP)

## Functional Requirements

### Autentikasi

- Pengguna diidentifikasi melalui akun Telegram.
- Pengguna baru mendaftar dengan email institusional yang domainnya ada di allowlist.
- Sistem mengirim OTP enam digit melalui adapter email; hanya hash aman yang disimpan.
- OTP berlaku lima menit (dapat dikonfigurasi), memiliki batas percobaan, cooldown kirim ulang, batas permintaan per jam, dan tidak dapat dipakai ulang.
- Email yang sudah terdaftar ditolak untuk akun lain; pengguna lama dikenali dari `telegram_id`.
- Verifikasi email OTP hanya diwajibkan saat registrasi pertama. Setelah berhasil, status `email_verified` disimpan permanen selama akun ada sehingga `/start`, sesi baru, atau fitur lain tidak meminta OTP lagi.
- Pengguna terverifikasi tidak dapat memicu pengiriman OTP baru melalui handler maupun callback.
- Penghapusan akun menghapus status verifikasi dan seluruh data terkait. Jika `telegram_id` yang sama mendaftar kembali setelah penghapusan, verifikasi OTP dimulai dari awal.
- Kegagalan pengiriman email dilaporkan jujur dan tidak menandai akun terverifikasi.

### Profil

- Pengguna dengan akun terverifikasi melengkapi tepat tujuh field: Foto, Gender (`M`/`F`), Nama, Angkatan, Fakultas, Deskripsi, Preferensi (`dating`, `just_friend`, `study_buddy`).
- Wizard mendukung kembali ke langkah sebelumnya dan preview sebelum konfirmasi.
- Pengguna dapat mengubah semua field tersebut dan mengganti foto.
- Mengedit profil tidak membuat akun baru.
- Pengguna dapat menonaktifkan/mengaktifkan visibilitas discovery tanpa menghapus profil.

### Discovery

- Discovery menampilkan satu profil kandidat per tampilan.
- Kandidat harus terverifikasi, profil lengkap, akun aktif, discovery aktif, tidak diblokir/diblokir oleh viewer, belum di-like/di-pass oleh viewer, dan memiliki preferensi yang sama.
- Profil yang ditampilkan berisi field profil yang relevan tanpa membocorkan email, Telegram ID, atau username.
- Pengguna dapat Like atau Pass. Pass mencegah profil muncul kembali pada discovery normal. Like hanya diterima untuk pengguna dengan preferensi yang sama sehingga callback yang dimanipulasi tidak dapat mencampur mode discovery.
- Callback berulang ditangani secara idempoten dan tidak mempercayai callback data sebagai sumber kebenaran.
- Pengguna yang menonaktifkan discovery tidak muncul di discovery pengguna lain dan tidak menerima like baru, tetapi tetap dapat melihat kandidat dan mengirim like.

### Matching

- Mutual like membuat satu match unik.
- Pembuatan match aman terhadap transaksi dan like bersamaan, serta tidak menimbulkan match atau notifikasi ganda.
- Kedua pengguna mendapat notifikasi match; kegagalan notifikasi tidak membatalkan match.
- Pengguna dapat melihat daftar match, detail match, dan unmatch.
- Unmatch menandai match `unmatched`; like yang sudah ada tidak dihapus sehingga pasangan tidak otomatis muncul kembali dan like ulang tidak membuat notifikasi baru.

### Keamanan dan Moderasi

- Pengguna dapat memblokir pengguna lain; blokir mencegah discovery, like, pass, dan match baru serta meng-unmatch match aktif.
- Pengguna dapat melaporkan pengguna lain dengan kategori terkontrol dan penjelasan opsional.
- Admin dapat melihat statistik dasar, meninjau laporan terbuka, melakukan suspend, ban, menolak laporan, dan restore akun.
- Semua aksi moderasi diotorisasi di sisi service dan dicatat.
- Pengguna dapat menghapus akun secara permanen melalui Pengaturan dengan konfirmasi.

## Non-Functional Requirements

- Keamanan: rahasia hanya dari environment, OTP di-hash, input divalidasi, output di-escape, rate limit pada aksi rawan penyalahgunaan.
- Privasi: tidak meminta dokumen identitas sensitif (KTM/KTP/NIM/kredensial SSO); data kontak tidak dibagikan saat match.
- Keandalan: transaksi database untuk matching, error yang diharapkan ditangani eksplisit, error tak terduga dicatat tanpa membocorkan detail internal ke pengguna.
- Maintainability: modular monolith, pemisahan handler/service/repository, type hints, dokumentasi sinkron.
- Biaya operasional: dirancang agar dapat berjalan di VM free-tier dengan Docker Compose dan PostgreSQL; ketersediaan free-tier tertentu tidak dijamin oleh kode.
- Kompatibilitas Telegram: pengalaman mobile-friendly melalui inline keyboard dan pesan singkat; long polling tanpa webhook publik.

## Perjalanan Pengguna

1. Pengguna baru membuka bot, mengirim `/start`, dan memasukkan email institusional.
2. Pengguna menerima OTP dan memverifikasi email.
3. Pengguna mengisi wizard tujuh field, melihat preview, lalu konfirmasi.
4. Pengguna membuka Cari Profil, melihat kandidat, lalu Like atau Pass.
5. Jika terjadi mutual like, kedua pengguna menerima notifikasi match dan dapat melihat detail match.
6. Pengguna dapat unmatch, block, report, mengubah profil, mengubah preferensi, mengatur visibilitas, atau menghapus akun.
7. Admin meninjau laporan dan mengambil tindakan suspend/ban/restore.

## Batas MVP

Termasuk: bot Telegram, verifikasi email OTP, profil tujuh field, discovery, like/pass, matching, notifikasi, match list, unmatch, block, report, moderasi admin dasar, pengaturan visibilitas, penghapusan akun, deployment Docker, backup/restore.

Tidak termasuk: web/app mobile terpisah, pembayaran, AI matching/chatbot, verifikasi KTM/SSO, relay chat anonim, analytics lanjutan, microservices, Kubernetes, atau perluasan field profil tanpa persetujuan pemilik produk.

## Keputusan Produk yang Belum Ditentukan

- Aturan kompatibilitas gender dalam discovery belum ditetapkan; implementasi saat ini tidak memfilter gender.
- Berbagi kontak dan chat anonim belum diaktifkan.
- Perubahan kebijakan retensi data atau field profil memerlukan persetujuan eksplisit pemilik produk.
