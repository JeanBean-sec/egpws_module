"""Headless Mode 1 alert calculations and a synthetic Kalman-filtered flight stream."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class Mode1Result:
    """Mode 1 alert states and the applicable descent-rate thresholds."""

    sink_rate_condition: bool
    sink_rate: bool
    pull_up: bool
    sink_rate_threshold_fpm: float | None
    pull_up_threshold_fpm: float | None


def _validate_finite(**values: float) -> None:
    for name, value in values.items():
        if not isfinite(value):
            raise ValueError("{} must be a finite number".format(name))


def sink_rate_threshold(altitude_agl_ft: float) -> float | None:
    """Return the Mode 1 Sink Rate threshold in ft/min, or None outside its bands."""
    _validate_finite(altitude_agl_ft=altitude_agl_ft)

    if 1000.0 < altitude_agl_ft <= 2450.0:
        return -((altitude_agl_ft + 1429.0) / 0.7749)
    if 50.0 <= altitude_agl_ft <= 1000.0:
        return -((altitude_agl_ft + 481.5) / 0.4727)
    return None


def pull_up_threshold(altitude_agl_ft: float) -> float | None:
    """Return the Mode 1 Pull Up threshold in ft/min, or None outside its bands."""
    _validate_finite(altitude_agl_ft=altitude_agl_ft)

    if 1000.0 < altitude_agl_ft <= 2450.0:
        return -((altitude_agl_ft + 400.0) / 0.40)
    if 485.0 <= altitude_agl_ft <= 1000.0:
        return -((altitude_agl_ft + 400.0) / 0.481)
    if 50.0 <= altitude_agl_ft < 485.0:
        return -((altitude_agl_ft + 400.0) / 0.216)
    return None


def evaluate_mode1(altitude_agl_ft: float, descent_rate_fpm: float) -> Mode1Result:
    """Evaluate Mode 1 using AGL altitude and vertical speed in ft/min.

    Descending rates are negative. Pull Up takes precedence over the externally
    visible Sink Rate alert, matching the original mode's output behavior.
    """
    _validate_finite(
        altitude_agl_ft=altitude_agl_ft,
        descent_rate_fpm=descent_rate_fpm,
    )
    sink_threshold = sink_rate_threshold(altitude_agl_ft)
    pull_threshold = pull_up_threshold(altitude_agl_ft)
    sink_condition = sink_threshold is not None and descent_rate_fpm <= sink_threshold
    pull_up = pull_threshold is not None and descent_rate_fpm <= pull_threshold

    return Mode1Result(
        sink_rate_condition=sink_condition,
        sink_rate=sink_condition and not pull_up,
        pull_up=pull_up,
        sink_rate_threshold_fpm=sink_threshold,
        pull_up_threshold_fpm=pull_threshold,
    )


def parse_waypoints(text: str) -> tuple[list[float], list[float]]:
    """Parse ``time_seconds, altitude_ft`` pairs from a multiline string."""
    times: list[float] = []
    altitudes: list[float] = []

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 2:
            raise ValueError("Line {} must contain time_seconds, altitude_ft".format(line_number))
        try:
            time_s, altitude_ft = (float(part) for part in parts)
        except ValueError as error:
            raise ValueError("Line {} contains a non-numeric value".format(line_number)) from error
        _validate_finite(time_s=time_s, altitude_ft=altitude_ft)
        if time_s < 0 or altitude_ft < 0:
            raise ValueError("Line {} values cannot be negative".format(line_number))
        times.append(time_s)
        altitudes.append(altitude_ft)

    if len(times) < 2:
        raise ValueError("Enter at least two altitude waypoints")
    if any(right <= left for left, right in zip(times, times[1:])):
        raise ValueError("Waypoint times must be strictly increasing")
    if times[0] != 0:
        raise ValueError("The first waypoint must start at 0 seconds")
    return times, altitudes


def simulate_flight(
    duration_s: float,
    delta_s: float,
    waypoint_times_s: Sequence[float],
    waypoint_altitudes_ft: Sequence[float],
    seed: int = 7,
    altitude_noise_ft: float = 18.0,
    rate_noise_fpm: float = 90.0,
    process_acceleration_ft_s2: float = 2.0,
) -> dict[str, np.ndarray]:
    """Generate noisy sensor observations and filter altitude/rate with a 2-state Kalman filter."""
    _validate_finite(
        duration_s=duration_s,
        delta_s=delta_s,
        altitude_noise_ft=altitude_noise_ft,
        rate_noise_fpm=rate_noise_fpm,
        process_acceleration_ft_s2=process_acceleration_ft_s2,
    )
    if duration_s <= 0 or delta_s <= 0:
        raise ValueError("duration_s and delta_s must be greater than zero")
    if altitude_noise_ft <= 0 or rate_noise_fpm <= 0 or process_acceleration_ft_s2 <= 0:
        raise ValueError("Noise and process-acceleration values must be greater than zero")
    if len(waypoint_times_s) != len(waypoint_altitudes_ft) or len(waypoint_times_s) < 2:
        raise ValueError("Provide matching time and altitude waypoint arrays with at least two points")
    if any(not isfinite(float(value)) for value in waypoint_times_s):
        raise ValueError("Waypoint times must be finite")
    if any(not isfinite(float(value)) for value in waypoint_altitudes_ft):
        raise ValueError("Waypoint altitudes must be finite")
    if waypoint_times_s[0] != 0 or any(
        right <= left for left, right in zip(waypoint_times_s, waypoint_times_s[1:])
    ):
        raise ValueError("Waypoint times must start at zero and be strictly increasing")
    if waypoint_times_s[-1] < duration_s:
        raise ValueError("The final waypoint must be at or after the simulation duration")
    if any(value < 0 for value in waypoint_altitudes_ft):
        raise ValueError("Waypoint altitudes cannot be negative")

    time_s = np.append(np.arange(0.0, duration_s, delta_s), duration_s)
    altitude_true = np.interp(time_s, waypoint_times_s, waypoint_altitudes_ft)
    rate_true_ft_s = np.gradient(altitude_true, time_s)
    rng = np.random.default_rng(seed)
    altitude_measured = altitude_true + rng.normal(0.0, altitude_noise_ft, len(time_s))
    rate_measured_ft_s = rate_true_ft_s + rng.normal(
        0.0, rate_noise_fpm / 60.0, len(time_s)
    )

    observation = np.eye(2)
    measurement_noise = np.diag(
        [altitude_noise_ft**2, (rate_noise_fpm / 60.0) ** 2]
    )
    state = np.array([altitude_measured[0], rate_measured_ft_s[0]])
    covariance = np.diag([altitude_noise_ft**2, (rate_noise_fpm / 60.0) ** 2])
    altitude_filtered = np.empty(len(time_s))
    rate_filtered_ft_s = np.empty(len(time_s))

    for index in range(len(time_s)):
        if index:
            step_s = time_s[index] - time_s[index - 1]
            transition = np.array([[1.0, step_s], [0.0, 1.0]])
            process_noise = process_acceleration_ft_s2**2 * np.array(
                [[step_s**4 / 4.0, step_s**3 / 2.0],
                 [step_s**3 / 2.0, step_s**2]]
            )
            state = transition @ state
            covariance = transition @ covariance @ transition.T + process_noise
        measurement = np.array([altitude_measured[index], rate_measured_ft_s[index]])
        innovation_covariance = observation @ covariance @ observation.T + measurement_noise
        kalman_gain = covariance @ observation.T @ np.linalg.inv(innovation_covariance)
        state = state + kalman_gain @ (measurement - observation @ state)
        covariance = (np.eye(2) - kalman_gain @ observation) @ covariance
        altitude_filtered[index], rate_filtered_ft_s[index] = state

    rate_true_fpm = rate_true_ft_s * 60.0
    rate_measured_fpm = rate_measured_ft_s * 60.0
    rate_filtered_fpm = rate_filtered_ft_s * 60.0
    results = [
        evaluate_mode1(float(altitude), float(rate))
        for altitude, rate in zip(altitude_filtered, rate_filtered_fpm)
    ]

    return {
        "time_s": time_s,
        "altitude_true_ft": altitude_true,
        "altitude_measured_ft": altitude_measured,
        "altitude_filtered_ft": altitude_filtered,
        "descent_rate_true_fpm": rate_true_fpm,
        "descent_rate_measured_fpm": rate_measured_fpm,
        "descent_rate_filtered_fpm": rate_filtered_fpm,
        "sink_rate": np.array([result.sink_rate for result in results]),
        "pull_up": np.array([result.pull_up for result in results]),
        "sink_rate_threshold_fpm": np.array([
            np.nan if result.sink_rate_threshold_fpm is None
            else result.sink_rate_threshold_fpm for result in results
        ]),
        "pull_up_threshold_fpm": np.array([
            np.nan if result.pull_up_threshold_fpm is None
            else result.pull_up_threshold_fpm for result in results
        ]),
    }
