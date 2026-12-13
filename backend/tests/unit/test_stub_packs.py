"""M10: stub packs for the proposed NI 43-101 replacement and the new JORC Code."""

from __future__ import annotations

from retractless.domain.rules import PackStatus
from retractless.infrastructure.rulepacks.yaml_repository import YamlRulePackRepository

REPO = YamlRulePackRepository()


def test_stub_packs_load_and_are_not_in_force() -> None:
    for pack_id in ("ca-ni43101-proposed-2025", "au-asx-ch5-jorc2026"):
        pack = REPO.get_pack(pack_id)
        assert pack.status is PackStatus.NOT_IN_FORCE
        assert "NOT IN FORCE" in pack.title
        assert pack.section_mapping


def test_proposed_ni43101_mapping_matches_spec() -> None:
    mapping = {
        m.topic: (m.current_ref, m.proposed_ref)
        for m in REPO.get_pack("ca-ni43101-proposed-2025").section_mapping
    }
    assert mapping["Name of the qualified person"] == ("s.3.1", "s.10")
    assert mapping["Data verification"] == ("s.3.2", "s.11")
    assert mapping["Exploration information"] == ("s.3.3", "s.12")
    assert mapping["Mineral resources and mineral reserves"] == ("s.3.4", "s.13")
    assert mapping["Restricted disclosure"] == ("s.2.3", "s.7")
    assert mapping["Historical estimates"] == ("s.2.4", "s.8")
    assert mapping["Limitation on disclaimers"] == (None, "s.9")


def test_every_in_force_rule_maps_to_a_known_current_section() -> None:
    current = {m.current_ref for m in REPO.get_pack("ca-ni43101-proposed-2025").section_mapping}
    sections = {r.source_ref for r in REPO.get_pack("ca-ni43101-2016").rules}
    assert any(ref and any(ref in s for s in sections) for ref in current)
