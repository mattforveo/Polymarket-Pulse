import aiohttp
import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

class AsyncPolymarketClient:
    """
    Async Client for interacting with Polymarket Public APIs (Gamma & CLOB).
    High throughput using aiohttp.
    """
    GAMMA_API_URL = "https://gamma-api.polymarket.com"
    CLOB_API_URL = "https://clob.polymarket.com"

    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession(headers={
            "User-Agent": "PolymarketPulse/Async1.0",
            "Accept": "application/json"
        })
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def get_markets(self, limit: int = 20, tag_slug: str = "", order: str = "volume24hr", ascending: bool = False) -> List[Dict[str, Any]]:
        """
        Fetches markets via Events REST endpoint.
        """
        if not self.session: raise RuntimeError("Client not initialized (use 'async with')")
        
        params = {
            "closed": "false", 
            "limit": 50,
            "order": order,
            "ascending": "true" if ascending else "false"
        } 
        if tag_slug:
            params["tag_slug"] = tag_slug
            
        try:
            async with self.session.get(f"{self.GAMMA_API_URL}/events", params=params, timeout=10) as resp:
                resp.raise_for_status()
                events = await resp.json()
                
            all_markets = []
            for event in events:
                markets = event.get("markets", [])
                for m in markets:
                    m['event_slug'] = event.get('slug')
                    all_markets.append(m)
            
            # Sort by volume
            def get_vol(m):
                try: return float(m.get("volume24hr") or 0)
                except: return 0
            
            all_markets.sort(key=get_vol, reverse=True)
            return all_markets[:limit]
            
        except Exception as e:
            logger.error(f"Error fetching markets (tag={tag_slug}): {e}")
            return []

    async def get_price_for_token(self, token_id: str) -> Optional[Dict]:
        """
        Single async fetch for a token's book.
        """
        try:
            async with self.session.get(f"{self.CLOB_API_URL}/book", params={"token_id": token_id}, timeout=5) as resp:
                # 404 means no orderbook, which is fine, just ignore
                if resp.status == 404: return None
                if resp.status != 200: return None
                
                book = await resp.json()
                
                best_bid = float(book["bids"][0]["price"]) if book.get("bids") else 0.0
                best_ask = float(book["asks"][0]["price"]) if book.get("asks") else 0.0
                
                if best_bid > 0 and best_ask > 0: mid = (best_bid + best_ask) / 2
                elif best_bid > 0: mid = best_bid
                else: mid = best_ask
                
                return {
                    "token_id": token_id,
                    "price": mid,
                    "best_bid": best_bid,
                    "best_ask": best_ask,
                    "timestamp": datetime.now().timestamp()
                }
        except Exception as e:
            # Debug only to avoid spam
            # logger.debug(f"Failed to fetch {token_id}: {e}")
            return None

    async def get_prices_batch(self, token_ids: List[str]) -> Dict[str, Any]:
        """
        Concurrent fetch for all provided token IDs.
        Returns dict: { token_id: { price, bid, ask... } }
        """
        if not self.session: raise RuntimeError("Client not initialized")
        
        tasks = [self.get_price_for_token(tid) for tid in token_ids if tid]
        results = await asyncio.gather(*tasks)
        
        prices_map = {}
        for res in results:
            if res:
                prices_map[res["token_id"]] = res
                
        return prices_map
