from contextlib import asynccontextmanager
import json
import logging
import time
from pathlib import Path
from typing import Any, Dict

import httpx
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse

from core.benchmark import run_benchmark_suite
from core.engine import RoomManager
from core.journal import build_review_report, export_replay
from core.models import AI_DIFFICULTY_PROFILES, ANIME_CHARACTERS, PRESETS, Phase, ROLE_INFO
from core.trace import create_branch_room

logging.basicConfig(level=logging.INFO)

rooms = RoomManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    rooms.start_gc_loop(interval=60.0)
    try:
        yield
    finally:
        rooms.stop_gc_loop()


app = FastAPI(title="Eclipse Council · Werewolf AI v3.5", lifespan=lifespan)

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"


@app.get("/api/meta")
async def get_meta():
    return {
        "presets": PRESETS,
        "roles": {r.value: info for r, info in ROLE_INFO.items()},
        "characters": ANIME_CHARACTERS,
        "ai_difficulties": AI_DIFFICULTY_PROFILES,
    }


@app.get("/api/rooms")
async def list_rooms():
    return {"rooms": rooms.list_rooms()}


@app.post("/api/rooms")
async def create_room(payload: Dict[str, Any]):
    session_id = str(payload.get("session_id", "")).strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="缺少会话标识")
    name = str(payload.get("name", "旅人")).strip() or "旅人"
    preset = str(payload.get("preset", "6p"))
    auto_fill_ai = bool(payload.get("auto_fill_ai", True))
    spectator = bool(payload.get("spectator", False))
    ai_config = payload.get("ai") if isinstance(payload.get("ai"), dict) else None

    custom_fields = (
        "role_counts",
        "win_rule",
        "enable_sheriff",
        "witch_self_save_first_night",
        "double_detonate_voids_badge",
        "wwk_drag_disables_hunter",
        "first_night_dead_can_run_sheriff",
        "competitive_night_mask",
        "fixed_night_window",
        "enable_challenges",
        "ai_difficulty",
    )
    custom_config = {k: payload[k] for k in custom_fields if k in payload}
    if preset == "custom" and "preset" not in custom_config:
        custom_config["preset"] = "custom"

    try:
        room = rooms.create_room(
            host_session_id=session_id,
            host_name=name,
            preset=preset,
            auto_fill_ai=auto_fill_ai,
            spectator=spectator,
            ai_config=ai_config,
            custom_config=custom_config or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": room.code, "state": room.build_state_for(session_id)}


@app.post("/api/ai/test")
async def test_ai_connection(payload: Dict[str, Any]):
    base_url = str(payload.get("base_url") or "").strip().rstrip("/")
    api_key = str(payload.get("api_key") or "").strip()
    model = str(payload.get("model") or "").strip()
    if not base_url or not api_key or not model:
        raise HTTPException(status_code=400, detail="请填写完整的 Base URL、模型名与 API Key")
    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": 8,
                    "messages": [{"role": "user", "content": "Reply OK"}],
                },
            )
        latency_ms = int(round((time.monotonic() - t0) * 1000))
        if resp.status_code != 200:
            return {"ok": False, "status_code": resp.status_code, "detail": f"接口返回 HTTP {resp.status_code}", "latency_ms": latency_ms}
        reply = ""
        try:
            reply = str(resp.json()["choices"][0]["message"]["content"]).strip()[:40]
        except Exception:
            reply = "OK"
        return {"ok": True, "model": model, "latency_ms": latency_ms, "reply": reply}
    except Exception as exc:
        latency_ms = int(round((time.monotonic() - t0) * 1000))
        return {"ok": False, "status_code": 0, "detail": f"连接失败：{type(exc).__name__}", "latency_ms": latency_ms}


@app.post("/api/rooms/{code}/join")
async def join_room(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在或已关闭")
    session_id = str(payload.get("session_id", "")).strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="缺少会话标识")
    name = str(payload.get("name", "旅人")).strip() or "旅人"
    spectator = bool(payload.get("spectator", False))
    preferred_seat = payload.get("seat_id")
    room.join_human(session_id, name, preferred_seat=preferred_seat, spectator=spectator)
    await room.broadcast_snapshot()
    return {"code": room.code, "state": room.build_state_for(session_id)}


@app.post("/api/rooms/{code}/config")
async def update_room_config(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if session_id != room.host_session_id:
        raise HTTPException(status_code=403, detail="仅房主可修改房间配置")
    try:
        room.update_config(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await room.broadcast_snapshot()
    return {"status": "ok", "config": room.config.to_dict()}


@app.post("/api/rooms/{code}/seats/{seat_id}/toggle-ai")
async def toggle_seat_ai(code: str, seat_id: int, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if session_id != room.host_session_id:
        raise HTTPException(status_code=403, detail="仅房主可调整座位")
    try:
        room.toggle_seat_ai(seat_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await room.broadcast_snapshot()
    return {"status": "ok"}


@app.post("/api/rooms/{code}/seats/{seat_id}/ai-model")
async def bind_seat_ai_model(code: str, seat_id: int, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if session_id != room.host_session_id:
        raise HTTPException(status_code=403, detail="仅房主可绑定座位模型")
    try:
        meta = room.set_seat_ai_model(seat_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await room.broadcast_snapshot()
    return {"status": "ok", "seat_id": seat_id, "ai": meta}


@app.post("/api/rooms/{code}/seats/{seat_id}/sit")
async def sit_on_seat(code: str, seat_id: int, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="缺少会话标识")
    name = str(payload.get("name", "旅人")).strip() or "旅人"
    try:
        room.sit_human(session_id, name, seat_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await room.broadcast_snapshot()
    return {"status": "ok", "state": room.build_state_for(session_id)}


@app.post("/api/rooms/{code}/seats/{seat_id}/character")
async def change_seat_character(code: str, seat_id: int, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    character_id = str(payload.get("character_id", "")).strip()
    if not session_id or not character_id:
        raise HTTPException(status_code=400, detail="缺少会话标识或角色ID")
    try:
        room.set_seat_character(session_id, seat_id, character_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await room.broadcast_snapshot()
    return {"status": "ok", "state": room.build_state_for(session_id)}


@app.post("/api/rooms/{code}/branch")
async def branch_room_from_checkpoint(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    checkpoint_id = str(payload.get("checkpoint_id", "")).strip()
    if not session_id or not checkpoint_id:
        raise HTTPException(status_code=400, detail="缺少会话标识或检查点ID")
    try:
        branch = await create_branch_room(rooms, room, checkpoint_id, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"code": branch.code, "state": branch.build_state_for(session_id)}


@app.post("/api/rooms/{code}/prefer-role")
async def prefer_role(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="缺少会话标识")
    role_key = str(payload.get("role", "random")).strip()
    try:
        room.set_preferred_role(session_id, role_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await room.broadcast_snapshot()
    return {"status": "ok", "preferred_role": room.config.preferred_roles.get(session_id, "random")}


@app.post("/api/rooms/{code}/clock")
async def control_clock(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="缺少会话标识")
    try:
        await room.handle_clock_control(session_id, payload)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "status": "ok",
        "clock": room.clock.to_dict(
            can_control=room._can_control_clock(session_id),
            god_view_enabled=session_id in room.god_view_sessions,
            can_toggle_god_view=room._can_toggle_god_view(session_id),
        ),
    }


@app.get("/api/rooms/{code}/review")
async def get_review(code: str, session_id: str = ""):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    if room.phase != Phase.GAME_OVER and not (session_id and room._is_god_viewer(session_id)):
        raise HTTPException(status_code=403, detail="仅对局结束或观战/上帝视角可查看全知复盘")
    return build_review_report(room)


@app.get("/api/rooms/{code}/replay")
async def get_replay(code: str, scope: str = "public", format: str = "json", session_id: str = ""):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    try:
        content, media_type = export_replay(room, scope=scope, session_id=session_id or None, fmt=format)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    ext = "md" if format == "markdown" else "json"
    return PlainTextResponse(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="eclipse_{room.code}_{scope}.{ext}"'},
    )


@app.post("/api/benchmark/run")
async def run_benchmark(payload: Dict[str, Any] = None):
    ai_cfg = payload.get("ai") if isinstance(payload, dict) and isinstance(payload.get("ai"), dict) else None
    return await run_benchmark_suite(ai_cfg)


@app.post("/api/rooms/{code}/fill-ai")
async def fill_ai(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if session_id != room.host_session_id:
        raise HTTPException(status_code=403, detail="仅房主可操作")
    room.fill_ai()
    await room.broadcast_snapshot()
    return {"status": "ok"}


@app.post("/api/rooms/{code}/start")
async def start_room(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if session_id != room.host_session_id:
        raise HTTPException(status_code=403, detail="仅房主可启动游戏")
    try:
        await room.start_game()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "started"}


@app.post("/api/rooms/{code}/reset")
async def reset_room(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    session_id = str(payload.get("session_id", "")).strip()
    if session_id != room.host_session_id:
        raise HTTPException(status_code=403, detail="仅房主可重置房间")
    await room.reset_to_lobby()
    return {"status": "reset"}


@app.post("/api/rooms/{code}/broadcast")
async def admin_broadcast(code: str, payload: Dict[str, Any]):
    room = rooms.get_room(code)
    if not room:
        raise HTTPException(status_code=404, detail="房间不存在")
    text = str(payload.get("message", "")).strip()
    if not text:
        raise HTTPException(status_code=400, detail="消息不能为空")
    await room.add_message("admin", text, sender_name="法官", channel="public")
    return {"status": "sent"}


@app.websocket("/ws/room/{code}")
async def room_websocket(
    websocket: WebSocket,
    code: str,
    session_id: str = "",
    name: str = "旅人",
    spectator: int = 0,
    last_seq: int = 0,
):
    room = rooms.get_room(code)
    if not room or not session_id:
        await websocket.accept()
        await websocket.close(code=1008)
        return

    await websocket.accept()
    room.join_human(session_id, name, spectator=bool(spectator))
    room.connections[session_id] = websocket
    missed = room.get_missed_events(session_id, last_seq) if last_seq > 0 else None
    if missed is not None:
        for env in missed:
            await room._send_json(session_id, env)
        await room._send_json(session_id, {"type": "event", "seq": room._next_seq_for(session_id), "event": {"type": "sync_complete"}})
    else:
        await room.broadcast_snapshot()

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict):
                await room.handle_client_message(session_id, data)
    except WebSocketDisconnect:
        pass
    finally:
        if room.connections.get(session_id) == websocket:
            room.connections.pop(session_id, None)
            await room.handle_disconnect(session_id)


@app.get("/assets/{asset_path:path}")
async def serve_frontend_asset(asset_path: str):
    assets_root = (FRONTEND_DIST_DIR / "assets").resolve()
    target = (assets_root / asset_path).resolve()
    if not str(target).startswith(str(assets_root)) or not target.is_file():
        raise HTTPException(status_code=404, detail="资源不存在")
    return FileResponse(target)


@app.get("/role-cards/{file_path:path}")
async def serve_role_card(file_path: str):
    dist_cards = (FRONTEND_DIST_DIR / "role-cards").resolve()
    public_cards = (BASE_DIR / "frontend" / "public" / "role-cards").resolve()
    for root in (dist_cards, public_cards):
        target = (root / file_path).resolve()
        if str(target).startswith(str(root)) and target.is_file():
            return FileResponse(target)
    raise HTTPException(status_code=404, detail="卡面资源不存在")


@app.get("/portraits/{file_path:path}")
async def serve_portrait(file_path: str):
    dist_portraits = (FRONTEND_DIST_DIR / "portraits").resolve()
    public_portraits = (BASE_DIR / "frontend" / "public" / "portraits").resolve()
    for root in (dist_portraits, public_portraits):
        target = (root / file_path).resolve()
        if str(target).startswith(str(root)) and target.is_file():
            return FileResponse(target)
    raise HTTPException(status_code=404, detail="立绘资源不存在")


@app.get("/favicon.svg")
@app.get("/favicon.ico")
async def serve_favicon():
    for candidate in (
        FRONTEND_DIST_DIR / "favicon.svg",
        BASE_DIR / "frontend" / "public" / "favicon.svg",
    ):
        if candidate.is_file():
            return FileResponse(candidate, media_type="image/svg+xml")
    raise HTTPException(status_code=404, detail="图标资源不存在")


@app.get("/admin")
@app.get("/admin/")
async def admin_page():
    return FileResponse(TEMPLATES_DIR / "admin.html")


@app.get("/")
async def index():
    dist_index = FRONTEND_DIST_DIR / "index.html"
    if dist_index.is_file():
        return FileResponse(dist_index)
    return FileResponse(TEMPLATES_DIR / "game.html")
