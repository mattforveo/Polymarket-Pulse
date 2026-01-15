# ⚡ Polymarket Pulse Monitor

A high-speed "radar" for betting markets on Polymarket. This system scans hundreds of markets per minute, detects price surges, tracks high-volume "whales," and provides a real-time dashboard for actionable intelligence.

## 🚀 Quick Start

### 1. Installation
Ensure you have Python 3.10+ and a virtual environment.
```bash
# Setup virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Running the System
You need to run two components simultaneously (it's recommended to use two terminal tabs):

**Tab 1: The Intelligence Engine (Monitor)**
This background process connects to the Polymarket API, polls prices, and detects surges.
```bash
python main_monitor_async.py
```

**Tab 2: The Dashboard (Web UI)**
This launches the local web server to visualize the data.
```bash
python dashboard_server.py
```
View the dashboard at: **http://127.0.0.1:5000**

---

## 🔍 Key Features

### 1. ⚡ Surge Detection
The "Early Warning" system watches for sudden price jumps. If a probability jumps significantly in a short window, it flags it as a potential breaking news event.

### 2. 🐋 Whale Watching
Automatically monitors **new markets** (under 24 hours old). If large trades are detected on these fresh markets, the bot alerts you, as this often indicates high-conviction "informed" traders.

### 3. 🔍 Liquidity & Spread Analysis
Filters for "Tight Spreads" (< 1%). This helps you find markets where you can enter and exit with minimal "tax" from market makers.

### 4. 📊 Real-Time Dashboard
*   **Live Sparklines:** Visual trend for every market in the last 60 minutes.
*   **Filtered Views:** Quickly switch between Politics, Crypto, Trending, and Ending Soon.
*   **Instant Alerts:** A sidebar feed of the most recent price surges and whale activity.

---

## 🛠 Project Structure

*   `main_monitor_async.py`: The core high-throughput polling engine.
*   `dashboard_server.py`: Flask-based API and web server.
*   `monitor/`:
    *   `async_client.py`: High-performance AIOHTTP client for Polymarket.
    *   `surge.py`: Logic for detecting price jumps and calculating trends.
    *   `alerts.py`: Manages the history and delivery of detection alerts.
*   `templates/index.html`: The modern dashboard interface.

---

## ⚙️ Configuration
The monitor uses safe default parameters for polling. You can adjust the sensitivity of surge detection in `monitor/surge.py`.

*Note: This tool is for informational purposes only. Trading involves risk.*
