#!/usr/bin/env python3
"""Tests for analyze.py."""
import unittest

import analyze


class PercentileTest(unittest.TestCase):
    def test_single_value(self):
        self.assertEqual(analyze.percentile([5], 95), 5)

    def test_median_interpolates(self):
        self.assertEqual(analyze.percentile([1, 2, 3, 4], 50), 2.5)

    def test_p95_interpolates(self):
        self.assertAlmostEqual(analyze.percentile(range(1, 21), 95), 19.05)

    def test_empty(self):
        self.assertIsNone(analyze.percentile([], 95))


class EffectiveInputTest(unittest.TestCase):
    def test_cached_input_weighted_at_ten_percent(self):
        row = {"input_tokens": "1000", "cached_input_tokens": "800"}
        self.assertAlmostEqual(analyze.effective_input(row), 280.0)


if __name__ == "__main__":
    unittest.main()
