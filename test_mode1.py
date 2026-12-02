import unittest

import numpy as np

from mode1 import evaluate_mode1, parse_waypoints, simulate_flight


class Mode1Tests(unittest.TestCase):
    def test_sink_rate_threshold_bands_and_edges(self):
        self.assertIsNone(evaluate_mode1(49.9, -5000).sink_rate_threshold_fpm)
        self.assertIsNotNone(evaluate_mode1(50, -5000).sink_rate_threshold_fpm)
        self.assertAlmostEqual(
            evaluate_mode1(1000, -5000).sink_rate_threshold_fpm,
            -((1000 + 481.5) / 0.4727),
        )
        self.assertAlmostEqual(
            evaluate_mode1(1000.1, -5000).sink_rate_threshold_fpm,
            -((1000.1 + 1429) / 0.7749),
        )
        self.assertIsNotNone(evaluate_mode1(2450, -5000).sink_rate_threshold_fpm)
        self.assertIsNone(evaluate_mode1(2450.1, -5000).sink_rate_threshold_fpm)

    def test_pull_up_preempts_sink_rate_output(self):
        result = evaluate_mode1(700, -4000)
        self.assertTrue(result.sink_rate_condition)
        self.assertTrue(result.pull_up)
        self.assertFalse(result.sink_rate)

    def test_sink_rate_only_and_clear_states(self):
        sink_only = evaluate_mode1(1500, -4000)
        self.assertTrue(sink_only.sink_rate)
        self.assertFalse(sink_only.pull_up)
        clear = evaluate_mode1(1500, -1000)
        self.assertFalse(clear.sink_rate)
        self.assertFalse(clear.pull_up)

    def test_rejects_non_finite_inputs(self):
        with self.assertRaises(ValueError):
            evaluate_mode1(float("nan"), -1000)

    def test_waypoint_parser_validates_order_and_start(self):
        self.assertEqual(parse_waypoints("0, 1200\n10, 800")[0], [0.0, 10.0])
        with self.assertRaises(ValueError):
            parse_waypoints("1, 1200\n10, 800")
        with self.assertRaises(ValueError):
            parse_waypoints("0, 1200\n0, 800")

    def test_simulation_is_repeatable_and_filter_reduces_noise(self):
        arguments = {
            "duration_s": 30,
            "delta_s": 0.5,
            "waypoint_times_s": [0, 15, 30],
            "waypoint_altitudes_ft": [2000, 700, 500],
        }
        first = simulate_flight(**arguments)
        second = simulate_flight(**arguments)
        np.testing.assert_array_equal(first["altitude_filtered_ft"], second["altitude_filtered_ft"])
        raw_error = np.mean(np.abs(first["altitude_measured_ft"] - first["altitude_true_ft"]))
        filtered_error = np.mean(np.abs(first["altitude_filtered_ft"] - first["altitude_true_ft"]))
        self.assertLess(filtered_error, raw_error)
        self.assertTrue(first["pull_up"].any())


if __name__ == "__main__":
    unittest.main()
