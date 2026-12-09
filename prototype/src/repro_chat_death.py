
import sys
import os
import time
import pygame

# Mock dependencies
sys.path.append(os.getcwd())

class MockPlayer:
    def __init__(self, id, name, team, unit, role_id, role, loadout):
        self.id = id
        self.name = name
        self.team = team
        self.unit = unit
        self.role_id = role_id
        self.role = role
        self.loadout = loadout

# Mock RCON for MapViewer init
class MockRcon:
    def __init__(self):
        self.crcon_ws_url = None
        self.crcon_api_token = None

import src.map_viewer as mv
mv.rcon = MockRcon()

# Instantiate MapViewer in a minimal state
viewer = mv.MapViewer(None)

# 1. Setup Data
print("--- Setting up Mock Data ---")
viewer.team_colors = {"Axis": (200, 50, 50), "Allies": (50, 100, 200)}

# Add a player to interpolation_data (The "Map Data")
p1 = MockPlayer("123", "TestPlayer", "Axis", "Able", "officer", "officer", "nco")
viewer.interpolation_data["123"] = {
    'player': p1,
    'display_pos': (100, 100),
    'start_pos': (100, 100),
    'target_pos': (100, 100),
    'start_time': time.time()
}
# Add interpolation data for killer too
pk = MockPlayer("999", "Killer", "Allies", "Baker", "rifleman", "rifleman", "standard issue")
viewer.interpolation_data["999"] = {
    'player': pk,
    'display_pos': (200, 200),
    'start_pos': (200, 200),
    'target_pos': (200, 200),
    'start_time': time.time()
}

# 2. Test Chat Logic
print("\n--- Testing Chat Logic ---")
chat_log = {
    "action": "CHAT",
    "message": "CHAT[Axis] TestPlayer: Hello World (123)", # Simulating ID in message
    "player": "TestPlayer" # RCON usually provides this
}
viewer._on_chat(chat_log)

if viewer.chat_feed:
    msg = viewer.chat_feed[0]
    print(f"Processed Chat Message: '{msg['message']}'")
    print(f"Resolved Squad: '{msg.get('squad')}' (Expected: 'Able')")
    print(f"Resolved Color: {msg.get('color')} (Expected: (255, 30, 30))")
    
    if msg.get('squad') == "Able" and msg.get('color') == (255, 30, 30) and "(123)" not in msg['message']:
        print(">> Chat Logic PASSED")
    else:
        print(">> Chat Logic FAILED")
else:
    print(">> Chat Logic FAILED (No message in feed)")

# 3. Test Death Logic
print("\n--- Testing Death Logic ---")
kill_log = {
    "player_id_1": "999", # killer
    "player_name_1": "Killer",
    "player_id_2": "123", # victim
    "player_name_2": "TestPlayer",
    "weapon": "Kar98k"
}
viewer._on_kill(kill_log)

print(f"Dying Players Count: {len(viewer.dying_players)}")
print(f"Dead Tombstones: {viewer.dead_tombstones.keys()}")

# Check for duplicates or incorrect keys
if len(viewer.dying_players) == 1:
    k = list(viewer.dying_players.keys())[0]
    print(f"Dying Key: {k}")
    entry = viewer.dying_players[k]
    print(f"Dying Role: {entry.get('role')} (Expected: officer)")
    print(f"Dying Loadout: {entry.get('loadout')} (Expected: nco)")
    
    if entry.get('role') == 'officer':
        print(">> Death Data Capture PASSED")
    else:
        print(">> Death Data Capture FAILED")
else:
    print(f">> Death Logic FAILED (Count {len(viewer.dying_players)})")

# Check suppression
print("\n--- Testing Suppression Logic ---")
# Simulate loop check
p_id = "123"
p_name_norm = "testplayer"
is_suppressed = (p_id in viewer.dead_tombstones) or (str(p_id) in viewer.dead_tombstones) or (p_name_norm in viewer.dead_tombstones)
print(f"Is Player '123' suppressed? {is_suppressed}")

if is_suppressed:
    print(">> Suppression PASSED")
else:
    print(">> Suppression FAILED")
