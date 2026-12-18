"""Сводка по собранным данным: какие режимы и карты попали в запись и достаточно ли их.

Запуск: python summarize.py data
"""

from __future__ import annotations

import glob
import gzip
import json
import os
import sys
from typing import Any, Dict, Iterator, List

MODES = ("warfare", "offensive", "skirmish", "conquest")
MIN_MATCH_SECONDS = 600
MIN_PLAYERS = 20


def read_records(directory: str) -> Iterator[Dict[str, Any]]:
    for path in sorted(glob.glob(os.path.join(directory, "*.jsonl.gz"))):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as f:
                for line in f:
                    try:
                        yield json.loads(line)
                    except ValueError:
                        continue
        except (EOFError, OSError):
            continue  # недописанный хвост файла после обрыва


def mode_of(session: Dict[str, Any]) -> str:
    """Сервер называет режимы по-разному ("USSR Offensive"), сводим к четырём."""
    name = str(session.get("gameMode") or "?").lower()
    for mode in MODES:
        if mode in name:
            return mode
    return name


def split_matches(records: Iterator[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Матч — подряд идущие сессии с одной картой и режимом без скачка оставшегося времени вверх."""
    matches: List[Dict[str, Any]] = []
    cur: Dict[str, Any] = {}
    last_remaining = None
    for rec in records:
        body = rec.get("b")
        if rec.get("c") != "GetServerInformation" or not isinstance(body, dict):
            continue
        if rec.get("a") == "session":
            key = (body.get("mapId"), mode_of(body))
            remaining = body.get("remainingMatchTime")
            jump = (isinstance(remaining, (int, float)) and last_remaining is not None
                    and remaining > last_remaining + 120)
            if not cur or key != cur["key"] or jump:
                cur = {"key": key, "start": rec["t"], "end": rec["t"], "scores": [],
                       "morale": [], "sessions": 0, "players_max": 0, "samples": 0, "zero": 0,
                       "positions": 0}
                matches.append(cur)
            if isinstance(remaining, (int, float)):
                last_remaining = remaining
            cur["end"] = rec["t"]
            cur["sessions"] += 1
            score = (body.get("alliedScore"), body.get("axisScore"))
            if not cur["scores"] or cur["scores"][-1][1:] != score:
                cur["scores"].append((rec["t"] - cur["start"],) + score)
            morale = (body.get("alliedMorale"), body.get("axisMorale"))
            if not cur["morale"] or cur["morale"][-1][1:] != morale:
                cur["morale"].append((rec["t"] - cur["start"],) + morale)
        elif rec.get("a") == "players" and cur:
            players = body.get("players") or []
            cur["players_max"] = max(cur["players_max"], len(players))
            for p in players:
                pos = p.get("worldPosition") or {}
                cur["samples"] += 1
                if not (pos.get("x") or pos.get("y") or pos.get("z")):
                    cur["zero"] += 1
    return matches


def log_kinds(directory: str) -> Dict[str, int]:
    """Строки админ-лога по типу: первое слово сообщения (KILL, CHAT, CONNECTED, MATCH...)."""
    kinds: Dict[str, int] = {}
    for rec in read_records(directory):
        if rec.get("c") == "GetAdminLogNew" and isinstance(rec.get("b"), list):
            for entry in rec["b"]:
                words = str(entry.get("message", "?")).replace(":", " ").replace("[", " ").split()
                kind = words[0] if words else "?"
                kinds[kind] = kinds.get(kind, 0) + 1
    return kinds


def verdict(matches: List[Dict[str, Any]]) -> List[str]:
    lines = []
    for mode in MODES:
        good = [m for m in matches if m["key"][1] == mode
                and m["end"] - m["start"] >= MIN_MATCH_SECONDS and m["players_max"] >= MIN_PLAYERS]
        seen = [m for m in matches if m["key"][1] == mode]
        if good:
            state = "ЕСТЬ (%d матч., лучший %d мин, %d игроков)" % (
                len(good), max(m["end"] - m["start"] for m in good) / 60,
                max(m["players_max"] for m in good))
        elif seen:
            state = "мало: матчей %d, но короче %d мин или меньше %d игроков" % (
                len(seen), MIN_MATCH_SECONDS // 60, MIN_PLAYERS)
        else:
            state = "НЕТ"
        lines.append("  %-10s %s" % (mode, state))
    return lines


def main(argv: List[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    if len(argv) != 2:
        print(__doc__)
        return 2
    directory = argv[1]
    matches = split_matches(read_records(directory))
    print("Матчей в данных: %d" % len(matches))
    for m in matches:
        minutes = (m["end"] - m["start"]) / 60
        zero = 100.0 * m["zero"] / m["samples"] if m["samples"] else 0.0
        print("- %s / %s: %.0f мин, до %d игроков, позиция (0,0,0): %.0f%%"
              % (m["key"][0], m["key"][1], minutes, m["players_max"], zero))
        print("    смен счёта: %d, первые: %s" % (len(m["scores"]), m["scores"][:6]))
        print("    смен морали: %d, первые: %s" % (len(m["morale"]), m["morale"][:4]))
    kinds = log_kinds(directory)
    print("Строк админ-лога: %d %s" % (sum(kinds.values()), dict(sorted(kinds.items()))))
    print("Покрытие режимов:")
    print("\n".join(verdict(matches)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
