import json
from pathlib import Path

import pytest

from lamacast.catalog import load_catalog
from lamacast.model import GameMode, Side

PROTOTYPE = json.loads(
    (Path(__file__).parent / "fixtures" / "prototype_names.json").read_text("utf-8")
)
catalog = load_catalog()


@pytest.mark.parametrize("map_id", PROTOTYPE["maps"])
def test_every_prototype_map_is_known(map_id: str) -> None:
    assert catalog.game_map(map_id) is not None


@pytest.mark.parametrize("layer_id", PROTOTYPE["layers"])
def test_every_recorded_layer_is_known(layer_id: str) -> None:
    assert catalog.layer(layer_id) is not None


@pytest.mark.parametrize("weapon_id", PROTOTYPE["weapons"])
def test_every_recorded_weapon_is_known(weapon_id: str) -> None:
    assert catalog.weapon(weapon_id).known


@pytest.mark.parametrize("name", PROTOTYPE["roles"])
def test_every_recorded_role_is_known(name: str) -> None:
    assert catalog.role(name) is not None


def test_pretty_map_name() -> None:
    layer = catalog.layer("stmariedumont_warfare_night")
    assert layer is not None
    assert catalog.game_map(layer.map_id).pretty_name == "St. Marie Du Mont"  # type: ignore[union-attr]


def test_layer_ignores_case() -> None:
    assert catalog.layer("SMOLENSK_OFFENSIVEGER_DAY") is catalog.layer("smolensk_offensiveGer_Day")
    assert catalog.layer("smolensk_offensiveGer_Day") is not None


def test_unknown_layer_is_none() -> None:
    assert catalog.layer("no_such_layer") is None


@pytest.mark.parametrize("mode", [m for m in GameMode if m is not GameMode.UNKNOWN])
def test_every_mode_has_layers_with_layouts(mode: GameMode) -> None:
    layers = catalog.layers_of(mode)
    assert layers
    assert all(
        layer.layout.sectors and layer.layout.columns * layer.layout.rows for layer in layers
    )


def test_every_layer_belongs_to_a_known_map() -> None:
    assert all(catalog.game_map(layer.map_id) for layer in catalog.layers)


def test_layout_of_warfare_layer() -> None:
    layout = catalog.layer("foy_warfare").layout  # type: ignore[union-attr]
    assert (layout.columns, layout.rows) == (3, 5)
    assert len(layout.sectors) == 5
    assert all(o.radius > 0 for sector in layout.sectors for o in sector)
    assert layout.sectors[0][0].name == "Road To Recogne"


def test_only_offensive_has_an_attacker() -> None:
    for layer in catalog.layers:
        assert (layer.attacker is not None) == (layer.mode is GameMode.OFFENSIVE), layer.id
    assert catalog.layer("kharkov_offensive_rus").attacker is Side.ALLIES  # type: ignore[union-attr]


def test_weapon_of_a_vehicle_names_the_vehicle() -> None:
    weapon = catalog.weapon("75MM CANNON [Sd.Kfz.171 Panther]")
    assert weapon.vehicle == "Sd.Kfz.171 Panther"
    assert catalog.vehicle(weapon.vehicle) is not None


def test_weapon_missing_from_hllrcon_is_added() -> None:
    weapon = catalog.weapon("StuH 43 L/12 [Strumpanzer IV Brummbar]")
    assert weapon.known
    assert weapon.name == "StuH 43 L/12"


def test_unlisted_weapon_keeps_its_log_name() -> None:
    weapon = catalog.weapon("NEW GUN 1945")
    assert not weapon.known
    assert weapon.name == "NEW GUN 1945"


def test_faction_by_number_and_name() -> None:
    us = catalog.faction("US")
    assert us is not None
    assert us.side is Side.ALLIES
    assert catalog.faction(1) is us
    assert catalog.faction("united states") is us
    assert catalog.faction(99) is None


def test_role_by_number_and_name() -> None:
    assert catalog.role(7) is catalog.role("antitank")
    assert catalog.role(7) is not None
