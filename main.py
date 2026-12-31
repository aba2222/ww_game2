import asyncio
from contextlib import asynccontextmanager
import hashlib
import hmac
from pathlib import Path
import secrets

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
import json

from constants import Tag
from game import game_main
from player import Player, manager
from protocol import stage_name
from state import GameState

import logging
logging.basicConfig(level=logging.INFO)

import random
roles = [
    ("Wolf", [Tag.WEREWOLF, Tag.ALIVE]),
    ("WolfKing", [Tag.WOLFKING, Tag.ALIVE]),
#    ("Witch", [Tag.WITCH, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE]),
    ("Seer", [Tag.SEER, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE]),
#    ("Hunter", [Tag.HUNTER, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE]),
    ("Guard", [Tag.GUARD, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE]),
    ("Villager", [Tag.VILLAGER, Tag.GOODPERSON, Tag.ALIVE]),
    ("Villager", [Tag.VILLAGER, Tag.GOODPERSON, Tag.ALIVE]),
]

ROLE_TAGS = {
    "Wolf": [Tag.WEREWOLF, Tag.ALIVE],
    "WolfKing": [Tag.WOLFKING, Tag.ALIVE],
    "Seer": [Tag.SEER, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE],
    "Guard": [Tag.GUARD, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE],
    "Villager": [Tag.VILLAGER, Tag.GOODPERSON, Tag.ALIVE],
}

def create_players(role_list):
    random.shuffle(role_list)

    players = []

    for player_id, (name, tags) in enumerate(role_list):
        players.append(
            Player(
                player_id,
                name,
                tags,
                f"token_{player_id}"
            )
        )

    return players

players = create_players(roles)

state = GameState(players)
manager.set_player_count(len(players))
game_start_event = asyncio.Event()
game_started = False
game_config_complete = False
admin_password_salt = None
admin_password_hash = None
admin_token = None


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)


def require_admin(x_admin_token: str = Header(default=None)):
    if not admin_token or not hmac.compare_digest(x_admin_token or "", admin_token):
        raise HTTPException(status_code=401, detail="管理员未登录")
    return True


def require_unstarted():
    if game_started:
        raise HTTPException(status_code=409, detail="游戏已经开始，不能修改配置")


def get_admin_snapshot():
    players_info = []
    for i, player in enumerate(players):
        players_info.append({
            "id": i,
            "identity": player.get_identity(),
            "alive": Tag.ALIVE in player.get_tags(),
            "tags": [tag.name for tag in player.get_tags()],
            "connected": manager.active_connections[i] is not None,
        })
    return {
        "game_started": game_started,
        "config_complete": game_config_complete,
        "password_configured": admin_password_hash is not None,
        "stage": stage_name(state.current_stage),
        "players": players_info,
        "history": state.admin_message_history[-100:],
    }


def configure_roles(role_names):
    if len(role_names) != len(players):
        raise HTTPException(status_code=400, detail="角色数量与玩家数量不一致")
    invalid_roles = [name for name in role_names if name not in ROLE_TAGS]
    if invalid_roles:
        raise HTTPException(status_code=400, detail=f"未知角色: {', '.join(invalid_roles)}")

    for player, role_name in zip(players, role_names):
        player.set_role(role_name, ROLE_TAGS[role_name])


async def broadcast_admin_message(message, scope="broadcast", recipient=None):
    event = {
        "type": "admin",
        "scope": scope,
        "player": "管理员",
        "msg": message,
    }
    if recipient is not None:
        event["recipient"] = recipient
    state.admin_message_history.append(event)
    if recipient is None:
        await manager.broadcast(json.dumps(event, ensure_ascii=False))
    else:
        await manager.send_personal_message(json.dumps(event, ensure_ascii=False), recipient)

async def wait_for_game_start():
    await game_start_event.wait()
    await game_main(state)

@asynccontextmanager
async def lifespan(app: FastAPI):
    game_task = asyncio.create_task(wait_for_game_start())
    yield
    game_task.cancel()

app = FastAPI(lifespan=lifespan)

@app.post("/start")
async def start_game(x_admin_token: str = Header(default=None)):
    require_admin(x_admin_token)
    if not game_config_complete:
        raise HTTPException(status_code=409, detail="请先完成角色配置")
    global game_started
    if game_started:
        return {"status": "started"}
    game_started = True
    game_start_event.set()
    return {"status": "started"}

@app.get("/")
async def game():
    template_path = Path(__file__).resolve().parent / "templates" / "game.html"
    return FileResponse(template_path)

@app.get("/admin")
@app.get("/admin/")
async def admin():
    template_path = Path(__file__).resolve().parent / "templates" / "admin.html"
    return FileResponse(template_path)

@app.get("/game-status")
async def game_status():
    return {
        "ready": game_started and game_config_complete,
        "started": game_started,
        "config_complete": game_config_complete,
    }

@app.get("/admin/bootstrap")
async def admin_bootstrap():
    return {"password_configured": admin_password_hash is not None}

@app.post("/admin/password")
async def set_admin_password(payload: dict):
    global admin_password_salt, admin_password_hash, admin_token
    if admin_password_hash is not None:
        raise HTTPException(status_code=409, detail="管理员密码已设置，请使用登录")
    password = payload.get("password")
    if not isinstance(password, str) or len(password) < 6:
        raise HTTPException(status_code=400, detail="管理员密码至少需要 6 位")
    admin_password_salt = secrets.token_bytes(16)
    admin_password_hash = hash_password(password, admin_password_salt)
    admin_token = secrets.token_urlsafe(32)
    return {"token": admin_token}

@app.post("/admin/login")
async def login_admin(payload: dict):
    password = payload.get("password")
    if admin_password_hash is None:
        raise HTTPException(status_code=409, detail="管理员密码尚未设置")
    if not isinstance(password, str):
        raise HTTPException(status_code=401, detail="密码错误")
    candidate = hash_password(password, admin_password_salt)
    if not hmac.compare_digest(candidate, admin_password_hash):
        raise HTTPException(status_code=401, detail="密码错误")
    global admin_token
    admin_token = secrets.token_urlsafe(32)
    return {"token": admin_token}

@app.get("/admin/status")
async def admin_status(x_admin_token: str = Header(default=None)):
    require_admin(x_admin_token)
    return get_admin_snapshot()

@app.post("/admin/roles")
async def set_roles(payload: dict, x_admin_token: str = Header(default=None)):
    require_admin(x_admin_token)
    require_unstarted()
    role_names = payload.get("roles")
    if not isinstance(role_names, list):
        raise HTTPException(status_code=400, detail="roles 必须是角色数组")
    configure_roles(role_names)
    global game_config_complete
    game_config_complete = True
    return {"status": "configured", "roles": role_names}

@app.post("/admin/broadcast")
async def broadcast(payload: dict, x_admin_token: str = Header(default=None)):
    require_admin(x_admin_token)
    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")
    await broadcast_admin_message(message.strip())
    return {"status": "sent"}

@app.post("/admin/private")
async def private_message(payload: dict, x_admin_token: str = Header(default=None)):
    require_admin(x_admin_token)
    message = payload.get("message")
    player_id = payload.get("player_id")
    if not isinstance(message, str) or not message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")
    if not isinstance(player_id, int) or isinstance(player_id, bool) or not 0 <= player_id < len(players):
        raise HTTPException(status_code=400, detail="无效的玩家编号")
    await broadcast_admin_message(message.strip(), scope="private", recipient=player_id)
    return {"status": "sent"}

@app.post("/admin/start")
async def admin_start(x_admin_token: str = Header(default=None)):
    return await start_game(x_admin_token)

@app.websocket("/ws/{player_id}")
async def websocket_endpoint(websocket: WebSocket, player_id: int, token: str = None):
    # 身份验证逻辑
    if player_id < 0 or player_id >= len(players) or players[player_id].token != token:
        await websocket.accept() # 必须先 accept 才能关闭并发送状态码，或者直接拒绝握手
        await websocket.close(code=1008) # 1008: Policy Violation
        logging.warning(f"Authentication failed for player_id: {player_id}, token: {token}")
        return

    if not game_started or not game_config_complete:
        await websocket.accept()
        await websocket.close(code=1008)
        logging.warning(f"Player {player_id} attempted to join before game configuration")
        return

    await manager.connect(player_id, websocket)
    
    # 连接成功后立即发送状态同步快照
    snapshot = state.get_snapshot(player_id)
    await manager.send_personal_message(json.dumps(snapshot), player_id)

    try:
        while True:
            await state.get_new_message(player_id, await websocket.receive_text())
    except WebSocketDisconnect:
        await manager.broadcast(json.dumps({"type": "system", "msg": f"{player_id} exit the game"}))
    finally:
        manager.disconnect(player_id, websocket)
