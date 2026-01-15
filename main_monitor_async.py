import asyncio
import logging
import json
import os
import time
from datetime import datetime, timezone, timedelta
from monitor.async_client import AsyncPolymarketClient
from monitor.surge import SurgeDetector
from monitor.alerts import AlertManager

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("monitor_async.log")
    ]
)
logger = logging.getLogger("MainAsync")

async def main():
    logger.info("🚀 Starting Async Polymarket Monitor...")
    
    detector = SurgeDetector(history_window_minutes=30)
    detector.load_state()
    alerts = AlertManager()
    
    # State cache
    market_metadata_cache = {}

    async with AsyncPolymarketClient() as client:
        while True:
            try:
                start_time = time.time()
                logger.info("--- Starting Async Scan Cycle ---")
                
                # 1. Fetch Markets (Concurrent Category Fetch)
                limit_per_cat = 50
                
                # Parallel fetch for different categories
                task_pol = client.get_markets(limit=limit_per_cat, tag_slug="politics")
                task_cry = client.get_markets(limit=limit_per_cat, tag_slug="crypto")
                task_new = client.get_markets(limit=20, order="createdAt", ascending=False)
                task_end = client.get_markets(limit=20, order="endDate", ascending=True)
                task_vol = client.get_markets(limit=40, order="volume24hr", ascending=False)

                res_pol, res_cry, res_new, res_end, res_vol = await asyncio.gather(
                    task_pol, task_cry, task_new, task_end, task_vol
                )
                
                # Assign categories
                for m in res_pol: m['source_category'] = 'Politics'
                for m in res_cry: m['source_category'] = 'Crypto'
                for m in res_new: m['source_category'] = 'New'
                for m in res_end: m['source_category'] = 'Ending'
                for m in res_vol: m['source_category'] = 'Trending'
                
                # Merge logic: Specific categories take precedence over generic trending
                merged_map = {}
                for lst in [res_vol, res_pol, res_cry, res_new, res_end]:
                    for m in lst:
                        merged_map[m.get('id')] = m
                    
                unique_markets = list(merged_map.values())
                
                # Collect tokens
                tokens_to_poll = []
                token_to_market_map = {}
                
                for m in unique_markets:
                    m_id = m.get('conditionId') or m.get('id')
                    market_metadata_cache[m_id] = m
                    
                    # Parse clobTokenIds safely
                    clob_ids = m.get('clobTokenIds', [])
                    if isinstance(clob_ids, str):
                        try: clob_ids = json.loads(clob_ids)
                        except: clob_ids = []
                        
                    # Only take first 2 outcomes for binary/simple markets to keep volume manageable 
                    # (though async can handle more, let's stick to core outcomes)
                    for tid in clob_ids[:2]: 
                        if tid:
                            tokens_to_poll.append(tid)
                            token_to_market_map[tid] = m_id

                logger.info(f"Fetched {len(unique_markets)} markets. Polling {len(tokens_to_poll)} tokens...")
                
                # 2. Async Price Fetch
                # This is the magic part - fetch 300+ prices in < 2 seconds
                price_data_map = await client.get_prices_batch(tokens_to_poll)
                
                # 3. Process & Detect
                for tid, p_data in price_data_map.items():
                    m_id = token_to_market_map.get(tid)
                    if not m_id: continue
                    
                    market_info = market_metadata_cache.get(m_id, {})
                    
                    # Enrich Metadata
                    market_info['live_price'] = p_data['price']
                    market_info['best_bid'] = p_data['best_bid']
                    market_info['best_ask'] = p_data['best_ask']
                    
                    if p_data['price'] > 0:
                        spread = p_data['best_ask'] - p_data['best_bid']
                        market_info['spread'] = spread
                        market_info['spread_pct'] = (spread / p_data['price']) * 100
                    else:
                        market_info['spread'] = 0
                        market_info['spread_pct'] = 0
                        
                    # Feed Detector
                    detector.add_price_point(
                        market_id=m_id,
                        outcome_id=tid,
                        price=p_data['price'],
                        timestamp=p_data['timestamp'],
                        volume_24h=float(market_info.get('volume24hr', 0) or 0)
                    )
                    
                    # Get Sparklines
                    hist = detector.get_sparkline_data(m_id, tid)
                    market_info['sparkline'] = hist['points']
                    market_info['change_1h'] = hist['change_1h']
                    market_info['pct_change_1h'] = hist['pct_change_1h']
                    
                    # Calculate New Market Status
                    is_new = False
                    created_at_str = market_info.get('createdAt')
                    if created_at_str:
                        try:
                            # Handle ISO format '2025-12-21T13:00:13.183494Z'
                            # Python 3.11+ handles Z correctly with fromisoformat, but let's be safe
                            dt = datetime.fromisoformat(created_at_str.replace('Z', '+00:00'))
                            if (datetime.now(timezone.utc) - dt) < timedelta(hours=24):
                                is_new = True
                        except Exception:
                            pass

                    # Check Surge
                    surge = detector.check_surge(m_id, tid, is_new_market=is_new)
                    if surge:
                         # Resolve Outcome Name
                         try:
                             c_ids = market_info.get('clobTokenIds')
                             if isinstance(c_ids, str): c_ids = json.loads(c_ids)
                             
                             out_names = market_info.get('outcomes')
                             if isinstance(out_names, str): out_names = json.loads(out_names)
                             
                             if tid in c_ids:
                                 idx = c_ids.index(tid)
                                 if idx < len(out_names):
                                     surge['outcome_name'] = out_names[idx]
                         except:
                             pass
                             
                         alerts.send_alert(surge, market_info)

                # 4. Dump State
                state = {
                    "last_updated": time.time(),
                    "status": "active (async)",
                    "markets_count": len(unique_markets),
                    "tokens_tracked": len(tokens_to_poll),
                    "scanned_markets": unique_markets,
                    "recent_alerts": alerts.history
                }
                
                with open("dashboard_state.tmp", "w") as f:
                    json.dump(state, f)
                os.replace("dashboard_state.tmp", "dashboard_state.json")
                
                # Persist History
                detector.save_state()
                
                elapsed = time.time() - start_time
                logger.info(f"✅ Async Cycle Complete. Scanned {len(unique_markets)} mkts / {len(tokens_to_poll)} tokens in {elapsed:.2f}s")
                
                # High-frequency streaming mode
                await asyncio.sleep(0.5)
                
            except Exception as e:
                logger.error(f"Cycle Error: {e}")
                await asyncio.sleep(10)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
