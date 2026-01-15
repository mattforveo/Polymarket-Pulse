import unittest
from monitor.surge import SurgeDetector
from collections import deque

class TestSurgeDetector(unittest.TestCase):
    def setUp(self):
        self.detector = SurgeDetector(history_window_minutes=15)
        self.market_id = "m1"
        self.outcome_id = "o1"
    
    def test_rule_a_fast_jump(self):
        # Baseline
        self.detector.add_price_point(self.market_id, self.outcome_id, 0.50, 1000, timestamp=1000)
        
        # 4 mins later, jump +0.09 (Threshold is 0.08)
        self.detector.add_price_point(self.market_id, self.outcome_id, 0.59, 1000, timestamp=1240)
        
        surge = self.detector.check_surge(self.market_id, self.outcome_id)
        self.assertIsNotNone(surge)
        self.assertEqual(surge['type'], "FAST_JUMP")
        self.assertAlmostEqual(surge['price_change'], 0.09)

    def test_rule_a_no_trigger_under_threshold(self):
        self.detector.add_price_point(self.market_id, self.outcome_id, 0.50, 1000, timestamp=1000)
        self.detector.add_price_point(self.market_id, self.outcome_id, 0.57, 1000, timestamp=1240) # +0.07
        
        surge = self.detector.check_surge(self.market_id, self.outcome_id)
        self.assertIsNone(surge)

    def test_rule_b_velocity(self):
        # Establish low velocity baseline
        # 0.50 -> 0.51 over 10 mins (0.001/min)
        ts = 1000
        price = 0.50
        for i in range(10):
            self.detector.add_price_point(self.market_id, self.outcome_id, price, 1000, timestamp=ts)
            ts += 60
            price += 0.001
            
        # Suddenly spike: 0.51 -> 0.57 in 1 min (0.06/min)
        # Avg velocity was small (~0.001). 0.06 is > 3x avg.
        self.detector.add_price_point(self.market_id, self.outcome_id, 0.57, 1000, timestamp=ts)
        
        surge = self.detector.check_surge(self.market_id, self.outcome_id)
        # Note: Depending on implementation details (using whole window avg), this should trigger.
        # But our implementation also has a minimum velocity check (>0.05). 0.06 > 0.05.
        self.assertIsNotNone(surge)
        self.assertEqual(surge['type'], "ABNORMAL_VELOCITY")

    def test_rule_c_liquidity(self):
        # Move small price but HUGE volume delta proxy (though our implementation uses total volume checks mostly currently?)
        # Implementation: liquidity_score = abs_price_change * volume_delta
        # Let's verify.
        
        self.detector.add_price_point(self.market_id, self.outcome_id, 0.50, 10000, timestamp=1000)
        # Price moves 0.05 (no rule A) but volume jumps +20,000
        # Score = 0.05 * 20000 = 1000. Threshold is 500.
        self.detector.add_price_point(self.market_id, self.outcome_id, 0.55, 30000, timestamp=1100)
        
        surge = self.detector.check_surge(self.market_id, self.outcome_id)
        self.assertIsNotNone(surge)
        self.assertEqual(surge['type'], "LIQUIDITY_SURGE")

if __name__ == '__main__':
    unittest.main()
