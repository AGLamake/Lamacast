from lamacast.analysis import VehicleKind, detect_vehicles, players_inside
from lamacast.catalog import load_catalog
from lamacast.model import Player, Position, Side

catalog = load_catalog()
A, X = Side.ALLIES, Side.AXIS


def rider(
    player_id: str, unit: str = "ABLE", role: str = "Rifleman", where: tuple[int, int] = (100, 200)
) -> Player:
    position = Position(*where, 0)
    return Player(player_id, player_id, A, unit=unit, role=role, position=position)


def test_two_squad_mates_on_one_spot_are_in_a_vehicle() -> None:
    (vehicle,) = detect_vehicles([rider("a"), rider("b")], catalog)
    assert vehicle.kind is VehicleKind.TRANSPORT
    assert (vehicle.side, vehicle.unit, vehicle.x, vehicle.y) == (A, "ABLE", 100, 200)
    assert vehicle.crew == ("a", "b")


def test_a_lone_player_is_not_a_vehicle() -> None:
    assert detect_vehicles([rider("a"), rider("b", where=(500, 200))], catalog) == ()


def test_different_squads_or_sides_do_not_share_a_vehicle() -> None:
    other_squad = rider("b", unit="BAKER")
    enemy = Player("c", "c", X, unit="ABLE", position=Position(100, 200, 0))
    assert detect_vehicles([rider("a"), other_squad, enemy], catalog) == ()


def test_players_without_a_squad_or_a_position_are_left_out() -> None:
    no_squad = [rider("a", unit=""), rider("b", unit="")]
    off_map = [Player("c", "c", A, unit="ABLE"), Player("d", "d", A, unit="ABLE")]
    assert detect_vehicles(no_squad + off_map, catalog) == ()


def test_tank_crews_make_armor() -> None:
    crew = [rider("a", role="Crewman"), rider("b", role="TankCommander")]
    assert detect_vehicles(crew, catalog)[0].kind is VehicleKind.ARMOR


def test_one_tanker_among_riders_is_enough_for_armor() -> None:
    crew = [rider("a", role="Rifleman"), rider("b", role="Crewman")]
    assert detect_vehicles(crew, catalog)[0].kind is VehicleKind.ARMOR


def test_artillery_crews_make_artillery() -> None:
    for role in ("ArtilleryObserver", "Operator", "Gunner", "ArtillerySupport"):
        crew = [rider("a", role=role), rider("b", role="Rifleman")]
        assert detect_vehicles(crew, catalog)[0].kind is VehicleKind.ARTILLERY, role


def test_unknown_roles_make_a_transport() -> None:
    crew = [rider("a", role="99"), rider("b", role="")]
    assert detect_vehicles(crew, catalog)[0].kind is VehicleKind.TRANSPORT


def test_every_group_on_the_map_is_found() -> None:
    players = [
        rider("a"),
        rider("b"),
        rider("c", unit="BAKER", where=(900, 900)),
        rider("d", unit="BAKER", where=(900, 900), role="Crewman"),
    ]
    vehicles = detect_vehicles(players, catalog)
    assert {v.kind for v in vehicles} == {VehicleKind.TRANSPORT, VehicleKind.ARMOR}
    assert players_inside(vehicles) == {"a", "b", "c", "d"}
