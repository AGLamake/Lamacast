"""Regenerate lamacast/catalog/names.json, the game's own translations of the catalog names.

Needs the `Game.locres` files of the game, unpacked and named by language into one folder:
`uv run python scripts/gen_names.py FOLDER` reads en.locres and translates into every other
language there. What the game does not translate is taken from own_names.json; names missing
there too are listed and left out.
"""

import argparse
import json
import re
import struct
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

CATALOG = Path(__file__).parent.parent / "lamacast" / "catalog"
OWN_NAMES = Path(__file__).parent / "own_names.json"

MAGIC = bytes.fromhex("0e147475674a03fc4a15909dc3377f1b")
VERSION = 2

Texts = dict[tuple[str, str], str]
"""The texts of a language by namespace and key."""

Names = dict[str, dict[str, str]]
"""The translations into a language by kind and catalog key."""

# Where the game keeps the plain name when the same words mean something else elsewhere.
NAMESPACES = {
    "modes": "HLLStatics",
    "roles": "HLLStatics",
    "factions": "LST_Factions",
    "points": "SectorNames",
}

# The catalog spells these differently from the game.
GAME_SPELLING = {
    "Dug Out Tank": "Dugout Tanks",
    "Federchecke Junction": "Federhecke Junction",
    "Mount Halais": "Mont Halais",
    "Russeau De Ferme": "Ruisseau De Ferme",
    "SATCHEL": "Satchel Charge",
    "Satchel": "Satchel Charge",
    "The Masbauch Approach": "Mausbach Approach",
}

WORD = re.compile(r"[А-ЯЁа-яё]+")
AFTER_NUMBERS = {"мм", "см", "й"}
PARTICLES = {"ам", "де", "дез", "дю", "ла", "ля", "сюр"}
"""Small words inside French and German names, such as Рю-де-ля-Гар."""
ACRONYMS = {"ВГМ", "ДТ", "ПВО", "РККА", "США"}
"""Those the game never writes next to small letters, so they cannot be told from words."""
ORDINARY = """
    аэродрома барабанный батарея гаубица грядка дамба депо железный завод западный кирпичный
    комбинат конвой крушение крыса курган кургану лопата мертвеца налет обр образный перешеек
    переезд поворот подходы поезд прослушивание пустынный пушка рабочий реке рельсов сады склон
    церкви южный
"""
"""Words the game writes small too rarely to tell them from names."""
FOREIGN = {"гран", "ферм"}
"""Parts of French names that look like the beginnings of Russian words."""


class Reader:
    """Reads the numbers and strings of a locres file one after another."""

    def __init__(self, data: bytes, position: int = 0) -> None:
        self._data = data
        self.position = position

    def number(self, kind: str) -> int:
        value: int = struct.unpack_from("<" + kind, self._data, self.position)[0]
        self.position += struct.calcsize("<" + kind)
        return value

    def text(self) -> str:
        length = self.number("i")
        size, encoding = (length, "utf-8") if length >= 0 else (-2 * length, "utf-16-le")
        raw = self._data[self.position : self.position + size]
        self.position += size
        return raw.decode(encoding).rstrip("\0")


def read_locres(data: bytes) -> Texts:
    if data[:16] != MAGIC or data[16] != VERSION:
        raise ValueError(f"not a locres file of version {VERSION}")
    reader = Reader(data, 17)
    strings = read_strings(Reader(data, reader.number("q")))
    reader.number("i")  # how many texts there are
    texts = {}
    for _ in range(reader.number("i")):
        reader.number("I")  # hash of the namespace
        namespace = reader.text()
        for _ in range(reader.number("i")):
            reader.number("I")  # hash of the key
            key = reader.text()
            reader.number("I")  # hash of the source text
            texts[namespace, key] = strings[reader.number("i")]
    return texts


def read_strings(reader: Reader) -> list[str]:
    strings = []
    for _ in range(reader.number("i")):
        strings.append(reader.text())
        reader.number("i")  # how many texts use it
    return strings


def squash(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name.replace("×", "x"))
    return re.sub(r"[^a-z0-9]", "", plain.lower())


class Translator:
    """Finds the translation of an English name among the texts of the game."""

    def __init__(self, english: Texts, translated: Texts) -> None:
        self._found: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for (namespace, key), text in english.items():
            if translation := translated.get((namespace, key), "").strip():
                self._found[squash(text)].append((namespace, translation))
        self._case = LetterCase(translated.values())

    def find(self, names: Iterable[str], namespace: str | None) -> str | None:
        """The translation of the first of the `names` the game has."""
        for name in names:
            found = self._found.get(squash(GAME_SPELLING.get(name, name)))
            if found:
                own = [text for where, text in found if where == namespace]
                return self._best(own or [text for _, text in found])
        return None

    def _best(self, texts: list[str]) -> str:
        """The most used spelling, if there is one in ordinary letters."""
        ordinary = [t for t in texts if is_ordinary(t) and t[0] != "("]
        best = Counter(ordinary or texts).most_common(1)[0][0]
        return best if ordinary else self._case.restore(best)


class LetterCase:
    """Undoes capitals in Russian, having seen which words the game writes small.

    Words are compared by their beginnings, as the endings change with the case.
    """

    def __init__(self, texts: Iterable[str]) -> None:
        self._small = Counter({stem(word): 1000 for word in ORDINARY.split()})
        self._capital: Counter[str] = Counter()
        self._acronyms = set(ACRONYMS)
        for text in filter(is_ordinary, texts):
            for match in WORD.finditer(text):
                word = match[0]
                if word.islower():
                    self._small[stem(word)] += 1
                elif word.isupper() and len(word) > 1:
                    self._acronyms.add(word)
                elif re.search(r"[\w,] $", text[: match.start()]):  # not at the start of a sentence
                    self._capital[stem(word)] += 1

    def restore(self, text: str) -> str:
        def fix(match: re.Match[str]) -> str:
            word, small = match[0].upper(), match[0].lower()
            before, after = text[: match.start()], text[match.end() :]
            if small in AFTER_NUMBERS or (before.endswith("-") and small in PARTICLES):
                return small
            if word in self._acronyms or is_designation(word, before, after):
                return word if match[0].islower() else match[0]
            if small in FOREIGN or not before:
                return word.capitalize()
            is_common = self._small[stem(word)] > self._capital[stem(word)]
            return small if is_common or re.search(r"\d-$", before) else word.capitalize()

        return WORD.sub(fix, text)


def is_ordinary(text: str) -> bool:
    """Neither all capitals nor all small; designations such as 57-мм M1 do not count."""
    if re.search(r"\d-?ММ", text):
        return False
    words = [word for word in WORD.findall(text) if len(word) > 2]
    return not (any(map(str.isupper, words)) or all(map(str.islower, words)))


def stem(word: str) -> str:
    return word.lower()[: max(4, len(word) - 2)]


def is_designation(word: str, before: str, after: str) -> bool:
    """Letters that go with a number or stand for a shape: ППШ-41, М18, 85-мм Д-5Т, Г-образный."""
    if len(word) == 1 and (after.startswith("-") or re.search(r"\d-?$", before)):
        return True
    return len(word) <= 4 and re.match(r"-?\d", after) is not None


def names_of(catalog: dict[str, Any]) -> dict[str, dict[str, list[str]]]:
    """What to translate: for each kind, the key in names.json and the English names to try."""
    points = {
        point["name"]
        for layer in catalog["layers"]
        for sector in layer["layout"]["sectors"]
        for point in sector
    }
    return {
        "maps": {m["id"]: [m["pretty_name"]] for m in catalog["maps"]},
        "modes": {mode: [mode] for mode in sorted({layer["mode"] for layer in catalog["layers"]})},
        "points": {name: [name] for name in sorted(points)},
        "factions": {f["short_name"]: [f["name"]] for f in catalog["factions"]},
        "roles": {r["name"]: [r["pretty_name"]] for r in catalog["roles"]},
        "loadouts": {loadout["name"]: [loadout["name"]] for loadout in catalog["loadouts"]},
        # The log names weapons and vehicles the way the game shows them.
        "weapons": {w["id"]: [w["id"].split(" [")[0], w["name"]] for w in catalog["weapons"]},
        "vehicles": {v["id"]: [v["id"], v["name"]] for v in catalog["vehicles"]},
    }


def translate(catalog: dict[str, Any], translator: Translator, own: Names) -> Names:
    """The names as the game has them, or else our `own`."""
    names: Names = {}
    for kind, wanted in names_of(catalog).items():
        found = {
            key: translator.find(english, NAMESPACES.get(kind)) or own.get(kind, {}).get(key)
            for key, english in wanted.items()
        }
        names[kind] = {key: text for key, text in found.items() if text}
        missing = [key for key, text in found.items() if not text]
        print(f"{kind}: {len(names[kind])} of {len(wanted)}")
        if missing:
            print("  not translated: " + ", ".join(missing))
    return names


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="holds en.locres, ru.locres and so on")
    folder = parser.parse_args().folder
    catalog = json.loads((CATALOG / "catalog.json").read_text("utf-8"))
    own = json.loads(OWN_NAMES.read_text("utf-8"))
    english = read_locres((folder / "en.locres").read_bytes())
    names = {}
    for path in sorted(folder.glob("*.locres")):
        if path.stem != "en":
            print(f"== {path.stem}")
            translator = Translator(english, read_locres(path.read_bytes()))
            names[path.stem] = translate(catalog, translator, own.get(path.stem, {}))
    output = CATALOG / "names.json"
    output.write_text(json.dumps(names, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
