from dataclasses import dataclass
from enum import StrEnum

from .model import Access, Catalog


class ModeClass(StrEnum):
    RETENTION = "RETENTION"
    POSE_HOLD = "POSE_HOLD"
    BALANCE = "BALANCE"
    COMPLIANCE = "COMPLIANCE"
    LOCOMOTION_TRACKING = "LOCOMOTION_TRACKING"
    PROTECTIVE = "PROTECTIVE"
    REST = "REST"


@dataclass(frozen=True, slots=True)
class VariantSource:
    code: str
    template: str
    tracks: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class S0ModeEntry:
    mode_class: ModeClass
    global_source: str | None
    base_codes: tuple[str, ...]
    variant_sources: tuple[VariantSource, ...]
    tracks: tuple[str, ...]
    active_profiles: tuple[tuple[str, str], ...]


def _exit_tracks(exits, mode):
    return tuple(dict.fromkeys(track for x in exits if x.get("mode_class") == mode for track in x["tracks"]))


def project_s0_modes(catalog: Catalog) -> tuple[S0ModeEntry, ...]:
    entries = []
    for mode in ModeClass:
        base, variants, tracks, profiles = [], [], [], []
        for row in catalog.rows:
            base_tracks = _exit_tracks(row.state_left, mode)
            sources = [
                VariantSource(row.code, v.template, vt)
                for v in row.template_variants
                if (vt := _exit_tracks(v.state_left or (), mode))
            ]
            variants.extend(sources)
            tracks.extend(base_tracks)
            for source in sources:
                tracks.extend(source.tracks)
            if base_tracks or (mode in row.realization["s0_mode_classes"] and not sources):
                base.append(row.code)
                if mode == ModeClass.COMPLIANCE and (profile := row.realization.get("active_s0_profile")):
                    profiles.append((row.code, profile))
                if mode == ModeClass.LOCOMOTION_TRACKING:
                    tracks.extend(t.track for t in row.tracks if not t.optional and t.access == Access.DRIVE)
        global_source = next((k for k, v in catalog.global_modes.items() if mode in v), None)
        entries.append(
            S0ModeEntry(
                mode,
                global_source,
                tuple(base),
                tuple(variants),
                tuple(dict.fromkeys(tracks)),
                tuple(profiles),
            )
        )
    return tuple(entries)
