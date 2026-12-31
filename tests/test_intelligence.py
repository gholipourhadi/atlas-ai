import unittest
from atlas.intelligence import detect, diagnose

class IntelligenceTests(unittest.TestCase):
    def test_warmup(self):
        self.assertEqual(detect([1], 100)["status"], "insufficient_history")
    def test_constant_baseline(self):
        self.assertEqual(detect([10]*8, 10)["status"], "normal")
        self.assertEqual(detect([10]*8, 30)["status"], "anomaly")
    def test_robustness(self):
        self.assertEqual(detect([10]*8+[1000], 10)["status"], "normal")
    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            detect([1]*8, float("nan"))
    def test_root(self):
        result = diagnose({"api":["db"], "worker":["api"]}, ["db","api","worker"])
        self.assertEqual(result[0]["candidate"], "db")
        self.assertEqual(result[0]["affected_downstream"], ["api","worker"])
    def test_cycle(self):
        result = diagnose({"a":["b"],"b":["a"]}, ["a","b"])
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["interpretation"], "hypothesis_only")
