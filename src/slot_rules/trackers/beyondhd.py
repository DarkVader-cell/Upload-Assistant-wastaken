"""BeyondHD rules 5.1-5.3. Slot occupancy alone never proves a trump."""

import re
from collections.abc import Sequence

from src.slot_rules.base import SlotRules, edition_text
from src.slot_rules.models import SlotDecision, Verdict
from src.slot_rules.profile import (
    DV,
    DVDRIP,
    ENCODE,
    H264,
    H265,
    HDR10P,
    RECOGNIZED_CUTS,
    WEBDL,
    WEBRIP,
    ReleaseProfile,
    has_unrecognized_cut_claim,
)

WEB = {WEBDL, WEBRIP}
HD = {"720p", "1080p"}
HEIGHT = {"SD": 576, "720p": 720, "1080p": 1080, "1440p": 1440, "2160p": 2160}
STREAM = re.compile(r"\bstream[ ._-]+optimi[sz]ed\b", re.I)


def colour(p: ReleaseProfile, evidence: str = "") -> str | None:
    if p.hdr is None:
        return None
    if DV in p.hdr:
        text = f"{p.name} {p.entry.get('media_info', '')} {evidence}"
        profiles = {a or b for a, b in re.findall(r"\bdv(?:he|h1)\.0?(\d+)\b|\b(?:DV[ ._-]*)?(?:profile[ .:_-]*|P)([578])\b", text, re.I)}
        if profiles == {"5"}:
            return "DV P5"
        return "P8/HDR" if profiles == {"8"} else None
    return "P8/HDR" if p.hdr else "SDR"


def dvd(p: ReleaseProfile) -> bool:
    return p.kind == DVDRIP or (p.kind == ENCODE and str(p.entry.get("source", "")).upper() in {"DVD", "NTSC DVD", "PAL DVD", "NTSC", "PAL"})


class BeyondHDSlotRules(SlotRules):
    TRACKER = "BEYONDHD"

    def evaluate(self, upload: ReleaseProfile, existing: Sequence[ReleaseProfile]) -> SlotDecision | None:
        exact = [p for p in existing if p.exact]
        if exact:
            return self.decision(Verdict.BLOCK, "This exact release is already on BHD", exact)
        web = upload.kind in WEB
        if not web and upload.kind not in {ENCODE, DVDRIP}:
            return None
        if not web and (STREAM.search(upload.name) or (self.meta and self.meta.get("stream_optimized") is True)):
            return self.decision(Verdict.REVIEW, "5.3.5: stream-optimized encodes are at staff discretion")
        res = upload.resolution
        cut = upload.edition & RECOGNIZED_CUTS
        peers = [p for p in existing if p.edition & RECOGNIZED_CUTS == cut and not (p.kind == ENCODE and STREAM.search(p.name))]
        kinds = WEB if web else {ENCODE, DVDRIP} if dvd(upload) else {ENCODE}
        peers = [p for p in peers if p.kind is None or p.kind in kinds]
        same = [p for p in peers if (dvd(upload) and dvd(p)) or p.resolution in {res, None, "OTHER"}]
        if has_unrecognized_cut_claim(edition_text(upload)) or any(has_unrecognized_cut_claim(edition_text(p)) for p in same):
            return self.decision(Verdict.REVIEW, "5.3.1: verify the cut before comparing slots")
        if any(p.kind is None or p.resolution in {None, "OTHER"} for p in same):
            return self.decision(Verdict.REVIEW, "A possible BHD occupant lacks format or resolution evidence")
        notes = []
        limit = 1
        if dvd(upload):
            holders = [p for p in same if dvd(p)]
            return self.decision(Verdict.REVIEW, "5.2.5: one DVD encode slot; verify eligibility under 2.4.1 and 2.4.2", holders)
        if res == "2160p" or (web and upload.hdr and res in HEIGHT):
            mi = (self.meta.mediainfo or {}) if self.meta else {}
            evidence = " ".join(
                str(t.get("HDR_Format", "")) + " " + str(t.get("HDR_Format_Profile", "")) for t in mi.get("media", {}).get("track", []) if t.get("@type") == "Video"
            )
            layer = colour(upload, evidence)
            if layer is None or any(colour(p) is None and not (layer == "SDR" and p.hdr) for p in same):
                return self.decision(Verdict.REVIEW, "Verify dynamic range and the Dolby Vision profile; a DV flag alone does not identify P5 or P8")
            if res != "2160p":
                higher = {r for r in HEIGHT if HEIGHT[r] > HEIGHT[res]}
                if any(p.kind in WEB and p.resolution in higher and colour(p) == layer and (HDR10P not in upload.hdr or HDR10P in (p.hdr or ())) for p in peers):
                    result = self.decision(Verdict.BLOCK, "5.1.4: this HDR/DV WEB format exists at a higher resolution")
                    result.constraint_violation = True
                    return result
                notes.append("5.1.4: confirm this is the highest available resolution for this WEB format; absence on BHD is not source availability proof")
            holders = [p for p in same if colour(p) == layer]
            if web and layer == "P8/HDR":
                # A standalone HDR10+ can coexist with P8/HDR without HDR10+.
                standalone = HDR10P in (upload.hdr or ()) and DV not in (upload.hdr or ())
                if standalone:
                    holders = [p for p in holders if HDR10P in (p.hdr or ())]
                elif HDR10P not in (upload.hdr or ()):
                    holders = [p for p in holders if DV in (p.hdr or ()) or HDR10P not in (p.hdr or ())]
            slot = f"{res} {'WEB' if web else 'encode'} {layer}"
            if not web and upload.audio_lossless is False:
                notes.append("5.1.2: 2160p encodes should include lossless audio")
        elif res in HD and web:
            holders = [p for p in same if p.is_sdr]
            slot = f"{res} WEB SDR"
        elif res in HD and upload.codec in {H264, H265}:
            if upload.codec == H265 and res != "1080p":
                return None
            if any(p.codec is None for p in same):
                return self.decision(Verdict.REVIEW, "Verify the codec of a possible HD encode slot occupant")
            holders = [p for p in same if p.codec == upload.codec and not dvd(p)]
            if upload.codec == H265 and not (self.meta and self.meta.uhd == "UHD"):
                notes.append("5.2.3: verify the encode comes from a UHD source")
            limit = 2 if res == "1080p" and upload.codec == H264 else 1
            slot = f"{res} {upload.codec} encode"
            if upload.audio_lossless is True:
                notes.append("5.2.4: HD encodes should include lossy audio, preferably DDP")
        else:
            return None
        full = len(holders) >= limit
        if (
            full
            and self.meta
            and (self.meta.anime or "animation" in {str(g).lower() for g in self.meta.genres or []})
            and any({len(upload.audio_languages or ()), len(p.audio_languages or ())} == {1, 2} for p in holders)
        ):
            notes.append("5.3.4: prefer verified dual audio to original-only audio for animation")
        if full and not web and res in HD and upload.codec == H264 and any(p.internal for p in holders):
            notes.append("5.2.1: replacing an Internal encode requires proof of superiority")
        if full and res == "1080p" and not web and upload.codec == H265:
            notes.append("5.2.3: compare quality before choosing the one 1080p x265 encode")
        review = full or (web and bool(upload.hdr) and res != "2160p") or (not web and res == "1080p" and upload.codec == H265 and not (self.meta and self.meta.uhd == "UHD"))
        return self.decision(
            Verdict.REVIEW if review else Verdict.ALLOW,
            f"{slot}: {len(holders)}/{limit} occupied" + ("; replacement needs review" if full else ""),
            holders if full else (),
            notes,
            slot=slot,
        )
