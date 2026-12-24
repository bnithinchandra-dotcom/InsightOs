from __future__ import annotations

import os
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class HardwareProfile:
    profile: str
    total_ram_gb: int
    available_ram_gb: int
    max_concurrent_requests: int
    max_csv_rows: int
    max_csv_mb: int
    resident_model_policy: str


def detect_physical_ram_gb() -> int:
    try:
        import psutil
        return max(1, int(psutil.virtual_memory().total / (1024 ** 3)))
    except Exception:
        return max(1, int(os.environ.get("INSIGHTOS_TEST_RAM_GB", "8")))


def detect_available_ram_gb() -> int:
    try:
        import psutil
        return max(1, int(psutil.virtual_memory().available / (1024 ** 3)))
    except Exception:
        return detect_physical_ram_gb()


def hardware_profile() -> HardwareProfile:
    total = detect_physical_ram_gb()
    available = min(detect_available_ram_gb(), total)
    if total < 8:
        return HardwareProfile(
            profile="unsupported_below_8gb",
            total_ram_gb=total,
            available_ram_gb=available,
            max_concurrent_requests=1,
            max_csv_rows=100_000,
            max_csv_mb=50,
            resident_model_policy="one_model_on_demand",
        )
    if total < 16:
        return HardwareProfile(
            profile="8gb_constrained",
            total_ram_gb=total,
            available_ram_gb=available,
            max_concurrent_requests=1,
            max_csv_rows=250_000,
            max_csv_mb=75,
            resident_model_policy="one_model_on_demand",
        )
    if total < 32:
        return HardwareProfile(
            profile="16gb_primary",
            total_ram_gb=total,
            available_ram_gb=available,
            max_concurrent_requests=2,
            max_csv_rows=1_000_000,
            max_csv_mb=150,
            resident_model_policy="one_model_on_demand",
        )
    return HardwareProfile(
        profile="32gb_capacity",
        total_ram_gb=total,
        available_ram_gb=available,
        max_concurrent_requests=3,
        max_csv_rows=2_000_000,
        max_csv_mb=300,
        resident_model_policy="one_model_on_demand",
    )


def resource_profile_payload() -> dict:
    profile = hardware_profile()
    payload = asdict(profile)
    payload["minimum_ram_gb"] = 8
    payload["recommended_ram_gb"] = 16
    payload["model_residency"] = "No simultaneous model residency; release after each inference."
    return payload
