# Kebijakan Privasi TelMatch

Dokumen ini menjelaskan bagaimana TelMatch menangani data pada implementasi MVP saat ini. Ini adalah dokumentasi teknis internal, bukan pengganti nasihat hukum.

## Data yang Dikumpulkan

### Data akun/autentikasi

- Telegram ID (untuk mengenali akun dan mengirim pesan bot).
- Alamat email institusional dan status verifikasinya.
- Hash OTP verifikasi email beserta metadata (waktu berlaku, jumlah percobaan, waktu konsumsi). OTP plaintext tidak disimpan.
- Status akun (`active`, `suspended`, `banned`), waktu pembuatan/pembaruan, dan preferensi visibilitas discovery.

### Data profil yang ditampilkan

Tepat tujuh field: foto (referensi `file_id` Telegram), gender (`M`/`F`), nama tampilan, tahun angkatan, fakultas, deskripsi singkat, dan preferensi (`Dating`, `Just Friend`, `Study Buddy`).

### Data interaksi

- Like dan pass.
- Match (pasangan pengguna, status, waktu).
- Blokir.
- Laporan (pelapor, terlapor, kategori, penjelasan opsional, status review, waktu).

## Tujuan Penggunaan Data

- Mengautentikasi dan memverifikasi akses email institusional.
- Menyimpan serta menampilkan profil untuk discovery dan matching.
- Menghubungkan pengguna yang saling menyukai dan mengirim notifikasi match.
- Menegakkan blokir, memproses laporan, dan menjalankan moderasi keamanan.
- Mencegah penyalahgunaan melalui rate limit dan pencatatan operasional.

## Data yang Tidak Dikumpulkan

TelMatch tidak meminta KTM, KTP, NIM, password SSO, kredensial portal akademik, atau screenshot dokumen identitas. Tidak ada field profil tambahan seperti tanggal lahir, usia, status hubungan, nomor telepon, akun media sosial, atau lokasi.

## Visibilitas Data

- Profil yang ditampilkan di discovery hanya memuat tujuh field profil.
- Email institusional, Telegram ID, dan username Telegram tidak pernah ditampilkan kepada pengguna lain.
- Saat match, kontak pribadi tidak dibagikan otomatis; berbagi kontak dan chat anonim belum diaktifkan.
- Admin melihat Telegram ID terlapor pada laporan untuk keperluan moderasi.
- Email dikirim melalui penyedia SMTP yang dikonfigurasi operator; penyedia tersebut menerima alamat email dan kode OTP untuk pengiriman. Pada development, backend console mencetak OTP ke log lokal dan tidak boleh digunakan untuk production.

## Verifikasi dan Keterbatasan

Verifikasi OTP membuktikan kemampuan mengakses kotak masuk email pada domain yang diizinkan. Ini tidak membuktikan status mahasiswa aktif atau kepemilikan identitas hukum. Pengguna tidak boleh menganggap verifikasi sebagai jaminan yang lebih kuat dari itu.

## Retensi dan Penghapusan

- Data disimpan selama akun aktif dan diperlukan untuk operasional layanan.
- Pengguna dapat menghapus akun secara permanen melalui menu Pengaturan. Penghapusan menghapus baris pengguna beserta status verifikasi emailnya dan, melalui cascade database, profil, verifikasi email, like, pass, match, blokir, dan laporan yang terkait dengan pengguna tersebut. Jika Telegram ID yang sama mendaftar kembali, pengguna harus memverifikasi email OTP dari awal.
- Laporan yang melibatkan pengguna yang dihapus ikut terhapus sesuai skema saat ini; tidak ada penyimpanan data pribadi tanpa batas waktu.
- Backup database mengikuti kebijakan retensi backup yang ditetapkan operator. Backup harus dilindungi dan dihapus secara berkala sesuai kebijakan operator.

## Keamanan

- Rahasia (token bot, kredensial SMTP, password database, `SECRET_KEY`) hanya berasal dari environment dan tidak boleh di-commit.
- OTP disimpan sebagai hash HMAC-SHA256; percobaan verifikasi dibatasi; OTP kedaluwarsa dan tidak dapat digunakan ulang.
- Log production tidak boleh memuat OTP plaintext atau kredensial.

## Perubahan Kebijakan

Perubahan cara pengumpulan data, visibilitas, retensi, atau penghapusan memerlukan persetujuan pemilik produk dan pembaruan dokumen ini sebelum diimplementasikan.
