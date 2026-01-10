# Panduan Menjalankan Trading Bot di Linux / Termux

Panduan ini membantu Anda menjalankan `bot.py` di lingkungan luar Replit, seperti **Termux (Android)** atau **Ubuntu/Debian (Linux)**.

## 1. Persiapan Sistem

Buka Terminal/Termux Anda dan jalankan perintah berikut:

### Di Termux:
```bash
pkg update && pkg upgrade
pkg install python clang make libta-lib
pip install pandas numpy ccxt rich scipy
```

### Di Ubuntu/Linux:
```bash
sudo apt update
sudo apt install python3 python3-pip build-essential libta-lib0-dev
pip3 install pandas numpy ccxt rich scipy
```

---

## 2. Instalasi TA-Lib (PENTING)

TA-Lib seringkali gagal jika hanya diinstall via `pip`. Anda harus menginstall library C-nya terlebih dahulu.

Jika di Termux `pkg install libta-lib` tidak tersedia, gunakan cara manual:
```bash
wget http://prdownloads.sourceforge.net/ta-lib/ta-lib-0.4.0-src.tar.gz
tar -xvzf ta-lib-0.4.0-src.tar.gz
cd ta-lib/
./configure --prefix=/usr
make
sudo make install
pip install TA-Lib
```

---

## 3. Menjalankan Bot

Pastikan file `bot.py` sudah ada di folder Anda.

```bash
python bot.py
```

### Tips untuk Termux:
- Gunakan layar horizontal (landscape) agar tampilan dashboard tidak berantakan.
- Jika teks terlalu besar, kecilkan font di pengaturan Termux.

## 4. Troubleshooting (Error Umum)

- **Error: `ModuleNotFoundError: No module named 'talib'`**
  - Solusi: Ulangi langkah nomor 2. TA-Lib memerlukan kompilasi C.
- **Error: `ccxt.base.errors.ExchangeError`**
  - Solusi: Pastikan koneksi internet stabil. Jika menggunakan Binance, gunakan VPN jika Anda berada di wilayah yang memblokir Binance, atau bot akan otomatis mencoba exchange lain.
- **Tampilan Berantakan:**
  - Solusi: Perbesar jendela terminal atau kecilkan ukuran font. Bot ini menggunakan library `rich` yang membutuhkan lebar terminal minimal 80 karakter.
