"""Writes the rows of every layer as the Python analysis sees them, for the web tests to match."""

import json
from pathlib import Path

from lamacast.analysis import capture_state
from lamacast.catalog import load_catalog
from lamacast.model import Session

SCORES = [(2, 2), (2, 3), (1, 4), (0, 5), (5, 0), (3, 1), (3, 0), (4, 1), (1, 1), (2, 1)]
OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "territory.json"


def main() -> None:
    catalog = load_catalog()
    cases = []
    for layer in catalog.layers:
        game_map = catalog.game_map(layer.map_id)
        if game_map is None:
            continue
        for allied, axis in SCORES:
            session = Session(
                server_name="t",
                map_name=layer.id,
                mode=layer.mode,
                allied_score=allied,
                axis_score=axis,
            )
            state = capture_state(layer, game_map, session)
            cases.append(
                {
                    "layer": layer.id,
                    "score": [allied, axis],
                    "contested": list(state.contested),
                    "owners": [side.value for side in state.owners],
                }
            )
    OUT.write_text(json.dumps(cases, separators=(",", ":")), encoding="utf-8")
    print(len(cases), "cases")


if __name__ == "__main__":
    main()
