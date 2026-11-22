# ruff: noqa: S101

from src.get_tracker_data import release_group_tracker_order
from src.meta import Meta
from web_ui.server import _build_config_items


def test_group_preference_moves_aither_before_normal_fallback():
    meta = Meta({"tag": "-Kitsune"})
    assert release_group_tracker_order(
        meta,
        {"kitsune": ["AITHER", "AITHER", "UNKNOWN"]},
        ["HDBITS", "AITHER", "BLUTOPIA"],
        available={"AITHER", "BLUTOPIA"},
    ) == ["AITHER", "HDBITS", "BLUTOPIA"]


def test_group_matching_ignores_case_and_leading_hyphens():
    meta = Meta({"tag": "-KITSUNE"})
    assert release_group_tracker_order(meta, {"--kitsune": "BLU"}, ["AITHER", "BLUTOPIA"]) == ["BLUTOPIA", "AITHER"]


def test_unconfigured_or_disabled_preference_falls_back_normally():
    meta = Meta({"tag": "-Kitsune"})
    normal = ["AITHER", "BLUTOPIA"]
    assert release_group_tracker_order(meta, {"Kitsune": ["AITHER"]}, normal, available=set()) == normal
    assert release_group_tracker_order(meta, {"Other": ["AITHER"]}, normal) == normal
    assert release_group_tracker_order(meta, {"Kitsune": {"tracker": "AITHER"}}, normal) == normal


def test_webui_keeps_group_order_setting_visible():
    items = _build_config_items(
        {"release_group_metadata_order": {}},
        {"release_group_metadata_order": {"Kitsune": ["AITHER"]}},
        {},
        {},
        ["DEFAULT"],
    )
    setting = next(item for item in items if item["key"] == "release_group_metadata_order")
    assert setting["children"][0]["key"] == "Kitsune"
    assert setting["children"][0]["value"] == ["AITHER"]


def test_invalid_group_or_duplicate_provider_does_not_drop_fallbacks():
    normal = ["HDBITS", "AITHER", "BLUTOPIA"]
    assert release_group_tracker_order(Meta({"tag": ""}), {"Kitsune": ["AITHER"]}, normal) == normal
    assert release_group_tracker_order(Meta({"tag": "-Kitsune"}), {"Kitsune": ["BLU", "BLUTOPIA"]}, normal) == [
        "BLUTOPIA",
        "HDBITS",
        "AITHER",
    ]
