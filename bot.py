import ccxt
import pandas as pd
import numpy as np
from scipy.stats import linregress
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.text import Text
from rich.logging import RichHandler
from rich.prompt import Prompt
import logging
import time
import talib
import threading
import http.server
import socketserver
from datetime import datetime

# Setup Logging
logging.basicConfig(
    level="INFO",
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, markup=True)]
)
log = logging.getLogger("rich")

console = Console()

# Configuration
SYMBOL = 'BTC/USDT'
TIMEFRAME = '15m'
LIMIT = 100

# Try multiple exchanges in case one is blocked
EXCHANGES = [
    ccxt.binance(),
    ccxt.kucoin(),
    ccxt.kraken(),
    ccxt.coinbase()
]
CURRENT_EXCHANGE_IDX = 0

# Strategy Parameters
LINREG_LENGTH = 20
LINREG_SIGNAL_LENGTH = 100
LINREG_UPPER = 1.5
LINREG_LOWER = -1.5

# Simulated Wallet
WALLET = {
    'USDT': 10000.0,
    'BTC': 0.0
}
TRADES = []

# --- DUMMY WEB SERVER FOR REPLIT ---
def start_web_server():
    PORT = 5000
    Handler = http.server.SimpleHTTPRequestHandler
    
    # Create a dummy index.html if it doesn't exist
    with open("index.html", "w") as f:
        f.write("""
        <!DOCTYPE html>
        <html>
        <head><title>Bot Running</title></head>
        <body style="background: black; color: green; font-family: monospace; text-align: center; padding-top: 50px;">
            <h1>TRADING BOT IS RUNNING</h1>
            <p>Please check the <b>Shell / Terminal</b> tab to interact with the bot.</p>
            <p>Silakan cek tab <b>Shell / Terminal</b> untuk melihat bot berjalan.</p>
        </body>
        </html>
        """)

    # Suppress server logs
    import sys
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

    try:
        with socketserver.TCPServer(("", PORT), QuietHandler) as httpd:
            httpd.serve_forever()
    except OSError:
        pass # Port already in use

# --- TRADING LOGIC ---

def get_exchange():
    return EXCHANGES[CURRENT_EXCHANGE_IDX]

def switch_exchange():
    global CURRENT_EXCHANGE_IDX
    CURRENT_EXCHANGE_IDX = (CURRENT_EXCHANGE_IDX + 1) % len(EXCHANGES)
    return EXCHANGES[CURRENT_EXCHANGE_IDX]

def fetch_data(symbol, timeframe, limit):
    exchange = get_exchange()
    try:
        # Standardize symbol for some exchanges if needed, but BTC/USDT is quite standard
        # Some exchanges might use BTC/USD
        sym = symbol
        if exchange.id == 'coinbase': sym = 'BTC/USD'
        if exchange.id == 'kraken': sym = 'BTC/USD'

        ohlcv = exchange.fetch_ohlcv(sym, timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        return df
    except Exception as e:
        # log.error(f"Error fetching data from {exchange.id}: {e}")
        return None

def calculate_linear_regression_oscillator(df):
    closes = df['close'].values
    n = len(closes)
    lr_values = np.full(n, np.nan)
    
    for i in range(LINREG_LENGTH, n):
        y = closes[i-LINREG_LENGTH+1:i+1]
        x = np.arange(LINREG_LENGTH)
        slope, intercept, _, _, _ = linregress(x, y)
        current_val = slope * (LINREG_LENGTH - 1) + intercept
        lr_values[i] = current_val * -1 

    df['linreg'] = lr_values
    
    linreg_values = df['linreg'].values
    linreg_values = np.nan_to_num(linreg_values)
    
    df['linreg_sma'] = talib.SMA(linreg_values, timeperiod=LINREG_SIGNAL_LENGTH)
    df['linreg_std'] = talib.STDDEV(linreg_values, timeperiod=LINREG_SIGNAL_LENGTH)
    
    std = df['linreg_std'].replace(0, np.nan)
    df['oscillator'] = (df['linreg'] - df['linreg_sma']) / std
    
    return df

def detect_ict_concepts(df):
    highs = df['high'].values
    lows = df['low'].values
    closes = df['close'].values
    opens = df['open'].values
    
    df['fvg_bullish'] = False
    df['fvg_bearish'] = False
    df['ob_bullish'] = False
    df['ob_bearish'] = False
    
    for i in range(2, len(df)):
        if highs[i-2] < lows[i] and closes[i-1] > opens[i-1]: 
             df.at[i, 'fvg_bullish'] = True
        if lows[i-2] > highs[i] and closes[i-1] < opens[i-1]: 
             df.at[i, 'fvg_bearish'] = True
             
    for i in range(3, len(df)):
        if df.at[i, 'fvg_bullish']:
            if closes[i-2] < opens[i-2]:
                df.at[i-2, 'ob_bullish'] = True 
        if df.at[i, 'fvg_bearish']:
            if closes[i-2] > opens[i-2]:
                df.at[i-2, 'ob_bearish'] = True

    return df

def generate_signals(df):
    last_row = df.iloc[-1]
    prev_row = df.iloc[-2]
    
    signals = []
    
    osc = last_row['oscillator']
    prev_osc = prev_row['oscillator']
    
    signal_type = None
    
    if prev_osc > LINREG_LOWER and osc <= LINREG_LOWER:
         signals.append("LinReg Crossunder Lower (BUY)")
         signal_type = "BUY"
    elif prev_osc < LINREG_UPPER and osc >= LINREG_UPPER:
         signals.append("LinReg Crossover Upper (SELL)")
         signal_type = "SELL"
         
    if last_row['fvg_bullish']:
        signals.append("Bullish FVG")
        if not signal_type: signal_type = "BUY"
        
    if last_row['fvg_bearish']:
        signals.append("Bearish FVG")
        if not signal_type: signal_type = "SELL"
        
    return signals, signal_type, last_row['close']

def execute_trade(signal_type, price):
    global WALLET
    amount_btc = 0.001 
    
    if signal_type == "BUY":
        cost = amount_btc * price
        if WALLET['USDT'] >= cost:
            WALLET['USDT'] -= cost
            WALLET['BTC'] += amount_btc
            TRADES.append({'type': 'BUY', 'price': price, 'amount': amount_btc, 'time': datetime.now()})
            # log.info(f"[green]BUY EXECUTED: {amount_btc} BTC @ {price:.2f}[/green]")
        else:
            pass # log.warning("Insufficient USDT balance for BUY")
            
    elif signal_type == "SELL":
        if WALLET['BTC'] >= amount_btc:
            gain = amount_btc * price
            WALLET['USDT'] += gain
            WALLET['BTC'] -= amount_btc
            TRADES.append({'type': 'SELL', 'price': price, 'amount': amount_btc, 'time': datetime.now()})
            # log.info(f"[red]SELL EXECUTED: {amount_btc} BTC @ {price:.2f}[/red]")
        else:
            pass # log.warning("Insufficient BTC balance for SELL")

def make_layout():
    # Sederhanakan layout agar tidak error di layar kecil (mobile)
    # Gunakan satu kolom vertikal saja
    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="market_data", ratio=1),
        Layout(name="portfolio", size=6),
        Layout(name="footer", size=3)
    )
    return layout

def generate_market_table(df):
    # Kurangi kolom agar muat di layar sempit
    # Hapus header jika perlu atau persingkat
    table = Table(title=f"{SYMBOL} ({TIMEFRAME})", expand=True, show_header=True, header_style="bold magenta", box=None)
    table.add_column("Time", style="cyan", no_wrap=True)
    table.add_column("Price", style="white", justify="right")
    table.add_column("Sig", justify="center") 
    
    subset = df.tail(8) 
    
    for index, row in subset.iterrows():
        osc_val = row['oscillator']
        
        # Determine Signal Text
        sig_str = "-"
        style = "dim"
        
        if not pd.isna(osc_val):
            if osc_val > LINREG_UPPER: 
                sig_str = "SELL"
                style = "bold red"
            elif osc_val < LINREG_LOWER: 
                sig_str = "BUY"
                style = "bold green"
        
        if row['fvg_bullish']:
            sig_str = "BUY"
            style = "bold green"
        elif row['fvg_bearish']:
            sig_str = "SELL"
            style = "bold red"
            
        table.add_row(
            row['timestamp'].strftime('%H:%M'),
            f"{row['close']:.0f}", 
            f"[{style}]{sig_str}[/{style}]"
        )
    return table

def generate_portfolio_panel(current_price):
    balance_usdt = WALLET['USDT']
    balance_btc = WALLET['BTC']
    total_val = balance_usdt + (balance_btc * current_price)
    
    # Format ringkas
    text = Text()
    text.append(f"USDT: ${balance_usdt:.0f} | BTC: {balance_btc:.4f}\n", style="green")
    text.append(f"Total: ${total_val:.0f}\n", style="bold white")
    text.append("-" * 30 + "\n", style="dim")
    
    # Hanya tampilkan 2 trade terakhir
    for t in TRADES[-2:]:
        color = "green" if t['type'] == 'BUY' else "red"
        text.append(f"{t['type']} {t['amount']} @ {t['price']:.0f}\n", style=color)
        
    return Panel(text, title="Simulated Wallet", border_style="blue")

def run_trading_bot():
    layout = make_layout()
    layout["header"].update(Panel(f"PYTHON TRADING BOT | {get_exchange().id.upper()}", style="bold white on blue"))
    
    layout["market_data"].update(Panel("[yellow]Connecting...[/yellow]", title="Market"))
    layout["portfolio"].update(Panel("[yellow]Loading...[/yellow]", title="Portfolio"))
    layout["footer"].update(Panel("Init...", title="Status"))

    console.clear()
    
    with Live(layout, refresh_per_second=1) as live:
        fail_count = 0
        while True:
            try:
                df = fetch_data(SYMBOL, TIMEFRAME, LIMIT)
                
                if df is not None and not df.empty:
                    fail_count = 0
                    df = calculate_linear_regression_oscillator(df)
                    df = detect_ict_concepts(df)
                    current_price = df.iloc[-1]['close']
                    
                    # Update Layout
                    layout["market_data"].update(generate_market_table(df))
                    layout["portfolio"].update(generate_portfolio_panel(current_price))
                    
                    signals, signal_type, price = generate_signals(df)
                    
                    if signal_type:
                        execute_trade(signal_type, price)
                    
                    status_text = f"Updated: {datetime.now().strftime('%H:%M:%S')} | {current_price:.2f}"
                    if signals:
                         status_text += f" | {signal_type}!"
                         
                    layout["footer"].update(Panel(status_text, title="Status", style="green" if not signals else "bold yellow"))
                    layout["header"].update(Panel(f"PYTHON TRADING BOT | {get_exchange().id.upper()} | {SYMBOL}", style="bold white on blue"))
                else:
                    fail_count += 1
                    layout["footer"].update(Panel(f"Connection Error ({fail_count}). Retrying...", title="Status", style="red"))
                    
                    if fail_count > 2:
                        # Try switching exchange
                        new_ex = switch_exchange()
                        layout["market_data"].update(Panel(f"[yellow]Switching to {new_ex.id.upper()}...[/yellow]", title="Market"))
                        fail_count = 0
                
                time.sleep(5) 
            except KeyboardInterrupt:
                break
            except Exception as e:
                layout["footer"].update(Panel(f"Error: {str(e)[:50]}", title="Status", style="bold red"))
                time.sleep(5)

# --- MENU SYSTEM ---

def show_help():
    console.clear()
    console.print(Panel.fit(
        "[bold cyan]PANDUAN PENGGUNAAN[/bold cyan]\n\n"
        "1. [bold]Simulator:[/bold] Uang tidak asli.\n"
        "2. [bold]Strategi:[/bold] ICT + Linear Regression.\n"
        "3. [bold]Sinyal:[/bold] Hijau = BUY, Merah = SELL.\n\n"
        "Tekan Enter kembali...",
        title="Help"
    ))
    input()

def show_strategy():
    console.clear()
    console.print(Panel.fit(
        "[bold magenta]STRATEGI[/bold magenta]\n\n"
        "1. [bold]LinReg Osc:[/bold] Mean Reversion.\n"
        "2. [bold]ICT:[/bold] FVG & Order Blocks.\n\n"
        "Tekan Enter kembali...",
        title="Strategy"
    ))
    input()

def main_menu():
    threading.Thread(target=start_web_server, daemon=True).start()

    while True:
        console.clear()
        console.print(Panel(
            "[bold white]PYTHON TRADING BOT SIMULATOR[/bold white]\n"
            "[dim]v1.1 - Mobile Friendly[/dim]",
            style="blue"
        ))
        
        console.print("\n[1] START BOT")
        console.print("[2] INFO STRATEGI")
        console.print("[3] BANTUAN")
        console.print("[4] EXIT")
        
        choice = Prompt.ask("\nPilih", choices=["1", "2", "3", "4"], default="1")
        
        if choice == "1":
            run_trading_bot()
        elif choice == "2":
            show_strategy()
        elif choice == "3":
            show_help()
        elif choice == "4":
            console.print("Bye...")
            break

if __name__ == "__main__":
    main_menu()
