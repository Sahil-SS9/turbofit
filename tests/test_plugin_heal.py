"""Registration heals: the provider must reach profile homes, not the active one N times."""

from __future__ import annotations

import yaml

from plugin_tools import _save_configuration_to_all_homes, ensure_provider_registered


def _home(tmp_path, monkeypatch):
    home = tmp_path / "hermes"
    (home / "profiles" / "turbosouth").mkdir(parents=True)
    (home / "profiles" / "turbosouth" / "config.yaml").write_text(
        "model: turbosouth-only\n", encoding="utf-8"
    )
    monkeypatch.setenv("HERMES_HOME", str(home))
    return home


def test_every_home_gets_a_turbofit_provider(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)

    touched = ensure_provider_registered(base_url="http://127.0.0.1:8091/v1")

    assert len(touched) == 2
    for config in (home / "config.yaml", home / "profiles/turbosouth/config.yaml"):
        payload = yaml.safe_load(config.read_text())
        assert payload["providers"]["turbofit"]["api"] == "http://127.0.0.1:8091/v1"


def test_the_heal_is_idempotent(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)

    ensure_provider_registered(base_url="http://127.0.0.1:8091/v1")
    assert ensure_provider_registered(base_url="http://127.0.0.1:8091/v1") == []


def test_the_heal_keeps_what_was_already_in_a_profile(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)

    ensure_provider_registered(base_url="http://127.0.0.1:8091/v1")

    payload = yaml.safe_load((home / "profiles/turbosouth/config.yaml").read_text())
    assert payload["model"] == "turbosouth-only"
    assert "turbofit" in payload["providers"]


def test_a_home_already_wired_to_the_gateway_is_left_byte_for_byte(tmp_path, monkeypatch):
    # A user-named provider on the same gateway (e.g. custom:turbofit-local) already serves
    # Turbofit; adding providers.turbofit made the /model picker list the gateway twice, and
    # the rewrite reformatted the user's whole config on every start.
    home = _home(tmp_path, monkeypatch)
    keyed = (
        "# keep me\n"
        "providers:\n"
        "  custom:turbofit-local:\n"
        "    base_url: http://127.0.0.1:8091/v1/\n"
        "    default_model: auto\n"
        "fallback_providers:\n"
        "  - provider: custom:turbofit-local\n"
        "    model: active:main\n"
    )
    (home / "config.yaml").write_text(keyed, encoding="utf-8")
    legacy = "custom_providers:\n- name: local\n  base_url: http://127.0.0.1:8091\n"
    (home / "profiles" / "turbosouth" / "config.yaml").write_text(legacy, encoding="utf-8")

    assert ensure_provider_registered(base_url="http://127.0.0.1:8091/v1") == []
    assert (home / "config.yaml").read_text(encoding="utf-8") == keyed
    assert (home / "profiles/turbosouth/config.yaml").read_text(encoding="utf-8") == legacy


def test_a_provider_on_a_different_host_does_not_count_as_wired(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    (home / "config.yaml").write_text(
        "providers:\n  spark:\n    base_url: http://100.67.226.1:8888/v1\n", encoding="utf-8"
    )

    ensure_provider_registered(base_url="http://127.0.0.1:8091/v1")

    payload = yaml.safe_load((home / "config.yaml").read_text())
    assert payload["providers"]["turbofit"]["api"] == "http://127.0.0.1:8091/v1"
    assert payload["providers"]["spark"]["base_url"] == "http://100.67.226.1:8888/v1"


def test_fanning_a_configuration_out_writes_distinct_homes(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)

    _save_configuration_to_all_homes({"providers": {"turbofit": {"api": "http://x/v1"}}})

    default = yaml.safe_load((home / "config.yaml").read_text())
    profile = yaml.safe_load((home / "profiles/turbosouth/config.yaml").read_text())
    assert default["providers"]["turbofit"]["api"] == "http://x/v1"
    assert profile["providers"]["turbofit"]["api"] == "http://x/v1"
    # The profile keeps its own identity -- the old stub rewrote one file N times.
    assert profile["model"] == "turbosouth-only"
