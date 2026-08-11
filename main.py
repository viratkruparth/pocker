from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import uuid

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/create_room")
async def create_room(size: int = 10):
    room_id = uuid.uuid4().hex[:6]
    manager.rooms.setdefault(room_id, {"players": {}, "host": None, "ready": {}, "max_players": size, "started": False})
    return {"room": room_id, "max_players": size}

class ConnectionManager:
    def __init__(self):
        # rooms: room_id -> {players: {username: websocket}, host: username, ready: {username: bool}, max_players: int, started: bool}
        self.rooms = {}

    async def connect(self, room_id: str, username: str, websocket: WebSocket):
        await websocket.accept()
        room = self.rooms.setdefault(room_id, {"players": {}, "host": username, "ready": {}, "max_players": 10, "started": False})
        # replace existing connection if present (reconnect)
        room["players"][username] = websocket
        room["ready"].setdefault(username, False)
        if not room.get("host"):
            room["host"] = username
        await self.broadcast_players(room_id)

    async def disconnect(self, room_id: str, username: str):
        room = self.rooms.get(room_id)
        if not room:
            return
        room["players"].pop(username, None)
        room["ready"].pop(username, None)
        if username == room.get("host"):
            room["host"] = next(iter(room["players"]), None)
        if not room["players"]:
            self.rooms.pop(room_id, None)
        else:
            await self.broadcast_players(room_id)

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

    async def broadcast_players(self, room_id: str):
        room = self.rooms.get(room_id)
        if not room:
            return
        players = []
        for name in list(room["players"].keys()):
            players.append({"name": name, "ready": room.get("ready", {}).get(name, False)})
        await self.broadcast(room_id, {"type": "players", "players": players, "host": room.get("host"), "max_players": room.get("max_players"), "started": room.get("started", False)})

manager = ConnectionManager()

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
                    await manager.broadcast_players(room_id)
            elif t == "start":
                room = manager.rooms.get(room_id, {})
                if room.get("host") == username and not room.get("started"):
                    # require minimum players and everyone ready
                    players = list(room.get("players", {}).keys())
                    min_players = 4
                    ready_map = room.get("ready", {})
                    if len(players) >= min_players and all(ready_map.get(p, False) for p in players):
                        room["started"] = True
                        # assign simple roles: 1 impostor if >=4
                        import random
                        roles = {}
                        impostors = 1 if len(players) >= 4 else 0
                        names = players.copy()
                        random.shuffle(names)
                        for i, n in enumerate(names):
                            roles[n] = "impostor" if i < impostors else "crewmate"
                        # send each player their role privately
                        for n, ws in room.get("players", {}).items():
                            try:
                                await ws.send_json({"type": "role", "role": roles.get(n, "crewmate")})
                            except:
                                pass
                        await manager.broadcast(room_id, {"type": "start", "by": username})
                    else:
                        await websocket.send_json({"type": "error", "msg": "Not all players ready or insufficient players"})
            elif t == "action":
                # game actions: bet, raise, fold, check — broadcast to room
                action = data.get("action")
                await manager.broadcast(room_id, {"type": "action", "username": username, "action": action})
            # WebRTC signaling messages: forward to target user
            elif t in ("webrtc-offer","webrtc-answer","webrtc-candidate"):
                target = data.get("target")
                payload = data.get("payload")
                if target:
                    await manager.send_to(room_id, target, {"type": t, "from": username, "payload": payload})
            elif t == "invite":
                # send a relative invite link back; client will build full URL
                await websocket.send_json({"type": "invite", "link": f"/?room={room_id}"})
    except WebSocketDisconnect:
        await manager.disconnect(room_id, username)
    except Exception:
        await manager.disconnect(room_id, username)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
