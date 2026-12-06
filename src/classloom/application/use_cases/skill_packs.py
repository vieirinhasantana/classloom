"""Skill pack lookup use case for classloom-oss."""

from __future__ import annotations

from classloom.domain.entities import SkillPack
from classloom.domain.ports import SkillPackCatalog


class SkillPackUseCases:
    """Serves competency skill packs from a SkillPackCatalog."""

    def __init__(self, *, catalog: SkillPackCatalog) -> None:
        self._catalog = catalog

    def get_skill_pack(self, pack_id: str) -> SkillPack:
        pack = self._catalog.get_pack(pack_id)
        if pack is None:
            raise KeyError(f"Skill pack {pack_id!r} not found")
        return pack
