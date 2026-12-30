# Portofolio Cahaya Bella

Aplikasi ini menggunakan Flask dan SQLite. Laragon dapat dipakai untuk membuka
terminal dan menjalankan aplikasi, tetapi Apache Laragon tidak menjalankan Flask
secara otomatis seperti situs PHP.

## Menjalankan melalui Laragon

1. Pastikan Python 3.10 atau lebih baru sudah terpasang.
2. Buka Laragon, pilih **Terminal**, lalu masuk ke folder proyek ini.
3. Jalankan `run_laragon.bat`. Script membuat virtual environment dan memasang
   dependensi bila belum tersedia, kemudian menjalankan server Waitress.
4. Buka halaman berikut:
   - Pengunjung: `http://localhost:5000/`
   - Login admin: `http://localhost:5000/admin/login`
   - Dashboard admin: `http://localhost:5000/admin`

Saat database pertama kali dibuat, atau bila password bawaan lama ditemukan,
kredensial admin sementara ditampilkan di terminal. Ganti password setelah
login melalui menu **Akun Admin**. Anda juga dapat menetapkan
`ADMIN_INITIAL_PASSWORD` (minimal 12 karakter) sebelum menjalankan aplikasi.
Untuk mengatur ulang password dari terminal tanpa menampilkannya di layar,
hentikan aplikasi lalu jalankan
`.\.venv\Scripts\python.exe reset_admin_password.py`.

## Akses dari perangkat lain di jaringan lokal

`run_laragon.bat` mengikat server ke seluruh antarmuka jaringan pada port 5000.
Cari alamat IPv4 komputer server dengan `ipconfig`, lalu buka
`http://ALAMAT-IP-KOMPUTER:5000/` dari perangkat lain yang berada di jaringan
yang sama. Jika Windows Firewall meminta izin, izinkan koneksi masuk hanya pada
jaringan privat yang dipercaya.

## URL publik sementara melalui localhost.run

Jalankan server di terminal Laragon pertama. Aplikasi hanya menerima koneksi
lokal dan mengirim cookie sesi admin sebagai cookie HTTPS:

```bat
set "HOST=127.0.0.1"
set "COOKIE_SECURE=1"
run_laragon.bat
```

Di terminal Laragon kedua, jalankan:

```bat
ssh -T -R 80:127.0.0.1:5000 -o ServerAliveInterval=30 nokey@localhost.run
```

Saat pertama terhubung, verifikasi host key SSH localhost.run dengan fingerprint
resmi yang tercantum di `https://localhost.run/docs/security`; jangan melewati
peringatan host key. Gunakan URL HTTPS `*.app.lhr.life` yang dicetak oleh
perintah. URL gratis dapat berubah dan tunnel hanya aktif selama kedua proses
berjalan serta komputer terhubung ke internet. Halaman pengunjung dan login
admin tersedia melalui URL tersebut; dashboard admin tetap memerlukan login.
Hentikan proses SSH untuk menutup akses publik.

Tunnel gratis sementara bukan layanan hosting permanen. Jangan publikasikan
password admin, dan hentikan proses tunnel bila sudah tidak diperlukan.

## Deploy ke Vercel

Vercel menjalankan Flask sebagai Python Function. SQLite lokal dan folder
unggahan tidak persisten di Vercel, jadi deployment ini memakai Neon
PostgreSQL untuk data dan Vercel Blob untuk gambar/CV.

1. Masukkan proyek ke Git lalu import repository di Vercel.
2. Dari Vercel Marketplace, hubungkan database Neon dan sebuah Vercel Blob Store
   bertipe **public** ke project yang sama.
3. Tambahkan environment variables Vercel:
   - `SECRET_KEY`: nilai acak rahasia minimal 32 byte.
   - `ADMIN_INITIAL_PASSWORD`: password awal admin minimal 12 karakter.
   - Pastikan integrasi Neon menyediakan `DATABASE_URL` atau `POSTGRES_URL`;
     integrasi Blob menyediakan `BLOB_READ_WRITE_TOKEN`.
4. Deploy. `app.py` menjadi entrypoint Flask dan `build.py` menyalin asset ke
   `public/static`. Database dibuat dan diisi konten awal saat function pertama
   berjalan.
5. Untuk memakai isi dari `portfolio.db` yang sekarang, hubungkan project lokal
   dengan `vercel link`, tarik environment production memakai
   `vercel env pull .env.local --environment=production`, lalu jalankan
   `.\.venv\Scripts\python.exe migrate_sqlite_to_postgres.py`. Migrasi menimpa
   data di database tujuan; pastikan Neon masih baru dan ketik `MIGRATE` saat
   diminta. Atur `ADMIN_INITIAL_PASSWORD` sebelum migrasi agar password admin
   lokal diganti dengan password yang Anda pilih.
6. Setelah deployment berhasil, tambahkan `bellaportofolio.com` sebagai domain
   project di Vercel dan ikuti record DNS yang ditampilkan Vercel.

Jangan commit `.env.local`, `.secret_key`, atau `portfolio.db`. Admin tetap
memerlukan login; unggahan di Vercel dibatasi 4 MB mengikuti batas request
function.
