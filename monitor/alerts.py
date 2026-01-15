import logging
import time
from typing import Dict, Any

# Setup logger for alerts specifically
logger = logging.getLogger("Alerts")
logger.setLevel(logging.INFO)

# Console handler
ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
formatter = logging.Formatter('%(message)s')
ch.setFormatter(formatter)
logger.addHandler(ch)

# File handler
fh = logging.FileHandler("alerts.log")
fh.setLevel(logging.INFO)
fh.setFormatter(logging.Formatter('%(asctime)s - %(message)s'))
logger.addHandler(fh)


class AlertManager:
    """
    Handles formatting and delivery of alerts.
    Currently supports: Console, Log file.
    Future: Telegram, Slack, etc.
    """
    def __init__(self, state_file="alerts_history.pkl"):
        self.state_file = state_file
        self.last_alert_time = {} # Dedup buffer: market_id -> timestamp
        self.history = [] # List of recent alerts for dashboard
        self.load_state()

    def send_alert(self, surge_data: Dict[str, Any], market_data: Dict[str, Any]):
        """
        Formats and sends the alert.
        """
        # Dedup: Don't spam the same market/outcome alert within 2 minutes unless it's a huge new update
        key = f"{surge_data['market_id']}_{surge_data['outcome_id']}"
        now = time.time()
        if key in self.last_alert_time:
            if now - self.last_alert_time[key] < 120: # 2 mins cooldown
                return
                
        self.last_alert_time[key] = now
        
        # Format
        # 🚨 POLYMARKET SURGE DETECTED
        # Market: Will X be indicted before March?
        # Side: YES
        # Price: 0.34 → 0.48 (+14pp)
        # Time: 4m 12s
        # Volume (5m): $92,400 (Approx)
        # Message: ...
        
        outcome_label = "YES" # Approximation, or derived from data
        if "outcome_id" in surge_data:
             # Try to map outcome ID to YES/NO if possible, or just use ID
             # For simpler logic, we might just pass 'YES' or 'NO' if we know it from the caller 
             pass
             
        title = market_data.get("question", "Unknown Market")
        start = surge_data['start_price']
        end = surge_data['end_price']
        delta = end - start
        
        # Determine side (simplified assumption: usually index 0 is Long/Yes in CLOB or need mapping)
        # In Gamma: outcomes ["Yes", "No"]. 
        # We will let the main loop figure out specific Outcome Name if possible, 
        # or just report the movement.
        
        os_id_short = surge_data['outcome_id'][-6:] + "..."
        alert_msg = (
            f"\n🚨 POLYMARKET SURGE DETECTED 🚨\n"
            f"------------------------------------\n"
            f"Market: {title}\n"
            f"ID: {os_id_short}\n"
            f"Price: {start:.2f} → {end:.2f} ({delta:+.2f})\n"
            f"Type: {surge_data['type']}\n"
            f"Details: {surge_data.get('message', '')}\n"
            f"Liquid: {market_data.get('volume24hr', 'N/A')}\n"
            f"------------------------------------\n"
        )
        
        # Store rich data for dashboard
        alert_record = {
            "timestamp": now,
            "title": title,
            "market_id": surge_data['market_id'],
            "outcome_id": os_id_short,
            "start_price": start,
            "end_price": end,
            "delta": delta,
            "type": surge_data['type'],
            "message": surge_data.get('message', ''),
            "volume": market_data.get('volume24hr', 'N/A'),
            "event_slug": market_data.get("event_slug"),
            "outcome_name": surge_data.get("outcome_name", "outcome")
        }
        self.history.insert(0, alert_record)
        if len(self.history) > 50:
             self.history.pop()

        # Save state
        self.save_state()

        # Send
        logger.info(alert_msg)
        
        # TODO: Add Telegram bot dispatch here
        # self.telegram_bot.send_message(alert_msg) 

    def save_state(self):
        import pickle
        try:
            with open(self.state_file, 'wb') as f:
                pickle.dump(self.history, f)
        except Exception as e:
            logger.error(f"Failed to save alerts history: {e}")

    def load_state(self):
        import pickle
        import os
        if not os.path.exists(self.state_file):
            return
        try:
            with open(self.state_file, 'rb') as f:
                self.history = pickle.load(f)
            logger.info(f"Loaded {len(self.history)} historical alerts.")
        except Exception as e:
            logger.error(f"Failed to load alerts history: {e}")
