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
import logging
import time
import talib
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
        lr_values[i] = current_val * -1 # Inverted as per original script logic

    df['linreg'] = lr_values
    
    linreg_values = df['linreg'].values
    # Handle NaNs before TA-Lib
    linreg_values = np.nan_to_num(linreg_values)
    
    df['linreg_sma'] = talib.SMA(linreg_values, timeperiod=LINREG_SIGNAL_LENGTH)
    df['linreg_std'] = talib.STDDEV(linreg_values, timeperiod=LINREG_SIGNAL_LENGTH)
    
    # Avoid division by zero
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
        # Bullish FVG
        if highs[i-2] < lows[i] and closes[i-1] > opens[i-1]: 
             df.at[i, 'fvg_bullish'] = True
             
        # Bearish FVG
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
    
    # Logic for signals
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
    amount_btc = 0.001 # Fixed trade size for simulation
    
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
            f"[{ict_style}]{ict_str}[/{ict_style}]"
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

def run_bot():
    layout = make_layout()
    layout["header"].update(Panel(f"PYTHON TRADING BOT - {SYMBOL} - {TIMEFRAME} | STRATEGY: ICT + LinReg\n[bold yellow]PRESS CTRL+C TO STOP[/bold yellow]", style="bold white on blue"))
    
    # Initial data fetch for displaying something immediately
    console.clear()
    console.print(Panel.fit(
        "[bold green]Trading Bot Starting...[/bold green]\n\n"
        "1. Connecting to Binance (BTC/USDT)...\n"
        "2. Calculating Linear Regression Oscillator...\n"
        "3. Scanning for ICT Patterns (Order Blocks & FVG)...\n"
        "4. Simulating Trades (Fake Money)...\n\n"
        "[italic]Please wait...[/italic]",
        title="System Boot"
    ))
    time.sleep(2)
    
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
                        log.info(f"Signal Detected: {', '.join(signals)}")
                        execute_trade(signal_type, price)
                    
                    # Log Panel (Footer) - simulation of log output area
                    # Ideally RichHandler would print to console, but in Live layout it might conflict.
                    # We print to footer simply by updating text, or let logs print above/below if live wasn't full screen.
                    # For now, let's just put last signal in footer
                    status_text = f"Last Check: {datetime.now().strftime('%H:%M:%S')} | Price: {current_price:.2f}"
                    if signals:
                         status_text += f" | ACTIVE SIGNAL: {signal_type}"
                    else:
                         status_text += " | No Signal"
                         
                    layout["footer"].update(Panel(status_text, title="System Status", style="green" if not signals else "bold yellow"))
                
                time.sleep(10) 
            except KeyboardInterrupt:
                log.info("Stopping bot...")
                break
            except Exception as e:
                log.error(f"Critical Error: {e}")
                time.sleep(5)

if __name__ == "__main__":
    run_bot()
