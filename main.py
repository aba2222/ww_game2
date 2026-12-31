import asyncio
from collections import Counter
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
    ("Witch", [Tag.WITCH, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE]),
    ("Seer", [Tag.SEER, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE]),
#    ("Hunter", [Tag.HUNTER, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE]),
    ("Guard", [Tag.GUARD, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE]),
    ("Villager", [Tag.VILLAGER, Tag.GOODPERSON, Tag.ALIVE]),
]

ROLE_TAGS = {
    "Wolf": [Tag.WEREWOLF, Tag.ALIVE],
    "WolfKing": [Tag.WOLFKING, Tag.ALIVE],
    "Witch": [Tag.WITCH, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE],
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
lobby_open = False
identities_visible = True
role_assignment_mode = "manual"
role_counts = {"Wolf": 1, "WolfKing": 1, "Witch": 1, "Seer": 1, "Guard": 1, "Villager": 1}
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
    identities_revealable = identities_visible
    players_info = []
    for i, player in enumerate(players):
        players_info.append({
            "id": i,
            "identity": player.get_identity() if identities_revealable else "未知",
            "alive": Tag.ALIVE in player.get_tags(),
            "tags": [tag.name for tag in player.get_tags()] if identities_revealable else [],
            "connected": manager.active_connections[i] is not None,
            "token": player.token,
        })
    return {
        "game_started": game_started,
        "config_complete": game_config_complete,
        "lobby_open": lobby_open,
        "identities_visible": identities_visible,
        "role_assignment_mode": role_assignment_mode,
        "role_config_hidden": not identities_visible or role_assignment_mode == "random",
        "role_counts": role_counts,
        "player_count": len(players),
        "password_configured": admin_password_hash is not None,
        "stage": stage_name(state.current_stage),
        "players": players_info,
        "history": state.admin_message_history[-100:],
    }


def configure_roles(role_names, assignment="manual", requested_role_counts=None):
    global role_counts
    if requested_role_counts is not None:
        if not isinstance(requested_role_counts, dict):
            raise HTTPException(status_code=400, detail="角色数量配置格式错误")
        invalid_roles = [name for name in requested_role_counts if name not in ROLE_TAGS]
        if invalid_roles:
            raise HTTPException(status_code=400, detail=f"未知角色: {', '.join(invalid_roles)}")
        normalized_counts = {}
        for role_name in ROLE_TAGS:
            count = requested_role_counts.get(role_name, 0)
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise HTTPException(status_code=400, detail=f"{role_name} 数量无效")
            normalized_counts[role_name] = count
        if sum(normalized_counts.values()) != len(players):
            raise HTTPException(status_code=400, detail="角色数量与玩家数量不一致")
        role_counts = normalized_counts

    if assignment == "random":
        role_names = [
            role_name
            for role_name, count in role_counts.items()
            for _ in range(count)
        ]
    if len(role_names) != len(players):
        raise HTTPException(status_code=400, detail="角色数量与玩家数量不一致")
    invalid_roles = [name for name in role_names if name not in ROLE_TAGS]
    if invalid_roles:
        raise HTTPException(status_code=400, detail=f"未知角色: {', '.join(invalid_roles)}")
    enabled_roles = {name for name, count in role_counts.items() if count > 0}
    disabled_roles = [name for name in role_names if name not in enabled_roles]
    if disabled_roles:
        raise HTTPException(status_code=400, detail="角色配置包含未启用的角色")
    role_name_counts = Counter(role_names)
    enabled_role_counts = {
        role_name: count
        for role_name, count in role_counts.items()
        if count > 0
    }
    if assignment == "manual" and role_name_counts != Counter(enabled_role_counts):
        raise HTTPException(status_code=400, detail="角色数量配置与手动分配不一致")

    assigned_roles = list(role_names)
    if assignment == "random":
        random.shuffle(assigned_roles)
    elif assignment != "manual":
        raise HTTPException(status_code=400, detail="未知角色分配方式")

    for player, role_name in zip(players, assigned_roles):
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
    await manager.broadcast(json.dumps({
        "type": "game_start",
        "duration": 10,
        "msg": "身份已确认，游戏即将开始",
    }, ensure_ascii=False))
    await asyncio.sleep(10)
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
        "ready": lobby_open or (game_started and game_config_complete),
        "started": game_started,
        "config_complete": game_config_complete,
        "lobby_open": lobby_open,
    }

@app.post("/admin/configuration")
async def configure_players(payload: dict, x_admin_token: str = Header(default=None)):
    require_admin(x_admin_token)
    require_unstarted()

    count = payload.get("player_count")
    tokens = payload.get("tokens")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise HTTPException(status_code=400, detail="玩家数量必须是正整数")
    if tokens is None:
        tokens = [f"token_{player_id}" for player_id in range(count)]
    if not isinstance(tokens, list) or len(tokens) != count:
        raise HTTPException(status_code=400, detail="token 数量必须与玩家数量一致")
    if any(not isinstance(token, str) or not token.strip() for token in tokens):
        raise HTTPException(status_code=400, detail="token 不能为空")

    global players, state, lobby_open, game_config_complete, role_counts
    players = [
        Player(player_id, "Villager", [Tag.VILLAGER, Tag.ALIVE], token.strip())
        for player_id, token in enumerate(tokens)
    ]
    state = GameState(players)
    manager.set_player_count(count)
    lobby_open = False
    game_config_complete = False
    role_counts = {role_name: 0 for role_name in ROLE_TAGS}
    role_counts["Villager"] = count
    return {"status": "configured", "player_count": count, "tokens": tokens}

@app.post("/admin/lobby")
async def set_lobby_open(payload: dict, x_admin_token: str = Header(default=None)):
    require_admin(x_admin_token)
    require_unstarted()
    open_lobby = payload.get("open")
    if not isinstance(open_lobby, bool):
        raise HTTPException(status_code=400, detail="open 必须是布尔值")
    if open_lobby and not game_config_complete:
        raise HTTPException(status_code=409, detail="请先保存角色配置")
    global lobby_open
    lobby_open = open_lobby
    return {"status": "open" if lobby_open else "closed", "lobby_open": lobby_open}

@app.post("/admin/identity-visibility")
async def set_identity_visibility(payload: dict, x_admin_token: str = Header(default=None)):
    require_admin(x_admin_token)
    visible = payload.get("visible")
    if not isinstance(visible, bool):
        raise HTTPException(status_code=400, detail="visible 必须是布尔值")
    global identities_visible
    identities_visible = visible
    return {"status": "visible" if visible else "hidden", "identities_visible": visible}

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
    role_count_payload = payload.get("role_counts")
    assignment = payload.get("assignment", "manual")
    if not identities_visible:
        assignment = "random"
    if assignment == "random":
        if not isinstance(role_count_payload, dict):
            raise HTTPException(status_code=400, detail="随机分配必须配置角色数量")
        configure_roles([], assignment, role_count_payload)
    else:
        if not isinstance(role_names, list):
            raise HTTPException(status_code=400, detail="roles 必须是角色数组")
        configure_roles(role_names, assignment, role_count_payload)
    global game_config_complete, role_assignment_mode
    role_assignment_mode = assignment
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

    if not lobby_open and not game_started:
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
