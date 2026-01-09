# PANDUAN PENGGUNAAN (INDONESIA)

Aplikasi ini adalah **Simulator Bot Trading** berbasis terminal.
Bot ini tidak menggunakan uang asli. Saldo yang ditampilkan adalah simulasi ($10,000 USDT).

## 1. Cara Menjalankan
1. Buka tab **Shell** atau **Terminal** di Replit.
2. Ketik perintah:
   ```bash
   python bot.py
   ```
3. Tekan **Enter**.
4. Akan muncul menu interaktif. Pilih angka **1** untuk memulai bot.

## 2. Fitur Bot
- **Monitoring Harga**: Memantau harga BTC/USDT secara real-time dari Binance.
- **Sinyal Trading**:
  - **Linear Regression**: Beli saat harga terlalu murah (oversold), Jual saat terlalu mahal (overbought).
  - **ICT Concepts**: Mendeteksi pola *Smart Money* seperti Order Block dan Fair Value Gap.
- **Simulasi Transaksi**: Bot akan "membeli" dan "menjual" secara otomatis dan mencatat untung/rugi di panel Portfolio.

## 3. Strategi
- **BUY (Beli)**: Jika indikator Oscillator turun di bawah -1.5 (Oversold) ATAU terdeteksi Bullish FVG.
- **SELL (Jual)**: Jika indikator Oscillator naik di atas 1.5 (Overbought) ATAU terdeteksi Bearish FVG.

## 4. Troubleshooting
- Jika bot berhenti atau error, tekan `Ctrl + C` untuk keluar, lalu jalankan lagi perintah `python bot.py`.
- Pastikan koneksi internet Replit stabil.

---

# USER GUIDE (ENGLISH)

This is a terminal-based **Trading Bot Simulator**.
It uses fake money ($10,000 USDT) to test trading strategies.

## 1. How to Run
1. Open the **Shell** or **Terminal** tab.
2. Type:
   ```bash
   python bot.py
   ```
3. Press **Enter**.
4. Select option **1** from the menu.

## 2. Features
- **Real-time Monitoring**: Tracks BTC/USDT price from Binance.
- **Trading Signals**: Uses Linear Regression Oscillator & ICT Concepts.
- **Paper Trading**: Simulates buy/sell orders and tracks PnL automatically.
