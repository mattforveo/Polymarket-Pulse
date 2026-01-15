import pytest
from shared.models import Market
from trade_bot.filters import MarketFilter
from datetime import datetime, timedelta

def test_market_filter_resolution_date():
    mf = MarketFilter()
    now = datetime.now()
    
    # Valid market (30 days out)
    valid_market = Market(
        id="1", condition_id="c1", question="q1", outcomes=[], outcome_prices=[], 
        volume=100000, liquidity=100000, end_date=now + timedelta(days=30), category="cat"
    )
    assert mf.check_resolution_date(valid_market) == True

    # Invalid market (too soon, 1 day)
    soon_market = Market(
        id="2", condition_id="c2", question="q2", outcomes=[], outcome_prices=[], 
        volume=100000, liquidity=100000, end_date=now + timedelta(days=1), category="cat"
    )
    assert mf.check_resolution_date(soon_market) == False

    # Invalid market (too far, 100 days)
    far_market = Market(
        id="3", condition_id="c3", question="q3", outcomes=[], outcome_prices=[], 
        volume=100000, liquidity=100000, end_date=now + timedelta(days=100), category="cat"
    )
    assert mf.check_resolution_date(far_market) == False
