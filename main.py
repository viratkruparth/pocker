from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uuid
import random
from itertools import combinations

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")

RANKS = "23456789TJQKA"
SUITS = ["♠", "♥", "♦", "♣"]
MIN_RAISE = 2
STARTING_CHIPS = 1000
BET_PRESETS = [2, 5, 10, 25, 50, 100, 500]
HAND_NAMES = {
    9: "Straight Flush",
    8: "Four of a Kind",
    7: "Full House",
    6: "Flush",
    5: "Straight",
    4: "Three of a Kind",
    3: "Two Pair",
    2: "One Pair",
    1: "High Card",
}


def make_deck():
    return [f"{r}{s}" for s in SUITS for r in RANKS]


def rank_value(card: str):
    return RANKS.index(card[0])


def find_straight_high(ranks):
    unique = sorted(set(ranks))
    if len(unique) < 5:
        return None
    for i in range(len(unique) - 4):
        window = unique[i : i + 5]
        if window == list(range(window[0], window[0] + 5)):
            return window[-1]
    if set([12, 0, 1, 2, 3]).issubset(unique):
        return 3
    return None


def evaluate_five(cards):
    ranks = sorted((rank_value(c) for c in cards), reverse=True)
    suits = [c[1] for c in cards]
    rank_counts = {r: ranks.count(r) for r in set(ranks)}
    sorted_counts = sorted(((cnt, r) for r, cnt in rank_counts.items()), reverse=True)
    flush = len(set(suits)) == 1
    straight_high = find_straight_high(ranks)

    if flush and straight_high is not None:
        return (9, straight_high)

    if sorted_counts[0][0] == 4:
        four = sorted_counts[0][1]
        kicker = max(r for r in ranks if r != four)
        return (8, four, kicker)

    if sorted_counts[0][0] == 3 and len(sorted_counts) > 1 and sorted_counts[1][0] == 2:
        three = sorted_counts[0][1]
        pair = sorted_counts[1][1]
        return (7, three, pair)

    if flush:
        return (6, *ranks)

    if straight_high is not None:
        return (5, straight_high)

    if sorted_counts[0][0] == 3:
        three = sorted_counts[0][1]
        kickers = sorted((r for r in ranks if r != three), reverse=True)[:2]
        return (4, three, *kickers)

    if sorted_counts[0][0] == 2 and len(sorted_counts) > 1 and sorted_counts[1][0] == 2:
        high_pair = max(sorted_counts[0][1], sorted_counts[1][1])
        low_pair = min(sorted_counts[0][1], sorted_counts[1][1])
        kicker = max(r for r in ranks if r != high_pair and r != low_pair)
        return (3, high_pair, low_pair, kicker)

    if sorted_counts[0][0] == 2:
        pair = sorted_counts[0][1]
        kickers = sorted((r for r in ranks if r != pair), reverse=True)[:3]
        return (2, pair, *kickers)

    return (1, *ranks)


def evaluate_best(cards):
    best = None
    for combo in combinations(cards, 5):
        score = evaluate_five(combo)
        if best is None or score > best:
            best = score
    return best


class ConnectionManager:
    def __init__(self):
        self.rooms = {}

    def create_room(self, room_id: str, size: int, starting_chips: int = STARTING_CHIPS):
        return {
            "players": {},
            "host": None,
            "ready": {},
            "player_state": {},
            "player_hands": {},
            "player_bets": {},
            "community": [],
            "deck": [],
            "pot": 0,
            "current_bet": 0,
            "turn_order": [],
            "turn_index": 0,
            "phase": "lobby",
            "started": False,
            "max_players": size,
            "buy_in": starting_chips,
            "bet_presets": BET_PRESETS,
            "winner": None,
            "round_actions": {},
        }

    async def connect(self, room_id: str, username: str, websocket: WebSocket):
        await websocket.accept()
        room = self.rooms.setdefault(room_id, self.create_room(room_id, 10))
        room["players"][username] = websocket
        room["ready"].setdefault(username, False)
        room["player_state"].setdefault(username, {"chips": room.get("buy_in", STARTING_CHIPS), "bet": 0, "status": "waiting", "ready": False})
        if not room.get("host"):
            room["host"] = username
        await self.broadcast_room(room_id)

    async def disconnect(self, room_id: str, username: str):
        room = self.rooms.get(room_id)
        if not room:
            return
        room["players"].pop(username, None)
        room["ready"].pop(username, None)
        room["player_state"].pop(username, None)
        room["player_hands"].pop(username, None)
        room["player_bets"].pop(username, None)
        room["round_actions"].pop(username, None)
        if username == room.get("host"):
            room["host"] = next(iter(room["players"]), None)
        if not room["players"]:
            self.rooms.pop(room_id, None)
        else:
            await self.broadcast_room(room_id)

    async def broadcast(self, room_id: str, message: dict):
        room = self.rooms.get(room_id)
        if not room:
            return
        websockets = list(room["players"].values())
        for ws in websockets:
            try:
                await ws.send_json(message)
            except:
                pass

    async def send_to(self, room_id: str, username: str, message: dict):
        room = self.rooms.get(room_id)
        if not room:
            return
        ws = room.get("players", {}).get(username)
        if not ws:
            return
        try:
            await ws.send_json(message)
        except:
            pass

    async def broadcast_room(self, room_id: str):
        room = self.rooms.get(room_id)
        if not room:
            return
        public_players = []
        current_player = None
        if room["started"] and room["turn_order"]:
            current_player = room["turn_order"][room["turn_index"]]
        for name in room["players"].keys():
            state = room["player_state"].get(name, {})
            public_players.append(
                {
                    "name": name,
                    "ready": state.get("ready", False),
                    "chips": state.get("chips", STARTING_CHIPS),
                    "status": state.get("status", "waiting"),
                    "bet": state.get("bet", 0),
                    "current": name == current_player,
                }
            )
        await self.broadcast(room_id, {"type": "players", "players": public_players, "host": room.get("host"), "max_players": room.get("max_players"), "started": room.get("started", False), "winner": room.get("winner")})
        await self.broadcast(
            room_id,
            {
                "type": "game_state",
                "phase": room.get("phase"),
                "community": room.get("community", []),
                "pot": room.get("pot", 0),
                "current_bet": room.get("current_bet", 0),
                "current_player": current_player,
                "min_raise": MIN_RAISE,
                "started": room.get("started", False),
                "buy_in": room.get("buy_in", STARTING_CHIPS),
                "bet_presets": room.get("bet_presets", BET_PRESETS),
            },
        )
        for name, ws in room["players"].items():
            player_state = room["player_state"].get(name, {})
            try:
                await ws.send_json(
                    {
                        "type": "private_state",
                        "hole": room["player_hands"].get(name, []),
                        "my_chips": player_state.get("chips", STARTING_CHIPS),
                        "my_bet": player_state.get("bet", 0),
                        "my_status": player_state.get("status", "waiting"),
                        "my_ready": player_state.get("ready", False),
                        "my_name": name,
                        "is_current": name == current_player,
                    }
                )
            except:
                pass

    def pay_bet(self, room, username, amount):
        bets = room["player_bets"]
        state = room["player_state"][username]
        amount = min(amount, state["chips"])
        state["chips"] -= amount
        bets[username] = bets.get(username, 0) + amount
        state["bet"] = bets[username]
        room["pot"] += amount

    def next_active_player(self, room):
        order = room["turn_order"]
        if not order:
            return None
        idx = room["turn_index"]
        for i in range(1, len(order) + 1):
            candidate = order[(idx + i) % len(order)]
            if room["player_state"].get(candidate, {}).get("status") == "active":
                return (idx + i) % len(order)
        return None

    def round_complete(self, room):
        active = [name for name, state in room["player_state"].items() if state.get("status") == "active"]
        if len(active) <= 1:
            return True
        for name in active:
            state = room["player_state"].get(name, {})
            if state.get("bet", 0) != room.get("current_bet", 0):
                return False
            if not room["round_actions"].get(name, False):
                return False
        return True

    async def advance_phase(self, room_id: str):
        room = self.rooms.get(room_id)
        if not room:
            return
        if room["phase"] == "preflop":
            room["community"] = [room["deck"].pop() for _ in range(3)]
            room["phase"] = "flop"
        elif room["phase"] == "flop":
            room["community"].append(room["deck"].pop())
            room["phase"] = "turn"
        elif room["phase"] == "turn":
            room["community"].append(room["deck"].pop())
            room["phase"] = "river"
        elif room["phase"] == "river":
            await self.resolve_showdown(room_id)
            return
        for name in room["turn_order"]:
            if room["player_state"].get(name, {}).get("status") == "active":
                room["turn_index"] = room["turn_order"].index(name)
                break
        room["current_bet"] = 0
        room["player_bets"] = {name: 0 for name in room["turn_order"]}
        for state in room["player_state"].values():
            if state.get("status") == "active":
                state["bet"] = 0
        room["round_actions"] = {name: False for name in room["turn_order"] if room["player_state"].get(name, {}).get("status") == "active"}
        await self.broadcast_room(room_id)

    async def resolve_showdown(self, room_id: str):
        room = self.rooms.get(room_id)
        if not room:
            return
        active_players = [name for name, state in room["player_state"].items() if state.get("status") == "active"]
        if not active_players:
            room["phase"] = "lobby"
            room["started"] = False
            room["winner"] = None
            await self.broadcast_room(room_id)
            return
        if len(active_players) == 1:
            winner = active_players[0]
            room["player_state"][winner]["chips"] += room["pot"]
            room["winner"] = [winner]
        else:
            best_scores = {}
            for name in active_players:
                all_cards = room["player_hands"].get(name, []) + room["community"]
                best_scores[name] = evaluate_best(all_cards)
            best_score = max(best_scores.values())
            winners = [name for name, score in best_scores.items() if score == best_score]
            share = room["pot"] // len(winners)
            for winner in winners:
                room["player_state"][winner]["chips"] += share
            room["winner"] = winners
        room["phase"] = "showdown"
        room["started"] = False
        await self.broadcast_room(room_id)

    async def process_action(self, room_id: str, username: str, action: str):
        room = self.rooms.get(room_id)
        if not room or not room.get("started"):
            await self.send_to(room_id, username, {"type": "error", "msg": "No active game"})
            return
        current = room["turn_order"][room["turn_index"]]
        if username != current:
            await self.send_to(room_id, username, {"type": "error", "msg": "Not your turn"})
            return
        state = room["player_state"].get(username)
        if not state or state.get("status") != "active":
            return
        amount = 0
        if isinstance(action, dict):
            action_type = action.get("type")
            amount = int(action.get("amount", 0) or 0)
        else:
            action_type = action
        if action_type == "fold":
            state["status"] = "folded"
            room["round_actions"][username] = True
        elif action_type == "check":
            if room["current_bet"] != state.get("bet", 0):
                await self.send_to(room_id, username, {"type": "error", "msg": "Cannot check when a bet is active"})
                return
            room["round_actions"][username] = True
        elif action_type == "call":
            pay_amount = room["current_bet"] - state.get("bet", 0)
            if pay_amount < 0:
                pay_amount = 0
            self.pay_bet(room, username, pay_amount)
            room["round_actions"][username] = True
        elif action_type == "bet":
            if room["current_bet"] != 0:
                await self.send_to(room_id, username, {"type": "error", "msg": "A bet is already active"})
                return
            if amount <= 0:
                amount = MIN_RAISE
            if amount < MIN_RAISE:
                await self.send_to(room_id, username, {"type": "error", "msg": f"Minimum bet is {MIN_RAISE}"})
                return
            self.pay_bet(room, username, amount)
            room["current_bet"] = state.get("bet", 0)
            for name, ps in room["player_state"].items():
                if ps.get("status") == "active":
                    room["round_actions"][name] = False
            room["round_actions"][username] = True
        elif action_type == "raise":
            if room["current_bet"] == 0:
                await self.send_to(room_id, username, {"type": "error", "msg": "Use Bet before raising"})
                return
            if amount <= room["current_bet"]:
                await self.send_to(room_id, username, {"type": "error", "msg": "Raise must exceed the current bet"})
                return
            if amount < room["current_bet"] + MIN_RAISE:
                await self.send_to(room_id, username, {"type": "error", "msg": f"Raise must be at least {MIN_RAISE} above current bet"})
                return
            self.pay_bet(room, username, amount - state.get("bet", 0))
            room["current_bet"] = state.get("bet", 0)
            for name, ps in room["player_state"].items():
                if ps.get("status") == "active":
                    room["round_actions"][name] = False
            room["round_actions"][username] = True
        else:
            return
        remaining = [name for name, ps in room["player_state"].items() if ps.get("status") == "active"]
        if len(remaining) <= 1:
            await self.resolve_showdown(room_id)
            return
        next_index = self.next_active_player(room)
        if next_index is not None:
            room["turn_index"] = next_index
        if self.round_complete(room):
            await self.advance_phase(room_id)
            return
        await self.broadcast_room(room_id)

    async def start_round(self, room_id: str):
        room = self.rooms.get(room_id)
        if not room:
            return
        players = list(room["players"].keys())
        if len(players) < 2:
            return
        random.shuffle(players)
        room["turn_order"] = players
        room["deck"] = make_deck()
        random.shuffle(room["deck"])
        room["player_hands"] = {name: [room["deck"].pop(), room["deck"].pop()] for name in players}
        room["player_bets"] = {name: 0 for name in players}
        room["community"] = []
        for name in players:
            state = room["player_state"].setdefault(name, {"chips": room.get("buy_in", STARTING_CHIPS), "bet": 0, "status": "waiting", "ready": False})
            state["status"] = "active"
            state["bet"] = 0
            state["ready"] = False
        room["pot"] = 0
        room["current_bet"] = 0
        room["phase"] = "preflop"
        room["started"] = True
        room["winner"] = None
        room["round_actions"] = {name: False for name in players}
        room["turn_index"] = 0
        await self.broadcast_room(room_id)

manager = ConnectionManager()

@app.get("/create_room")
async def create_room(size: int = 10, buy_in: int = STARTING_CHIPS):
    room_id = uuid.uuid4().hex[:6]
    manager.rooms.setdefault(room_id, manager.create_room(room_id, size, buy_in))
    return {"room": room_id, "max_players": size, "buy_in": buy_in}

@app.get("/")
async def get_index():
    return FileResponse("static/index.html")

@app.websocket("/ws/{room_id}/{username}")
async def websocket_endpoint(websocket: WebSocket, room_id: str, username: str):
    await manager.connect(room_id, username, websocket)
    try:
        while True:
            data = await websocket.receive_json()
            t = data.get("type")
            if t == "chat":
                await manager.broadcast(room_id, {"type": "chat", "username": username, "text": data.get("text")})
            elif t == "ready":
                room = manager.rooms.get(room_id, {})
                if room is not None:
                    room.setdefault("ready", {})[username] = bool(data.get("ready", True))
                    state = room.setdefault("player_state", {}).setdefault(username, {"chips": room.get("buy_in", STARTING_CHIPS), "bet": 0, "status": "waiting", "ready": False})
                    state["ready"] = bool(data.get("ready", True))
                    await manager.broadcast_room(room_id)
            elif t == "start":
                room = manager.rooms.get(room_id, {})
                if room.get("host") == username and not room.get("started"):
                    players = list(room.get("players", {}).keys())
                    ready_map = room.get("ready", {})
                    if len(players) >= 2 and all(ready_map.get(p, False) for p in players):
                        await manager.start_round(room_id)
                    else:
                        await websocket.send_json({"type": "error", "msg": "Not all players ready or insufficient players"})
            elif t == "action":
                action = data.get("action")
                await manager.process_action(room_id, username, action)
            elif t in ("webrtc-offer", "webrtc-answer", "webrtc-candidate"):
                target = data.get("target")
                payload = data.get("payload")
                if target:
                    await manager.send_to(room_id, target, {"type": t, "from": username, "payload": payload})
            elif t == "invite":
                await websocket.send_json({"type": "invite", "link": f"/?room={room_id}"})
    except WebSocketDisconnect:
        await manager.disconnect(room_id, username)
    except Exception:
        await manager.disconnect(room_id, username)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
