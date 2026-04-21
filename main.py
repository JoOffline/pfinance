from flask import Flask, request, jsonify
import yfinance as yf
import pandas as pd
import numpy as np

app = Flask(__name__)


def calculate_rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = -delta.clip(upper=0).rolling(period).mean()
    # Hindari division by zero
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi


def safe_float(value):
    """Konversi nilai ke float, tangani NaN dan Inf."""
    try:
        f = float(value)
        if np.isnan(f) or np.isinf(f):
            return None
        return f
    except (TypeError, ValueError):
        return None


@app.route("/")
def home():
    return jsonify({"status": "API is running"})


@app.route("/research")
def research():
    symbols = request.args.get("symbols")
    if not symbols:
        return jsonify({"error": "symbols parameter is required"}), 400

    symbol_list = [s.strip().upper() for s in symbols.split(",") if s.strip()]

    if not symbol_list:
        return jsonify({"error": "No valid symbols provided"}), 400

    results = []

    for sym in symbol_list:
        try:
            ticker = yf.Ticker(sym)
            data = ticker.history(period="3mo", interval="1d")

            if data.empty:
                results.append({"symbol": sym, "error": "No data found for this symbol"})
                continue

            # Pastikan data cukup untuk kalkulasi (minimal 20 hari untuk MA20)
            if len(data) < 20:
                results.append({"symbol": sym, "error": f"Insufficient data: only {len(data)} days available"})
                continue

            close = data["Close"].dropna()
            volume = data["Volume"].dropna()

            if close.empty or volume.empty:
                results.append({"symbol": sym, "error": "Close or Volume data is empty"})
                continue

            last_price = safe_float(close.iloc[-1])
            ma20 = safe_float(close.rolling(20).mean().iloc[-1])
            rsi_series = calculate_rsi(close)
            rsi = safe_float(rsi_series.iloc[-1])
            avg_volume = safe_float(volume.rolling(20).mean().iloc[-1])
            last_volume = safe_float(volume.iloc[-1])

            # Validasi nilai penting tidak None
            if last_price is None or ma20 is None:
                results.append({"symbol": sym, "error": "Could not calculate price or MA20"})
                continue

            # Volume spike — aman jika avg_volume None atau 0
            if avg_volume and avg_volume > 0 and last_volume is not None:
                volume_spike = bool(last_volume > avg_volume * 1.5)
            else:
                volume_spike = False

            trend = "bullish" if last_price > ma20 else "bearish"

            if rsi is None:
                signal = "unknown"
            elif rsi > 70:
                signal = "overbought"
            elif rsi < 30:
                signal = "oversold"
            else:
                signal = "neutral"

            results.append({
                "symbol": sym,
                "price": round(last_price, 2),
                "ma20": round(ma20, 2),
                "rsi": round(rsi, 2) if rsi is not None else None,
                "trend": trend,
                "signal": signal,
                "volume_spike": volume_spike,
            })

        except Exception as e:
            results.append({
                "symbol": sym,
                "error": f"Failed to process: {str(e)}"
            })

    return jsonify(results)


if __name__ == "__main__":
    # debug=False untuk production; gunakan debug=True hanya saat development
    app.run(host="0.0.0.0", port=5000, debug=False)