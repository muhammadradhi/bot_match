# TelMatch — Manual End-to-End QA Playbook

Dokumen ini untuk pengujian langsung melalui Telegram oleh project owner.
Isi kolom **Actual Result** dan **Status** secara manual (`PASS` / `FAIL` / `BLOCKED`).

**Standar keyboard yang diuji:** semua aksi interaktif Public Bot dan Admin Bot memakai ReplyKeyboard kontekstual. Hanya ada dua pengecualian InlineKeyboard yang diizinkan: tombol URL chat pada notifikasi Match berhasil, dan prompt chat pada detail Match (tombol URL chat + tombol `Bukan chat dengan @username`). Tidak ada InlineKeyboard lain yang boleh muncul.

## 0. Kondisi Environment Saat Ini (hasil pemeriksaan read-only)

- Entry point Public Bot: `.venv/bin/python -m app.main`
- Entry point Admin Bot: `.venv/bin/python -m app.admin_bot.main`
- Virtualenv: `/home/alek/BOT/.venv` (Python 3.14.10, aiogram 3.34.0, SQLAlchemy 2.1.10, Alembic 1.20.1)
- Database aplikasi: PostgreSQL lokal aktif di `127.0.0.1:5432`, koneksi berhasil, revision Alembic `b2c3d4e5f6a7` (head), tabel `user_feedbacks` tersedia untuk fitur Hubungi Admin.
- Docker tidak tersedia di mesin ini; gunakan PostgreSQL lokal (bukan Docker Compose).
- Private storage: `var/private/campus_outfit` ada, permission `0700`, kosong.
- Konfigurasi wajib terdeteksi: `BOT_TOKEN`, `ADMIN_BOT_TOKEN`, `ADMIN_BOT_PASSWORD_HASH`, `ADMIN_TELEGRAM_IDS` (1 admin), `DATABASE_URL`, `FACULTIES` (7), `ACADEMIC_YEARS` (9 tahun).
- Verifikasi otomatis dijalankan pada PostgreSQL sementara terisolasi di `127.0.0.1:55432/telmatch_test`; database aplikasi di `127.0.0.1:5432` tidak disentuh. Untuk menjalankan ulang test, siapkan database test terpisah di port tersebut atau set `TEST_DATABASE_URL`.

## A. Startup

Jalankan dari dua terminal berbeda. Jangan jalankan instance kedua untuk bot yang sama.

| ID | Langkah | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| S-01 | Terminal 1: `cd /home/alek/BOT && .venv/bin/python -m app.main` | Log `bot_starting` muncul; bot aktif polling; tidak ada traceback. | | |
| S-02 | Terminal 2: `cd /home/alek/BOT && .venv/bin/python -m app.admin_bot.main` | Log `admin_bot_starting` muncul; bot admin aktif; tidak ada traceback. | | |
| S-03 | Kirim `/start` ke `@TelMatch_Bot` dari akun Telegram yang belum pernah terdaftar | Bot membalas; tidak ada error internal. | | |
| S-04 | Kirim `/start` ke `@TMADMN_bot` dari akun Telegram admin yang terdaftar di `ADMIN_TELEGRAM_IDS` | Bot meminta login/password atau menampilkan menu admin jika sesi masih aktif. | | |
| S-05 | Cek log kedua terminal | Tidak ada token, password, file_id foto, atau isi evidence yang tercetak di log. | | |
| S-06 | Hentikan masing-masing bot dengan `Ctrl+C` di terminalnya | Muncul log `bot_stopped` / `admin_bot_stopped`; proses berhenti bersih. | | |
| S-07 | Cek tidak ada instance ganda: `pgrep -af "python -m app"` sebelum start ulang | Tidak ada proses lama yang masih berjalan sebelum start baru. | | |

Catatan: jika PostgreSQL lokal belum aktif, cek dengan `pg_isready -h 127.0.0.1 -p 5432` lalu nyalakan service PostgreSQL. Sebelum QA manual, pastikan schema sudah di head dengan `.venv/bin/alembic upgrade head` dan cek `.venv/bin/alembic current`; bot lokal tidak menjalankan migrasi otomatis. Jangan menjalankan migration pada production tanpa backup dan persetujuan.

## B. Fresh Account (Akun A)

Prasyarat: akun Telegram A **punya username** (Settings → Username), belum pernah `/start` ke `@TelMatch_Bot`.

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| F-01 | Kirim `/start` | Muncul penjelasan **Verifikasi Campus Outfit** (syarat foto, tujuan, akses, penyimpanan, penghapusan) dengan tombol `Saya Setuju` / `Batal`. | | |
| F-02 | Tekan `Saya Setuju` | Bot meminta kirim **foto Campus Outfit** sebagai foto biasa; tombol `Batal`. | | |
| F-03 | Kirim teks biasa (bukan foto) | Bot menolak dan meminta kirim foto biasa (bukan dokumen/teks). | | |
| F-04 | Kirim foto seragam merah/putih Telkom University dengan pose peace dan tulisan Telkom University terlihat (wajah boleh terlihat/tertutup) | Bot menerima foto; muncul status **Sedang diperiksa**; admin menerima notifikasi pengajuan baru. | | |
| F-05 | Coba kirim `/status` | Status verifikasi tetap **Sedang diperiksa**; tombol `Cek Status` tersedia. | | |
| F-06 | Di `@TMADMN_bot`, login admin lalu buka **Verifikasi Campus Outfit** | Antrean menampilkan pengajuan baru (ID pengajuan + Telegram ID). | | |
| F-07 | Klik item antrean | Detail menampilkan data pengajuan dan **foto evidence** dapat dilihat; tombol `Setujui` / `Tolak` muncul. | | |
| F-08 | Tekan `Setujui` | Admin melihat konfirmasi; pengajuan hilang dari antrean; Akun A menerima notifikasi disetujui dan diminta melengkapi profil / menerima prompt foto profil. | | |
| F-09 | Kembali ke Akun A, kirim `/start` (jika prompt onboarding tidak otomatis) | Bot memulai wizard profil: **Kirim foto profil kamu**. | | |
| F-10 | Kirim foto profil | Lanjut ke pilihan gender. | | |
| F-11 | Pilih `Laki-laki` atau `Perempuan` | Lanjut ke input nama. | | |
| F-12 | Ketik nama (2–50 karakter) | Nama diterima, lanjut ke pilihan angkatan. | | |
| F-13 | Pilih salah satu angkatan pada tombol | Lanjut ke pilihan fakultas. | | |
| F-14 | Pilih salah satu fakultas | Lanjut ke input deskripsi (opsional). | | |
| F-15 | Ketik deskripsi singkat (≤500 karakter) atau tekan `Lewati` | Lanjut ke pilihan preferensi. | | |
| F-16 | Pilih `Dating` / `Just Friend` / `Study Buddy` | Muncul **Preview Profil** dengan ReplyKeyboard `Simpan Profil`, `Ubah Data`, dan `Batal` (tanpa tombol inline). | | |
| F-17 | Tekan `Ubah Data`, ubah satu field (mis. Nama), kembali ke preview | Perubahan tercermin di preview; alur tidak macet. | | |
| F-18 | Tekan `Simpan Profil` | Bot konfirmasi profil dibuat dan menampilkan **Menu Utama** dengan tombol angka 1–7. | | |
| F-19 | Kirim `/start` lagi | Bot masuk ke **Menu Utama**, bukan mengulang onboarding/verifikasi. | | |

### Skenario Rejection & Resubmission (gunakan akun fresh lain atau akun sebelum approval)

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| R-01 | Kirim `/start`, setuju, kirim foto Campus Outfit | Status **Sedang diperiksa**. | | |
| R-02 | Admin buka detail pengajuan lalu tekan `Tolak` | Admin diminta mengirim alasan penolakan (maks 500 karakter). | | |
| R-03 | Admin kirim alasan penolakan | Pengajuan hilang dari antrean; pengguna menerima notifikasi ditolak beserta alasan. | | |
| R-04 | Pengguna buka `/status` | Status **Ditolak** + alasan tampil; tombol `Ajukan Ulang` tersedia. | | |
| R-05 | Tekan `Ajukan Ulang`, beri consent, kirim foto baru | Pengajuan baru berstatus **Sedang diperiksa**; evidence lama tidak tersisa di storage (hanya 1 file baru). | | |
| R-06 | Admin setujui pengajuan ulang | Pengguna dapat lanjut onboarding profil. | | |

## C. Account Recovery

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| C-01 | Akun terverifikasi dan berprofil: buka `Pengaturan` → `Hapus Akun` → `Ya, Hapus Akun` | Akun dihapus; muncul pesan dengan tombol `Buat Akun Baru` / `Nanti Saja`. | | |
| C-02 | Pilih `Nanti Saja` | Bot menyatakan tidak masuk proses pendaftaran dan menampilkan tombol `Start`. | | |
| C-03 | Tekan tombol `Start` | Bot menjalankan entry flow `/start` (penjelasan Campus Outfit), bukan loop onboarding lama. | | |
| C-04 | Ulangi hapus akun, lalu pilih `Buat Akun Baru` | Akun baru dibuat dari identitas Telegram yang sama; masuk consent Campus Outfit; tidak ada sisa profil lama. | | |
| C-05 | Saat berstatus `PENDING_REVIEW`, kirim `/start` dari akun tersebut | Bot menampilkan status verifikasi, bukan membuat pengajuan baru. | | |
| C-06 | Batal di tengah consent (`Batal`) lalu tekan `Start` beberapa kali | Tidak terjadi loop; flow consent dimulai ulang dengan benar. | | |
| C-07 | Setelah hapus akun, kirim `/start` langsung | Flow dimulai layaknya akun baru; tidak muncul error/user lama. | | |

## D. Public Bot Navigation

Gunakan akun yang sudah approved dan berprofil.

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| N-01 | Tekan tombol `1`–`8` di Menu Utama | Bubble text terkirim; halaman sesuai: 1 Cari Profil, 2 Filter, 3 Profil Saya, 4 Match Saya, 5 Likes You, 6 Daftar Blokir, 7 Pengaturan, 8 Hubungi Admin. | | |
| N-02 | Kirim angka `9` di Menu Utama | Pesan pilihan tidak dikenal; menu utama tetap tersedia. | | |
| N-03 | Dari halaman mana pun, tekan tombol ReplyKeyboard `Menu Utama` | Kembali ke Menu Utama dan tombol angka 1–8 muncul. | | |
| N-04 | Tekan `Cari Profil` | Halaman discovery terbuka (profil kandidat atau pesan belum ada kandidat). | | |
| N-05 | Tekan `Filter Pencarian` | Ringkasan filter dan tombol kategori 1–4, `Reset Filter`, `Mulai Cari`, `Menu Utama` tampil. | | |
| N-06 | Tekan `3. Profil Saya` (atau tombol `Profil Saya` jika memakai label lama) | Profil sendiri tampil dengan keterangan `1. Edit Profil`, `2. Cari Profil`, `3. Menu Utama` dan ReplyKeyboard ringkas `1 2 3`. | | |
| N-07 | Tekan `Match Saya` | Daftar match atau pesan belum ada match tampil. | | |
| N-08 | Tekan `Likes You` | Daftar like masuk (atau pesan belum ada like) tampil; daftar berisi menampilkan prompt `Pilih nomor Like untuk membuka profil pengirimnya.` dengan ReplyKeyboard nomor like, navigasi halaman, `Cari Profil`, dan `Menu Utama`; tidak ada InlineKeyboard. | | |
| N-09 | Tekan `Daftar Blokir` | Daftar blokir (atau pesan belum ada) tampil dengan ReplyKeyboard nomor pengguna, navigasi halaman, dan `Menu Utama`. | | |
| N-10 | Tekan `7. Pengaturan` | Status visibilitas discovery + keterangan `1. Sembunyikan/Tampilkan di Discovery`, `2. Hapus Akun`, `3. Menu Utama` dengan ReplyKeyboard ringkas `1 2 3` tampil. Tekan `2` untuk melihat peringatan hapus akun dengan ReplyKeyboard `Ya, Hapus Akun` / `Batal` (tanpa tombol inline). | | |
| N-11 | Tekan `Kembali` / `Batal` pada langkah wizard/filter yang relevan | Kembali ke langkah/halaman sebelumnya atau membatalkan flow; tidak nyangkut di state. | | |
| N-12 | Periksa apakah tombol navigasi diedit/dihapus pesannya | Pesan navigasi tetap tampil sebagai riwayat chat; tidak ada loop pesan berulang. | | |

## E. Profile dan Wizard

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| P-01 | Buka `3. Profil Saya` | Tujuh field tampil: Foto, Gender, Nama, Angkatan, Fakultas, Deskripsi, Preferensi, dengan aksi `1. Edit Profil`, `2. Cari Profil`, `3. Menu Utama`. | | |
| P-02 | Tekan angka `1` (atau tombol `Edit Profil` bila memakai label lama) | Menu pilihan field: Foto, Gender, Nama, Angkatan, Fakultas, Deskripsi, Preferensi, `Kembali ke Profil`. | | |
| P-03 | Edit `Foto` → kirim foto baru | Foto profil diperbarui; kembali ke tampilan profil. | | |
| P-04 | Edit `Gender` → pilih lawan | Gender berubah. | | |
| P-05 | Edit `Nama` → nama valid baru | Nama berubah. | | |
| P-06 | Edit `Nama` → teks 1 karakter | Ditolak dengan pesan validasi; state edit tetap menunggu input valid. | | |
| P-07 | Edit `Angkatan` → pilih tahun | Angkatan berubah. | | |
| P-08 | Edit `Fakultas` → pilih fakultas | Fakultas berubah. | | |
| P-09 | Edit `Deskripsi` → ketik deskripsi baru | Deskripsi berubah. | | |
| P-10 | Edit `Deskripsi` → tekan `Hapus Deskripsi` | Deskripsi menjadi kosong. | | |
| P-11 | Edit `Preferensi` → pilih mode lain | Preferensi berubah. | | |
| P-12 | Edit field lalu tekan `Batal` | Edit dibatalkan; kembali ke profil tanpa perubahan tersimpan. | | |
| P-13 | Wizard awal: di langkah deskripsi tekan `Lewati` | Deskripsi kosong; lanjut ke preferensi. | | |
| P-14 | Wizard awal: tekan `Kembali` di langkah tertentu | Kembali ke langkah sebelumnya; data yang sudah diisi tidak hilang. | | |
| P-15 | Wizard awal: tekan `Batal` | Wizard dibatalkan; Menu Utama muncul. | | |
| P-16 | Di wizard, tekan `Kembali` pada langkah pertama (foto) | Pesan tidak ada langkah sebelumnya; tidak crash. | | |

## F. Discovery dan Filter

Gunakan minimal dua akun approved+berprofil (Akun A dan Akun B) dengan preferensi yang kompatibel.

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| D-00 | Buka `2. Filter Pencarian` lalu `Mulai Cari` | Kandidat / pesan kosong tampil langsung tanpa bubble filler `Memuat profil...`; ReplyKeyboard kandidat `💗 👎 💌 ⋯ 🏠` terpasang pada foto. | | |
| D-01 | Buka `2. Filter Pencarian` | Ringkasan filter saat ini tampil. | | |
| D-02 | Pilih `1` (Fakultas), pilih satu/beberapa, tekan `Selesai` | Filter fakultas tersimpan dan tampil di ringkasan. | | |
| D-03 | Pilih `2` (Angkatan), pilih tahun, tekan `Selesai` | Filter angkatan tersimpan. | | |
| D-04 | Pilih `3` (Gender), pilih `Laki-laki`/`Perempuan`/`Semua Gender` | Filter gender tersimpan; toggle pilihan bekerja. | | |
| D-05 | Pilih `4` (Preferensi), pilih mode, tekan `Selesai` | Filter preferensi tersimpan. | | |
| D-06 | Tekan `Reset Filter` | Semua filter kembali default (Semua). | | |
| D-07 | Tekan `Mulai Cari` | Discovery menampilkan kandidat sesuai filter, atau pesan kosong yang jelas. | | |
| D-08 | Set filter yang tidak cocok dengan kandidat mana pun, lalu `Mulai Cari` | Pesan belum ada profil cocok; tidak error. | | |
| D-09 | Pastikan kandidat yang sudah di-Love/Pass tidak muncul lagi | Kandidat tidak berulang. | | |
| D-10 | Blokir satu kandidat lalu buka discovery lagi | Kandidat terblokir tidak muncul (dua arah). | | |
| D-11 | Pastikan akun belum approved / belum lengkap profil / discovery nonaktif tidak muncul | Kandidat tidak eligible tidak muncul. | | |
| D-12 | Periksa tampilan kandidat | Tidak ada email, Telegram ID, atau username yang ditampilkan sebelum match. | | |

## G. Like, Note, Match, Block

Gunakan Akun A dan Akun B yang saling eligible di discovery.

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| L-01 | Akun A tekan `💗 Love` pada profil Akun B | Konfirmasi Love tersimpan; kandidat berikutnya tampil. | | |
| L-02 | Akun B menerima notifikasi like masuk | Notifikasi netral tanpa identitas pengirim, dengan tombol `💗 Mau lihat` dan `🙈 Ngga dulu`. | | |
| L-03 | Akun B tekan `🙈 Ngga dulu` | Like tetap tersimpan; tidak membuat Pass; Akun B masih bisa membuka Likes You nanti. | | |
| L-04 | Akun B buka `5. Likes You` | Pengirim tampil di daftar FIFO dengan prompt `Pilih nomor Like untuk membuka profil pengirimnya.` dan ReplyKeyboard nomor like (tanpa tombol inline). | | |
| L-05 | Akun B tekan nomor like pada ReplyKeyboard | Foto profil pengirim tampil, lalu prompt terpisah memasang ReplyKeyboard kontekstual `[💗 Love][👎 Pass]` / `[↩️ Kembali ke Daftar]` / `[🏠 Menu Utama]`; keyboard angka global 1–7 tidak tampil. | | |
| L-06 | Akun B tekan tombol ReplyKeyboard `💗 Love` | Mutual match terjadi; kedua akun menerima notifikasi match (InlineKeyboard hanya tombol URL chat bila username tersedia) dan pesan terpisah dengan ReplyKeyboard `Lihat Match` / `Cari Profil` / `Menu Utama`; username/chat link tampil otomatis; Likes You kembali ke daftar dengan tombol navigasi kontekstual. | | |
| L-07 | Akun A/B buka `4. Match Saya` → pilih nomor match | Detail match menampilkan username terbaru dengan ReplyKeyboard `💬 Buka Chat`, `💔 Unmatch`, `🚫 Blokir`, `Kembali ke Daftar`, `Menu Utama`. | | |
| L-08 | Di detail match, tekan `💬 Buka Chat` lalu `Bukan chat dengan @username` (atau akun target tanpa username) | Prompt chat hanya memuat InlineKeyboard URL chat dan tombol decline `Bukan chat dengan @username`; decline mengembalikan ke detail tanpa mengubah data. Jika tanpa username, penjelasan bahwa pasangan belum punya username tampil; tidak ada crash. | | |
| L-09 | Love + Note: Akun A pilih kandidat → `💌` → tulis note ≤200 karakter | Prompt input memakai ReplyKeyboard `Batal`; preview menampilkan tujuan dan isi pesan dengan ReplyKeyboard `Kirim` / `Ubah` / `Batal`. | | |
| L-10 | Love + Note: tulis note >200 karakter | Ditolak dengan pesan validasi; bisa menulis ulang. | | |
| L-11 | Love + Note: tekan `Ubah` lalu kirim note baru | Preview terbaru tampil; note lama tidak terkirim. | | |
| L-12 | Love + Note: tekan `Batal` | Kembali ke discovery; tidak ada like terkirim. | | |
| L-13 | Love + Note: tekan `Kirim` | Like dengan note tersimpan; penerima melihat note saat membuka profil/menjadi match. | | |
| L-14 | Love + Note pada akun yang sudah saling love | Match/notifikasi sesuai aturan; tidak duplikat. | | |
| L-15 | Akun A `Pass` pada kandidat | Kandidat di-Pass; tidak muncul lagi di discovery normal. | | |
| L-16 | Akun B seperti sudah Love A, lalu Akun A Pass B | Pass tidak menghapus Like masuk milik B; tidak membuat match. | | |
| L-17 | Match detail → `💔 Unmatch` → konfirmasi ReplyKeyboard `Ya, Unmatch` | Match tidak aktif; username/chat link hilang dari kedua sisi; riwayat like tetap ada. | | |
| L-18 | Setelah unmatch, cari ulang lalu Love lagi | Bisa menemukan dan Like lagi sesuai aturan; tidak error; tidak menggandakan match. | | |
| L-19 | Match detail → `🚫 Blokir` → konfirmasi ReplyKeyboard `Ya, Blokir Pengguna` | Match di-unmatch; blokir dua arah mencegah like/match/interaksi baru. | | |
| L-20 | Buka `6. Daftar Blokir` → pilih nomor pengguna → `Buka Blokir` → konfirmasi `Konfirmasi Unblock` | Pengguna hilang dari daftar blokir; tidak otomatis membuat like/match. | | |
| L-21 | Aktifkan beberapa like masuk (≤5) lalu buka Likes You; jika >5 uji ReplyKeyboard `Lanjut ➡️`/`⬅️ Kembali` | Urutan FIFO dan pagination benar; callback lama/stale aman. | | |
| L-22 | Tekan ulang tombol atau callback lama `Mau lihat`/`Love` yang sudah tidak berlaku (mis. setelah dihapus/diproses) | Jawaban aman tanpa mutasi, tidak crash. | | |
| L-23 | Dari profil like masuk, tekan `↩️ Kembali ke Daftar` | Daftar Likes You halaman sebelumnya tampil kembali dengan tombol navigasi daftar `Cari Profil` / `Menu Utama`; tidak ada error. | | |
| L-24 | Dari profil like masuk, tekan `🏠 Menu Utama` | Kembali ke Menu Utama dengan ReplyKeyboard angka 1–7; state profil like masuk bersih. | | |
| L-25 | Di profil like masuk tekan `👎 Pass`, lalu tekan ulang tombol lama/tekan `👎 Pass` lagi | Pass tersimpan sekali, like hilang dari antrean, bukan match, daftar kembali tampil; tekan ulang aman tanpa error atau Pass ganda. | | |

## H. Admin Bot

Prasyarat: akun admin ada di `ADMIN_TELEGRAM_IDS`; password admin diketahui owner. Untuk pengujian **Pengumuman Shutdown**, gunakan environment test dengan bot dan database test; jangan menguji broadcast massal ke pengguna production.

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| A-01 | Dari chat pribadi `@TMADMN_bot`, kirim `/start` atau `/login` | Bot meminta password admin dengan ReplyKeyboard `Batal Login` (tanpa tombol inline). | | |
| A-02 | Kirim password salah 1x | Ditolak; pesan password dihapus otomatis; diminta mencoba lagi. | | |
| A-03 | Kirim password salah sampai batas percobaan | Setelah batas (default 5x) akun terkunci sementara (default 15 menit) dengan pesan jelas. | | |
| A-04 | Tunggu/unlock atau gunakan sesi baru, kirim password benar | Login berhasil; pesan password dihapus otomatis; menu admin langsung muncul dengan ReplyKeyboard deskriptif `[Verifikasi][Laporan]` / `[Cari User][Dashboard]` / `[Pengumuman Shutdown]` / `[Aktivitas][Logout]` dan teks penjelasan tiap fitur (bukan instruksi angka 1–5). | | |
| A-05 | Tekan `Dashboard` (atau angka `1` kompatibilitas lama) | Statistik pengguna, verifikasi, laporan, suspend/ban tampil; hanya satu permukaan menu (tidak ada menu inline duplikat). | | |
| A-06 | Tekan `Verifikasi` (atau angka `2` kompatibilitas lama) | Antrean pengajuan `PENDING_REVIEW` tampil dengan ReplyKeyboard nomor pengajuan, navigasi halaman, `Segarkan`, dan `Kembali ke Menu`. | | |
| A-07 | Pilih nomor pengajuan lalu tekan ReplyKeyboard `Setujui` | Evidence terhapus setelah keputusan; pengguna menerima notifikasi; keyboard menu admin tetap konsisten. | | |
| A-08 | Buka detail pengajuan lain lalu `Tolak` | Prompt alasan muncul dengan ReplyKeyboard `Batal` (tanpa keyboard menu admin). Kirim alasan; pengguna menerima alasan; evidence terhapus; menu admin kembali aktif bersama antrean. Uji juga `Batal` mengembalikan antrean tanpa menolak. | | |
| A-09 | Tekan `Laporan` (atau angka `3` kompatibilitas lama) | Daftar laporan terbuka dengan ReplyKeyboard nomor laporan dan filter `Terbuka`/`Ditindak`/`Ditolak`. | | |
| A-10 | Buka detail laporan lalu tekan `Suspend` atau `Ban` | Muncul layar konfirmasi ReplyKeyboard (`Ya, Suspend`/`Ya, Ban` dan `Batal`). `Batal` kembali ke detail tanpa mengubah status. Konfirmasi menerapkan status laporan/akun, mengirim notifikasi, dan mencatat audit log; teks/callback konfirmasi duplikat aman ditolak tanpa notifikasi ganda. `Tolak` menutup laporan sebagai ditolak. | | |
| A-11 | Tekan `Cari User` (atau angka `4` kompatibilitas lama) | Prompt pencarian muncul dengan ReplyKeyboard `Batal`; cari berdasarkan Telegram ID/nama. Setelah hasil tampil, hasil bernomor dengan `Cari Lagi` / `Kembali ke Menu`; `Batal` mengembalikan menu pengguna. | | |
| A-12 | Pilih nomor hasil lalu uji `Suspend`, `Ban`, `Pulihkan` | Konfirmasi ReplyKeyboard muncul; status akun berubah; pengguna tidak bisa memakai Public Bot saat suspend/ban. | | |
| A-13 | Tekan `Aktivitas` (atau angka `5` kompatibilitas lama) | Riwayat tindakan admin tampil (keputusan verifikasi, moderasi, dll). | | |
| A-14 | Tekan `Logout` (label lama `Logout Admin` tetap dikenali) | Logout berhasil; sesi diakhiri; ReplyKeyboard diganti `Login Admin`. | | |
| A-15 | Setelah logout, kirim `/menu` atau `/admin` | Ditolak; diminta login ulang dengan tombol `Login Admin`. | | |
| A-16 | Setelah logout, tekan callback lama (mis. `Dashboard` dari pesan sebelumnya) | Ditolak dengan pesan sesi berakhir; tidak ada data admin yang tampil. | | |
| A-17 | Dari akun non-admin kirim `/start` ke `@TMADMN_bot` | Akses ditolak. | | |
| A-18 | From Public Bot account, pastikan tidak ada command admin seperti `/admin`, `/login` admin | Public Bot tidak mengeksekusi fitur admin; fallback/bot biasa menangani. | | |
| A-19 | Saat prompt alasan penolakan aktif, kirim teks `Dashboard` | Teks tetap diperlakukan sebagai alasan penolakan, bukan navigasi ke Dashboard. Saat prompt pencarian pengguna aktif, teks `Dashboard` diperlakukan sebagai kata kunci pencarian. | | |
| A-20 | Tekan `Pengumuman Shutdown`, lalu kirim teks tidak dikenal saat pemilihan jenis | Bot menolak pilihan tidak dikenal dan tetap menampilkan pilihan `Maintenance`/`Offline Mode` atau `Batal`. | | |
| A-21 | Pilih `Maintenance`, periksa pratinjau, lalu tekan `Batal` | Pratinjau pesan pemeliharaan tampil dengan `Ya, Kirim Pengumuman`/`Batal`; setelah `Batal`, tidak ada pengumuman yang dibuat atau dikirim dan menu admin kembali. | | |
| A-22 | Tekan `Pengumuman Shutdown` → `Offline Mode` → `Ya, Kirim Pengumuman` (environment test) | Pesan offline dikirim ke seluruh `users.telegram_id` terdaftar (tanpa ID bot sendiri, duplikat tidak dikirim); satu kegagalan penerima tidak menghentikan penerima lain; laporan total target/berhasil/gagal tampil dan menu admin kembali. | | |
| A-23 | Periksa database test setelah A-22 | Baris `shutdown_announcements` berstatus `completed` dengan `recovery_status=pending`; status per penerima tersimpan di `broadcast_delivery_status` dengan tipe `initial`; belum ada pengiriman recovery sebelum restart. | | |
| A-24 | Hentikan lalu nyalakan kembali Public Bot (atau Admin Bot) setelah A-23 | Sebelum polling, pengumuman pemulihan dikirim otomatis ke pengguna terdaftar; `recovery_status` menjadi `completed`; laporan recovery kumulatif; tidak ada konfigurasi tambahan yang diminta. | | |
| A-25 | Restart lagi setelah A-24 selesai | Tidak ada pengiriman pemulihan kedua untuk pengumuman yang sama. | | |
| A-26 | Jalankan Public Bot dan Admin Bot bersamaan saat ada pengumuman menunggu recovery | Hanya satu proses yang menjalankan recovery untuk pengumuman tersebut; tidak ada pengiriman ganda akibat dua proses startup. | | |
| A-27 | Tekan `User Feedback` di menu Admin Bot | Daftar feedback berstatus `Pending` tampil dengan tombol filter `Pending`/`Reviewed`/`Resolved`, `Segarkan`, `Kembali ke Menu`, serta peringatan jumlah notifikasi gagal jika ada. | | |
| A-28 | Pilih nomor feedback lalu tekan `Tandai Reviewed`, lalu `Tandai Resolved` | Detail menampilkan kategori, pelapor, Telegram ID, waktu, status notifikasi, dan pesan lengkap. Perubahan status tersimpan di database dan tercatat di `Aktivitas`. | | |

## H2. Hubungi Admin (Menu 8 — User Feedback)

| ID | Langkah di Telegram | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| FB-01 | Dari Menu Utama, tekan tombol `8` | Pesan pembuka **Hubungi Admin TelMatch** tampil dengan ReplyKeyboard kategori: `1. Laporkan Bug`, `2. Laporkan Kendala`, `3. Saran & Masukan`, `4. Pertanyaan Lainnya`, `5. Kembali ke Menu Utama`. | | |
| FB-02 | Tekan `5. Kembali ke Menu Utama` | Kembali ke Menu Utama tanpa membuat laporan. | | |
| FB-03 | Buka menu `8`, ketik teks bebas (bukan tombol kategori) | Ditolak dengan pesan meminta memilih tombol kategori. | | |
| FB-04 | Pilih `1. Laporkan Bug`, lalu tekan `Batal` | Batal memulihkan Menu Utama tanpa membuat laporan. | | |
| FB-05 | Pilih kategori, kirim pesan kosong/spasi atau >2000 karakter | Ditolak dengan pesan validasi yang jelas; keyboard `Batal` tetap aktif. | | |
| FB-06 | Uji kirim laporan pada masing-masing kategori (`1`–`4`) dengan deskripsi valid ≤2000 karakter | Laporan tersimpan di `user_feedbacks`, pesan konfirmasi tampil, kembali ke Menu Utama, dan admin allowlist menerima notifikasi melalui Admin Bot. | | |
| FB-07 | Pastikan fitur **Report User** (dari discovery) tetap berjalan terpisah | Laporan pengguna masuk ke tabel `reports` (menu `Laporan` Admin Bot), bukan `User Feedback`. | | |

## I. Regression dan UX Checklist

| ID | Pemeriksaan | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| X-01 | Semua tombol ReplyKeyboard mengirim label dan membuka halaman tepat | Tidak ada tombol mati/salah halaman. | | |
| X-02 | Router/handler tidak saling menangkap pesan salah | Input wizard tidak memicu navigasi yang tidak dimaksud. | | |
| X-03 | FSM tidak nyangkut setelah batal/back/pindah menu | State bersih; menu utama berfungsi. | | |
| X-04 | Tidak ada pesan duplikat atau notifikasi like/match duplikat | Satu aksi = satu notifikasi. | | |
| X-05 | Tidak ada navigation looping | Pesan tidak berulang tanpa henti. | | |
| X-06 | Keyboard tidak hilang saat dibutuhkan | ReplyKeyboard muncul di halaman yang tepat; input bebas memakai keyboard `Batal`/`Batal Login` yang sesuai lalu kembali ke layar sebelumnya setelah selesai/batal. | | |
| X-07 | Semua callback legacy dijawab (`callback.answer`) | Tidak ada spinner loading berkepanjangan di Telegram untuk callback lama yang masih didukung. | | |
| X-08 | Username/contact tidak bocor sebelum mutual match | Tidak tampil di discovery/likes list/notifikasi like. | | |
| X-09 | Tidak ada command/fitur admin di Public Bot | Public Bot hanya fitur pengguna. | | |
| X-10 | Pesan error tidak membocorkan stack trace/internal ID | Pesan ramah pengguna. | | |
| X-11 | Hanya dua InlineKeyboard diizinkan | InlineKeyboard hanya muncul pada tombol URL chat notifikasi Match berhasil dan prompt chat detail Match (`Buka chat dengan @username` + `Bukan chat dengan @username`); layar lain hanya ReplyKeyboard. | | |

## J. Format Bug Report untuk Owner

Kirim bug report dengan format berikut agar bisa langsung dianalisis dan diperbaiki:

| Field | Isi |
|---|---|
| Bug ID | |
| Scenario | |
| Steps to reproduce | |
| Expected behavior | |
| Actual behavior | |
| Screenshot/teks pesan | |
| Waktu kejadian (perkiraan) | |

Setelah menerima bug report, OpenCode akan mengisi Root cause, Files affected, Fix, Regression tests, dan Retest result.

## K. Automated Verification (saat ini)

- `ruff check app scripts tests` dan `ruff format --check app scripts tests`: PASS.
- `pytest -q`: **298 passed** menggunakan PostgreSQL sementara terisolasi di `127.0.0.1:55432/telmatch_test`.
- Mencakup unit keyboard policy, functional Public Bot, functional Admin Bot (termasuk pengumuman shutdown dan pemulihan otomatis), integration, schema broadcast, dan lifecycle backend.
- Jangan arahkan test ke database aplikasi (`telmatch`) karena fixture mereset schema `public`. Siapkan database PostgreSQL test terpisah terlebih dahulu, lalu jalankan dengan `TEST_DATABASE_URL` yang menunjuk database test tersebut.
