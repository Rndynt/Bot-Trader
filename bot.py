import ccxt
import pandas as pd
import numpy as np
from scipy.stats import linregress
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
import time
import talib
from datetime import datetime

console = Console()

# Configuration
SYMBOL = 'BTC/USDT'
TIMEFRAME = '15m'
EXCHANGE = ccxt.binance()
LIMIT = 200

# Strategy Parameters
LINREG_LENGTH = 20
LINREG_SIGNAL_LENGTH = 100
LINREG_UPPER = 1.5
LINREG_LOWER = -1.5

def fetch_data(symbol, timeframe, limit):
    try:
        ohlcv = EXCHANGE.fetch_ohlcv(symbol, timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        return df
    except Exception as e:
        console.print(f"[red]Error fetching data: {e}[/red]")
        return None

def calculate_linear_regression_oscillator(df):
    # Calculate Linear Regression Curve
    # LinReg of Close price over Length
    # In Pine Script: linear_regression = ((m * bar_index + c)*-1) ?? Wait, the script says:
    # m = slope, c = intercept
    # linear_regression = ((m * bar_index + c)*-1) -> This looks like it flips the trend?
    # Let's interpret "Linear Regression Oscillator" typically:
    # It's usually the deviation of price from the LinReg line, or the Slope.
    # The provided Pine Script calculates a line, then normalizes it.
    
    # We will implement a rolling linear regression forecast
    
    closes = df['close'].values
    n = len(closes)
    lr_values = np.full(n, np.nan)
    
    # This is slow in a loop, but for 200 candles it's fine.
    # We only need it for the last few hundred points.
    
    for i in range(LINREG_LENGTH, n):
        y = closes[i-LINREG_LENGTH+1:i+1]
        x = np.arange(LINREG_LENGTH)
        slope, intercept, _, _, _ = linregress(x, y)
        
        # Pine Script: linear_regression = ((m * bar_index + c)*-1)
        # In the script loop: i goes 0 to n-1. 
        # m = (n*sum_xy - sum_x*sum_y) ... standard slope formula
        # c = intercept
        # linear_regression = ((m * bar_index + c) * -1)
        # This seems to project the current value based on regression, then invert it?
        # Let's stick to a standard Linear Regression Channel implementation for "Oscillator"
        # usually = (Close - LinRegValue)
        
        # However, to be faithful to the user's request "convert this strategy":
        # The script calculates `linear_regression` variable.
        # It takes the End Point of the regression line.
        
        current_val = slope * (LINREG_LENGTH - 1) + intercept
        lr_values[i] = current_val # This is the "LinReg" value at this point.
        
        # The script multiplies by -1? "linear_regression = ((m * bar_index + c)*-1)"
        # This is weird. Let's assume it's capturing the trend direction inverted for mean reversion.
        lr_values[i] = lr_values[i] * -1

    df['linreg'] = lr_values
    
    # Normalization: (val - sma(val, 100)) / stdev(val, 100)
    # Ensure input is float numpy array and handle NaNs if needed
    linreg_values = df['linreg'].values
    
    # Simple Moving Average
    df['linreg_sma'] = talib.SMA(linreg_values, timeperiod=LINREG_SIGNAL_LENGTH)
    # Standard Deviation
    df['linreg_std'] = talib.STDDEV(linreg_values, timeperiod=LINREG_SIGNAL_LENGTH)
    
    # Avoid division by zero
    df['oscillator'] = (df['linreg'] - df['linreg_sma']) / df['linreg_std'].replace(0, np.nan)
    
    return df

def detect_ict_concepts(df):
    # Simplified ICT Concepts
    # 1. Swing Highs/Lows (Fractals)
    # 2. Fair Value Gaps (FVG)
    
    highs = df['high'].values
    lows = df['low'].values
    closes = df['close'].values
    opens = df['open'].values
    
    df['fvg_bullish'] = False
    df['fvg_bearish'] = False
    
    # FVG Detection
    # Bullish FVG: High[i-2] < Low[i] (Gap between candle 1 and 3)
    # Bearish FVG: Low[i-2] > High[i]
    
    for i in range(2, len(df)):
        # Bullish FVG
        if highs[i-2] < lows[i] and closes[i-1] > opens[i-1]: # Middle candle usually green
             df.at[i, 'fvg_bullish'] = True
             
        # Bearish FVG
        if lows[i-2] > highs[i] and closes[i-1] < opens[i-1]: # Middle candle usually red
             df.at[i, 'fvg_bearish'] = True
             
    # Order Blocks (Simplified)
    # A Bearish OB is the last up-candle before a down-move that breaks structure (or FVG).
    # A Bullish OB is the last down-candle before an up-move.
    
    # For this terminal app, we'll mark the last candle of opposite color before a FVG as a potential OB.
    df['ob_bullish'] = False
    df['ob_bearish'] = False
    
    for i in range(3, len(df)):
        if df.at[i, 'fvg_bullish']:
            # Look for last red candle in recent history
            if closes[i-2] < opens[i-2]:
                df.at[i-2, 'ob_bullish'] = True # Mark the candle creating the move
                
        if df.at[i, 'fvg_bearish']:
            # Look for last green candle
            if closes[i-2] > opens[i-2]:
                df.at[i-2, 'ob_bearish'] = True

    return df

def generate_signals(df):
    last_row = df.iloc[-1]
    prev_row = df.iloc[-2]
    
    signals = []
    
    # LinReg Signals
    osc = last_row['oscillator']
    prev_osc = prev_row['oscillator']
    
    if prev_osc > LINREG_LOWER and osc <= LINREG_LOWER:
         signals.append("[cyan]LinReg Crossunder Lower (Buy Potential)[/cyan]")
    elif prev_osc < LINREG_UPPER and osc >= LINREG_UPPER:
         signals.append("[magenta]LinReg Crossover Upper (Sell Potential)[/magenta]")
         
    if prev_osc > 0 and osc <= 0:
        signals.append("[yellow]LinReg Crossunder 0[/yellow]")
    elif prev_osc < 0 and osc >= 0:
        signals.append("[yellow]LinReg Crossover 0[/yellow]")
        
    # ICT Signals
    if last_row['fvg_bullish']:
        signals.append("[green]Bullish FVG Detected[/green]")
    if last_row['fvg_bearish']:
        signals.append("[red]Bearish FVG Detected[/red]")
        
    return signals

def make_layout():
    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="main", ratio=1),
        Layout(name="footer", size=3)
    )
    return layout

def generate_table(df):
    table = Table(title=f"Market Data: {SYMBOL} ({TIMEFRAME})")
    table.add_column("Time", justify="right", style="cyan", no_wrap=True)
    table.add_column("Price", style="white")
    table.add_column("LinReg Osc", justify="right")
    table.add_column("ICT Event", justify="center")
    
    # Show last 10 candles
    subset = df.tail(10)
    
    for index, row in subset.iterrows():
        osc_val = row['oscillator']
        if pd.isna(osc_val):
            osc_str = "N/A"
            osc_style = "white"
        else:
            osc_str = f"{osc_val:.2f}"
            if osc_val > LINREG_UPPER: osc_style = "red"
            elif osc_val < LINREG_LOWER: osc_style = "green"
            else: osc_style = "white"
            
        ict_event = ""
        if row['fvg_bullish']: ict_event += "FVG Bull "
        if row['fvg_bearish']: ict_event += "FVG Bear "
        if row['ob_bullish']: ict_event += "OB Bull "
        if row['ob_bearish']: ict_event += "OB Bear "
        
        ict_style = "bold green" if "Bull" in ict_event else "bold red" if "Bear" in ict_event else "dim"
        
        table.add_row(
            row['timestamp'].strftime('%H:%M:%S'),
            f"{row['close']:.2f}",
            f"[{osc_style}]{osc_str}[/{osc_style}]",
            f"[{ict_style}]{ict_event}[/{ict_style}]"
        )
    return table

def run_bot():
    layout = make_layout()
    layout["header"].update(Panel(f"Running Bot - {SYMBOL} - {TIMEFRAME}", style="bold blue"))
    
    with Live(layout, refresh_per_second=1) as live:
        while True:
            try:
                df = fetch_data(SYMBOL, TIMEFRAME, LIMIT)
                if df is not None:
                    df = calculate_linear_regression_oscillator(df)
                    df = detect_ict_concepts(df)
                    
                    table = generate_table(df)
                    layout["main"].update(Panel(table))
                    
                    signals = generate_signals(df)
                    if signals:
                        signal_text = " | ".join(signals)
                    else:
                        signal_text = "No active signals."
                        
                    layout["footer"].update(Panel(f"Status: {signal_text}", title="Signals"))
                
                time.sleep(10) # Update every 10 seconds
            except KeyboardInterrupt:
                break
            except Exception as e:
                console.print(f"Error: {e}")
                time.sleep(5)

if __name__ == "__main__":
    run_bot()
