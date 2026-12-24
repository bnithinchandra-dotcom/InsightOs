from app.resource_policy import hardware_profile


def test_resource_profiles_are_bounded(monkeypatch):
    monkeypatch.setenv("INSIGHTOS_TEST_RAM_GB", "8")
    profile = hardware_profile()
    assert profile.profile in {"8gb_constrained", "unsupported_below_8gb"}
    assert profile.max_concurrent_requests >= 1
    assert profile.resident_model_policy == "one_model_on_demand"
