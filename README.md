# Python Trading Bot

This is a terminal-based trading bot implementing:
1. **Linear Regression Oscillator**
2. **ICT Pure Price Action (Simplified)**

## Setup

The environment is already set up with necessary packages (`ccxt`, `pandas`, `numpy`, `rich`, `scipy`, `ta-lib`).

## Running the Bot

Run the following command in the terminal:

```bash
python bot.py
```

## Configuration

Edit `bot.py` to change:
- `SYMBOL` (default: 'BTC/USDT')
- `TIMEFRAME` (default: '15m')
- `EXCHANGE` (default: Binance)
