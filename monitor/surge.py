import logging
import numpy as np
from collections import deque
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

class SurgeDetector:
    """
    Core detection logic for Polymarket price surges.
    Implements rules for Fast Probability Jump, Abnormal Velocity, and Liquidity-Weighted Surge.
    """
    def __init__(self, history_window_minutes: int = 15):
        self.history_window_minutes = history_window_minutes
        # Structure: history[market_id][outcome_id] = deque([(timestamp, price, volume), ...])
        self.history: Dict[str, Dict[str, deque]] = {}
        
        # Thresholds
        self.JUMP_THRESHOLD = 0.08  # Rule A: +8pp jump
        self.VELOCITY_MULTIPLIER = 3.0 # Rule B: 3x rolling avg velocity
        self.LIQUIDITY_FACTOR_THRESHOLD = 50000 # Rule C: Experimental volume * price_change threshold (e.g. $50k * 0.01 change? Needs tuning)
        # Note: Rule C "price_change * volume_5min > threshold" - let's interpret volume_5min as $ volume.
        # If price moves 0.01 (1%) and volume is $100k, score is 1000. 
        # If price moves 0.10 (10%) and volume is $10k, score is 1000.
        # User example: $92,400 vol. 
        
    def add_price_point(self, market_id: str, outcome_id: str, price: float, volume_24h: float = 0, timestamp: float = 0):
        """
        Ingests a new data point.
        """
        if market_id not in self.history:
            self.history[market_id] = {}
        if outcome_id not in self.history[market_id]:
            self.history[market_id][outcome_id] = deque()
            
        dq = self.history[market_id][outcome_id]
        
        # Add new point
        dq.append((timestamp, price, volume_24h))
        
        # Prune old points
        cutoff_time = timestamp - (self.history_window_minutes * 60)
        while dq and dq[0][0] < cutoff_time:
            dq.popleft()
            
    def check_surge(self, market_id: str, outcome_id: str, is_new_market: bool = False) -> Optional[Dict]:
        """
        Evaluates rules against the current history buffer.
        Returns a dict with surge details if detected, else None.
        """
        if market_id not in self.history or outcome_id not in self.history[market_id]:
            return None
            
        dq = self.history[market_id][outcome_id]
        if len(dq) < 2:
            return None
            
        curr_ts, curr_price, curr_vol = dq[-1]
        
        # 1. Get comparators (5 mins ago, or oldest available if < 5m but > 1m)
        five_min_ago_ts = curr_ts - 300
        # Find point closest to 5 mins ago
        past_point = None
        for i in range(len(dq)):
            if dq[i][0] >= five_min_ago_ts:
                past_point = dq[i]
                break
                
        if not past_point:
            # Should not happen if history management is correct, but safe fallback
            past_point = dq[0]
            
        past_ts, past_price, past_vol = past_point
        
        time_delta = curr_ts - past_ts
        if time_delta < 30: # Need at least 30s of data to judge surge meaningfully?
            return None
            
        price_change = curr_price - past_price
        abs_price_change = abs(price_change)
        
        # --- Rule A: Fast Probability Jump ---
        # abs(price_now - price_5min_ago) >= 0.08
        if abs_price_change >= self.JUMP_THRESHOLD:
            return {
                "type": "FAST_JUMP",
                "market_id": market_id,
                "outcome_id": outcome_id,
                "price_change": price_change,
                "start_price": past_price,
                "end_price": curr_price,
                "time_window": time_delta,
                "message": f"Price jumped {price_change:+.2f} in {time_delta:.0f}s"
            }
            
        # --- Rule B: Abnormal Velocity ---
        # price_change_per_min > 3x rolling_average_velocity
        # This requires calculating a baseline velocity from the window BEFORE the current spike.
        # Let's say: compare last 1 min velocity vs prior 14 mins avg velocity.
        
        # Simplified for now: 
        # 1. Calc current velocity (last 1 min window for immediate surge)
        # Find point closest to 1 min ago
        one_min_ago_ts = curr_ts - 60
        near_point = None
        for i in range(len(dq)-2, -1, -1):
            if dq[i][0] <= one_min_ago_ts:
                 near_point = dq[i]
                 # If we found one just before 1 min, good. 
                 # If we don't have enough granularity, closest might be far back? 
                 # If we can't find exact 1 min, just take the immediate last point if it's close enough?
                 # Let's try to find point strictly within last 2 mins but at least 30s ago?
                 break
        
        # Fallback: if no point exactly 1 min ago, use the point from check A (5 min) 
        # BUT ideally we want the last step velocity.
        if len(dq) >= 2:
            last_dt = curr_ts - dq[-2][0]
            if last_dt > 0:
                last_dp = abs(curr_price - dq[-2][1])
                curr_velocity = last_dp / (last_dt / 60)
            else:
                curr_velocity = 0
        else:
             curr_velocity = 0
        
        # 2. Calc rolling avg velocity
        pass # loop below handles it

        # Implementation:
        deltas = []
        for i in range(1, len(dq)):
            dt = dq[i][0] - dq[i-1][0]
            if dt > 0:
                dp = abs(dq[i][1] - dq[i-1][1])
                velocity = dp / (dt / 60) # change per minute
                deltas.append(velocity)
                
        if deltas:
            avg_velocity = np.mean(deltas)
            # Avoid div by zero or noise on flat markets
            if avg_velocity > 0.001: 
                if curr_velocity > (avg_velocity * self.VELOCITY_MULTIPLIER) and curr_velocity > 0.05: # Min threshold to avoid noise
                    return {
                        "type": "ABNORMAL_VELOCITY",
                        "market_id": market_id,
                        "outcome_id": outcome_id,
                        "price_change": price_change,
                         "start_price": past_price,
                        "end_price": curr_price,
                        "current_velocity": curr_velocity,
                        "avg_velocity": avg_velocity,
                        "time_window": time_delta,
                        "message": f"Velocity {curr_velocity:.2f}/min > 3x Avg ({avg_velocity:.2f})"
                    }

        # --- Rule C: Liquidity-Weighted Surge ---
        # price_change * volume_5min > threshold
        # We don't have granular volume buckets unless we track volume delta. 
        # Gamma gives "volume24hr". We can approximate volume_current_check by tracking change in volume24hr
        # OR just use the user's heuristic notion. 
        # If we are tracking volume_24h in add_price_point, we can calc volume_delta.
        
        volume_delta = curr_vol - past_vol
        if volume_delta < 0: volume_delta = 0 # reset or data drift protection
        
        liquidity_score = abs_price_change * volume_delta
        
        # Tunable threshold. Example: 0.05 change * $10,000 vol = 500. 
        # 0.02 * $100,000 = 2000.
        # User suggested: "price_change * volume_5min > threshold"
        # Let's set a conservative starter threshold.
        LIQUIDITY_SCORE_THRESHOLD = 500 # eg 0.05 * $10k
        
        if liquidity_score > LIQUIDITY_SCORE_THRESHOLD:
             return {
                "type": "LIQUIDITY_SURGE",
                "market_id": market_id,
                "outcome_id": outcome_id,
                "price_change": price_change,
                 "start_price": past_price,
                "end_price": curr_price,
                "volume_delta": volume_delta,
                "score": liquidity_score,
                "time_window": time_delta,
                "message": f"High impact move: score {liquidity_score:.0f} (Vol ${volume_delta:,.0f})"
            }

        # --- Rule D: Whale Watcher (New Markets) ---
        # If market is < 24h old and sees > $2k volume inflow in short window
        if is_new_market and volume_delta > 2000:
             return {
                "type": "WHALE_WATCH",
                "market_id": market_id,
                "outcome_id": outcome_id,
                "price_change": price_change,
                "start_price": past_price,
                "end_price": curr_price,
                "volume_delta": volume_delta,
                "time_window": time_delta,
                "message": f"🐋 WHALE: +${volume_delta:,.0f} Vol in {time_delta:.0f}s"
            }

    def get_sparkline_data(self, market_id: str, outcome_id: str, num_points: int = 20) -> Dict:
        """
        Returns sampled history for visualization and 1h change.
        """
        if market_id not in self.history or outcome_id not in self.history[market_id]:
            return {"points": [], "change_1h": 0.0}
            
        dq = self.history[market_id][outcome_id]
        if not dq:
            return {"points": [], "change_1h": 0.0}
            
        # 1. 1h Change
        curr_ts, curr_price, _ = dq[-1]
        one_hour_ago = curr_ts - 3600
        
        # Find closest point to 1h ago (or oldest point)
        oldest_ts, oldest_price, _ = dq[0]
        ref_price = oldest_price
        
        for p in dq:
            if p[0] >= one_hour_ago:
                ref_price = p[1]
                break
                
        change_1h = curr_price - ref_price
        
        # 2. Resample points for sparkline
        # Simple implementation: just take every Nth point or last N points
        # To make it look good, we want the last N points regardless of time, 
        # but time-spaced is better. Let's just return the last N raw points for now.
        
        raw_points = [p[1] for p in dq]
        if len(raw_points) > num_points:
            # Resample linearly
            indices = np.linspace(0, len(raw_points)-1, num_points).astype(int)
            points = [raw_points[i] for i in indices]
        else:
            points = raw_points
            
        return {
            "points": points,
            "change_1h": change_1h,
            "pct_change_1h": (change_1h / ref_price * 100) if ref_price > 0 else 0
        }

    def save_state(self, filename: str = "surge_history.pkl"):
        """Saves history to disk."""
        import pickle
        try:
            with open(filename, 'wb') as f:
                pickle.dump(self.history, f)
        except Exception as e:
            logger.error(f"Failed to save state: {e}")

    def load_state(self, filename: str = "surge_history.pkl"):
        """Loads history from disk."""
        import pickle
        import os
        if not os.path.exists(filename):
            return
        try:
            with open(filename, 'rb') as f:
                self.history = pickle.load(f)
            logger.info(f"Loaded history for {len(self.history)} markets")
        except Exception as e:
            logger.error(f"Failed to load state: {e}")

