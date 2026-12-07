"""FSIF fields used by cross-mission campaign checks."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field

from FSIF_to_FS2_Converter.data_models import AudioSettingsInput, PlayerSetupInput, ShipInput, ShipTemplateInput
from common.fs_data import PLAYER_START_WING_NAMES

from .campaign_unlocks import Unlock, analyze_unlocks


class _PlayerSetup(PlayerSetupInput):
    start_ship: Optional[str] = None


class _Wing(BaseModel):
    name: str
    template: str
    count: int = Field(1, ge=1, le=6)


class _Entities(BaseModel):
    ship_templates: Optional[dict[str, ShipTemplateInput]] = None
    ships: Optional[list[ShipInput]] = None
    wings: Optional[list[_Wing]] = None


class _NamedFormula(BaseModel):
    name: Optional[str] = None
    formula: Optional[str] = None


class _Flow(BaseModel):
    goals: Optional[list[_NamedFormula]] = None
    events: Optional[list[_NamedFormula]] = None


class _MissionInfo(BaseModel):
    flags: Optional[list[str]] = None


class MissionData(BaseModel):
    """Read the fields a campaign needs, including partial reference missions."""
    player_setup: Optional[_PlayerSetup] = None
    entities: Optional[_Entities] = None
    mission_flow: Optional[_Flow] = None
    mission_info: Optional[_MissionInfo] = None
    audio: Optional[AudioSettingsInput] = None

    def player_loadout(self):
        setup = self.player_setup or _PlayerSetup()
        ships = {choice.ship_class for choice in setup.additional_ship_choices or []}
        weapons = set(setup.additional_weapons or [])
        entities = self.entities or _Entities()
        templates = entities.ship_templates or {}

        def add(ship_class, banks):
            if ship_class:
                ships.add(ship_class)
            if banks:
                weapons.update(filter(None, (banks.primary or []) + (banks.secondary or [])))

        for wing in entities.wings or []:
            template = templates.get(wing.template)
            if wing.name in PLAYER_START_WING_NAMES and template and template.team == "Friendly":
                add(template.ship_class, template.weapons)
        for ship in entities.ships or []:
            if ship.name == setup.start_ship:
                template = templates.get(ship.template) or ShipTemplateInput()
                add(ship.ship_class or template.ship_class, ship.weapons or template.weapons)
        return ships, weapons

    def carry_names(self):
        entities = self.entities or _Entities()
        templates = entities.ship_templates or {}
        names = set()
        for ship in entities.ships or []:
            template = templates.get(ship.template)
            flags = ship.flags if ship.flags is not None else (template.flags if template else None)
            if "red-alert-carry" in (flags or []):
                names.add(ship.name)
        for wing in entities.wings or []:
            template = templates.get(wing.template)
            if template and "red-alert-carry" in (template.flags or []):
                names.update(f"{wing.name} {index}" for index in range(1, wing.count + 1))
        return names


@dataclass
class MissionFile:
    path: Path
    data: Optional[MissionData] = None
    unlocks: list[Unlock] = field(default_factory=list)
    guaranteed_unlocks: set[tuple[str, str]] = field(default_factory=set)
    error: str = ""
    unavailable: bool = False

    @classmethod
    def read(cls, path, advance=(None, None, None)):
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls(path, error=f"file not found at '{path}'", unavailable=True)
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            return cls(path, error=f"could not load '{path}': {exc}", unavailable=True)
        if not isinstance(raw, dict):
            return cls(path, error=f"'{path}' did not parse as a YAML mapping", unavailable=True)
        try:
            data = MissionData.model_validate(raw)
            flow = data.mission_flow or _Flow()
            guaranteed, unlocks = analyze_unlocks(flow.events or [], flow.goals or [], advance)
            return cls(path, data, unlocks=unlocks, guaranteed_unlocks=guaranteed)
        except ValueError as exc:
            return cls(path, error=f"'{path}': {exc}")
