# ruff: noqa: S101
import asyncio
from unittest.mock import AsyncMock, Mock, patch

import pytest

from src.meta import Meta
from src.slot_rules.models import Verdict
from src.slot_rules.profile import profile_from_entry
from src.slot_rules.registry import evaluate_slots
from src.slot_rules.trackers.beyondhd import BeyondHDSlotRules
from src.trackers.beyondhd import BEYONDHD


def release(traits, group="OLD"):
    return profile_from_entry({"name": f"Example.2020.{traits}-{group}"})


@pytest.mark.parametrize(
    "candidate,site,expected",
    [
        ("1080p.BluRay.x264", ["1080p.BluRay.x264"], Verdict.ALLOW),
        ("1080p.BluRay.x264", ["1080p.BluRay.x264"] * 2, Verdict.REVIEW),
        ("720p.BluRay.x264", ["720p.BluRay.x264"], Verdict.REVIEW),
        ("1080p.WEB-DL", ["1080p.WEBRip"], Verdict.REVIEW),
        ("1080p.WEB-DL", ["1080p.BluRay.x264", "Extended.1080p.WEB-DL"], Verdict.ALLOW),
        ("2160p.DV.P5.WEB-DL", ["2160p.DV.P8.HDR.WEB-DL"], Verdict.ALLOW),
        ("2160p.DV.WEB-DL", [], Verdict.REVIEW),
        ("2160p.HDR10+.WEB-DL", ["2160p.DV.P8.HDR.WEB-DL"], Verdict.ALLOW),
        ("2160p.HDR10+.WEB-DL", ["2160p.DV.P8.HDR10+.WEB-DL"], Verdict.REVIEW),
        ("2160p.HDR10+.BluRay.x265", ["2160p.HDR.BluRay.x265"], Verdict.REVIEW),
        ("1080p.HDR.WEBRip", ["2160p.HDR.WEB-DL"], Verdict.BLOCK),
        ("1080p.HDR.WEBRip", ["2160p.HDR.BluRay.x265"], Verdict.REVIEW),
        ("1080p.BluRay.Stream.Optimized.x264", [], Verdict.REVIEW),
    ],
)
def test_bhd_slots(candidate, site, expected):
    decision = BeyondHDSlotRules().evaluate(release(candidate, "NEW"), [release(traits, f"OLD{i}") for i, traits in enumerate(site)])
    assert decision.verdict is expected
    assert not decision.trump


def test_remux_outside_supplied_format_rules():
    assert BeyondHDSlotRules().evaluate(release("2160p.BluRay.REMUX"), []) is None


def test_episode_blocked_only_by_matching_pack():
    meta = Meta(category="TV", season="S01", episode="E03", type="WEBDL", resolution="1080p", name="Example.S01E03.1080p.WEB-DL-NEW")
    for season, expected in [("S01", Verdict.BLOCK), ("S02", Verdict.ALLOW)]:
        result = asyncio.run(evaluate_slots([{"name": f"Example.{season}.1080p.WEB-DL-OLD"}], meta, "BEYONDHD", {}))
        assert result.verdict is expected
        assert not result.trump


def test_search_keeps_hdr10plus_and_sees_higher_resolution():
    tracker = BEYONDHD({"TRACKERS": {"BEYONDHD": {}}})
    meta = Meta(category="MOVIE", type="WEBDL", resolution="1080p", hdr="HDR", tmdb=123)
    post = AsyncMock(
        return_value=Mock(json=lambda: {"status_code": 1, "results": [{"name": "Example.2160p.HDR10+.WEB-DL-OLD", "url": "https://example.org/1", "size": 123, "hdr10+": 1}]})
    )
    with patch("src.trackers.beyondhd.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.post = post
        results = asyncio.run(tracker.search_existing(meta))
    assert post.await_args.kwargs["params"] == {"action": "search", "categories": "Movies", "tmdb_id": "movie/123"}
    assert results[0]["flags"] == ["HDR10+"]
    assert asyncio.run(evaluate_slots(results, meta, "BEYONDHD", {})).verdict is Verdict.BLOCK
