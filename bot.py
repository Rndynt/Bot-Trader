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
EXCHANGE = ccxt.binance()
LIMIT = 100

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

    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print(f"Web server active at port {PORT}")
        httpd.serve_forever()

# --- TRADING LOGIC ---

def fetch_data(symbol, timeframe, limit):
    try:
        ohlcv = EXCHANGE.fetch_ohlcv(symbol, timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        return df
    except Exception as e:
        log.error(f"Error fetching data: {e}")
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
            log.info(f"[green]BUY EXECUTED: {amount_btc} BTC @ {price:.2f}[/green]")
        else:
            log.warning("Insufficient USDT balance for BUY")
            
    elif signal_type == "SELL":
        if WALLET['BTC'] >= amount_btc:
            gain = amount_btc * price
            WALLET['USDT'] += gain
            WALLET['BTC'] -= amount_btc
            TRADES.append({'type': 'SELL', 'price': price, 'amount': amount_btc, 'time': datetime.now()})
            log.info(f"[red]SELL EXECUTED: {amount_btc} BTC @ {price:.2f}[/red]")
        else:
            log.warning("Insufficient BTC balance for SELL")

def make_layout():
    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="body", ratio=1),
        Layout(name="footer", size=10)
    )
    layout["body"].split_row(
        Layout(name="market_data", ratio=2),
        Layout(name="portfolio", ratio=1)
    )
    return layout

def generate_market_table(df):
    table = Table(title=f"Market Data: {SYMBOL} ({TIMEFRAME})", expand=True)
    table.add_column("Time", style="cyan", no_wrap=True)
    table.add_column("Price", style="white", justify="right")
    table.add_column("LinReg Osc", justify="right")
    table.add_column("ICT Concepts", justify="center")
    
    subset = df.tail(15)
    
    for index, row in subset.iterrows():
        osc_val = row['oscillator']
        if pd.isna(osc_val):
            osc_str = "N/A"
            osc_style = "dim"
        else:
            osc_str = f"{osc_val:.2f}"
            if osc_val > LINREG_UPPER: osc_style = "bold red"
            elif osc_val < LINREG_LOWER: osc_style = "bold green"
            else: osc_style = "white"
            
        ict_event = []
        if row['fvg_bullish']: ict_event.append("FVG+")
        if row['fvg_bearish']: ict_event.append("FVG-")
        if row['ob_bullish']: ict_event.append("OB+")
        if row['ob_bearish']: ict_event.append("OB-")
        
        ict_str = " ".join(ict_event) if ict_event else "-"
        ict_style = "green" if "+" in ict_str else "red" if "-" in ict_str else "dim"
        
        table.add_row(
            row['timestamp'].strftime('%H:%M:%S'),
            f"{row['close']:.2f}",
            f"[{osc_style}]{osc_str}[/{osc_style}]",
            f"[{ict_style}]{ict_event}[/{ict_style}]"
        )
    return table

def generate_portfolio_panel(current_price):
    balance_usdt = WALLET['USDT']
    balance_btc = WALLET['BTC']
    total_val = balance_usdt + (balance_btc * current_price)
    
    text = Text()
    text.append(f"Balance USDT: ${balance_usdt:.2f}\n", style="bold green")
    text.append(f"Balance BTC:  {balance_btc:.4f} BTC\n", style="bold yellow")
    text.append(f"Est. Value:   ${total_val:.2f}\n\n", style="bold white")
    
    text.append("Recent Trades:\n", style="underline")
    for t in TRADES[-5:]:
        color = "green" if t['type'] == 'BUY' else "red"
        text.append(f"{t['time'].strftime('%H:%M')} {t['type']} @ {t['price']:.2f}\n", style=color)
        
    return Panel(text, title="Portfolio Simulation", border_style="blue")

def run_trading_bot():
    layout = make_layout()
    layout["header"].update(Panel(f"PYTHON TRADING BOT - {SYMBOL} - {TIMEFRAME} | STRATEGY: ICT + LinReg\n[bold yellow]PRESS CTRL+C TO STOP[/bold yellow]", style="bold white on blue"))
    
    # Set initial placeholders so the screen isn't empty
    layout["market_data"].update(Panel("[yellow]Connecting to Binance...[/yellow]", title="Market Data"))
    layout["portfolio"].update(Panel("[yellow]Loading Wallet...[/yellow]", title="Portfolio"))
    layout["footer"].update(Panel("System initializing...", title="System Status"))

    console.clear()
    
    with Live(layout, refresh_per_second=1) as live:
        while True:
            try:
                df = fetch_data(SYMBOL, TIMEFRAME, LIMIT)
                
                if df is not None:
                    df = calculate_linear_regression_oscillator(df)
                    df = detect_ict_concepts(df)
                    current_price = df.iloc[-1]['close']
                    
                    # Update Layout
                    layout["market_data"].update(generate_market_table(df))
                    layout["portfolio"].update(generate_portfolio_panel(current_price))
                    
                    signals, signal_type, price = generate_signals(df)
                    
                    # Signal Logic
                    if signal_type:
                        # Log to file or handling list, avoid printing to stdout which breaks TUI
                        # log.info(...) is handled by RichHandler but might mess up layout if not careful
                        execute_trade(signal_type, price)
                    
                    status_text = f"Last Check: {datetime.now().strftime('%H:%M:%S')} | Price: {current_price:.2f}"
                    if signals:
                         status_text += f" | ACTIVE SIGNAL: {signal_type}"
                    else:
                         status_text += " | No Signal"
                         
                    layout["footer"].update(Panel(status_text, title="System Status", style="green" if not signals else "bold yellow"))
                else:
                    layout["market_data"].update(Panel("[bold red]Connection Error: Unable to fetch data from Binance.[/bold red]\nRetrying...", title="Market Data"))
                    layout["footer"].update(Panel("Connection Error", title="System Status", style="red"))
                
                time.sleep(5) 
            except KeyboardInterrupt:
                break
            except Exception as e:
                # Update footer with error instead of crashing layout
                layout["footer"].update(Panel(f"Critical Error: {str(e)}", title="System Status", style="bold red"))
                time.sleep(5)

# --- MENU SYSTEM ---

def show_help():
    console.clear()
    console.print(Panel.fit(
        "[bold cyan]PANDUAN PENGGUNAAN / HOW TO USE[/bold cyan]\n\n"
        "1. [bold]Aplikasi ini adalah Simulator.[/bold] Tidak menggunakan uang asli.\n"
        "   Saldo awal: $10,000 USDT (Simulasi).\n\n"
        "2. [bold]Tujuan Aplikasi:[/bold]\n"
        "   - Menguji strategi 'ICT + Linear Regression' secara otomatis.\n"
        "   - Melihat apakah strategi ini profit atau loss di pasar real-time.\n\n"
        "3. [bold]Cara Baca Dashboard:[/bold]\n"
        "   - [green]Hijau[/green] = Sinyal Beli (Buy) / Indikasi Bullish\n"
        "   - [red]Merah[/red] = Sinyal Jual (Sell) / Indikasi Bearish\n"
        "   - [blue]Portfolio[/blue] = Menunjukkan saldo simulasi Anda.\n\n"
        "Tekan Enter untuk kembali ke menu...",
        title="Help"
    ))
    input()

def show_strategy():
    console.clear()
    console.print(Panel.fit(
        "[bold magenta]PENJELASAN STRATEGI[/bold magenta]\n\n"
        "[bold]1. Linear Regression Oscillator:[/bold]\n"
        "   - Mengukur deviasi harga dari garis tren regresi.\n"
        "   - [green]BUY[/green] saat Oscillator < -1.5 (Oversold)\n"
        "   - [red]SELL[/red] saat Oscillator > 1.5 (Overbought)\n\n"
        "[bold]2. ICT Concepts (Smart Money):[/bold]\n"
        "   - [bold]FVG (Fair Value Gap):[/bold] Celah harga yang menandakan ketidakseimbangan.\n"
        "   - [bold]Order Block (OB):[/bold] Area di mana institusi besar kemungkinan menaruh order.\n\n"
        "Bot akan menggabungkan kedua sinyal ini untuk keputusan trading.",
        title="Strategy Logic"
    ))
    input("\nTekan Enter untuk kembali...")

def main_menu():
    # Start web server for Replit health check
    threading.Thread(target=start_web_server, daemon=True).start()

    while True:
        console.clear()
        console.print(Panel(
            "[bold white]PYTHON TRADING BOT SIMULATOR[/bold white]\n"
            "[dim]v1.0 - ICT & Linear Regression Strategy[/dim]",
            style="blue"
        ))
        
        console.print("\n[1] [bold green]Jalankan Bot (Start)[/bold green]")
        console.print("[2] Penjelasan Strategi")
        console.print("[3] Cara Penggunaan (Help)")
        console.print("[4] Keluar (Exit)")
        
        choice = Prompt.ask("\nPilih menu", choices=["1", "2", "3", "4"], default="1")
        
        if choice == "1":
            run_trading_bot()
        elif choice == "2":
            show_strategy()
        elif choice == "3":
            show_help()
        elif choice == "4":
            console.print("Exiting...")
            break

if __name__ == "__main__":
    main_menu()

