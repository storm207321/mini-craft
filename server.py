"""
server.py — HTTP & WebSocket Server for "CRAFT KING"
Serves index.html on http://localhost:8000 and synchronizes the 5x 10km realms,
20-minute day/night cycles, 10s enemy respawns, 60s tree respawns, rock mining,
wooden house building, water pond refills, friend requests, and secure disk saves over ws://localhost:8765.
"""

import asyncio
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
import uuid

from game import CraftKingWorld

try:
    import websockets
except ImportError as exc:
    raise SystemExit("Install websockets first: pip install websockets") from exc


WORLD = CraftKingWorld()
CLIENTS = {}


def run_http(port: int = 8000):
    root = os.path.dirname(os.path.abspath(__file__))
    handler = partial(SimpleHTTPRequestHandler, directory=root)
    httpd = ThreadingHTTPServer(("0.0.0.0", port), handler)
    print(f"[HTTP] CRAFT KING running at http://localhost:{port}")
    httpd.serve_forever()


async def ws_client(websocket):
    pid = str(uuid.uuid4())[:8]
    WORLD.add_player(pid)
    CLIENTS[pid] = websocket
    print(f"[JOIN] Player {pid} entered CRAFT KING.")

    try:
        async for raw in websocket:
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            kind = msg.get("type")
            if kind == "move":
                WORLD.update_kinematics(
                    pid,
                    float(msg.get("x", 0.0)),
                    float(msg.get("y", 0.0)),
                    float(msg.get("z", 12.0)),
                    float(msg.get("yaw", 0.0)),
                    float(msg.get("pitch", 0.12)),
                )
            elif kind == "update_profile":
                res = WORLD.update_profile(
                    pid,
                    player_name=msg.get("player_name"),
                    country_flag=msg.get("country_flag"),
                    char_id=msg.get("selected_char_id"),
                    dress_id=msg.get("selected_dress_id"),
                )
                await websocket.send(json.dumps({"type": "profile_result", **res}))
            elif kind == "friend_request":
                res = WORLD.send_friend_request(pid, str(msg.get("target_uid", "")))
                await websocket.send(json.dumps({"type": "friend_result", **res}))
            elif kind == "enemy_provoked":
                WORLD.mark_enemy_provoked(pid, str(msg.get("enemy_id", "")))
            elif kind == "enemy_killed":
                WORLD.queue_enemy_respawn(
                    str(msg.get("enemy_id", "")),
                    str(msg.get("name", "Poacher")),
                    float(msg.get("spawn_x", 0.0)),
                    float(msg.get("spawn_z", 0.0)),
                    int(msg.get("map_idx", 0)),
                )
            elif kind == "tree_felled":
                res = WORLD.record_tree_felled(
                    pid,
                    str(msg.get("tree_id", "")),
                    float(msg.get("x", 0.0)),
                    float(msg.get("z", 0.0)),
                    int(msg.get("map_idx", 0)),
                )
                await websocket.send(json.dumps({"type": "tree_result", **res}))
            elif kind == "rock_broken":
                res = WORLD.record_rock_broken(pid, int(msg.get("pieces", 4)))
                await websocket.send(json.dumps({"type": "rock_result", **res}))
            elif kind == "build_house":
                res = WORLD.build_wooden_house(pid, float(msg.get("x", 0.0)), float(msg.get("z", 0.0)))
                await websocket.send(json.dumps({"type": "house_result", **res}))
            elif kind == "fill_water":
                res = WORLD.refill_water_bottle(pid)
                await websocket.send(json.dumps({"type": "water_result", **res}))
            elif kind == "tame_pet":
                res = WORLD.record_tamed_pet(pid, str(msg.get("animal_name", "Wild Beast")))
                await websocket.send(json.dumps({"type": "tame_result", **res}))
            elif kind == "complete_tasks":
                res = WORLD.complete_map_tasks(pid, int(msg.get("map_idx", 0)))
                await websocket.send(json.dumps({"type": "task_unlock", **res}))
            elif kind == "portal":
                res = WORLD.enter_next_portal(pid)
                await websocket.send(json.dumps({"type": "portal_result", **res}))
    except websockets.ConnectionClosed:
        pass
    finally:
        CLIENTS.pop(pid, None)
        WORLD.remove_player(pid)
        print(f"[LEAVE] Player {pid} disconnected (Progress saved to craft_king_save.json).")


async def world_tick_loop():
    while True:
        respawned_enemies, respawned_trees = WORLD.tick(0.05)
        if CLIENTS:
            snap = WORLD.snapshot()
            enemy_payload = [
                {
                    "enemy_id": r.enemy_id,
                    "name": r.name,
                    "x": r.spawn_x,
                    "z": r.spawn_z,
                    "map_idx": r.map_idx,
                }
                for r in respawned_enemies
            ]
            tree_payload = [
                {
                    "tree_id": t.tree_id,
                    "x": t.x,
                    "z": t.z,
                    "map_idx": t.map_idx,
                }
                for t in respawned_trees
            ]
            for pid, ws in list(CLIENTS.items()):
                try:
                    await ws.send(
                        json.dumps({
                            "type": "state",
                            "self_id": pid,
                            "respawned_enemies": enemy_payload,
                            "respawned_trees": tree_payload,
                            **snap,
                        })
                    )
                except Exception:
                    pass
        await asyncio.sleep(0.05)


async def main():
    threading.Thread(target=run_http, args=(8000,), daemon=True).start()
    print("[WS] CRAFT KING server listening on ws://localhost:8765")
    async with websockets.serve(ws_client, "0.0.0.0", 8765):
        await world_tick_loop()


if __name__ == "__main__":
    asyncio.run(main())