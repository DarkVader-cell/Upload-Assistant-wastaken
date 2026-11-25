# ruff: noqa: S101

import asyncio
from typing import Any

import pytest

from src.meta import Meta
from src.rehostimages import _image_host
from src.trackers.digitalcore import DigitalCore


@pytest.mark.parametrize(
    ("meta", "expected"),
    [
        (Meta(category="MOVIE", audio_languages=["Russian", "English"]), "russian"),
        (Meta(category="TV", audio_languages=["pl"]), "polish"),
        (Meta(category="MOVIE", audio_languages=["pt-BR"]), "portuguese"),
        (Meta(category="MOVIE", audio_languages=["und", "French"]), "french"),
        (Meta(category="MOVIE", original_language="en", audio_languages=["English", "German"]), "german"),
        (Meta(category="TV", original_language="en", audio_languages=["en", "fr", "de"]), "french"),
        (Meta(category="MOVIE", original_language="ru", audio_languages=["Russian"]), "russian"),
        (Meta(category="MOVIE", original_language="pt", audio_languages=["pt-BR", "English"]), "english"),
        (Meta(category="MOVIE", original_language="xx", audio_languages=["Japanese", "English"]), "japanese"),
        (Meta(category="MOVIE", audio_languages=[]), ""),
        (Meta(category="BOOK", book_language="German", audio_languages=["Russian"]), "german"),
        (Meta(category="GAME", audio_languages=["Russian"]), ""),
    ],
)
def test_language_tag_follows_the_release(meta, expected):
    assert DigitalCore.get_language(DigitalCore.__new__(DigitalCore), meta) == expected


def test_uses_the_image_hosts_approved_by_digitalcore():
    assert "ptscreens" in DigitalCore.approved_image_hosts
    assert "onlyimage" not in DigitalCore.approved_image_hosts
    assert _image_host("https://img2.ptscreens.com/image.png", DigitalCore.image_host_policy.url_host_mapping) == "ptscreens"


def test_dupe_search_uses_pending_aware_paginated_endpoint() -> None:
    requests: list[dict[str, str | int]] = []

    class Response:
        def __init__(self, payload: dict[str, Any]) -> None:
            self.payload = payload

        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict[str, Any]:
            return self.payload

    class Session:
        def __init__(self) -> None:
            self.headers: dict[str, str] = {}

        async def get(self, url: str, *, params: dict[str, str | int], **_kwargs: Any) -> Response:
            assert url.endswith("/dupe-search")
            requests.append(dict(params))
            index = int(params["index"])
            if index == 0:
                return Response(
                    {
                        "results": [{"id": 1, "category": 6, "name": "first", "size": 1, "numfiles": 1}],
                        "index": 0,
                        "limit": 100,
                        "count": 1,
                        "total": 2,
                        "includesPending": True,
                    }
                )
            return Response(
                {
                    "results": [{"id": 2, "category": 6, "name": "second", "size": 2, "numfiles": 1}],
                    "index": 1,
                    "limit": 100,
                    "count": 1,
                    "total": 2,
                    "includesPending": True,
                }
            )

    tracker = DigitalCore({"DEFAULT": {}, "TRACKERS": {"DIGITALCORE": {"api_key": "key"}}})
    tracker.session = Session()  # type: ignore[assignment]
    meta = Meta(category="MOVIE", resolution="1080p", imdb="1234567", imdb_tt="tt1234567", name="Movie.2026")

    results = asyncio.run(tracker.search_existing(meta))

    assert [item["name"] for item in results] == ["first", "second"]
    assert requests == [
        {"limit": 100, "index": 0, "imdb": "tt1234567", "releaseName": "Movie.2026"},
        {"limit": 100, "index": 1, "imdb": "tt1234567", "releaseName": "Movie.2026"},
    ]


def test_force_rehost_images_uses_digitalcore_sharex_without_changing_global_host():
    config = {
        "DEFAULT": {
            "img_host_1": "ptscreens",
            "sharex_url": "https://img.digitalcore.club/api/upload",
            "sharex_api_key": "secret",
        },
        "TRACKERS": {"DIGITALCORE": {"api_key": "tracker-key", "force_rehost_images": True}},
    }

    tracker = DigitalCore(config)

    assert tracker.image_host_policy.approved_image_hosts == ("sharex",)  # noqa: S101
    assert tracker.rehost_images_manager.default_config["img_host_1"] == "sharex"  # noqa: S101
    assert config["DEFAULT"]["img_host_1"] == "ptscreens"  # noqa: S101
