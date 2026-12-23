import json
import re
import struct
from pathlib import Path

import pytest

from lamacast.catalog import load_catalog
from scripts.gen_names import (
    MAGIC,
    OWN_NAMES,
    LetterCase,
    Translator,
    names_of,
    read_locres,
    translate,
)

CATALOG = Path(__file__).parent.parent / "lamacast" / "catalog"
RUSSIAN = json.loads((CATALOG / "names.json").read_text("utf-8"))["ru"]


def packed(text: str) -> bytes:
    if text.isascii():
        return struct.pack("<i", len(text) + 1) + text.encode() + b"\0"
    return struct.pack("<i", -len(text) - 1) + (text + "\0").encode("utf-16-le")


def locres(texts: dict[str, dict[str, str]]) -> bytes:
    """A file of version 2, as the game has them."""
    strings = [text for keys in texts.values() for text in keys.values()]
    body = struct.pack("<ii", len(strings), len(texts))
    index = 0
    for namespace, keys in texts.items():
        body += struct.pack("<I", 0) + packed(namespace) + struct.pack("<i", len(keys))
        for key in keys:
            body += struct.pack("<I", 0) + packed(key) + struct.pack("<Ii", 0, index)
            index += 1
    table = struct.pack("<i", len(strings))
    table += b"".join(packed(text) + struct.pack("<i", 1) for text in strings)
    return MAGIC + struct.pack("<Bq", 2, 25 + len(body)) + body + table


def test_reads_the_texts_of_the_game() -> None:
    data = locres({"": {"A1": "Garrison"}, "SectorNames": {"B2": "ГАРНИЗОН", "C3": "FOY"}})
    assert read_locres(data) == {
        ("", "A1"): "Garrison",
        ("SectorNames", "B2"): "ГАРНИЗОН",
        ("SectorNames", "C3"): "FOY",
    }


def test_refuses_another_format() -> None:
    with pytest.raises(ValueError, match="version 2"):
        read_locres(MAGIC + b"\x03" + bytes(30))


def test_finds_a_name_whatever_its_accents_and_capitals() -> None:
    translator = Translator({("", "k"): "HÜRTGEN FOREST 6×30"}, {("", "k"): "Лес"})
    assert translator.find(["Unheard", "Hurtgen Forest 6x30"], None) == "Лес"
    assert translator.find(["Unheard"], None) is None


def test_prefers_the_namespace_of_the_kind() -> None:
    english = {("", "a"): "Officer", ("", "b"): "Officer", ("HLLStatics", "c"): "Officer"}
    russian = {("", "a"): "Лидер", ("", "b"): "Лидер", ("HLLStatics", "c"): "Офицер"}
    assert Translator(english, russian).find(["Officer"], "HLLStatics") == "Офицер"
    assert Translator(english, russian).find(["Officer"], None) == "Лидер"


@pytest.mark.parametrize(
    ("shouted", "expected"),
    [
        ("ДОРОГА К КАРАНТАНУ", "Дорога к Карантану"),
        ("ДЫМОВАЯ ГРАНАТА М18", "Дымовая граната М18"),
        ("РЮ-ДЕ-ЛЯ-ГАР", "Рю-де-ля-Гар"),
        ("75-ММ ПУШКА", "75-мм пушка"),
        ("ППШ-41", "ППШ-41"),
        ("СЕТЬ ПВО", "Сеть ПВО"),
    ],
)
def test_undoes_capitals(shouted: str, expected: str) -> None:
    case = LetterCase(["Самая длинная дорога к мосту", "Брошена граната", "Город Карантан взят"])
    assert case.restore(shouted) == expected


def test_translations_belong_to_the_catalog() -> None:
    wanted = names_of(json.loads((CATALOG / "catalog.json").read_text("utf-8")))
    assert RUSSIAN.keys() == wanted.keys()
    for kind, names in RUSSIAN.items():
        assert names.keys() <= wanted[kind].keys(), kind


@pytest.mark.parametrize("kind", ["maps", "modes", "factions", "roles", "loadouts"])
def test_these_are_translated_in_full(kind: str) -> None:
    wanted = names_of(json.loads((CATALOG / "catalog.json").read_text("utf-8")))
    assert RUSSIAN[kind].keys() == wanted[kind].keys()


def test_every_point_is_translated_but_the_strongpoints() -> None:
    wanted = names_of(json.loads((CATALOG / "catalog.json").read_text("utf-8")))["points"]
    left = wanted.keys() - RUSSIAN["points"].keys()
    assert [name for name in left if not re.fullmatch(r"WN\d+", name)] == []


def test_our_own_names_belong_to_the_catalog() -> None:
    wanted = names_of(json.loads((CATALOG / "catalog.json").read_text("utf-8")))
    for language in json.loads(OWN_NAMES.read_text("utf-8")).values():
        for kind, names in language.items():
            assert names.keys() <= wanted[kind].keys(), kind


def test_the_game_goes_before_our_own_names() -> None:
    points = [{"name": "Foy"}, {"name": "Water Mill"}, {"name": "WN73"}]
    catalog = {
        "layers": [{"mode": "warfare", "layout": {"sectors": [points]}}],
        **{kind: [] for kind in ("maps", "factions", "roles", "loadouts", "weapons", "vehicles")},
    }
    game = Translator({("SectorNames", "a"): "FOY"}, {("SectorNames", "a"): "Фой"})
    own = {"points": {"Foy": "Фуа", "Water Mill": "Водяная мельница"}}
    names = translate(catalog, game, own)
    assert names["points"] == {"Foy": "Фой", "Water Mill": "Водяная мельница"}


# As the server and CRCON report them.
@pytest.mark.parametrize("name", ["Standard Issue", "Point Man", "NCO", "Nco", "Pionier"])
def test_a_loadout_is_found_by_the_name_in_a_recording(name: str) -> None:
    assert load_catalog().loadout(name) is not None


def test_an_unknown_loadout_is_none() -> None:
    assert load_catalog().loadout("") is None
