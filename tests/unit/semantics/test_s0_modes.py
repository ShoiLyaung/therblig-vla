import re

from therblig_vla.semantics.s0_modes import project_s0_modes

GUARDED = {
    "move_payload_guarded_drawer",
    "stage_for_next_use_guarded_drawer",
    "release_to_support_guarded_drawer",
}
SWEEP = {"sweep_into_pan"}
TABLE = {
    "RETENTION": (None, "G H TL P PP U DA", GUARDED | SWEEP),
    "POSE_HOLD": (None, "H U UD PN", GUARDED),
    "BALANCE": ("continuous", "TL x.locomote", GUARDED | SWEEP),
    "COMPLIANCE": (None, "G P PP A U DA", set()),
    "LOCOMOTION_TRACKING": (None, "x.locomote", set()),
    "PROTECTIVE": ("on_protection", "", set()),
    "REST": (None, "R", set()),
}


def test_section_c(catalog):
    entries = project_s0_modes(catalog)
    assert [e.mode_class for e in entries] == list(TABLE)
    for e in entries:
        glob, base, variants = TABLE[e.mode_class]
        assert e.global_source == glob
        assert set(e.base_codes) == set(base.split())
        assert {v.template for v in e.variant_sources} == variants
        for v in e.variant_sources:
            assert v.code == catalog.row_for_template(v.template).code
            retention = {"LH"} if v.template == "release_to_support_guarded_drawer" else {"LH", "RH"}
            assert (
                set(v.tracks) == {"RETENTION": retention, "POSE_HOLD": {"LA"}, "BALANCE": {"L"}}[e.mode_class]
            )
    by_mode = {e.mode_class: e for e in entries}
    assert set(by_mode["RETENTION"].tracks) == {"LH", "RH"}
    assert {"LA", "RA", "W"} <= set(by_mode["POSE_HOLD"].tracks)
    assert by_mode["BALANCE"].tracks == ("L",)
    assert by_mode["LOCOMOTION_TRACKING"].tracks == ("L",)
    assert by_mode["COMPLIANCE"].active_profiles == (("G", "hand.acquire_slow"),)


def test_document_drift(catalog, repo_root):
    doc = (repo_root / "docs/derivations.md").read_text().split("## C.")[1].split("## D.")[0]
    cells = [line.split("|")[1:3] for line in doc.splitlines() if line.startswith("| `")]
    for (name, description), entry in zip(cells, project_s0_modes(catalog), strict=True):
        assert name.strip(" `") == entry.mode_class
        codes = set()
        for group in re.findall(r"`([^`]+)`", description):
            for token in group.split("/"):
                if token in {"global_modes.continuous", "global_modes.on_protection"}:
                    assert token.endswith("." + entry.global_source)
                elif "." in token and token != "x.locomote":
                    code, template = token.split(".", 1)
                    assert (code, template) in {(s.code, s.template) for s in entry.variant_sources}
                    codes.add(code)
                else:
                    codes.add("x.locomote" if token == "LO" else token)
        assert (
            set(entry.base_codes) <= codes <= set(entry.base_codes) | {s.code for s in entry.variant_sources}
        )
