import asyncio
import json
import random
import time
import websockets

# Define players by team
players = {
    "Axis": [
        {"name": "IronWolf", "steamId": "76561198000000001"},
        {"name": "PanzerAce", "steamId": "76561198000000002"},
        {"name": "MG42Max", "steamId": "76561198000000003"},
    ],
    "Allies": [
        {"name": "TommyGun", "steamId": "76561198000000011"},
        {"name": "YankSniper", "steamId": "76561198000000012"},
        {"name": "CaptainJoe", "steamId": "76561198000000013"},
    ],
}

weapons = [
    "MP40",
    "M1 GARAND",
    "THOMPSON",
    "KARABINER 98K",
    "STG44",
    "BAR",
]

async def mock_crcon(websocket):
    print("🧪 Client connected to mock server")
    
    async def send_kills():
        while True:
            # Random teams
            killer_team = "Axis" if random.random() < 0.5 else "Allies"
            victim_team = "Allies" if killer_team == "Axis" else "Axis"
            
            killer = random.choice(players[killer_team])
            victim = random.choice(players[victim_team])
            weapon = random.choice(weapons)
            now_ms = int(time.time() * 1000)
            
            message = f"{killer['name']}({killer_team}/{killer['steamId']}) -> {victim['name']}({victim_team}/{victim['steamId']}) with {weapon}"
            
            fake_kill = {
                "logs": [
                    {
                        "id": f"{now_ms}-0",
                        "log": {
                            "version": 1,
                            "timestamp_ms": now_ms,
                            "relative_time_ms": -100,
                            "raw": "",
                            "line_without_time": "",
                            "action": "KILL",
                            "player": killer["name"],
                            "steam_id_64_1": killer["steamId"],
                            "player2": victim["name"],
                            "steam_id_64_2": victim["steamId"],
                            "weapon": weapon,
                            "message": message,
                            "sub_content": None,
                        },
                    }
                ]
            }
            
            try:
                await websocket.send(json.dumps(fake_kill))
            except Exception as e:
                print(f"🧪 Send fail: {e}")
                break
            await asyncio.sleep(2)

    try:
        async for message in websocket:
            print(f"🧪 Received: {message}")
            # Start sending kills after first message/subscription
            asyncio.create_task(send_kills())
    except websockets.exceptions.ConnectionClosed:
        print("🧪 Client disconnected")

async def main():
    async with websockets.serve(mock_crcon, "localhost", 4000):
        print("🧪 Mock CRCON WebSocket running at ws://localhost:4000")
        await asyncio.Future()  # run forever

if __name__ == "__main__":
    asyncio.run(main())
