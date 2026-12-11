"""
game.py — Authoritative 10km x 10km Open-World State for "CRAFT KING"
Features:
- Five 10,000m x 10,000m realms with distinct colors, terrain & shuffled object placements.
- 20-minute Day/Night cycle (1200s) with blue/dark-blue day sky to pitch-black starry night.
- 6 Free Fire-style Characters (Jai, J Bees, Alock, Kelly, Misha, Nora) & 10 Animated Costumes each.
- Neutral-until-provoked enemy AI state, 5-hit falling trees with 60s respawn, 4-6 hit cracking rocks,
  collectible wood/stone drops, and player-built 3D wooden houses.
- Secure SHA-256 Offline Google Account Save Vault, Free Fire-style Unique ID & Friend Request Mail.
"""

from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
import time
from typing import Dict, List, Optional


WORLD_HALF_METERS = 5000.0
DAY_NIGHT_CYCLE_SEC = 1200.0  # 20 minutes
TREE_RESPAWN_SEC = 60.0       # 1 minute
ENEMY_RESPAWN_SEC = 10.0      # 10 seconds
SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "craft_king_save.json")

ALPHABETICAL_REALMS = [
    {"code": "A", "name": "[A] Yellow-Gold Sunburst Desert", "weather": "Extreme Heat", "boss": "Ignis Scorp-Titan", "boss_hp": 1200},
    {"code": "B", "name": "[B] White-Blue Frostpeak Snow", "weather": "Winter and Snow", "boss": "Valkyr Frost-Behemoth", "boss_hp": 1600},
    {"code": "C", "name": "[C] Blue-Gold Coastal Sea", "weather": "Sea Wind", "boss": "Tempest Leviathan-Lord", "boss_hp": 2000},
    {"code": "D", "name": "[D] Deep Monsoon Rainforest", "weather": "Heavy Rain", "boss": "Maelstrom Kong-Jaguar", "boss_hp": 2400},
    {"code": "E", "name": "[E] Rainbow Heaven & Granny's Haven", "weather": "Rainbow Paradise", "boss": "Elysian Eclipse Warden", "boss_hp": 2800},
]

VALID_CHARACTER_IDS = {"m_jai", "m_jbees", "m_alock", "f_kelly", "f_misha", "f_nora"}


def hash_google_vault(email: str, pin: str) -> tuple[str, str]:
    clean_email = email.strip().lower()
    vault_hash = hashlib.sha256(f"CRAFTKING_SALT_V3::{clean_email}::{pin}".encode("utf-8")).hexdigest()
    uid = "CK-" + hashlib.sha256(f"UID::{clean_email}".encode("utf-8")).hexdigest()[:8].upper()
    return vault_hash, uid


@dataclass
class InventoryItem:
    name: str
    qty: int = 1


@dataclass
class EnemyRespawnEntry:
    enemy_id: str
    name: str
    spawn_x: float
    spawn_z: float
    map_idx: int = 0
    remaining_sec: float = ENEMY_RESPAWN_SEC


@dataclass
class TreeRespawnEntry:
    tree_id: str
    x: float
    z: float
    map_idx: int = 0
    remaining_sec: float = TREE_RESPAWN_SEC


@dataclass
class BuiltHouseEntry:
    house_id: str
    owner_id: str
    map_idx: int
    x: float
    z: float


@dataclass
class CraftKingPlayer:
    player_id: str
    player_name: str = "CraftKing"
    country_flag: str = "🇮🇳"
    unique_id: str = "CK-OFFLINE"
    google_vault_hash: str = ""
    selected_char_id: str = "m_jai"
    selected_dress_id: str = "m_jai_c1"
    friends: List[str] = field(default_factory=list)
    mailbox: List[dict] = field(default_factory=list)
    map_idx: int = 0
    x: float = 0.0
    y: float = 0.0
    z: float = 12.0
    yaw: float = 0.0
    pitch: float = 0.12
    hp: float = 100.0
    hydration: float = 100.0
    water_bottle_level: float = 100.0
    stamina: float = 100.0
    hunger: float = 100.0
    coins: int = 3
    tamed_pets: List[str] = field(default_factory=list)
    key_fragments: List[str] = field(default_factory=list)
    tasks_completed: List[int] = field(default_factory=lambda: [0, 0, 0, 0, 0])
    portal_unlocked: List[bool] = field(default_factory=lambda: [False, False, False, False, False])
    built_houses: List[dict] = field(default_factory=list)
    inventory: List[Optional[InventoryItem]] = field(default_factory=lambda: [None] * 500)

    def __post_init__(self):
        starter = [
            InventoryItem("King Sword", 1),
            InventoryItem("Miner Shovel", 1),
            InventoryItem("Capture Ball", 20),
            InventoryItem("Water Bottle", 1),
            InventoryItem("Campfire+Match", 5),
        ]
        for idx, item in enumerate(starter):
            if self.inventory[idx] is None:
                self.inventory[idx] = item

    def add_item(self, name: str, qty: int = 1) -> bool:
        for item in self.inventory:
            if item and item.name == name:
                item.qty += qty
                return True
        for idx in range(len(self.inventory)):
            if self.inventory[idx] is None:
                self.inventory[idx] = InventoryItem(name=name, qty=qty)
                return True
        return False

    def consume_item(self, name: str, qty: int = 1) -> bool:
        for idx, item in enumerate(self.inventory):
            if item and item.name == name and item.qty >= qty:
                item.qty -= qty
                if item.qty <= 0:
                    self.inventory[idx] = None
                return True
        return False


class CraftKingWorld:
    """Authoritative offline-capable simulation for CRAFT KING with secure disk saves."""

    def __init__(self):
        self.players: Dict[str, CraftKingPlayer] = {}
        self.respawn_queue: List[EnemyRespawnEntry] = []
        self.tree_respawn_queue: List[TreeRespawnEntry] = []
        self.built_houses: List[BuiltHouseEntry] = []
        self.provoked_enemies: Dict[str, set] = {}  # enemy_id -> set of player_ids
        self.is_night: bool = False
        self.cycle_remaining_sec: float = DAY_NIGHT_CYCLE_SEC
        self.saved_profiles: Dict[str, dict] = self._load_from_disk()

    def _load_from_disk(self) -> Dict[str, dict]:
        if os.path.exists(SAVE_FILE):
            try:
                with open(SAVE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def save_to_disk(self):
        for pid, p in self.players.items():
            profile_key = p.google_vault_hash or pid
            self.saved_profiles[profile_key] = {
                "player_name": p.player_name,
                "country_flag": p.country_flag,
                "unique_id": p.unique_id,
                "selected_char_id": p.selected_char_id,
                "selected_dress_id": p.selected_dress_id,
                "friends": list(p.friends),
                "mailbox": list(p.mailbox),
                "map_idx": p.map_idx,
                "x": p.x,
                "z": p.z,
                "coins": p.coins,
                "water_bottle_level": p.water_bottle_level,
                "tamed_pets": list(p.tamed_pets),
                "key_fragments": list(p.key_fragments),
                "tasks_completed": list(p.tasks_completed),
                "portal_unlocked": list(p.portal_unlocked),
                "built_houses": list(p.built_houses),
                "inventory": [asdict(it) if it else None for it in p.inventory],
                "saved_at": time.time(),
            }
        try:
            with open(SAVE_FILE, "w", encoding="utf-8") as f:
                json.dump(self.saved_profiles, f, indent=2)
        except Exception as exc:
            print(f"[SAVE ERROR] Could not write {SAVE_FILE}: {exc}")

    def add_player(self, player_id: str, vault_hash: str = "") -> CraftKingPlayer:
        p = CraftKingPlayer(player_id=player_id, google_vault_hash=vault_hash)
        lookup = vault_hash or player_id
        if lookup in self.saved_profiles:
            prof = self.saved_profiles[lookup]
            p.player_name = prof.get("player_name", "CraftKing")
            p.country_flag = prof.get("country_flag", "🇮🇳")
            p.unique_id = prof.get("unique_id", "CK-OFFLINE")
            char_id = prof.get("selected_char_id", "m_jai")
            p.selected_char_id = char_id if char_id in VALID_CHARACTER_IDS else "m_jai"
            p.selected_dress_id = prof.get("selected_dress_id", f"{p.selected_char_id}_c1")
            p.friends = list(prof.get("friends", []))
            p.mailbox = list(prof.get("mailbox", []))
            p.map_idx = prof.get("map_idx", 0)
            p.x = prof.get("x", 0.0)
            p.z = prof.get("z", 12.0)
            p.coins = prof.get("coins", 3)
            p.water_bottle_level = prof.get("water_bottle_level", 100.0)
            p.tamed_pets = list(prof.get("tamed_pets", []))
            p.key_fragments = list(prof.get("key_fragments", []))
            p.tasks_completed = list(prof.get("tasks_completed", [0, 0, 0, 0, 0]))
            p.portal_unlocked = list(prof.get("portal_unlocked", [False, False, False, False, False]))
            p.built_houses = list(prof.get("built_houses", []))
            raw_inv = prof.get("inventory", [])
            for idx in range(min(500, len(raw_inv))):
                if raw_inv[idx]:
                    p.inventory[idx] = InventoryItem(**raw_inv[idx])
        self.players[player_id] = p
        return p

    def remove_player(self, player_id: str):
        self.save_to_disk()
        self.players.pop(player_id, None)

    def update_profile(self, player_id: str, player_name: Optional[str] = None, country_flag: Optional[str] = None,
                       char_id: Optional[str] = None, dress_id: Optional[str] = None) -> Dict:
        p = self.players.get(player_id)
        if not p:
            return {"ok": False}
        if player_name:
            p.player_name = player_name.strip()[:20] or p.player_name
        if country_flag:
            p.country_flag = country_flag
        if char_id and char_id in VALID_CHARACTER_IDS:
            p.selected_char_id = char_id
        if dress_id:
            p.selected_dress_id = dress_id
        self.save_to_disk()
        return {
            "ok": True,
            "player_name": p.player_name,
            "country_flag": p.country_flag,
            "selected_char_id": p.selected_char_id,
            "selected_dress_id": p.selected_dress_id,
        }

    def send_friend_request(self, player_id: str, target_uid: str) -> Dict:
        p = self.players.get(player_id)
        if not p or not target_uid or target_uid == p.unique_id:
            return {"ok": False}
        mail_entry = {
            "id": f"req_out_{int(time.time() * 1000)}",
            "type": "sent_request",
            "from": f"{p.country_flag} {p.player_name}",
            "fromId": target_uid,
            "title": f"Friend Request sent to {target_uid}",
            "read": False,
        }
        p.mailbox.insert(0, mail_entry)
        self.save_to_disk()
        return {"ok": True, "mailbox": p.mailbox}

    def update_kinematics(self, player_id: str, x: float, y: float, z: float, yaw: float, pitch: float = 0.12):
        p = self.players.get(player_id)
        if not p:
            return
        p.x = max(-WORLD_HALF_METERS, min(WORLD_HALF_METERS, x))
        p.y = y
        p.z = max(-WORLD_HALF_METERS, min(WORLD_HALF_METERS, z))
        p.yaw = yaw
        p.pitch = max(-0.85, min(1.25, pitch))

    def mark_enemy_provoked(self, player_id: str, enemy_id: str):
        if enemy_id not in self.provoked_enemies:
            self.provoked_enemies[enemy_id] = set()
        self.provoked_enemies[enemy_id].add(player_id)

    def queue_enemy_respawn(self, enemy_id: str, name: str, spawn_x: float, spawn_z: float, map_idx: int = 0):
        self.provoked_enemies.pop(enemy_id, None)
        self.respawn_queue.append(
            EnemyRespawnEntry(
                enemy_id=enemy_id,
                name=name,
                spawn_x=spawn_x,
                spawn_z=spawn_z,
                map_idx=map_idx,
                remaining_sec=ENEMY_RESPAWN_SEC,
            )
        )

    def record_tree_felled(self, player_id: str, tree_id: str, x: float, z: float, map_idx: int = 0) -> Dict:
        p = self.players.get(player_id)
        if not p:
            return {"ok": False}
        p.add_item("Wooden Piece", 5)
        self.tree_respawn_queue.append(
            TreeRespawnEntry(tree_id=tree_id, x=x, z=z, map_idx=map_idx, remaining_sec=TREE_RESPAWN_SEC)
        )
        self.save_to_disk()
        return {"ok": True, "respawn_sec": TREE_RESPAWN_SEC, "wood_added": 5}

    def record_rock_broken(self, player_id: str, pieces: int = 4) -> Dict:
        p = self.players.get(player_id)
        if not p:
            return {"ok": False}
        p.add_item("Small Stone Piece", max(1, pieces))
        p.coins += 1
        self.save_to_disk()
        return {"ok": True, "stone_added": max(1, pieces), "coins": p.coins}

    def build_wooden_house(self, player_id: str, x: float, z: float) -> Dict:
        p = self.players.get(player_id)
        if not p:
            return {"ok": False, "reason": "Player not found"}
        if not p.consume_item("Wooden Piece", 5):
            return {"ok": False, "reason": "Need 5 Wooden Pieces in Bag"}
        house_id = f"house_{int(time.time() * 1000)}"
        entry = BuiltHouseEntry(house_id=house_id, owner_id=player_id, map_idx=p.map_idx, x=x, z=z)
        self.built_houses.append(entry)
        p.built_houses.append(asdict(entry))
        self.save_to_disk()
        return {"ok": True, "house": asdict(entry)}

    def refill_water_bottle(self, player_id: str) -> Dict:
        p = self.players.get(player_id)
        if not p:
            return {"ok": False}
        p.water_bottle_level = 100.0
        p.hydration = 100.0
        self.save_to_disk()
        return {"ok": True, "water_bottle_level": p.water_bottle_level}

    def record_tamed_pet(self, player_id: str, animal_name: str) -> Dict:
        p = self.players.get(player_id)
        if not p:
            return {"ok": False}
        p.tamed_pets.append(animal_name)
        self.save_to_disk()
        return {"ok": True, "tamed_pets": p.tamed_pets}

    def complete_map_tasks(self, player_id: str, map_idx: int) -> Dict:
        p = self.players.get(player_id)
        if not p or not (0 <= map_idx < 5):
            return {"ok": False}
        p.tasks_completed[map_idx] = 12
        p.portal_unlocked[map_idx] = True
        if map_idx < 4:
            frag = f"Key Piece [{map_idx + 1}/4]"
            if frag not in p.key_fragments:
                p.key_fragments.append(frag)
        self.save_to_disk()
        return {"ok": True, "keys": p.key_fragments, "portal_unlocked": True}

    def enter_next_portal(self, player_id: str) -> Dict:
        p = self.players.get(player_id)
        if not p or p.map_idx >= 4:
            return {"ok": False}
        if not p.portal_unlocked[p.map_idx]:
            return {"ok": False, "reason": "Complete all 12 map tasks first"}
        if p.map_idx == 3 and len(p.key_fragments) < 4:
            return {"ok": False, "reason": "All 4 broken key pieces required for [E] Rainbow Heaven"}
        p.map_idx += 1
        p.x, p.y, p.z = 0.0, 0.0, 12.0
        self.save_to_disk()
        return {"ok": True, "realm": ALPHABETICAL_REALMS[p.map_idx]}

    def tick(self, dt: float) -> tuple[List[EnemyRespawnEntry], List[TreeRespawnEntry]]:
        self.cycle_remaining_sec -= dt
        if self.cycle_remaining_sec <= 0.0:
            self.is_night = not self.is_night
            self.cycle_remaining_sec = DAY_NIGHT_CYCLE_SEC

        ready_enemies: List[EnemyRespawnEntry] = []
        remaining_enemies: List[EnemyRespawnEntry] = []
        for entry in self.respawn_queue:
            entry.remaining_sec -= dt
            if entry.remaining_sec <= 0.0:
                ready_enemies.append(entry)
            else:
                remaining_enemies.append(entry)
        self.respawn_queue = remaining_enemies

        ready_trees: List[TreeRespawnEntry] = []
        remaining_trees: List[TreeRespawnEntry] = []
        for t_entry in self.tree_respawn_queue:
            t_entry.remaining_sec -= dt
            if t_entry.remaining_sec <= 0.0:
                ready_trees.append(t_entry)
            else:
                remaining_trees.append(t_entry)
        self.tree_respawn_queue = remaining_trees

        return ready_enemies, ready_trees

    def snapshot(self) -> Dict:
        return {
            "timestamp": time.time(),
            "is_night": self.is_night,
            "sky_body": "Moon" if self.is_night else "Sun",
            "cycle_duration_sec": DAY_NIGHT_CYCLE_SEC,
            "cycle_remaining_sec": round(self.cycle_remaining_sec, 1),
            "built_houses_count": len(self.built_houses),
            "players": {
                pid: {
                    "player_name": p.player_name,
                    "country_flag": p.country_flag,
                    "unique_id": p.unique_id,
                    "selected_char_id": p.selected_char_id,
                    "selected_dress_id": p.selected_dress_id,
                    "map_idx": p.map_idx,
                    "x": round(p.x, 2),
                    "y": round(p.y, 2),
                    "z": round(p.z, 2),
                    "yaw": round(p.yaw, 3),
                    "pitch": round(p.pitch, 3),
                    "keys": len(p.key_fragments),
                    "pets": len(p.tamed_pets),
                }
                for pid, p in self.players.items()
            },
        }