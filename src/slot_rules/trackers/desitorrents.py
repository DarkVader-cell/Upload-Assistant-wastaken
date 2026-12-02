"""DesiTorrents coexistence and slot rules."""
from __future__ import annotations

import re
from collections.abc import Sequence

from src.slot_rules.base import SlotRules, UnknownTraitError
from src.slot_rules.models import SlotDecision, Verdict
from src.slot_rules.profile import DISC, DV, ENCODE, H264, H265, HDR10, HDR10P, SD, WEBDL, WEBRIP, ReleaseProfile


class DesiTorrentsSlotRules(SlotRules):
    """Implement the supplied DesiTorrents release-slot guidelines."""

    TRACKER = "DESITORRENTS"

    @staticmethod
    def _multi(profile: ReleaseProfile) -> bool:
        if profile.audio_languages and len(profile.audio_languages) > 1:
            return True
        return bool(re.search(r"\b(?:multi|dual)[ ._-]*(?:audio|language)?\b|dubbed", profile.name, re.I))

    @staticmethod
    def _cut(profile: ReleaseProfile) -> frozenset[str]:
        return profile.edition

    @staticmethod
    def _provider(profile: ReleaseProfile) -> str:
        provider = profile.provider or profile.entry.get("provider") or profile.entry.get("Provider")
        if provider:
            return str(provider).casefold()
        if profile.kind in {WEBDL, WEBRIP}:
            match = re.search(r"\b(AMZN|NF|NETFLIX|DSNP|HMAX|ATVP|HULU|ZEE5|SONYLIV|JIOCINEMA|VOOT)\b", profile.name, re.I)
            if match:
                return match.group(1).casefold()
        return "unknown"

    @staticmethod
    def _range(profile: ReleaseProfile) -> str:
        if profile.hdr is None:
            raise UnknownTraitError("dynamic range")
        if DV in profile.hdr and not ({HDR10, HDR10P} & profile.hdr):
            return "P5"
        if DV in profile.hdr:
            return "P8"
        if HDR10P in profile.hdr:
            return "HDR10+"
        if HDR10 in profile.hdr:
            return "HDR10"
        return "SDR"

    @staticmethod
    def _season_pack(profile: ReleaseProfile) -> bool:
        if profile.entry.get("tv_pack") is True or profile.entry.get("season_pack") is True:
            return True
        return bool(re.search(r"\b(?:complete|full)[ ._-]*(?:season|series)\b|\bS\d{1,2}\b", profile.name, re.I)) and not re.search(r"\bS\d{1,2}E\d{1,2}\b", profile.name, re.I)

    def _slot(self, profile: ReleaseProfile) -> tuple[object, ...] | None:
        resolution = self.require(profile.resolution, "resolution")
        kind = self.require(profile.kind, "release type")
        cut = self._cut(profile)
        multi = self._multi(profile)
        if kind == DISC:
            return None
        if kind == "DVDRIP" or resolution == SD:
            return ("DVD", cut)
        if resolution == "2160p":
            dynamic = self._range(profile)
            if kind in {WEBDL, WEBRIP}:
                return ("UHD WEB", dynamic, self._provider(profile), cut)
            if kind in {ENCODE, "REMUX"}:
                if not profile.audio_lossless:
                    raise UnknownTraitError("lossless UHD audio")
                return ("UHD encode", dynamic, cut)
            raise UnknownTraitError("UHD release format")
        if kind in {WEBDL, WEBRIP}:
            if profile.hdr:
                raise UnknownTraitError("HDR WEB resolution exception")
            if resolution not in {"720p", "1080p"}:
                raise UnknownTraitError("HD WEB resolution")
            return ("WEB", kind, resolution, self._provider(profile), multi, cut)
        if kind in {ENCODE, "REMUX"}:
            if resolution == "720p":
                return ("HD encode", "720p", profile.codec, cut)
            if resolution == "1080p" and profile.codec == H264:
                return ("HD encode", "1080p", "x264", cut)
            if resolution == "1080p" and profile.codec == H265:
                return ("HD encode", "1080p", "x265", cut)
            raise UnknownTraitError("HD encode resolution or codec")
        return None

    @staticmethod
    def _coexists(upload: ReleaseProfile, existing: ReleaseProfile) -> bool:
        return (
            upload.resolution == "1080p"
            and upload.codec == H264
            and existing.resolution == "1080p"
            and existing.codec == H264
            and not upload.internal
            and not existing.internal
            and bool(upload.group or upload.entry.get("group"))
            and bool(existing.group or existing.entry.get("group"))
            and (upload.group or upload.entry.get("group")) != (existing.group or existing.entry.get("group"))
        )

    @staticmethod
    def _trump(upload: ReleaseProfile, existing: ReleaseProfile) -> tuple[Verdict, str]:
        if upload.internal != existing.internal and existing.internal:
            return Verdict.BLOCK, "An Internal 1080p x264 encode occupies a protected slot and cannot be trumped without proof it is inferior."
        if upload.audio_lossless is True and existing.audio_lossless is not True:
            return Verdict.ALLOW, "Lossless audio is preferred for UHD encodes."
        if upload.video_bitrate_kbps and existing.video_bitrate_kbps and upload.video_bitrate_kbps > existing.video_bitrate_kbps:
            return Verdict.ALLOW, "The incoming encode has a higher measured video bitrate."
        return Verdict.REVIEW, "Both releases occupy the same DesiTorrents slot; prove superior quality before replacing the existing release."

    def decide(self, upload: ReleaseProfile, existing: Sequence[ReleaseProfile]) -> SlotDecision | None:
        if upload.kind == DISC:
            return self.decision(Verdict.ALLOW, "Untouched disc releases are outside the encoded-release slot table.")
        if upload.resolution in {"720p", "1080p"} and upload.kind in {WEBDL, WEBRIP} and upload.hdr:
            return self.decision(Verdict.REVIEW, "HDR/Dolby Vision WEB below 2160p is not normally allowed; confirm that the format is unavailable at 2160p.")
        key = self._slot(upload)
        if key is None:
            return self.decision(Verdict.ALLOW, "This release does not occupy a defined DesiTorrents slot.")
        capacity = 2 if key[:3] == ("HD encode", "1080p", "x264") else 1
        label = " · ".join(str(part) for part in key)
        if key[:3] == ("HD encode", "1080p", "x264") and upload.internal:
            capacity = 1
        return self.by_slot(upload, existing, self._slot, label, trump=self._trump, coexists=self._coexists, capacity=capacity)
