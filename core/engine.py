import asyncio
import json
import logging
import random
import time
import uuid
from collections import Counter, deque
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

from fastapi import WebSocket

from core.ai_engine import AIController
from core.clock import GameClock
from core.journal import AIMemoryStore, EventJournal, build_review_report
from core.trace import GameTrace, capture_checkpoint
from core.models import (
    AI_DIFFICULTY_PROFILES,
    ANIME_CHARACTERS,
    AIConfig,
    DEATH_CAUSE_LABELS,
    DeathCause,
    DeathEvent,
    NightResolution,
    PRESETS,
    Phase,
    ROLE_INFO,
    Role,
    RoomConfig,
    Seat,
)

logger = logging.getLogger(__name__)

_NIGHT_SUBPHASES: Set[Phase] = {
    Phase.NIGHT_DREAMCATCHER,
    Phase.NIGHT_DANCER,
    Phase.NIGHT_MASQUERADE_CHECK,
    Phase.NIGHT_MASQUERADE_MASK,
    Phase.NIGHT_GUARD,
    Phase.NIGHT_WOLF,
    Phase.NIGHT_WOLF_BEAUTY,
    Phase.NIGHT_WITCH,
    Phase.NIGHT_SEER,
    Phase.NIGHT_GRAVEKEEPER,
}

_DETONATE_ALLOWED_PHASES: Set[Phase] = {
    Phase.SHERIFF_SIGNUP,
    Phase.SHERIFF_SPEECH,
    Phase.SHERIFF_PK_SPEECH,
    Phase.DAY_SPEECH,
    Phase.DAY_PK_SPEECH,
}


def _is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


class DetonateInterrupt(Exception):
    def __init__(self, wolf_seat_id: int, in_sheriff_phase: bool = False):
        self.wolf_seat_id = wolf_seat_id
        self.in_sheriff_phase = in_sheriff_phase


class GameRoom:
    """Event-driven Werewolf room with Resolution Engine, Observer View Masking, GameClock & 4-Layer AI Memory."""

    def __init__(self, code: str, host_session_id: str, config: Optional[RoomConfig] = None):
        self.code = code
        self.host_session_id = host_session_id
        self.config = config or RoomConfig()
        self.seats: List[Seat] = []
        self.spectators: Dict[str, str] = {}
        self.connections: Dict[str, WebSocket] = {}
        self.join_order: List[str] = [host_session_id]
        self.host_grace_seconds: float = 30.0
        self._host_migration_task: Optional[asyncio.Task] = None

        self.seq: int = 0
        self._client_seq: Dict[str, int] = {}
        self.phase: Phase = Phase.LOBBY
        self.phase_id: int = 0
        self.day: int = 0
        self.phase_deadline: float = 0.0
        self.phase_duration: int = 0
        self.night_deadline: float = 0.0
        self.night_duration: int = 0
        self._night_public_phase_id: int = 0
        self._night_masked_sent_for_day: int = -1
        self.current_speaker: Optional[int] = None
        self.ai_thinking_seat: Optional[int] = None
        self.sheriff_id: Optional[int] = None
        self.sheriff_candidates: List[int] = []
        self._sheriff_skipped: Set[int] = set()
        self._sheriff_signup_done = asyncio.Event()
        self._last_llm_fallback_notice_ts: float = 0.0
        self.current_pk_candidates: List[int] = []
        self.sheriff_detonate_count: int = 0
        self.sheriff_election_pending: bool = False
        self.badge_voided: bool = False

        self.eligible_actors: Set[int] = set()
        self.valid_targets: List[int] = []
        self.allow_skip_action: bool = True
        self.action_purpose: str = ""
        self.submitted_actions: Dict[int, Optional[int]] = {}
        self.wolf_plans: Dict[int, Optional[int]] = {}
        self._processed_action_ids: Set[str] = set()
        self._action_event = asyncio.Event()
        self._speech_end_event = asyncio.Event()
        self._detonate_event = asyncio.Event()
        self._detonated_wolf: Optional[int] = None
        self._detonated_in_sheriff: bool = False
        self._active_ai_tasks: Set[asyncio.Task] = set()
        self._state_lock = asyncio.Lock()

        # Role state
        self.witch_save_used: bool = False
        self.witch_poison_used: bool = False
        self.last_guard_target: Optional[int] = None
        self.seer_checks: Dict[int, bool] = {}
        self.fake_checks: Dict[int, Dict[int, bool]] = {}
        self.night_wolf_target: Optional[int] = None
        self.night_guard_target: Optional[int] = None
        self.night_witch_save: Optional[int] = None
        self.night_witch_poison: Optional[int] = None
        self.last_night_deaths: List[int] = []
        self.pending_night_resolution: Optional[NightResolution] = None

        # New roles: Gravekeeper, Dreamcatcher, Wolf Beauty
        self.last_exiled_seat: Optional[int] = None
        self.gravekeeper_verdicts: List[Dict[str, Any]] = []
        self.last_dream_target: Optional[int] = None
        self.last_dream_day: int = -1
        self.night_dream_target: Optional[int] = None
        self.night_charm_target: Optional[int] = None
        self.danced_seats: Set[int] = set()
        self.night_dance_pool: List[int] = []
        self.night_mask_target: Optional[int] = None
        self.last_mask_target: Optional[int] = None
        self.masquerade_checks: List[Dict[str, Any]] = []

        # Clock, Journal, Memory, Review & Lifecycle
        self.clock = GameClock()
        self.journal = EventJournal()
        self.memory = AIMemoryStore()
        self.trace = GameTrace()
        self.checkpoints: List[Dict[str, Any]] = []
        self.branch_origin: Optional[Dict[str, Any]] = None
        self._branch_resume_point: Optional[Dict[str, Any]] = None
        self.active_challenge: Optional[Dict[str, Any]] = None
        self._pending_challenge: Optional[Dict[str, Any]] = None
        self._challenges_used_today: Dict[int, int] = {}
        self._round_challenges_count: int = 0
        self._speech_queue: List[int] = []
        self._client_event_buffer: Dict[str, List[Dict[str, Any]]] = {}
        self.god_view_sessions: Set[str] = set()
        self.messages: List[Dict[str, Any]] = []
        self.timeline: List[Dict[str, Any]] = []
        self.vote_history: List[Dict[str, Any]] = []
        self.night_history: List[Dict[str, Any]] = []
        self.ai_metrics: Dict[int, Dict[str, Any]] = {}
        self._msg_seq: int = 0
        self.winner: Optional[str] = None
        self.win_reason: str = ""
        self.last_activity_ts: float = time.time()
        self.ended_at_ts: Optional[float] = None
        self.game_task: Optional[asyncio.Task] = None
        self.ai = AIController(self)

        self._init_seats(self.config.player_count)

    # ---------- Seats & Lobby ----------

    def _init_seats(self, count: int):
        old_humans = [s for s in self.seats if s.session_id and not s.is_ai]
        self.seats = []
        for i in range(count):
            ch = ANIME_CHARACTERS[i % len(ANIME_CHARACTERS)]
            self.seats.append(
                Seat(
                    seat_id=i + 1,
                    character_id=ch["id"],
                    character_title=ch["title"],
                )
            )
        for idx, human in enumerate(old_humans[:count]):
            seat = self.seats[idx]
            seat.session_id = human.session_id
            seat.name = human.name
            seat.connected = human.connected

    def get_seat(self, seat_id: int) -> Optional[Seat]:
        if 1 <= seat_id <= len(self.seats):
            return self.seats[seat_id - 1]
        return None

    def find_seat_by_session(self, session_id: str) -> Optional[Seat]:
        for s in self.seats:
            if s.session_id == session_id:
                return s
        return None

    def _char_for_seat(self, seat_id: int) -> Dict[str, str]:
        return ANIME_CHARACTERS[(seat_id - 1) % len(ANIME_CHARACTERS)]

    def _is_solo_mode(self) -> bool:
        human_seats = [s for s in self.seats if s.session_id and not s.is_ai]
        return len(human_seats) <= 1

    def _touch(self):
        self.last_activity_ts = time.time()

    def fill_ai(self):
        if self.phase != Phase.LOBBY:
            return
        for seat in self.seats:
            if not seat.is_occupied():
                ch = self._char_for_seat(seat.seat_id)
                seat.is_ai = True
                seat.character_id = ch["id"]
                seat.character_title = ch["title"]
                seat.name = ch["name"]
                seat.ai_persona = ch["style"]
                seat.ai_trait = ch["trait"]
                seat.connected = True
        self._touch()

    def toggle_seat_ai(self, seat_id: int) -> Seat:
        if self.phase != Phase.LOBBY:
            raise ValueError("对局进行中无法修改座位")
        seat = self.get_seat(seat_id)
        if not seat:
            raise ValueError("座位不存在")
        if seat.session_id and not seat.is_ai:
            raise ValueError("该座位已有真人玩家入座")
        if seat.is_ai:
            seat.is_ai = False
            seat.name = ""
            seat.ai_persona = ""
            seat.connected = False
        else:
            ch = self._char_for_seat(seat.seat_id)
            seat.is_ai = True
            seat.character_id = ch["id"]
            seat.character_title = ch["title"]
            seat.name = ch["name"]
            seat.ai_persona = ch["style"]
            seat.ai_trait = ch["trait"]
            seat.connected = True
        self._touch()
        return seat

    def set_seat_ai_model(self, seat_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        if self.phase != Phase.LOBBY:
            raise ValueError("对局进行中无法修改座位模型")
        seat = self.get_seat(seat_id)
        if not seat or not seat.is_ai:
            raise ValueError("仅支持为 AI 座位绑定独立模型")
        key = str(seat_id)
        existing = self.config.seat_ai_overrides.get(key, {})
        enabled = bool(payload.get("enabled", False))
        base_url = str(payload.get("base_url") or existing.get("base_url") or self.config.ai.base_url).strip()
        model = str(payload.get("model") or existing.get("model") or self.config.ai.model).strip()
        api_key = str(payload.get("api_key")).strip() if payload.get("api_key") else str(existing.get("api_key") or "")
        persona = str(payload.get("persona") or existing.get("persona") or seat.ai_persona).strip()
        if not enabled:
            self.config.seat_ai_overrides.pop(key, None)
            return {"enabled": False}
        self.config.seat_ai_overrides[key] = {
            "enabled": True,
            "base_url": base_url,
            "model": model,
            "api_key": api_key,
            "persona": persona,
        }
        if persona:
            seat.ai_persona = persona
        self._touch()
        return {"enabled": True, "base_url": base_url, "model": model, "persona": persona, "has_api_key": bool(api_key)}

    def sit_human(self, session_id: str, name: str, target_seat_id: int) -> Seat:
        if self.phase != Phase.LOBBY:
            raise ValueError("对局进行中无法换座")
        target = self.get_seat(target_seat_id)
        if not target:
            raise ValueError("座位不存在")
        if target.session_id and not target.is_ai and target.session_id != session_id:
            raise ValueError("该座位已有其他真人玩家")

        clean_name = (name or "").strip()[:16] or "旅人"
        current = self.find_seat_by_session(session_id)
        if current and current.seat_id == target_seat_id:
            current.name = clean_name
            return current

        if current:
            ch = self._char_for_seat(current.seat_id)
            current.session_id = None
            current.is_ai = True
            current.character_id = ch["id"]
            current.character_title = ch["title"]
            current.name = ch["name"]
            current.ai_persona = ch["style"]
            current.ai_trait = ch["trait"]
            current.connected = True

        target.is_ai = False
        target.ai_persona = ""
        target.session_id = session_id
        target.name = clean_name
        target.connected = True
        self.spectators.pop(session_id, None)
        if session_id not in self.join_order:
            self.join_order.append(session_id)
        self._touch()
        return target

    def set_preferred_role(self, session_id: str, role_key: str):
        if self.phase != Phase.LOBBY:
            raise ValueError("对局开始后无法预约身份")
        if not role_key or role_key == "random":
            self.config.preferred_roles.pop(session_id, None)
            return
        valid_keys = {r.value for r in Role}
        if role_key not in valid_keys:
            raise ValueError("无效的角色类型")
        if self.config.role_counts.get(role_key, 0) <= 0:
            raise ValueError("当前版型不包含该角色")
        self.config.preferred_roles[session_id] = role_key
        self._touch()

    def set_seat_character(self, session_id: str, seat_id: int, character_id: str) -> Seat:
        if self.phase != Phase.LOBBY:
            raise ValueError("对局开始后无法更换角色")
        target_seat = self.get_seat(seat_id)
        if not target_seat:
            raise ValueError("座位不存在")
        is_host = session_id == self.host_session_id
        my_seat = self.find_seat_by_session(session_id)
        if not is_host and (not my_seat or my_seat.seat_id != seat_id):
            raise PermissionError("仅房主或本人可更换该座位角色")
        ch = next((c for c in ANIME_CHARACTERS if c["id"] == character_id), None)
        if not ch:
            raise ValueError("角色不存在")
        if target_seat.character_id == ch["id"]:
            return target_seat
        old_ch = next((c for c in ANIME_CHARACTERS if c["id"] == target_seat.character_id), None)
        other = next((s for s in self.seats if s.seat_id != seat_id and s.character_id == ch["id"]), None)
        if other and old_ch:
            other.character_id = old_ch["id"]
            other.character_title = old_ch["title"]
            if other.is_ai:
                other.name = old_ch["name"]
                other.ai_persona = old_ch["style"]
                other.ai_trait = old_ch["trait"]
        target_seat.character_id = ch["id"]
        target_seat.character_title = ch["title"]
        if target_seat.is_ai:
            target_seat.name = ch["name"]
            target_seat.ai_persona = ch["style"]
            target_seat.ai_trait = ch["trait"]
        self._touch()
        return target_seat

    def join_human(
        self,
        session_id: str,
        name: str,
        preferred_seat: Optional[int] = None,
        spectator: bool = False,
    ) -> Optional[Seat]:
        clean_name = (name or "").strip()[:16] or "旅人"
        if session_id not in self.join_order:
            self.join_order.append(session_id)
        if session_id == self.host_session_id and self._host_migration_task and not self._host_migration_task.done():
            self._host_migration_task.cancel()
            self._host_migration_task = None
        self._touch()

        existing = self.find_seat_by_session(session_id)
        if existing:
            existing.name = clean_name
            existing.connected = True
            existing.disconnected_at = None
            existing.ai_takeover = False
            self.spectators.pop(session_id, None)
            return existing

        if spectator or self.phase != Phase.LOBBY:
            self.spectators[session_id] = clean_name
            return None

        target_seat = None
        if preferred_seat:
            cand = self.get_seat(preferred_seat)
            if cand and (not cand.is_occupied() or cand.is_ai):
                target_seat = cand
        if not target_seat:
            for s in self.seats:
                if not s.is_occupied():
                    target_seat = s
                    break
        if not target_seat:
            for s in reversed(self.seats):
                if s.is_ai:
                    target_seat = s
                    break

        if not target_seat:
            self.spectators[session_id] = clean_name
            return None

        target_seat.is_ai = False
        target_seat.ai_persona = ""
        target_seat.session_id = session_id
        target_seat.name = clean_name
        target_seat.connected = True
        target_seat.disconnected_at = None
        target_seat.ai_takeover = False
        self.spectators.pop(session_id, None)
        return target_seat

    async def handle_disconnect(self, session_id: str):
        seat = self.find_seat_by_session(session_id)
        if seat and not seat.is_ai:
            seat.connected = False
            seat.disconnected_at = time.time()
            await self.emit_event("seat_patched", {"seat_id": seat.seat_id, "patch": {"connected": False}})
        if session_id == self.host_session_id:
            self._schedule_host_migration(self.host_grace_seconds)
        self._touch()

    def _schedule_host_migration(self, delay: float):
        if self._host_migration_task and not self._host_migration_task.done():
            self._host_migration_task.cancel()

        async def _migrate():
            try:
                await asyncio.sleep(delay)
                if self.host_session_id in self.connections:
                    return
                candidate = None
                for sid in self.join_order:
                    if sid != self.host_session_id and sid in self.connections:
                        if self.find_seat_by_session(sid) is not None:
                            candidate = sid
                            break
                if not candidate:
                    for sid in list(self.connections.keys()):
                        if sid != self.host_session_id:
                            candidate = sid
                            break
                if candidate:
                    self.host_session_id = candidate
                    seat = self.find_seat_by_session(candidate)
                    who = f"{seat.seat_id}号 {seat.name}" if seat else self.spectators.get(candidate, "新房主")
                    await self.add_message("system", f"原房主离线超时，房主权限已自动移交至 {who}。")
                    await self.broadcast_snapshot()
            except asyncio.CancelledError:
                pass

        try:
            loop = asyncio.get_running_loop()
            self._host_migration_task = loop.create_task(_migrate())
        except RuntimeError:
            pass

    def update_config(self, payload: Dict[str, Any]):
        if self.phase != Phase.LOBBY:
            raise ValueError("对局开始后无法修改房间配置")
        preset = payload.get("preset")
        if preset in PRESETS:
            p = PRESETS[preset]
            self.config.preset = preset
            self.config.player_count = p["player_count"]
            self.config.role_counts = dict(p["roles"])
            if preset == "12p_masquerade" and "witch_self_save_first_night" not in payload:
                self.config.witch_self_save_first_night = False
            self._init_seats(p["player_count"])
            if payload.get("auto_fill_ai", True):
                self.fill_ai()

        if payload.get("win_rule") in ("side", "city"):
            self.config.win_rule = payload["win_rule"]

        if "role_counts" in payload and isinstance(payload["role_counts"], dict):
            cleaned: Dict[str, int] = {}
            total = 0
            for role_key in [r.value for r in Role]:
                raw_val = payload["role_counts"].get(role_key, 0)
                if not _is_strict_int(raw_val) or raw_val < 0:
                    raise ValueError("角色数量必须为非负整数")
                cleaned[role_key] = raw_val
                total += raw_val
            if total < 4 or total > 12:
                raise ValueError("总人数需在 4 至 12 人之间")
            wolves = cleaned["wolf"] + cleaned["wolf_king"] + cleaned["white_wolf_king"] + cleaned["wolf_beauty"] + cleaned["masquerade"]
            if wolves < 1:
                raise ValueError("至少需要 1 名狼人阵营角色")
            good = total - wolves
            if good < 1:
                raise ValueError("至少需要 1 名好人阵营角色")
            villagers = cleaned["villager"]
            gods = good - villagers
            if self.config.win_rule == "side" and (gods == 0 or villagers == 0):
                raise ValueError("屠边规则需同时包含神职与村民，否则请切换为屠城规则")
            self.config.role_counts = cleaned
            if payload.get("preset") not in PRESETS:
                self.config.preset = "custom"
            if total != self.config.player_count:
                self.config.player_count = total
                self._init_seats(total)
                if payload.get("auto_fill_ai", True):
                    self.fill_ai()

        if payload.get("ai_speed") in ("normal", "fast"):
            self.config.ai_speed = payload["ai_speed"]
        if payload.get("ai_difficulty") in AI_DIFFICULTY_PROFILES:
            self.config.ai_difficulty = payload["ai_difficulty"]
        for bool_field in (
            "enable_sheriff",
            "witch_self_save_first_night",
            "double_detonate_voids_badge",
            "wwk_drag_disables_hunter",
            "first_night_dead_can_run_sheriff",
            "competitive_night_mask",
            "fixed_night_window",
            "solo_god_view_on_death",
            "enable_challenges",
        ):
            if isinstance(payload.get(bool_field), bool):
                setattr(self.config, bool_field, payload[bool_field])
        if _is_strict_int(payload.get("speech_seconds")) and 15 <= payload["speech_seconds"] <= 120:
            self.config.speech_seconds = payload["speech_seconds"]
        if _is_strict_int(payload.get("night_seconds")) and 1 <= payload["night_seconds"] <= 90:
            self.config.night_seconds = payload["night_seconds"]

        ai_cfg = payload.get("ai")
        if isinstance(ai_cfg, dict):
            if isinstance(ai_cfg.get("enabled"), bool):
                self.config.ai.enabled = ai_cfg["enabled"]
            if isinstance(ai_cfg.get("base_url"), str) and ai_cfg["base_url"].strip():
                self.config.ai.base_url = ai_cfg["base_url"].strip()
            if isinstance(ai_cfg.get("model"), str) and ai_cfg["model"].strip():
                self.config.ai.model = ai_cfg["model"].strip()
            if isinstance(ai_cfg.get("api_key"), str) and ai_cfg["api_key"].strip():
                self.config.ai.api_key = ai_cfg["api_key"].strip()

        # Prune stale preferred roles & out-of-range seat AI overrides after board/preset change
        self.config.preferred_roles = {
            sid: rk
            for sid, rk in self.config.preferred_roles.items()
            if self.config.role_counts.get(rk, 0) > 0
        }
        self.config.seat_ai_overrides = {
            k: v
            for k, v in self.config.seat_ai_overrides.items()
            if k.isdigit() and 1 <= int(k) <= self.config.player_count
        }
        self._touch()

    async def start_game(self):
        if self.phase != Phase.LOBBY:
            return
        self.fill_ai()

        role_pool: List[Role] = []
        for role_key, count in self.config.role_counts.items():
            if count > 0:
                role_pool.extend([Role(role_key)] * count)
        if len(role_pool) != len(self.seats):
            raise ValueError("角色总数与座位数不一致")

        assigned: Dict[int, Role] = {}
        for seat in self.seats:
            if seat.session_id and not seat.is_ai:
                pref = self.config.preferred_roles.get(seat.session_id)
                if pref:
                    try:
                        pref_role = Role(pref)
                    except ValueError:
                        continue
                    if pref_role in role_pool:
                        role_pool.remove(pref_role)
                        assigned[seat.seat_id] = pref_role

        random.shuffle(role_pool)
        pool_iter = iter(role_pool)
        for seat in self.seats:
            seat.role = assigned.get(seat.seat_id) or next(pool_iter)
            seat.alive = True
            seat.sheriff = False
            seat.idiot_revealed = False
            seat.can_vote = True
            seat.ai_takeover = False
            seat.eliminated_reason = ""
            seat.expression = "neutral"
            seat.wolf_tactic = ""

        ai_wolves = [s for s in self.seats if s.is_ai and s.is_pack_wolf()]
        if ai_wolves:
            random.shuffle(ai_wolves)
            tactics = ["jump", "charge", "hook"]
            for i, w in enumerate(ai_wolves):
                w.wolf_tactic = tactics[i] if i < len(tactics) else "charge"

        self.day = 1
        self.phase_id = 0
        self._processed_action_ids.clear()
        self.sheriff_id = None
        self.sheriff_candidates = []
        self._sheriff_skipped.clear()
        self._sheriff_signup_done.clear()
        self.current_pk_candidates = []
        self.sheriff_detonate_count = 0
        self.sheriff_election_pending = False
        self.badge_voided = False
        self.witch_save_used = False
        self.witch_poison_used = False
        self.last_guard_target = None
        self.last_exiled_seat = None
        self.gravekeeper_verdicts = []
        self.last_dream_target = None
        self.last_dream_day = -1
        self.night_dream_target = None
        self.night_charm_target = None
        self.danced_seats = set()
        self.night_dance_pool = []
        self.night_mask_target = None
        self.last_mask_target = None
        self.masquerade_checks = []
        self.pending_night_resolution = None
        self._night_masked_sent_for_day = -1
        self.seer_checks = {}
        self.fake_checks = {}
        self.wolf_plans = {}
        self.god_view_sessions.clear()
        self.timeline = []
        self.vote_history = []
        self.night_history = []
        self.ai_metrics = {}
        self.journal.clear()
        self.memory.clear()
        self.trace.clear()
        self.trace.record_setup(self)
        self.checkpoints = []
        self.branch_origin = None
        self._branch_resume_point = None
        self.active_challenge = None
        self._pending_challenge = None
        self._challenges_used_today = {}
        self._round_challenges_count = 0
        self._speech_queue = []
        self.clock.reset()
        self.winner = None
        self.win_reason = ""
        self.ended_at_ts = None
        self._detonated_wolf = None
        self._detonated_in_sheriff = False
        self._detonate_event.clear()
        self.messages = []
        self._touch()

        if self.game_task and not self.game_task.done():
            self.game_task.cancel()
        self.game_task = asyncio.create_task(self._run_game_loop())

    async def reset_to_lobby(self):
        self._cancel_active_ai_tasks()
        if self.game_task and not self.game_task.done():
            self.game_task.cancel()
            try:
                await self.game_task
            except asyncio.CancelledError:
                pass
        self.phase = Phase.LOBBY
        self.phase_id += 1
        self.day = 0
        self.current_speaker = None
        self.ai_thinking_seat = None
        self.sheriff_id = None
        self.sheriff_candidates = []
        self._sheriff_skipped.clear()
        self._sheriff_signup_done.clear()
        self.current_pk_candidates = []
        self.sheriff_detonate_count = 0
        self.sheriff_election_pending = False
        self.badge_voided = False
        self.eligible_actors = set()
        self.valid_targets = []
        self.submitted_actions = {}
        self.wolf_plans = {}
        self.fake_checks = {}
        self.vote_history = []
        self.night_history = []
        self.danced_seats = set()
        self.night_dance_pool = []
        self.night_mask_target = None
        self.last_mask_target = None
        self.masquerade_checks = []
        self.pending_night_resolution = None
        self.god_view_sessions.clear()
        self.active_challenge = None
        self._pending_challenge = None
        self._challenges_used_today = {}
        self._round_challenges_count = 0
        self._speech_queue = []
        self.checkpoints = []
        self.branch_origin = None
        self._branch_resume_point = None
        self.clock.reset()
        self.winner = None
        self.win_reason = ""
        self.ended_at_ts = None
        self._detonated_wolf = None
        self._detonated_in_sheriff = False
        self._detonate_event.clear()
        for seat in self.seats:
            seat.role = None
            seat.alive = True
            seat.sheriff = False
            seat.idiot_revealed = False
            seat.can_vote = True
            seat.ai_takeover = False
            seat.eliminated_reason = ""
            seat.expression = "neutral"
            seat.wolf_tactic = ""
        self._touch()
        await self.add_message("system", "房间已重置，准备开启新一轮月蚀议会。")
        await self.broadcast_snapshot()

    # ---------- Observer View & Incremental Event Bus ----------

    def _is_night_subphase(self, phase: Phase) -> bool:
        return phase in _NIGHT_SUBPHASES

    def _is_god_viewer(self, session_id: str) -> bool:
        if self.phase == Phase.GAME_OVER or session_id in self.spectators:
            return True
        if session_id in self.god_view_sessions and self._is_solo_mode() and self.config.solo_god_view_on_death:
            seat = self.find_seat_by_session(session_id)
            if seat and not seat.alive and seat.seat_id not in self.eligible_actors:
                return True
        return False

    def _can_control_clock(self, session_id: str) -> bool:
        if self.phase in (Phase.LOBBY, Phase.GAME_OVER):
            return False
        if self._is_solo_mode():
            return session_id == self.host_session_id or self.find_seat_by_session(session_id) is not None
        return False

    def _can_toggle_god_view(self, session_id: str) -> bool:
        if not self._is_solo_mode() or not self.config.solo_god_view_on_death:
            return False
        seat = self.find_seat_by_session(session_id)
        return bool(seat and not seat.alive and seat.seat_id not in self.eligible_actors)

    def _can_see_night_phase(self, phase: Phase, seat: Optional[Seat], is_god: bool) -> bool:
        if is_god or not self.config.competitive_night_mask or not self._is_night_subphase(phase):
            return True
        if seat is None:
            return False
        if seat.seat_id in self.eligible_actors:
            return True
        if not seat.alive:
            return False
        role_map = {
            Phase.NIGHT_GUARD: (Role.GUARD,),
            Phase.NIGHT_WOLF: (Role.WOLF, Role.WOLF_KING, Role.WHITE_WOLF_KING, Role.WOLF_BEAUTY, Role.MASQUERADE),
            Phase.NIGHT_WITCH: (Role.WITCH,),
            Phase.NIGHT_SEER: (Role.SEER,),
            Phase.NIGHT_GRAVEKEEPER: (Role.GRAVEKEEPER,),
            Phase.NIGHT_DREAMCATCHER: (Role.DREAMCATCHER,),
            Phase.NIGHT_DANCER: (Role.DANCER,),
            Phase.NIGHT_MASQUERADE_CHECK: (Role.MASQUERADE,),
            Phase.NIGHT_MASQUERADE_MASK: (Role.MASQUERADE,),
            Phase.NIGHT_WOLF_BEAUTY: (Role.WOLF_BEAUTY,),
        }
        if phase == Phase.NIGHT_WOLF:
            return self._can_seat_use_wolf_channel(seat)
        return seat.role in role_map.get(phase, ())

    def _next_seq(self) -> int:
        self.seq += 1
        return self.seq

    def _next_seq_for(self, session_id: str) -> int:
        nxt = self._client_seq.get(session_id, 0) + 1
        self._client_seq[session_id] = nxt
        return nxt

    async def _send_json(self, session_id: str, payload: Dict[str, Any]):
        if payload.get("type") == "event" and isinstance(payload.get("seq"), int):
            buf = self._client_event_buffer.setdefault(session_id, [])
            buf.append(payload)
            if len(buf) > 120:
                del buf[:-120]
        ws = self.connections.get(session_id)
        if not ws:
            return
        try:
            await ws.send_text(json.dumps(payload, ensure_ascii=False))
        except Exception:
            pass

    def get_missed_events(self, session_id: str, last_seq: int) -> Optional[List[Dict[str, Any]]]:
        """Returns contiguous buffered envelopes after last_seq, or None if snapshot is required."""
        if last_seq <= 0:
            return None
        cur_seq = self._client_seq.get(session_id, 0)
        if last_seq == cur_seq:
            return []
        if last_seq > cur_seq:
            return None
        buf = self._client_event_buffer.get(session_id)
        if not buf:
            return None
        first_seq = int(buf[0].get("seq", 0))
        if last_seq < first_seq - 1:
            return None
        missed = [env for env in buf if int(env.get("seq", 0)) > last_seq]
        if not missed:
            return None
        expected = last_seq + 1
        for env in missed:
            if int(env.get("seq", 0)) != expected:
                return None
            expected += 1
        return missed

    def _masquerade_inherited_knife(self) -> bool:
        return not any(s.alive and s.is_pack_wolf() for s in self.seats)

    def _can_seat_use_wolf_channel(self, seat: Optional[Seat]) -> bool:
        if seat is None:
            return False
        if seat.is_pack_wolf():
            return True
        return seat.role == Role.MASQUERADE and self._masquerade_inherited_knife()

    async def emit_event(
        self,
        event_type: str,
        payload: Dict[str, Any],
        channel: str = "public",
        visible_to: Optional[Set[int]] = None,
    ):
        self._next_seq()
        tasks = []
        for sid in list(self.connections.keys()):
            seat = self.find_seat_by_session(sid)
            is_god = self._is_god_viewer(sid)
            allowed = False
            if is_god or channel == "public":
                allowed = True
            elif channel == "wolf" and self._can_seat_use_wolf_channel(seat):
                allowed = True
            elif visible_to is not None and seat and seat.seat_id in visible_to:
                allowed = True
            if allowed:
                cseq = self._next_seq_for(sid)
                envelope = {"type": "event", "seq": cseq, "event": {"type": event_type, **payload}}
                tasks.append(self._send_json(sid, envelope))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _emit_phase_changed(
        self,
        phase: Phase,
        duration: int,
        banner: Optional[Dict[str, Any]] = None,
    ):
        self._next_seq()
        is_night = self._is_night_subphase(phase)
        night_rem = max(0, int(round(self.night_deadline - time.time()))) if self.night_deadline > 0 else duration
        send_masked_this_call = False

        tasks = []
        for sid in list(self.connections.keys()):
            seat = self.find_seat_by_session(sid)
            is_god = self._is_god_viewer(sid)
            if not is_night or self._can_see_night_phase(phase, seat, is_god):
                cseq = self._next_seq_for(sid)
                tasks.append(
                    self._send_json(
                        sid,
                        {
                            "type": "event",
                            "seq": cseq,
                            "event": {
                                "type": "phase_changed",
                                "phase": phase.value,
                                "phase_id": self.phase_id,
                                "day": self.day,
                                "remaining_seconds": duration,
                                "phase_duration": duration,
                                "speaking_order": list(self._speech_queue),
                                "banner": banner,
                            },
                        },
                    )
                )
            else:
                # Non-actor during night: emit neutral night_action ONLY ONCE per night (no event-count side channel)
                if self._night_masked_sent_for_day != self.day:
                    send_masked_this_call = True
                    cseq = self._next_seq_for(sid)
                    tasks.append(
                        self._send_json(
                            sid,
                            {
                                "type": "event",
                                "seq": cseq,
                                "event": {
                                    "type": "phase_changed",
                                    "phase": Phase.NIGHT_ACTION.value,
                                    "phase_id": self._night_public_phase_id,
                                    "day": self.day,
                                    "remaining_seconds": night_rem,
                                    "phase_duration": self.night_duration or duration,
                                    "banner": {
                                        "title": f"第 {self.day} 夜 · 暗夜降临",
                                        "subtitle": "天黑请闭眼，静候黎明到来",
                                        "tone": "night",
                                        "sound": "night_fall",
                                    },
                                },
                            },
                        )
                    )
        if send_masked_this_call:
            self._night_masked_sent_for_day = self.day
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _emit_vote_progress(self, completed: int, total: int):
        if self._is_night_subphase(self.phase) and self.config.competitive_night_mask:
            channel = "wolf" if self.phase == Phase.NIGHT_WOLF else "private"
            await self.emit_event(
                "vote_progress",
                {"completed": completed, "total": total},
                channel=channel,
                visible_to=set(self.eligible_actors) if channel == "private" else None,
            )
        else:
            await self.emit_event("vote_progress", {"completed": completed, "total": total})

    async def _emit_public_evidence(self):
        await self.emit_event(
            "evidence_updated",
            {"public_evidence": self.memory.build_public_evidence_projection(self)},
        )

    async def emit_clock_update(self):
        self._next_seq()
        tasks = []
        for sid in list(self.connections.keys()):
            cseq = self._next_seq_for(sid)
            tasks.append(
                self._send_json(
                    sid,
                    {
                        "type": "event",
                        "seq": cseq,
                        "event": {
                            "type": "clock_updated",
                            "clock": self.clock.to_dict(
                                can_control=self._can_control_clock(sid),
                                god_view_enabled=sid in self.god_view_sessions,
                                can_toggle_god_view=self._can_toggle_god_view(sid),
                            ),
                        },
                    },
                )
            )
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def emit_permissions(self):
        self._next_seq()
        tasks = []
        for sid in list(self.connections.keys()):
            seat = self.find_seat_by_session(sid)
            perms, ctxs = self._compute_permissions_for(seat)
            cseq = self._next_seq_for(sid)
            tasks.append(
                self._send_json(
                    sid,
                    {
                        "type": "event",
                        "seq": cseq,
                        "event": {
                            "type": "permissions_updated",
                            "permissions": perms,
                            **ctxs,
                        },
                    },
                )
            )
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def broadcast_snapshot(self):
        self._next_seq()
        tasks = []
        for sid in list(self.connections.keys()):
            cseq = self._next_seq_for(sid)
            tasks.append(self._send_json(sid, {"type": "snapshot", "seq": cseq, "state": self.build_state_for(sid)}))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _record_timeline(self, title: str, detail: str, tone: str = "neutral"):
        self.timeline.append({
            "day": self.day,
            "phase": self.phase.value,
            "title": title,
            "detail": detail,
            "tone": tone,
        })

    async def add_message(
        self,
        kind: str,
        text: str,
        seat_id: Optional[int] = None,
        sender_name: Optional[str] = None,
        channel: str = "public",
        visible_to: Optional[Set[int]] = None,
        meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self._msg_seq += 1
        entry = {
            "id": self._msg_seq,
            "kind": kind,
            "text": text,
            "seat_id": seat_id,
            "sender_name": sender_name,
            "channel": channel,
            "visible_to": list(visible_to) if visible_to is not None else None,
            "meta": meta or {},
            "day": self.day,
            "phase": self.phase.value,
            "ts": int(time.time() * 1000),
        }
        self.messages.append(entry)
        if len(self.messages) > 320:
            self.messages = self.messages[-320:]
        if kind == "chat" and channel == "public" and seat_id is not None:
            self.memory.ingest_public_speech(entry["id"], self.day, seat_id, text, [s.seat_id for s in self.seats])
        public_entry = {k: v for k, v in entry.items() if k != "visible_to"}
        await self.emit_event("message_added", {"message": public_entry}, channel=channel, visible_to=visible_to)
        if kind == "chat" and channel == "public" and seat_id is not None:
            await self._emit_public_evidence()
        return entry

    def _can_see_message(self, entry: Dict[str, Any], seat: Optional[Seat], is_god_view: bool) -> bool:
        if is_god_view or self.phase == Phase.GAME_OVER:
            return True
        if entry["channel"] == "public":
            return True
        if seat is None:
            return False
        if entry["channel"] == "wolf":
            return self._can_seat_use_wolf_channel(seat)
        if entry["visible_to"] is not None:
            return seat.seat_id in entry["visible_to"]
        return False

    def public_messages_for_ai(self, seat: Seat, limit: int = 28) -> List[str]:
        visible = [m for m in self.messages if self._can_see_message(m, seat, False)]
        out = []
        for m in visible[-limit:]:
            mid = m.get("id", "?")
            if m["kind"] == "chat":
                prefix = "[狼队]" if m["channel"] == "wolf" else ""
                out.append(f"[#{mid}] {prefix}{m['seat_id']}号({m['sender_name']}): {m['text']}")
            else:
                out.append(f"[#{mid}] [系统] {m['text']}")
        return out

    def _can_seat_speak(self, seat: Optional[Seat]) -> bool:
        if seat is None:
            return False
        if self.phase == Phase.LOBBY:
            return True
        if self.phase == Phase.NIGHT_WOLF:
            return seat.alive and self._can_seat_use_wolf_channel(seat)
        if self.phase in (Phase.SHERIFF_SPEECH, Phase.SHERIFF_PK_SPEECH, Phase.DAY_SPEECH, Phase.DAY_PK_SPEECH, Phase.TESTAMENT, Phase.CHALLENGE_RESPONSE):
            return self.current_speaker == seat.seat_id
        return False

    def _compute_permissions_for(self, my_seat: Optional[Seat]):
        my_id = my_seat.seat_id if my_seat else None
        can_speak = self._can_seat_speak(my_seat)
        can_act = my_id is not None and my_id in self.eligible_actors and my_id not in self.submitted_actions
        can_detonate = (
            my_seat is not None
            and my_seat.alive
            and my_seat.is_pack_wolf()
            and my_seat.role != Role.WOLF_BEAUTY
            and self.phase in _DETONATE_ALLOWED_PHASES
        )
        can_end_speech = (
            my_id is not None
            and self.current_speaker == my_id
            and self.phase in (Phase.SHERIFF_SPEECH, Phase.SHERIFF_PK_SPEECH, Phase.DAY_SPEECH, Phase.DAY_PK_SPEECH, Phase.TESTAMENT, Phase.CHALLENGE_RESPONSE)
        )
        challenges_used = self._challenges_used_today.get(my_id, 0) if my_id is not None else 99
        can_challenge = (
            my_seat is not None
            and my_seat.alive
            and bool(self.config.enable_challenges)
            and self.phase == Phase.DAY_SPEECH
            and challenges_used < 1
            and self._round_challenges_count < 2
            and self._pending_challenge is None
        )
        can_sheriff_join = (
            my_seat is not None
            and my_seat.alive
            and my_seat.can_vote
            and self.phase == Phase.SHERIFF_SIGNUP
            and my_id not in self.sheriff_candidates
            and (
                self.config.first_night_dead_can_run_sheriff
                or not self.pending_night_resolution
                or my_id not in self.pending_night_resolution.deaths
            )
        )
        can_sheriff_withdraw = (
            my_id is not None
            and self.phase == Phase.SHERIFF_SPEECH
            and self.current_speaker == my_id
            and my_id in self.sheriff_candidates
        )

        perms = {
            "can_speak": can_speak,
            "can_act": can_act,
            "can_detonate": can_detonate,
            "can_end_speech": can_end_speech,
            "can_sheriff_join": can_sheriff_join,
            "can_sheriff_skip": can_sheriff_join and (my_id not in self._sheriff_skipped),
            "can_sheriff_withdraw": can_sheriff_withdraw,
            "can_challenge": can_challenge,
            "challenges_left": max(0, 1 - challenges_used) if (my_seat and my_seat.alive and self.config.enable_challenges) else 0,
            "valid_targets": list(self.valid_targets) if can_act else [],
            "allow_skip": self.allow_skip_action if can_act else False,
            "action_purpose": self.action_purpose if can_act else "",
            "my_submitted_action": self.submitted_actions.get(my_id) if (my_id in self.submitted_actions) else "__none__",
        }

        ctxs: Dict[str, Any] = {
            "witch": None,
            "guard": None,
            "gravekeeper": None,
            "dreamcatcher": None,
            "wolf_beauty": None,
            "dancer": None,
            "masquerade": None,
        }
        if my_seat and my_seat.role == Role.WITCH:
            ctxs["witch"] = {
                "save_used": self.witch_save_used,
                "poison_used": self.witch_poison_used,
                "wolf_victim": self.night_wolf_target if (self.phase == Phase.NIGHT_WITCH and not self.witch_save_used) else None,
            }
        if my_seat and my_seat.role == Role.GUARD:
            ctxs["guard"] = {"last_guard_target": self.last_guard_target}
        if my_seat and my_seat.role == Role.GRAVEKEEPER:
            ctxs["gravekeeper"] = {"verdicts": list(self.gravekeeper_verdicts)}
        if my_seat and my_seat.role == Role.DREAMCATCHER:
            ctxs["dreamcatcher"] = {"last_dream_target": self.last_dream_target}
        if my_seat and my_seat.role == Role.WOLF_BEAUTY:
            ctxs["wolf_beauty"] = {"charm_target": self.night_charm_target}
        if my_seat and my_seat.role == Role.DANCER:
            ctxs["dancer"] = {
                "danced_seats": sorted(self.danced_seats),
                "current_pool": list(self.night_dance_pool),
            }
        if my_seat and my_seat.role == Role.MASQUERADE:
            ctxs["masquerade"] = {
                "last_mask_target": self.last_mask_target,
                "checks": list(self.masquerade_checks),
                "inherited_knife": self._masquerade_inherited_knife(),
            }
        return perms, ctxs

    def build_state_for(self, session_id: str) -> Dict[str, Any]:
        my_seat = self.find_seat_by_session(session_id)
        is_spectator = session_id in self.spectators
        is_god = self._is_god_viewer(session_id)
        reveal_all = is_god or self.phase == Phase.GAME_OVER

        seats_payload = []
        for s in self.seats:
            show_role = reveal_all or s.idiot_revealed or (my_seat is not None and s.seat_id == my_seat.seat_id)
            wolf_ally = my_seat is not None and my_seat.is_pack_wolf() and s.is_pack_wolf() and self.phase != Phase.LOBBY
            role_val = s.role.value if (s.role and (show_role or wolf_ally)) else None
            seer_verdict = None
            if my_seat and my_seat.role == Role.SEER and s.seat_id in self.seer_checks:
                seer_verdict = "wolf" if self.seer_checks[s.seat_id] else "good"
            seats_payload.append({
                "seat_id": s.seat_id,
                "character_id": s.character_id,
                "character_title": s.character_title,
                "name": s.name,
                "is_ai": s.is_ai,
                "ai_persona": s.ai_persona,
                "occupied": s.is_occupied(),
                "connected": s.connected,
                "alive": s.alive,
                "sheriff": s.sheriff,
                "idiot_revealed": s.idiot_revealed,
                "can_vote": s.can_vote,
                "role": role_val,
                "role_name": ROLE_INFO[s.role]["name"] if (s.role and (show_role or wolf_ally)) else None,
                "wolf_ally": wolf_ally,
                "seer_verdict": seer_verdict,
                "eliminated_reason": s.eliminated_reason,
                "is_candidate": s.seat_id in self.sheriff_candidates,
                "expression": s.expression,
            })

        my_id = my_seat.seat_id if my_seat else None
        my_role_info = None
        if my_seat and my_seat.role:
            info = ROLE_INFO[my_seat.role]
            my_role_info = {
                "key": my_seat.role.value,
                "name": info["name"],
                "team": info["team"],
                "faction": info["faction"],
                "tip": info["tip"],
            }

        perms, ctxs = self._compute_permissions_for(my_seat)
        can_see_phase = self._can_see_night_phase(self.phase, my_seat, is_god)
        projected_phase = self.phase.value if can_see_phase else Phase.NIGHT_ACTION.value

        if self._is_night_subphase(self.phase) and not can_see_phase:
            remaining = max(0, int(round(self.night_deadline - time.time()))) if self.night_deadline > 0 else 0
            phase_dur = self.night_duration or self.phase_duration
            vote_prog = {"completed": 0, "total": 0}
            ai_thinking = None
        else:
            remaining = max(0, int(round(self.phase_deadline - time.time()))) if self.phase_deadline > 0 else 0
            phase_dur = self.phase_duration
            vote_prog = {"completed": len(self.submitted_actions), "total": len(self.eligible_actors)}
            ai_thinking = self.ai_thinking_seat

        visible_msgs = [
            {k: v for k, v in m.items() if k != "visible_to"}
            for m in self.messages
            if self._can_see_message(m, my_seat, is_god)
        ]

        wolf_plans_visible = {}
        if self._can_seat_use_wolf_channel(my_seat) or reveal_all:
            wolf_plans_visible = {str(k): v for k, v in self.wolf_plans.items()}

        # Observer-filtered phase progress (strictly masked during competitive night)
        is_night_masked = self._is_night_subphase(self.phase) and not can_see_phase
        if is_night_masked:
            phase_progress = {
                "stage": "night",
                "speaking_order": [],
                "current_index": -1,
                "turns_until_me": None,
                "my_submitted": False,
                "masked": True,
            }
        else:
            p_val = self.phase.value
            if p_val in ("lobby", "reveal"):
                stage = "lobby"
            elif self._is_night_subphase(self.phase) or p_val == "night_action":
                stage = "night"
            elif p_val in ("day_announce", "sheriff_signup", "sheriff_speech", "sheriff_vote", "sheriff_pk_speech", "sheriff_pk_vote", "sheriff_order"):
                stage = "dawn"
            elif p_val in ("day_speech", "day_pk_speech", "challenge_response", "testament"):
                stage = "speech"
            elif p_val in ("day_vote", "day_pk_vote"):
                stage = "vote"
            elif p_val == "game_over":
                stage = "over"
            else:
                stage = "exile"
            order = list(self._speech_queue)
            cur_idx = order.index(self.current_speaker) if (self.current_speaker in order) else -1
            turns_until_me = None
            if my_id is not None and my_id in order and cur_idx >= 0:
                my_idx = order.index(my_id)
                if my_idx >= cur_idx:
                    turns_until_me = my_idx - cur_idx
            phase_progress = {
                "stage": stage,
                "speaking_order": order,
                "current_index": cur_idx,
                "turns_until_me": turns_until_me,
                "my_submitted": bool(my_id is not None and my_id in self.submitted_actions),
                "masked": False,
            }

        cp_summary = []
        if self.phase == Phase.GAME_OVER or is_god:
            cp_summary = [
                {
                    "id": cp["id"],
                    "day": cp["day"],
                    "phase": cp["phase"],
                    "label": cp["label"],
                    "trigger_purpose": cp["trigger_purpose"],
                }
                for cp in self.checkpoints
            ]

        return {
            "room_code": self.code,
            "is_host": session_id == self.host_session_id,
            "is_spectator": is_spectator,
            "my_seat_id": my_id,
            "my_role": my_role_info,
            "my_preferred_role": self.config.preferred_roles.get(session_id, "random"),
            "phase": projected_phase,
            "phase_id": self.phase_id if can_see_phase else self._night_public_phase_id,
            "day": self.day,
            "remaining_seconds": remaining,
            "phase_duration": phase_dur,
            "current_speaker": self.current_speaker if can_see_phase else None,
            "ai_thinking_seat": ai_thinking,
            "sheriff_id": self.sheriff_id,
            "sheriff_candidates": list(self.sheriff_candidates),
            "vote_progress": vote_prog,
            "wolf_plans": wolf_plans_visible,
            "phase_progress": phase_progress,
            "public_evidence": self.memory.build_public_evidence_projection(self),
            "active_challenge": dict(self.active_challenge) if self.active_challenge else None,
            "checkpoints": cp_summary,
            "branch_origin": dict(self.branch_origin) if self.branch_origin else None,
            "seats": seats_payload,
            "config": self.config.to_dict(),
            "permissions": perms,
            "clock": self.clock.to_dict(
                can_control=self._can_control_clock(session_id),
                god_view_enabled=session_id in self.god_view_sessions,
                can_toggle_god_view=self._can_toggle_god_view(session_id),
            ),
            **ctxs,
            "winner": self.winner,
            "win_reason": self.win_reason,
            "timeline": self.timeline if reveal_all else [],
            "review": build_review_report(self) if (self.phase == Phase.GAME_OVER or is_god) else None,
            "messages": visible_msgs[-160:],
        }

    # ---------- Client Incoming Commands ----------

    async def handle_clock_control(self, session_id: str, data: Dict[str, Any]):
        if not self._can_control_clock(session_id):
            raise PermissionError("当前模式不支持调整节奏控制")
        action = str(data.get("action") or "")
        snapshot_needed = False
        if action == "pause":
            self.clock.pause()
        elif action == "resume":
            self.clock.resume()
        elif action == "speed":
            self.clock.set_speed(data.get("value", 1.0))
        elif action == "skip_to_human_turn":
            self.clock.set_skip_to_human(bool(data.get("value", True)))
        elif action == "toggle_god_view":
            if not self._can_toggle_god_view(session_id):
                raise PermissionError("仅单人局已出局玩家可切换上帝视角")
            if session_id in self.god_view_sessions:
                self.god_view_sessions.discard(session_id)
            else:
                self.god_view_sessions.add(session_id)
            snapshot_needed = True
        else:
            raise ValueError("未知的节奏控制指令")
        self._touch()
        if snapshot_needed:
            await self.broadcast_snapshot()
        else:
            await self.emit_clock_update()

    async def notify_host_llm_fallback(self, reason: str):
        now = time.time()
        if now - self._last_llm_fallback_notice_ts < 30.0:
            return
        self._last_llm_fallback_notice_ts = now
        safe_reason = str(reason or "连接异常")[:60]
        text = f"大模型调用失败（{safe_reason}），本轮已自动降级为内置本地 AI。"
        host_seat = self.find_seat_by_session(self.host_session_id)
        if host_seat:
            await self.add_message("private", text, channel="private", visible_to={host_seat.seat_id})
        else:
            cseq = self._next_seq_for(self.host_session_id)
            self._msg_seq += 1
            await self._send_json(
                self.host_session_id,
                {
                    "type": "event",
                    "seq": cseq,
                    "event": {
                        "type": "message_added",
                        "message": {
                            "id": self._msg_seq,
                            "kind": "private",
                            "text": text,
                            "seat_id": None,
                            "sender_name": None,
                            "channel": "private",
                            "meta": {},
                            "day": self.day,
                            "phase": self.phase.value,
                            "ts": int(now * 1000),
                        },
                    },
                },
            )

    def _maybe_finish_sheriff_signup(self):
        night_dead_ids = set(self.pending_night_resolution.deaths.keys()) if self.pending_night_resolution else set()
        eligible_humans = [
            s for s in self.seats
            if s.alive
            and s.can_vote
            and not s.is_ai
            and s.connected
            and (self.config.first_night_dead_can_run_sheriff or s.seat_id not in night_dead_ids)
        ]
        if all(s.seat_id in self.sheriff_candidates or s.seat_id in self._sheriff_skipped for s in eligible_humans):
            self._sheriff_signup_done.set()

    async def handle_client_message(self, session_id: str, data: Dict[str, Any]):
        async with self._state_lock:
            self._touch()
            msg_type = data.get("type")
            seat = self.find_seat_by_session(session_id)

            # Reject stale phase_id when explicitly supplied
            action_id = data.get("action_id")
            has_aid = isinstance(action_id, str) and bool(action_id)

            async def _ack(status: str):
                if has_aid:
                    await self._send_json(
                        session_id,
                        {
                            "type": "event",
                            "seq": self._next_seq_for(session_id),
                            "event": {"type": "action_ack", "action_id": action_id, "status": status},
                        },
                    )

            if msg_type in ("action", "detonate", "sheriff_join", "sheriff_skip", "sheriff_withdraw", "end_speech", "challenge"):
                if "phase_id" in data and data["phase_id"] is not None:
                    try:
                        if int(data["phase_id"]) != self.phase_id:
                            await _ack("rejected")
                            return
                    except (TypeError, ValueError):
                        await _ack("rejected")
                        return

            # Deduplicate retried action_id
            if has_aid:
                if action_id in self._processed_action_ids:
                    await _ack("duplicate")
                    return
                self._processed_action_ids.add(action_id)
                if len(self._processed_action_ids) > 1000:
                    self._processed_action_ids.clear()

            if msg_type == "clock_control":
                try:
                    await self.handle_clock_control(session_id, data)
                except (PermissionError, ValueError):
                    pass
                return

            if msg_type == "chat":
                text = str(data.get("text", "")).strip()
                if not text or not self._can_seat_speak(seat):
                    return
                channel = "wolf" if self.phase == Phase.NIGHT_WOLF else "public"
                meta: Dict[str, Any] = {}
                quote_id = data.get("quote_msg_id")
                if _is_strict_int(quote_id):
                    orig = next((m for m in self.messages if m.get("id") == quote_id), None)
                    quote_allowed = False
                    if orig and self._can_see_message(orig, seat, False):
                        if channel == "public":
                            quote_allowed = orig.get("channel") == "public"
                        elif channel == "wolf":
                            quote_allowed = orig.get("channel") in ("public", "wolf")
                    if quote_allowed and orig is not None:
                        meta["quote"] = {
                            "msg_id": orig["id"],
                            "day": orig["day"],
                            "seat_id": orig.get("seat_id"),
                            "sender_name": orig.get("sender_name"),
                            "excerpt": str(orig.get("text", ""))[:80],
                        }
                await self.add_message(
                    "chat",
                    text[:420],
                    seat_id=seat.seat_id,
                    sender_name=seat.name,
                    channel=channel,
                    meta=meta,
                )

            elif msg_type == "end_speech":
                if seat and self.current_speaker == seat.seat_id:
                    self._speech_end_event.set()

            elif msg_type == "wolf_plan":
                if seat and seat.alive and self._can_seat_use_wolf_channel(seat) and self.phase == Phase.NIGHT_WOLF:
                    target = data.get("target")
                    if target is None or (_is_strict_int(target) and target in self.valid_targets):
                        self.wolf_plans[seat.seat_id] = target
                        await self.emit_event(
                            "wolf_plan_updated",
                            {"plans": {str(k): v for k, v in self.wolf_plans.items()}},
                            channel="wolf",
                        )

            elif msg_type == "action":
                if not seat or seat.seat_id not in self.eligible_actors or seat.seat_id in self.submitted_actions:
                    return
                if self.action_purpose == "night_dancer":
                    raw_targets = data.get("targets")
                    if raw_targets is None and self.allow_skip_action:
                        self.submitted_actions[seat.seat_id] = None
                    elif (
                        isinstance(raw_targets, list)
                        and len(raw_targets) == 3
                        and all(_is_strict_int(t) and t in self.valid_targets for t in raw_targets)
                        and len(set(raw_targets)) == 3
                    ):
                        self.submitted_actions[seat.seat_id] = list(raw_targets)
                    else:
                        await _ack("rejected")
                        return
                else:
                    target = data.get("target")
                    if target is None:
                        if not self.allow_skip_action:
                            return
                        self.submitted_actions[seat.seat_id] = None
                    elif _is_strict_int(target) and target in self.valid_targets:
                        self.submitted_actions[seat.seat_id] = target
                        if self.phase == Phase.NIGHT_WOLF:
                            self.wolf_plans[seat.seat_id] = target
                            await self.emit_event(
                                "wolf_plan_updated",
                                {"plans": {str(k): v for k, v in self.wolf_plans.items()}},
                                channel="wolf",
                            )
                    else:
                        return
                await self._emit_vote_progress(len(self.submitted_actions), len(self.eligible_actors))
                await self.emit_permissions()
                await _ack("accepted")
                if self.eligible_actors.issubset(self.submitted_actions.keys()):
                    self._action_event.set()

            elif msg_type == "challenge":
                if (
                    not seat
                    or not seat.alive
                    or not self.config.enable_challenges
                    or self.phase != Phase.DAY_SPEECH
                    or self._challenges_used_today.get(seat.seat_id, 0) >= 1
                    or self._round_challenges_count >= 2
                    or self._pending_challenge is not None
                ):
                    await _ack("rejected")
                    return
                target_id = data.get("target_seat")
                quote_id = data.get("quote_msg_id")
                question = str(data.get("question") or "").strip()[:140]
                target_seat = self.get_seat(target_id) if _is_strict_int(target_id) else None
                orig = next((m for m in self.messages if m.get("id") == quote_id), None) if _is_strict_int(quote_id) else None
                if (
                    not target_seat
                    or not target_seat.alive
                    or target_seat.seat_id == seat.seat_id
                    or not orig
                    or orig.get("channel") != "public"
                    or not self._can_see_message(orig, seat, False)
                ):
                    await _ack("rejected")
                    return
                self._challenges_used_today[seat.seat_id] = self._challenges_used_today.get(seat.seat_id, 0) + 1
                self._round_challenges_count += 1
                self._pending_challenge = {
                    "challenger_seat": seat.seat_id,
                    "challenger_name": seat.name,
                    "target_seat": target_seat.seat_id,
                    "target_name": target_seat.name,
                    "quote_msg_id": orig["id"],
                    "quote_excerpt": str(orig.get("text", ""))[:80],
                    "quote_day": orig.get("day", self.day),
                    "question": question or f"请就你在 D{orig.get('day', self.day)} 的这段发言正面回应。",
                }
                await _ack("accepted")
                await self.emit_permissions()

            elif msg_type == "sheriff_join":
                if (
                    seat
                    and seat.alive
                    and seat.can_vote
                    and self.phase == Phase.SHERIFF_SIGNUP
                    and (
                        self.config.first_night_dead_can_run_sheriff
                        or not self.pending_night_resolution
                        or seat.seat_id not in self.pending_night_resolution.deaths
                    )
                ):
                    if seat.seat_id not in self.sheriff_candidates:
                        self.sheriff_candidates.append(seat.seat_id)
                        await self.emit_event("seat_patched", {"seat_id": seat.seat_id, "patch": {"is_candidate": True}})
                        await self.add_message("system", f"{seat.seat_id}号 {seat.name} 报名竞选警长。")
                        await self.emit_permissions()
                        self._maybe_finish_sheriff_signup()

            elif msg_type == "sheriff_skip":
                if seat and seat.alive and seat.can_vote and self.phase == Phase.SHERIFF_SIGNUP:
                    if seat.seat_id not in self._sheriff_skipped and seat.seat_id not in self.sheriff_candidates:
                        self._sheriff_skipped.add(seat.seat_id)
                        await self.emit_permissions()
                        self._maybe_finish_sheriff_signup()

            elif msg_type == "sheriff_withdraw":
                if seat and self.phase == Phase.SHERIFF_SPEECH and self.current_speaker == seat.seat_id:
                    if seat.seat_id in self.sheriff_candidates:
                        self.sheriff_candidates.remove(seat.seat_id)
                        await self.emit_event("seat_patched", {"seat_id": seat.seat_id, "patch": {"is_candidate": False}})
                        await self.add_message("system", f"{seat.seat_id}号 {seat.name} 宣布退水，退出警长竞选。")
                        self._speech_end_event.set()
                        await self.emit_permissions()

            elif msg_type == "detonate":
                if (
                    seat
                    and seat.alive
                    and seat.is_pack_wolf()
                    and seat.role != Role.WOLF_BEAUTY
                    and self.phase in _DETONATE_ALLOWED_PHASES
                ):
                    self._detonated_wolf = seat.seat_id
                    self._detonated_in_sheriff = self.phase in (
                        Phase.SHERIFF_SIGNUP,
                        Phase.SHERIFF_SPEECH,
                        Phase.SHERIFF_PK_SPEECH,
                    )
                    self._detonate_event.set()
                    self._cancel_active_ai_tasks()
                    seat.alive = False
                    seat.eliminated_reason = "翻牌自爆"
                    seat.expression = "surprised"
                    label = "白狼王" if seat.role == Role.WHITE_WOLF_KING else "狼人"
                    self._record_timeline(f"{label}自爆", f"{seat.seat_id}号 {seat.name} 翻牌自爆，强行入夜", "danger")
                    self.journal.record(self.day, self.phase.value, "detonate", actor_seat=seat.seat_id, visibility="public")
                    await self.emit_event(
                        "seat_patched",
                        {"seat_id": seat.seat_id, "patch": {"alive": False, "eliminated_reason": "翻牌自爆", "expression": "surprised"}},
                    )
                    await self.emit_event(
                        "banner",
                        {"title": f"{label}自爆", "subtitle": f"{seat.seat_id}号 {seat.name} 翻牌自爆，立即入夜", "tone": "danger", "sound": "detonate"},
                    )
                    await self.add_message("system", f"【自爆】{seat.seat_id}号 {seat.name}（{label}）翻牌自爆！当前阶段立刻终止。")
                    self._speech_end_event.set()
                    self._action_event.set()
                    await self.emit_permissions()

    def _cancel_active_ai_tasks(self):
        for t in list(self._active_ai_tasks):
            if not t.done():
                t.cancel()
        self._active_ai_tasks.clear()

    # ---------- Phase Helpers ----------

    async def _set_phase(
        self,
        phase: Phase,
        duration: int,
        banner: Optional[Dict[str, Any]] = None,
    ):
        await self.clock.wait_until_running()
        self.phase = phase
        self.phase_id += 1
        self.phase_duration = duration
        self.phase_deadline = time.time() + duration if duration > 0 else 0.0
        self.eligible_actors = set()
        self.valid_targets = []
        self.submitted_actions = {}
        self.action_purpose = ""
        self._action_event.clear()
        await self._emit_phase_changed(phase, duration, banner=banner)
        await self._emit_vote_progress(0, 0)
        await self.emit_permissions()

    async def _collect_actions(
        self,
        phase: Phase,
        duration: int,
        actors: List[int],
        valid_targets: List[int],
        purpose: str,
        allow_skip: bool = True,
        extra_hint: str = "",
        banner: Optional[Dict[str, Any]] = None,
    ) -> Dict[int, Optional[int]]:
        self.phase = phase
        self.phase_id += 1
        expected_phase_id = self.phase_id
        self.phase_duration = duration
        self.phase_deadline = time.time() + duration
        self.eligible_actors = set(actors)
        self.valid_targets = list(valid_targets)
        self.allow_skip_action = allow_skip
        self.action_purpose = purpose
        self.submitted_actions = {}
        self._action_event.clear()

        await self._emit_phase_changed(phase, duration, banner=banner)
        await self._emit_vote_progress(0, len(actors))
        await self.emit_permissions()

        human_involved = any(
            (self.get_seat(aid) and not self.get_seat(aid).is_ai and self.get_seat(aid).connected)
            for aid in actors
        )

        # Capture pre-decision solo checkpoint & auto-exit fast-forward on human turn
        if human_involved and self._is_solo_mode():
            if self.clock.skip_to_human_turn:
                self.clock.set_skip_to_human(False)
                await self.emit_clock_update()
            if purpose in ("night_witch_save", "night_witch_poison", "night_seer", "day_vote") and not self.branch_origin:
                cp_labels = {
                    "night_witch_save": f"D{self.day} 夜 · 女巫解药抉择",
                    "night_witch_poison": f"D{self.day} 夜 · 女巫毒药抉择",
                    "night_seer": f"D{self.day} 夜 · 预言家查验",
                    "day_vote": f"D{self.day} 昼 · 放逐投票前",
                }
                actor_id = next(
                    (aid for aid in actors if self.get_seat(aid) and not self.get_seat(aid).is_ai and self.get_seat(aid).connected),
                    actors[0],
                )
                capture_checkpoint(self, cp_labels[purpose], phase.value, purpose, actor_id)

        # Handle two-phase wolf coordination for AI wolves during NIGHT_WOLF
        ai_tasks: List[asyncio.Task] = []
        if purpose == "night_wolf":
            ai_wolves = [
                self.get_seat(aid)
                for aid in actors
                if self.get_seat(aid) and (self.get_seat(aid).is_ai or not self.get_seat(aid).connected)
            ]
            for s in ai_wolves:
                if not s.is_ai and not s.connected:
                    s.ai_takeover = True

            async def _run_wolf_coord():
                try:
                    # Let AI wolves post brief wolf-chat ideas in parallel first
                    for w in ai_wolves[:2]:
                        if self.phase_id == expected_phase_id:
                            await self._stream_ai_chat(w, "狼人夜话商议刀口", channel="wolf")
                    human_props = {
                        k: v for k, v in self.wolf_plans.items()
                        if self.get_seat(k) and not self.get_seat(k).is_ai
                    }
                    coord_votes = await self.ai.coordinate_wolf_night(ai_wolves, valid_targets, human_proposals=human_props)
                    if self.phase_id != expected_phase_id:
                        return
                    for wid, choice in coord_votes.items():
                        if wid in self.eligible_actors and wid not in self.submitted_actions:
                            self.submitted_actions[wid] = choice
                    await self._emit_vote_progress(len(self.submitted_actions), len(self.eligible_actors))
                    if self.eligible_actors.issubset(self.submitted_actions.keys()):
                        self._action_event.set()
                except asyncio.CancelledError:
                    pass

            if ai_wolves:
                t = asyncio.create_task(_run_wolf_coord())
                ai_tasks.append(t)
                self._active_ai_tasks.add(t)
        else:
            for aid in actors:
                seat = self.get_seat(aid)
                if not seat:
                    continue
                if seat.is_ai or not seat.connected:
                    if not seat.is_ai and not seat.connected:
                        seat.ai_takeover = True
                    t = asyncio.create_task(
                        self._run_ai_action(seat, valid_targets, allow_skip, purpose, extra_hint, expected_phase_id)
                    )
                    ai_tasks.append(t)
                    self._active_ai_tasks.add(t)

        try:
            await self.clock.wait_for_event(
                self._action_event,
                timeout=duration,
                is_human_involved=human_involved,
                interrupt_event=self._detonate_event if phase not in _NIGHT_SUBPHASES else None,
            )
        finally:
            for t in ai_tasks:
                self._active_ai_tasks.discard(t)
                if not t.done():
                    t.cancel()
            result = dict(self.submitted_actions)
            self.eligible_actors = set()
            self.valid_targets = []
            self.submitted_actions = {}
            await self._emit_vote_progress(0, 0)
            await self.emit_permissions()

        return result

    async def _stream_ai_chat(self, seat: Seat, stage_hint: str, channel: str = "public"):
        expected_phase_id = self.phase_id
        self._msg_seq += 1
        msg_id = self._msg_seq
        entry = {
            "id": msg_id,
            "kind": "chat",
            "text": "",
            "seat_id": seat.seat_id,
            "sender_name": seat.name,
            "channel": channel,
            "visible_to": None,
            "meta": {"streaming": True},
            "day": self.day,
            "phase": self.phase.value,
            "ts": int(time.time() * 1000),
        }
        self.messages.append(entry)
        await self.emit_event(
            "speech_start",
            {"message": {k: v for k, v in entry.items() if k != "visible_to"}},
            channel=channel,
        )

        async def on_delta(chunk: str):
            if self.phase_id != expected_phase_id or self._detonated_wolf is not None:
                raise asyncio.CancelledError()
            entry["text"] += chunk
            await self.emit_event("speech_delta", {"message_id": msg_id, "delta": chunk}, channel=channel)

        try:
            final_text = await self.ai.stream_speech(seat, stage_hint, on_delta)
        except asyncio.CancelledError:
            # Remove aborted incomplete speech so late fragments never pollute history
            if entry in self.messages and not entry["text"].strip():
                self.messages.remove(entry)
            entry["meta"] = {"streaming": False, "aborted": True}
            await self.emit_event("speech_finished", {"message_id": msg_id, "text": entry["text"]}, channel=channel)
            raise

        if self.phase_id != expected_phase_id or self._detonated_wolf is not None:
            entry["meta"] = {"streaming": False, "aborted": True}
            return

        entry["text"] = final_text
        entry["meta"] = {"streaming": False}
        if channel == "public":
            self.memory.ingest_public_speech(msg_id, self.day, seat.seat_id, final_text, [s.seat_id for s in self.seats])
            expr = self.ai.infer_public_expression(final_text, self.phase)
            if expr != seat.expression:
                seat.expression = expr
                await self.emit_event("seat_patched", {"seat_id": seat.seat_id, "patch": {"expression": expr}})
        await self.emit_event("speech_finished", {"message_id": msg_id, "text": final_text}, channel=channel)
        if channel == "public":
            await self._emit_public_evidence()

    async def _run_ai_action(
        self,
        seat: Seat,
        valid_targets: List[int],
        allow_skip: bool,
        purpose: str,
        extra_hint: str,
        expected_phase_id: int,
    ):
        try:
            choice = await self.ai.choose_target(seat, valid_targets, allow_skip, purpose, extra_hint)
            if self.phase_id != expected_phase_id:
                return
            if seat.seat_id in self.eligible_actors and seat.seat_id not in self.submitted_actions:
                self.submitted_actions[seat.seat_id] = choice
                await self._emit_vote_progress(len(self.submitted_actions), len(self.eligible_actors))
                if self.eligible_actors.issubset(self.submitted_actions.keys()):
                    self._action_event.set()
        except asyncio.CancelledError:
            pass

    async def _run_speaker_turn(self, phase: Phase, seat: Seat, duration: int, stage_hint: str):
        await self.clock.wait_until_running()
        self.phase = phase
        self.phase_id += 1
        self.phase_duration = duration
        self.phase_deadline = time.time() + duration
        self.current_speaker = seat.seat_id
        self._speech_end_event.clear()

        await self._emit_phase_changed(phase, duration)
        await self.emit_event("speaker_changed", {"seat_id": seat.seat_id, "ai_thinking": seat.is_ai})
        await self.emit_permissions()

        if seat.is_ai or not seat.connected:
            if not seat.is_ai and not seat.connected:
                seat.ai_takeover = True
            self.ai_thinking_seat = seat.seat_id
            seat.expression = "thinking"
            await self.emit_event("seat_patched", {"seat_id": seat.seat_id, "patch": {"expression": "thinking"}})
            speech_task = asyncio.create_task(self._stream_ai_chat(seat, stage_hint, channel="public"))
            self._active_ai_tasks.add(speech_task)
            try:
                await speech_task
                if self._detonated_wolf is not None:
                    raise DetonateInterrupt(self._detonated_wolf, self._detonated_in_sheriff)
                await self.clock.sleep(0.3 if self.config.ai_speed == "fast" else 0.7, interrupt_event=self._detonate_event)
            except asyncio.CancelledError:
                if self._detonated_wolf is not None:
                    raise DetonateInterrupt(self._detonated_wolf, self._detonated_in_sheriff)
                raise
            finally:
                self._active_ai_tasks.discard(speech_task)
                self.ai_thinking_seat = None
                self.current_speaker = None
                seat.expression = "neutral"
                await self.emit_event("seat_patched", {"seat_id": seat.seat_id, "patch": {"expression": "neutral"}})
                await self.emit_event("speaker_changed", {"seat_id": None, "ai_thinking": False})
                await self.emit_permissions()
            return

        if not seat.is_ai and seat.connected and self._is_solo_mode() and self.clock.skip_to_human_turn:
            self.clock.set_skip_to_human(False)
            await self.emit_clock_update()

        try:
            await self.clock.wait_for_event(
                self._speech_end_event,
                timeout=duration,
                is_human_involved=True,
                interrupt_event=self._detonate_event,
            )
        finally:
            self.current_speaker = None
            await self.emit_event("speaker_changed", {"seat_id": None, "ai_thinking": False})
            await self.emit_permissions()

        if self._detonated_wolf is not None:
            raise DetonateInterrupt(self._detonated_wolf, self._detonated_in_sheriff)

    async def _run_challenge_response(self, challenge: Dict[str, Any]):
        """Runs a single non-recursive CHALLENGE_RESPONSE rebuttal turn."""
        target = self.get_seat(int(challenge["target_seat"]))
        if not target or not target.alive:
            return
        self.active_challenge = dict(challenge)
        self.phase = Phase.CHALLENGE_RESPONSE
        self.phase_id += 1
        duration = 20
        self.phase_duration = duration
        self.phase_deadline = time.time() + duration
        self.current_speaker = target.seat_id
        self._speech_end_event.clear()

        target.expression = "surprised"
        await self.emit_event("seat_patched", {"seat_id": target.seat_id, "patch": {"expression": "surprised"}})
        await self.emit_event("challenge_updated", {"challenge": self.active_challenge})
        await self._emit_phase_changed(
            Phase.CHALLENGE_RESPONSE,
            duration,
            banner={
                "title": "议会质询交锋",
                "subtitle": f"{challenge['challenger_seat']}号 → {target.seat_id}号 · 引用 D{challenge['quote_day']} 发言",
                "tone": "crimson",
            },
        )
        await self.add_message(
            "system",
            f"【议会质询】{challenge['challenger_seat']}号 {challenge['challenger_name']} 质询 {target.seat_id}号 {target.name}：「{challenge['question']}」",
            meta={
                "quote": {
                    "msg_id": challenge["quote_msg_id"],
                    "day": challenge["quote_day"],
                    "seat_id": target.seat_id,
                    "sender_name": target.name,
                    "excerpt": challenge["quote_excerpt"],
                }
            },
        )
        await self.emit_event("speaker_changed", {"seat_id": target.seat_id, "ai_thinking": target.is_ai})
        await self.emit_permissions()

        try:
            if target.is_ai or not target.connected:
                target.expression = "serious"
                await self.emit_event("seat_patched", {"seat_id": target.seat_id, "patch": {"expression": "serious"}})
                expected_phase_id = self.phase_id
                self._msg_seq += 1
                msg_id = self._msg_seq
                entry = {
                    "id": msg_id,
                    "kind": "chat",
                    "text": "",
                    "seat_id": target.seat_id,
                    "sender_name": target.name,
                    "channel": "public",
                    "visible_to": None,
                    "meta": {"streaming": True},
                    "day": self.day,
                    "phase": Phase.CHALLENGE_RESPONSE.value,
                    "ts": int(time.time() * 1000),
                }
                self.messages.append(entry)
                await self.emit_event("speech_start", {"message": {k: v for k, v in entry.items() if k != "visible_to"}})

                async def on_delta(chunk: str):
                    if self.phase_id != expected_phase_id or self._detonated_wolf is not None:
                        raise asyncio.CancelledError()
                    entry["text"] += chunk
                    await self.emit_event("speech_delta", {"message_id": msg_id, "delta": chunk})

                final_text = await self.ai.stream_challenge_rebuttal(target, challenge, on_delta)
                entry["text"] = final_text
                entry["meta"] = {"streaming": False}
                self.memory.ingest_public_speech(msg_id, self.day, target.seat_id, final_text, [s.seat_id for s in self.seats])
                await self.emit_event("speech_finished", {"message_id": msg_id, "text": final_text})
                await self._emit_public_evidence()
                await self.clock.sleep(0.3 if self.config.ai_speed == "fast" else 0.6, interrupt_event=self._detonate_event)
            else:
                if self._is_solo_mode() and self.clock.skip_to_human_turn:
                    self.clock.set_skip_to_human(False)
                    await self.emit_clock_update()
                await self.clock.wait_for_event(
                    self._speech_end_event,
                    timeout=duration,
                    is_human_involved=True,
                    interrupt_event=self._detonate_event,
                )
        finally:
            self.active_challenge = None
            self.current_speaker = None
            target.expression = "neutral"
            await self.emit_event("seat_patched", {"seat_id": target.seat_id, "patch": {"expression": "neutral"}})
            await self.emit_event("challenge_updated", {"challenge": None})
            await self.emit_event("speaker_changed", {"seat_id": None, "ai_thinking": False})
            await self.emit_permissions()

        if self._detonated_wolf is not None:
            raise DetonateInterrupt(self._detonated_wolf, self._detonated_in_sheriff)

    # ---------- Helpers & Win Check ----------

    def _alive_ids(self) -> List[int]:
        return [s.seat_id for s in self.seats if s.alive]

    def _alive_voter_ids(self) -> List[int]:
        return [s.seat_id for s in self.seats if s.alive and s.can_vote]

    def _role_alive_ids(self, roles: List[Role]) -> List[int]:
        return [s.seat_id for s in self.seats if s.alive and s.role in roles]

    def _has_role_in_game(self, role: Role) -> bool:
        return any(s.role == role for s in self.seats)

    def _order_speech_seats(self, alive_seats: List[Seat], direction: int = 1) -> List[Seat]:
        """Order alive seats by Sheriff direction (1=警左顺时针, 2=警右逆时针), Sheriff speaks LAST."""
        if not self.sheriff_id:
            return alive_seats
        idx = next((i for i, s in enumerate(alive_seats) if s.seat_id == self.sheriff_id), -1)
        if idx == -1:
            return alive_seats
        sheriff_seat = alive_seats[idx]
        if direction == 2:
            ordered = list(reversed(alive_seats[:idx])) + list(reversed(alive_seats[idx + 1 :]))
        else:
            ordered = alive_seats[idx + 1 :] + alive_seats[:idx]
        ordered.append(sheriff_seat)
        return ordered

    def _check_winner(self) -> Optional[str]:
        wolves = sum(1 for s in self.seats if s.alive and s.is_wolf())
        gods = sum(1 for s in self.seats if s.alive and s.is_god())
        villagers = sum(1 for s in self.seats if s.alive and s.role == Role.VILLAGER)

        if wolves == 0:
            self.winner = "good"
            self.win_reason = "所有狼人已被放逐或淘汰，好人阵营获胜。"
            return "good"
        if self.config.win_rule == "side":
            has_gods = any(s.is_god() for s in self.seats)
            has_villagers = any(s.role == Role.VILLAGER for s in self.seats)
            if has_gods and gods == 0:
                self.winner = "wolf"
                self.win_reason = "所有神职均已出局（屠边达成），狼人阵营获胜。"
                return "wolf"
            if has_villagers and villagers == 0:
                self.winner = "wolf"
                self.win_reason = "所有平民均已出局（屠边达成），狼人阵营获胜。"
                return "wolf"
        else:
            if wolves >= gods + villagers:
                self.winner = "wolf"
                self.win_reason = "存活狼人数已达到或超过好人数，狼人阵营获胜。"
                return "wolf"
        return None

    # ---------- Resolution Engine (Night Freeze + Unified Death Queue) ----------

    def _compute_night_resolution(self) -> NightResolution:
        deaths: Dict[int, Set[DeathCause]] = {}

        def add_cause(seat_id: Optional[int], cause: DeathCause):
            if seat_id is None:
                return
            seat = self.get_seat(seat_id)
            if not seat or not seat.alive:
                return
            deaths.setdefault(seat_id, set()).add(cause)

        dreamed = self.night_dream_target
        # Dreamcatcher overdose (same target on two CONSECUTIVE nights)
        if dreamed is not None and dreamed == self.last_dream_target and self.last_dream_day == self.day - 1:
            add_cause(dreamed, DeathCause.DREAM_OVERDOSE)

        # Dancer self-in-pool wolf shield (protects all 3 dancers from tonight's wolf kill)
        dance_shield: Set[int] = set()
        if len(self.night_dance_pool) == 3 and any(
            self.get_seat(sid) and self.get_seat(sid).role == Role.DANCER for sid in self.night_dance_pool
        ):
            dance_shield = set(self.night_dance_pool)

        # Wolf kill (Dreamcatcher & Dancer self-pool protect against wolf kill)
        wt = self.night_wolf_target
        if wt is not None and wt != dreamed and wt not in dance_shield:
            if wt == self.night_guard_target and wt == self.night_witch_save:
                add_cause(wt, DeathCause.GUARD_WITCH_CONFLICT)
            elif wt != self.night_guard_target and wt != self.night_witch_save:
                add_cause(wt, DeathCause.WOLF_KILL)

        # Witch poison (Dreamcatcher protects; Dancer & Masquerade are innately immune to poison)
        pt = self.night_witch_poison
        if pt is not None and pt != dreamed:
            p_seat = self.get_seat(pt)
            if p_seat and p_seat.role not in (Role.DANCER, Role.MASQUERADE):
                add_cause(pt, DeathCause.POISON)

        # Dance pool minority elimination (Masquerade mask flips that player's faction for calculation)
        if len(self.night_dance_pool) == 3:
            eff_wolves: List[int] = []
            eff_goods: List[int] = []
            for sid in self.night_dance_pool:
                ds = self.get_seat(sid)
                if not ds or not ds.alive:
                    continue
                is_w = ds.is_wolf()
                if self.night_mask_target == sid:
                    is_w = not is_w
                if is_w:
                    eff_wolves.append(sid)
                else:
                    eff_goods.append(sid)
            if len(eff_wolves) == 1 and len(eff_goods) >= 2:
                add_cause(eff_wolves[0], DeathCause.DANCE_ELIMINATION)
            elif len(eff_goods) == 1 and len(eff_wolves) >= 2:
                add_cause(eff_goods[0], DeathCause.DANCE_ELIMINATION)

        # Dreamcatcher night-death link: if Dreamcatcher dies tonight, dreamed player dies too
        if dreamed is not None and dreamed not in deaths:
            for dc_id in self._role_alive_ids([Role.DREAMCATCHER]):
                if dc_id in deaths:
                    add_cause(dreamed, DeathCause.DREAM_LINK)
                    break

        self.last_dream_target = dreamed
        if dreamed is not None:
            self.last_dream_day = self.day

        res = NightResolution(
            night_id=self.day,
            deaths=deaths,
            wolf_target=wt,
            guard_target=self.night_guard_target,
            witch_save=self.night_witch_save,
            witch_poison=pt,
            dream_target=dreamed,
            charm_target=self.night_charm_target,
            dance_pool=list(self.night_dance_pool),
            mask_target=self.night_mask_target,
            gravekeeper_verdict=self.gravekeeper_verdicts[-1] if (self.gravekeeper_verdicts and self.gravekeeper_verdicts[-1].get("day") == self.day) else None,
        )
        self.pending_night_resolution = res
        self.night_history.append({
            "night_id": self.day,
            "wolf_target": wt,
            "guard_target": self.night_guard_target,
            "witch_save": self.night_witch_save,
            "witch_poison": pt,
            "dream_target": dreamed,
            "charm_target": self.night_charm_target,
            "dance_pool": list(self.night_dance_pool),
            "mask_target": self.night_mask_target,
            "deaths": sorted(deaths.keys()),
        })
        self.journal.record(
            self.day,
            "night_frozen",
            "night_resolution",
            visibility="god",
            data={"deaths": {str(k): [c.value for c in v] for k, v in deaths.items()}},
        )
        return res

    async def _settle_night_resolution(self, announce_testament: bool = True) -> List[int]:
        """Idempotently applies frozen NightResolution once (safe after Sheriff detonate interrupt)."""
        res = self.pending_night_resolution
        if res is None or res.applied:
            return []
        res.applied = True
        res.announced = True

        # Deduplicate against any seat already killed by detonate/drag before dawn settlement
        events: List[DeathEvent] = []
        live_death_ids: List[int] = []
        for did in sorted(res.deaths.keys()):
            seat = self.get_seat(did)
            if seat and seat.alive:
                live_death_ids.append(did)
                events.append(
                    DeathEvent(
                        event_id=f"d_{self.day}_n_{did}_{uuid.uuid4().hex[:6]}",
                        seat_id=did,
                        causes=set(res.deaths[did]),
                        batch_id=self.day,
                    )
                )

        self.last_night_deaths = list(live_death_ids)
        if live_death_ids:
            names = "、".join(f"{did}号 {self.get_seat(did).name}" for did in live_death_ids)
            await self._set_phase(
                Phase.DAY_ANNOUNCE,
                3,
                banner={"title": f"第 {self.day} 天 · 天亮了", "subtitle": f"昨夜出局：{names}", "tone": "day", "sound": "death"},
            )
            await self.add_message("system", f"天亮了，昨夜 {names} 倒牌出局。")
            await self._resolve_death_queue(events)
            # Check winner immediately after ALL chained death skills complete, before testament!
            if self._check_winner():
                return live_death_ids
            if announce_testament and self.day == 1:
                for did in live_death_ids:
                    if DeathCause.POISON in res.deaths.get(did, set()):
                        continue
                    s = self.get_seat(did)
                    if s:
                        await self.add_message("system", f"请首夜出局的 {s.seat_id}号 {s.name} 发表遗言。")
                        await self._run_speaker_turn(Phase.TESTAMENT, s, 30, "首夜遗言")
        else:
            await self._set_phase(
                Phase.DAY_ANNOUNCE,
                3,
                banner={"title": f"第 {self.day} 天 · 平安夜", "subtitle": "昨夜无人出局", "tone": "day", "sound": "day_break"},
            )
            self._record_timeline("平安夜", f"第 {self.day} 夜无人出局", "good")
            await self.add_message("system", "天亮了，昨晚是一个平安夜，无人出局。")
        return live_death_ids

    async def _resolve_death_queue(self, initial_events: List[DeathEvent]) -> Set[int]:
        """FIFO death resolution queue merging duplicate causes and handling all chained triggers."""
        queue: Deque[DeathEvent] = deque()
        pending_by_seat: Dict[int, DeathEvent] = {}
        resolved_seats: Set[int] = set()

        def enqueue(ev: DeathEvent):
            if ev.seat_id in resolved_seats:
                return
            if ev.seat_id in pending_by_seat:
                pending_by_seat[ev.seat_id].causes.update(ev.causes)
                return
            pending_by_seat[ev.seat_id] = ev
            queue.append(ev)

        for ev in initial_events:
            enqueue(ev)

        # Pre-merge same-batch Wolf Beauty charm links so queue order never lets a charmed Hunter shoot
        for ev in list(queue):
            s = self.get_seat(ev.seat_id)
            if s and s.role == Role.WOLF_BEAUTY and self.night_charm_target is not None:
                charmed = self.get_seat(self.night_charm_target)
                if charmed and charmed.alive and charmed.seat_id != ev.seat_id:
                    enqueue(
                        DeathEvent(
                            event_id=f"charm_{s.seat_id}_{charmed.seat_id}",
                            seat_id=charmed.seat_id,
                            causes={DeathCause.CHARM_LINK},
                            source_id=s.seat_id,
                            batch_id=ev.batch_id,
                        )
                    )

        while queue:
            ev = queue.popleft()
            pending_by_seat.pop(ev.seat_id, None)
            if ev.seat_id in resolved_seats:
                continue
            seat = self.get_seat(ev.seat_id)
            if not seat:
                continue
            resolved_seats.add(seat.seat_id)

            causes = ev.causes
            # Determine human-readable elimination reason
            if seat.alive:
                seat.alive = False
                priority_order = [
                    DeathCause.DETONATE,
                    DeathCause.WHITE_WOLF_DRAG,
                    DeathCause.HUNTER_SHOT,
                    DeathCause.WOLF_KING_SHOT,
                    DeathCause.CHARM_LINK,
                    DeathCause.EXILE,
                    DeathCause.POISON,
                    DeathCause.GUARD_WITCH_CONFLICT,
                    DeathCause.DREAM_OVERDOSE,
                    DeathCause.DREAM_LINK,
                    DeathCause.WOLF_KILL,
                ]
                chosen_cause = next((c for c in priority_order if c in causes), DeathCause.WOLF_KILL)
                seat.eliminated_reason = DEATH_CAUSE_LABELS.get(chosen_cause, "已出局")
                seat.expression = "surprised"
                await self.emit_event(
                    "seat_patched",
                    {"seat_id": seat.seat_id, "patch": {"alive": False, "eliminated_reason": seat.eliminated_reason, "expression": "surprised"}},
                )
                self.journal.record(
                    self.day,
                    self.phase.value,
                    "death",
                    actor_seat=ev.source_id,
                    target_seat=seat.seat_id,
                    visibility="public",
                    data={"causes": [c.value for c in causes]},
                )

            # Wolf Beauty charm link: charmed target dies with Wolf Beauty (cannot shoot)
            if seat.role == Role.WOLF_BEAUTY and self.night_charm_target is not None:
                charmed = self.get_seat(self.night_charm_target)
                if charmed and charmed.alive and charmed.seat_id not in resolved_seats:
                    await self.add_message("system", f"【殉情】狼美人 {seat.seat_id}号 出局，魅惑目标 {charmed.seat_id}号 {charmed.name} 殉情倒牌！")
                    self._record_timeline("狼美人殉情", f"{seat.seat_id}号带走魅惑目标 {charmed.seat_id}号", "danger")
                    enqueue(
                        DeathEvent(
                            event_id=f"charm_{seat.seat_id}_{charmed.seat_id}",
                            seat_id=charmed.seat_id,
                            causes={DeathCause.CHARM_LINK},
                            source_id=seat.seat_id,
                            batch_id=ev.batch_id,
                        )
                    )

            # Determine shoot skill eligibility strictly by DeathCause + Role + RoomConfig
            shoot_phase: Optional[Phase] = None
            shoot_label = ""
            shoot_cause: Optional[DeathCause] = None
            no_gun_causes = {DeathCause.POISON, DeathCause.CHARM_LINK, DeathCause.DREAM_LINK, DeathCause.DREAM_OVERDOSE}

            if seat.role == Role.HUNTER:
                if causes & no_gun_causes:
                    await self.add_message("system", f"{seat.seat_id}号 {seat.name} 因技能封锁原因，无法开枪。")
                elif DeathCause.WHITE_WOLF_DRAG in causes and self.config.wwk_drag_disables_hunter:
                    await self.add_message("system", f"{seat.seat_id}号 {seat.name} 被白狼王带走，按本局规则不可开枪。")
                else:
                    shoot_phase = Phase.SHOOT_HUNTER
                    shoot_label = "猎人"
                    shoot_cause = DeathCause.HUNTER_SHOT
            elif seat.role == Role.WOLF_KING:
                if causes & no_gun_causes:
                    await self.add_message("system", f"{seat.seat_id}号 {seat.name} 无法发动开枪技能。")
                elif DeathCause.DETONATE in causes:
                    await self.add_message("system", f"{seat.seat_id}号 {seat.name} 自爆不可开枪。")
                elif causes & {DeathCause.EXILE, DeathCause.HUNTER_SHOT}:
                    shoot_phase = Phase.SHOOT_WOLF_KING
                    shoot_label = "狼王"
                    shoot_cause = DeathCause.WOLF_KING_SHOT
            elif seat.role == Role.WHITE_WOLF_KING:
                if DeathCause.DETONATE in causes:
                    shoot_phase = Phase.SHOOT_WHITE_WOLF
                    shoot_label = "白狼王"
                    shoot_cause = DeathCause.WHITE_WOLF_DRAG
                elif causes & {DeathCause.POISON, DeathCause.EXILE}:
                    await self.add_message("system", f"{seat.seat_id}号 {seat.name}（白狼王）仅主动自爆可带人。")

            if shoot_phase and shoot_cause:
                targets = [s.seat_id for s in self.seats if s.alive and s.seat_id not in resolved_seats]
                if targets:
                    await self.add_message("system", f"{seat.seat_id}号 {seat.name} 翻牌为{shoot_label}，请选择开枪带走的目标。")
                    actions = await self._collect_actions(
                        shoot_phase,
                        20,
                        [seat.seat_id],
                        targets,
                        "shoot",
                        allow_skip=True,
                        banner={"title": f"{shoot_label}翻牌", "subtitle": f"{seat.seat_id}号 {seat.name} 发动技能", "tone": "danger", "sound": "gunshot"},
                    )
                    shot = actions.get(seat.seat_id)
                    if shot is not None:
                        victim = self.get_seat(shot)
                        if victim and victim.alive:
                            self._record_timeline(f"{shoot_label}开枪", f"{seat.seat_id}号带走 {victim.seat_id}号 {victim.name}", "danger")
                            await self.add_message("system", f"【开枪】{shoot_label} {seat.seat_id}号开枪带走了 {victim.seat_id}号 {victim.name}。")
                            enqueue(
                                DeathEvent(
                                    event_id=f"shot_{seat.seat_id}_{victim.seat_id}",
                                    seat_id=victim.seat_id,
                                    causes={shoot_cause},
                                    source_id=seat.seat_id,
                                    batch_id=ev.batch_id,
                                )
                            )

            # Sheriff badge transfer (exclude both already resolved AND pending same-batch deaths)
            if self.sheriff_id == seat.seat_id and not self.badge_voided:
                unavailable = resolved_seats | set(pending_by_seat.keys())
                targets = [s.seat_id for s in self.seats if s.alive and s.can_vote and s.seat_id not in unavailable]
                await self.add_message("system", f"警长 {seat.seat_id}号 {seat.name} 出局，请选择移交警徽或撕毁警徽。")
                actions = await self._collect_actions(Phase.SHERIFF_TRANSFER, 20, [seat.seat_id], targets, "sheriff_transfer", allow_skip=True)
                chosen = actions.get(seat.seat_id)
                seat.sheriff = False
                await self.emit_event("seat_patched", {"seat_id": seat.seat_id, "patch": {"sheriff": False}})
                if chosen:
                    next_sheriff = self.get_seat(chosen)
                    if next_sheriff and next_sheriff.alive and next_sheriff.can_vote:
                        next_sheriff.sheriff = True
                        self.sheriff_id = chosen
                        self._record_timeline("警徽移交", f"{seat.seat_id}号将警徽移交 {next_sheriff.seat_id}号 {next_sheriff.name}", "sheriff")
                        await self.emit_event("seat_patched", {"seat_id": chosen, "patch": {"sheriff": True}})
                        await self.add_message("system", f"警徽已移交给 {next_sheriff.seat_id}号 {next_sheriff.name}。")
                    else:
                        self.sheriff_id = None
                else:
                    self.sheriff_id = None
                    self._record_timeline("警徽撕毁", f"{seat.seat_id}号选择撕毁警徽", "neutral")
                    await self.add_message("system", "警长选择撕毁警徽，本局之后无警长。")

        return resolved_seats

    async def _handle_death_triggers(
        self,
        seat: Seat,
        poisoned: bool = False,
        detonated: bool = False,
        visited: Optional[Set[int]] = None,
    ):
        """Backward-compatible wrapper delegating to unified FIFO death queue."""
        causes: Set[DeathCause] = set()
        if poisoned:
            causes.add(DeathCause.POISON)
        elif detonated:
            causes.add(DeathCause.DETONATE)
        else:
            causes.add(DeathCause.EXILE)
        resolved = await self._resolve_death_queue(
            [DeathEvent(event_id=f"compat_{seat.seat_id}_{uuid.uuid4().hex[:6]}", seat_id=seat.seat_id, causes=causes)]
        )
        if visited is not None:
            visited.update(resolved)

    async def _run_decoy_night_window(self, seconds: float):
        if self.config.fixed_night_window and seconds > 0:
            await self.clock.sleep(seconds, scale=self._is_solo_mode(), is_human_turn=False)

    # ---------- Main Async Game Loop ----------

    async def _run_game_loop(self):
        try:
            resume = self._branch_resume_point
            self._branch_resume_point = None
            if not resume:
                self.phase = Phase.REVEAL
                self.phase_id += 1
                self.phase_duration = 5
                self.phase_deadline = time.time() + 5
                await self.broadcast_snapshot()
                await self.clock.sleep(5, scale=True, is_human_turn=False)
            else:
                await self.add_message("system", f"【命运岔轨】已从原房间 {self.branch_origin['source_code']} · {self.branch_origin['label']} 进入平行推演！")
                await self.broadcast_snapshot()

            while True:
                skip_to_purpose = resume.get("trigger_purpose") if resume else None
                resume = None
                self._challenges_used_today = {}
                self._round_challenges_count = 0
                self._pending_challenge = None
                self.active_challenge = None
                self._detonated_wolf = None
                self._detonated_in_sheriff = False
                self._detonate_event.clear()
                if not skip_to_purpose:
                    self.night_wolf_target = None
                    self.night_guard_target = None
                    self.night_witch_save = None
                    self.night_witch_poison = None
                    self.night_dream_target = None
                    self.night_charm_target = None
                    self.night_dance_pool = []
                    self.night_mask_target = None
                    self.pending_night_resolution = None
                    self.wolf_plans = {}
                    self.current_pk_candidates = []

                ns = self.config.night_seconds
                total_night_est = ns * 4 + 12
                self.night_duration = total_night_est
                self.night_deadline = time.time() + total_night_est
                self._night_public_phase_id = self.phase_id + 1
                self._night_masked_sent_for_day = -1

                skip_night = skip_to_purpose == "day_vote"
                if not skip_night and not skip_to_purpose:
                    await self.add_message("system", f"第 {self.day} 夜降临，天黑请闭眼。")

                # 0. Dreamcatcher
                if not skip_night and not skip_to_purpose and self._has_role_in_game(Role.DREAMCATCHER):
                    dcs = self._role_alive_ids([Role.DREAMCATCHER])
                    if dcs:
                        await self.add_message("private", f"摄梦人请睁眼，选择今晚入梦的目标（上晚入梦：{self.last_dream_target or '无'}，连续两晚同目标将梦死）。", channel="private", visible_to=set(dcs))
                        res = await self._collect_actions(Phase.NIGHT_DREAMCATCHER, ns, dcs, [tid for tid in self._alive_ids() if tid != dcs[0]], "night_dreamcatcher", allow_skip=True)
                        self.night_dream_target = res.get(dcs[0])
                        if self.night_dream_target:
                            self._record_timeline("摄梦人入梦", f"{dcs[0]}号摄梦了 {self.night_dream_target}号", "night")
                    else:
                        await self._run_decoy_night_window(min(ns, 2))

                # 0.5 Dancer (Day 2+) & Masquerade (Check + Mask after Dancer, before Wolves)
                if not skip_night and not skip_to_purpose and self.day >= 2 and self._has_role_in_game(Role.DANCER):
                    dancers = self._role_alive_ids([Role.DANCER])
                    eligible_dancers = [tid for tid in self._alive_ids() if tid not in self.danced_seats]
                    if dancers and len(eligible_dancers) >= 3:
                        did = dancers[0]
                        await self.add_message(
                            "private",
                            "舞者请睁眼，选择 3 名尚未进入过舞池的存活玩家共舞（可选自己以免疫当夜狼刀）。",
                            channel="private",
                            visible_to={did},
                        )
                        res = await self._collect_actions(
                            Phase.NIGHT_DANCER,
                            ns + 6,
                            [did],
                            eligible_dancers,
                            "night_dancer",
                            allow_skip=False,
                        )
                        chosen_pool = res.get(did)
                        if isinstance(chosen_pool, list) and len(chosen_pool) == 3:
                            self.night_dance_pool = sorted(chosen_pool)
                            self.danced_seats.update(self.night_dance_pool)
                            pool_txt = "、".join(f"{x}号" for x in self.night_dance_pool)
                            self._record_timeline("舞者开舞", f"{did}号舞者邀 {pool_txt} 进入舞池", "night")
                            await self.add_message("private", f"你今晚邀请了 {pool_txt} 进入舞池。", channel="private", visible_to={did})
                    else:
                        await self._run_decoy_night_window(min(ns, 2))

                if not skip_night and not skip_to_purpose and self.day >= 2 and self._has_role_in_game(Role.MASQUERADE):
                    masks = self._role_alive_ids([Role.MASQUERADE])
                    if masks and len(self.night_dance_pool) == 3:
                        mid = masks[0]
                        await self.add_message("private", "假面请睁眼：先查验 1 名存活玩家是否在今晚的舞池中。", channel="private", visible_to={mid})
                        chk_res = await self._collect_actions(
                            Phase.NIGHT_MASQUERADE_CHECK,
                            min(ns, 16),
                            [mid],
                            self._alive_ids(),
                            "night_masquerade_check",
                            allow_skip=True,
                        )
                        chk_t = chk_res.get(mid)
                        if chk_t is not None:
                            in_pool = chk_t in self.night_dance_pool
                            self.masquerade_checks.append({"day": self.day, "seat_id": chk_t, "in_pool": in_pool})
                            await self.add_message(
                                "private",
                                f"舞池查验：{chk_t}号 {'在今晚舞池中' if in_pool else '不在今晚舞池中'}。",
                                channel="private",
                                visible_to={mid},
                            )
                        valid_mask = [tid for tid in self._alive_ids() if tid != self.last_mask_target]
                        await self.add_message(
                            "private",
                            f"是否为 1 名玩家戴上面具以反转其舞池阵营结算？（上晚：{self.last_mask_target or '无'}，不可连戴）",
                            channel="private",
                            visible_to={mid},
                        )
                        m_res = await self._collect_actions(
                            Phase.NIGHT_MASQUERADE_MASK,
                            min(ns, 16),
                            [mid],
                            valid_mask,
                            "night_masquerade_mask",
                            allow_skip=True,
                        )
                        mt = m_res.get(mid)
                        self.night_mask_target = mt
                        self.last_mask_target = mt
                        if mt is not None:
                            self._record_timeline("假面赐具", f"{mid}号假面将面具戴在 {mt}号 身上", "danger")
                            await self.add_message("private", f"你今晚将面具戴在了 {mt}号 身上。", channel="private", visible_to={mid})
                    else:
                        await self._run_decoy_night_window(min(ns, 2))

                # 1. Guard
                if not skip_night and not skip_to_purpose and self._has_role_in_game(Role.GUARD):
                    guards = self._role_alive_ids([Role.GUARD])
                    if guards:
                        valid_guard = [tid for tid in self._alive_ids() if tid != self.last_guard_target]
                        await self.add_message("private", f"守卫请睁眼，选择今晚守护的目标（上晚守护：{self.last_guard_target or '无'}）。", channel="private", visible_to=set(guards))
                        res = await self._collect_actions(
                            Phase.NIGHT_GUARD,
                            ns,
                            guards,
                            valid_guard,
                            "night_guard",
                            allow_skip=True,
                            banner={"title": f"第 {self.day} 夜 · 守卫行动", "subtitle": "选择今晚守护目标", "tone": "night", "sound": "night_fall"},
                        )
                        chosen = res.get(guards[0])
                        self.night_guard_target = chosen
                        self.last_guard_target = chosen
                        if chosen:
                            self._record_timeline("守卫守护", f"{guards[0]}号守卫守护了 {chosen}号", "night")
                        await self.add_message("private", f"你今晚{'守护了 ' + str(chosen) + '号' if chosen else '选择空守'}。", channel="private", visible_to=set(guards))
                    else:
                        await self._run_decoy_night_window(min(ns, 2))

                # 2. Wolves (pack wolves first; Masquerade solo-inherits the knife once all pack wolves are out)
                pack_wolves = self._role_alive_ids([Role.WOLF, Role.WOLF_KING, Role.WHITE_WOLF_KING, Role.WOLF_BEAUTY])
                wolves = pack_wolves if pack_wolves else self._role_alive_ids([Role.MASQUERADE])
                if not skip_night and not skip_to_purpose and wolves:
                    await self.add_message("private", "狼人请睁眼，在狼队频道商议并统一今晚刀口。", channel="wolf")
                    res = await self._collect_actions(
                        Phase.NIGHT_WOLF,
                        ns + 8,
                        wolves,
                        self._alive_ids(),
                        "night_wolf",
                        allow_skip=True,
                        banner={"title": f"第 {self.day} 夜 · 狼人行动", "subtitle": "狼群正在暗影中商议刀口", "tone": "night"},
                    )
                    votes = [v for v in res.values() if v is not None]
                    if votes:
                        top_count = Counter(votes).most_common(1)[0][1]
                        tied = [k for k, c in Counter(votes).items() if c == top_count]
                        self.night_wolf_target = random.choice(tied)
                        self._record_timeline("狼人落刀", f"狼队将刀口锁定在 {self.night_wolf_target}号", "danger")
                        await self.add_message("private", f"狼队已统一刀口：{self.night_wolf_target}号。", channel="wolf")

                # 2.5 Wolf Beauty charm
                if not skip_night and not skip_to_purpose and self._has_role_in_game(Role.WOLF_BEAUTY):
                    wbs = self._role_alive_ids([Role.WOLF_BEAUTY])
                    if wbs:
                        valid_charm = [tid for tid in self._alive_ids() if not self.get_seat(tid).is_wolf()]
                        if valid_charm:
                            await self.add_message("private", "狼美人请睁眼，选择今晚魅惑一名非狼玩家。", channel="private", visible_to=set(wbs))
                            res = await self._collect_actions(Phase.NIGHT_WOLF_BEAUTY, min(ns, 16), wbs, valid_charm, "night_wolf_beauty", allow_skip=True)
                            self.night_charm_target = res.get(wbs[0])
                            if self.night_charm_target:
                                self._record_timeline("狼美人魅惑", f"{wbs[0]}号魅惑了 {self.night_charm_target}号", "danger")
                    else:
                        await self._run_decoy_night_window(min(ns, 2))

                # 3. Witch
                if not skip_night and skip_to_purpose in (None, "night_witch_save", "night_witch_poison") and self._has_role_in_game(Role.WITCH):
                    witches = self._role_alive_ids([Role.WITCH])
                    if witches:
                        wid = witches[0]
                        used_tonight = False
                        if skip_to_purpose != "night_witch_poison" and not self.witch_save_used and self.night_wolf_target is not None:
                            can_save_self = self.config.witch_self_save_first_night and self.day == 1
                            if self.night_wolf_target != wid or can_save_self:
                                await self.add_message("private", f"女巫请睁眼：今晚 {self.night_wolf_target}号 中刀，是否使用解药？", channel="private", visible_to={wid})
                                res = await self._collect_actions(Phase.NIGHT_WITCH, 18, [wid], [self.night_wolf_target], "night_witch_save", allow_skip=True)
                                if res.get(wid) == self.night_wolf_target:
                                    self.night_witch_save = self.night_wolf_target
                                    self.witch_save_used = True
                                    used_tonight = True
                                    self._record_timeline("女巫解药", f"{wid}号女巫救活了 {self.night_wolf_target}号", "good")
                                    await self.add_message("private", f"你使用了解药救活 {self.night_wolf_target}号。", channel="private", visible_to={wid})
                        if not used_tonight and not self.witch_poison_used:
                            await self.add_message("private", "是否对一名存活玩家使用毒药？", channel="private", visible_to={wid})
                            res = await self._collect_actions(Phase.NIGHT_WITCH, 18, [wid], self._alive_ids(), "night_witch_poison", allow_skip=True)
                            poison_t = res.get(wid)
                            if poison_t is not None:
                                self.night_witch_poison = poison_t
                                self.witch_poison_used = True
                                self._record_timeline("女巫毒药", f"{wid}号女巫毒杀了 {poison_t}号", "danger")
                                await self.add_message("private", f"你对 {poison_t}号 使用了毒药。", channel="private", visible_to={wid})
                    else:
                        await self._run_decoy_night_window(min(ns, 2))

                # 4. Seer
                if not skip_night and skip_to_purpose in (None, "night_witch_save", "night_witch_poison", "night_seer") and self._has_role_in_game(Role.SEER):
                    seers = self._role_alive_ids([Role.SEER])
                    if seers:
                        sid = seers[0]
                        await self.add_message("private", "预言家请睁眼，选择一名存活玩家查验阵营。", channel="private", visible_to={sid})
                        res = await self._collect_actions(Phase.NIGHT_SEER, ns, [sid], self._alive_ids(), "night_seer", allow_skip=True)
                        chk = res.get(sid)
                        if chk is not None:
                            target_seat = self.get_seat(chk)
                            is_wolf = bool(target_seat and target_seat.is_wolf())
                            self.seer_checks[chk] = is_wolf
                            self._record_timeline("预言家查验", f"{sid}号查验 {chk}号（{'狼人' if is_wolf else '好人'}）", "night")
                            await self.emit_event(
                                "seat_patched",
                                {"seat_id": chk, "patch": {"seer_verdict": "wolf" if is_wolf else "good"}},
                                channel="private",
                                visible_to={sid},
                            )
                            await self.add_message("private", f"查验结果：{chk}号 {target_seat.name} 是【{'狼人（查杀）' if is_wolf else '好人（金水）'}】。", channel="private", visible_to={sid})
                    else:
                        await self._run_decoy_night_window(min(ns, 2))

                # 5. Gravekeeper (Day 2+)
                if not skip_night and self._has_role_in_game(Role.GRAVEKEEPER) and self.day >= 2 and self.last_exiled_seat is not None:
                    gks = self._role_alive_ids([Role.GRAVEKEEPER])
                    if gks:
                        gk_id = gks[0]
                        exiled_seat = self.get_seat(self.last_exiled_seat)
                        if exiled_seat:
                            is_w = exiled_seat.is_wolf()
                            verdict = {"day": self.day, "seat_id": exiled_seat.seat_id, "name": exiled_seat.name, "is_wolf": is_w}
                            self.gravekeeper_verdicts.append(verdict)
                            self._record_timeline("守墓人验尸", f"{gk_id}号得知 {exiled_seat.seat_id}号 为{'狼人' if is_w else '好人'}", "night")
                            await self.add_message("private", f"守墓人密报：昨日放逐的 {exiled_seat.seat_id}号 {exiled_seat.name} 属于【{'狼人阵营' if is_w else '好人阵营'}】。", channel="private", visible_to={gk_id})
                            self.last_exiled_seat = None
                            await self._collect_actions(Phase.NIGHT_GRAVEKEEPER, 6, [gk_id], [exiled_seat.seat_id], "night_gravekeeper", allow_skip=True)
                    else:
                        await self._run_decoy_night_window(min(ns, 2))

                # Freeze night resolution BEFORE Sheriff election so detonate never swallows night deaths!
                if not skip_night:
                    self._compute_night_resolution()

                # === DAY ===
                try:
                    if not skip_night:
                        if self.config.enable_sheriff and not self.badge_voided and (self.day == 1 or self.sheriff_election_pending):
                            await self._run_sheriff_election()
                            self.sheriff_election_pending = False

                        await self._settle_night_resolution(announce_testament=True)
                        if self._check_winner():
                            break

                        # Sheriff chooses speaking order (1=警左顺时针, 2=警右逆时针)
                        alive_seats = [s for s in self.seats if s.alive]
                        direction = 1
                        sheriff_seat = self.get_seat(self.sheriff_id) if self.sheriff_id else None
                        if sheriff_seat and sheriff_seat.alive:
                            await self.add_message("system", f"请警长 {sheriff_seat.seat_id}号 选择发言顺序（警左顺时针 / 警右逆时针）。")
                            ord_res = await self._collect_actions(
                                Phase.SHERIFF_ORDER,
                                12,
                                [sheriff_seat.seat_id],
                                [1, 2],
                                "sheriff_order",
                                allow_skip=False,
                            )
                            direction = 2 if ord_res.get(sheriff_seat.seat_id) == 2 else 1
                            await self.add_message("system", f"警长选择从{'警右逆时针' if direction == 2 else '警左顺时针'}开始发言，警长最后归票。")
                        alive_seats = self._order_speech_seats(alive_seats, direction)
                        self._speech_queue = [s.seat_id for s in alive_seats]

                        await self.add_message("system", "进入白天按序发言环节。")
                        for s in alive_seats:
                            if not s.alive:
                                continue
                            if s.is_ai and self.ai.should_white_wolf_detonate(s):
                                self._detonated_wolf = s.seat_id
                                self._detonated_in_sheriff = False
                                self._detonate_event.set()
                                s.alive = False
                                s.eliminated_reason = "翻牌自爆"
                                self._record_timeline("白狼王自爆", f"{s.seat_id}号 {s.name} 翻牌自爆", "danger")
                                await self.emit_event("seat_patched", {"seat_id": s.seat_id, "patch": {"alive": False, "eliminated_reason": "翻牌自爆", "expression": "surprised"}})
                                await self.add_message("system", f"【自爆】{s.seat_id}号 {s.name}（白狼王）翻牌自爆！")
                                raise DetonateInterrupt(s.seat_id, in_sheriff_phase=False)
                            await self._run_speaker_turn(Phase.DAY_SPEECH, s, self.config.speech_seconds, f"第 {self.day} 天白天发言")
                            if self.config.enable_challenges and self._round_challenges_count < 2:
                                ch = self._pending_challenge
                                self._pending_challenge = None
                                if ch is None and s.is_ai:
                                    for watcher in self.seats:
                                        if watcher.alive and watcher.is_ai and watcher.seat_id != s.seat_id and self._challenges_used_today.get(watcher.seat_id, 0) < 1:
                                            planned = self.ai.maybe_plan_challenge(watcher)
                                            if planned:
                                                self._challenges_used_today[watcher.seat_id] = 1
                                                self._round_challenges_count += 1
                                                orig_m = next((m for m in self.messages if m.get("id") == planned["quote_msg_id"]), None)
                                                tseat = self.get_seat(planned["target_seat"])
                                                if orig_m and tseat:
                                                    ch = {
                                                        "challenger_seat": watcher.seat_id,
                                                        "challenger_name": watcher.name,
                                                        "target_seat": tseat.seat_id,
                                                        "target_name": tseat.name,
                                                        "quote_msg_id": orig_m["id"],
                                                        "quote_excerpt": str(orig_m.get("text", ""))[:80],
                                                        "quote_day": orig_m.get("day", self.day),
                                                        "question": planned["question"],
                                                    }
                                                break
                                if ch is not None:
                                    await self._run_challenge_response(ch)
                        self._speech_queue = []

                    await self.add_message("system", "发言结束，进入放逐投票环节。")
                    voters = self._alive_voter_ids()
                    targets = self._alive_ids()
                    votes = await self._collect_actions(
                        Phase.DAY_VOTE,
                        self.config.vote_seconds,
                        voters,
                        targets,
                        "day_vote",
                        allow_skip=True,
                        banner={"title": "放逐投票", "subtitle": "点击圆桌座位投票（警长 1.5 票）", "tone": "day"},
                    )
                    exiled, tied = await self._tally_and_announce_votes(votes, weighted=True, title=f"第 {self.day} 天放逐投票")

                    # Tie-break PK flow
                    if exiled is None and len(tied) >= 2:
                        self.current_pk_candidates = list(tied)
                        tied_txt = "、".join(f"{tid}号" for tid in tied)
                        await self.add_message("system", f"{tied_txt} 平票，进入 PK 发言与复投环节！")
                        for tid in tied:
                            ts = self.get_seat(tid)
                            if ts and ts.alive:
                                await self._run_speaker_turn(Phase.DAY_PK_SPEECH, ts, 25, "放逐 PK 辩护发言")
                        pk_voters = [vid for vid in self._alive_voter_ids() if vid not in tied]
                        if pk_voters:
                            pk_votes = await self._collect_actions(
                                Phase.DAY_PK_VOTE,
                                20,
                                pk_voters,
                                list(tied),
                                "day_pk_vote",
                                allow_skip=True,
                                banner={"title": "PK 复投", "subtitle": f"仅限非 PK 玩家在 {tied_txt} 中选择", "tone": "day"},
                            )
                            exiled, _ = await self._tally_and_announce_votes(pk_votes, weighted=True, title=f"第 {self.day} 天 PK 复投")
                        self.current_pk_candidates = []

                    if exiled is not None:
                        victim = self.get_seat(exiled)
                        if victim.role == Role.IDIOT and not victim.idiot_revealed:
                            self.last_exiled_seat = None
                            victim.idiot_revealed = True
                            victim.can_vote = False
                            patch: Dict[str, Any] = {
                                "idiot_revealed": True,
                                "can_vote": False,
                                "role": Role.IDIOT.value,
                                "role_name": ROLE_INFO[Role.IDIOT]["name"],
                            }
                            if victim.sheriff:
                                victim.sheriff = False
                                self.sheriff_id = None
                                patch["sheriff"] = False
                            self._record_timeline("白痴翻牌免死", f"{victim.seat_id}号 {victim.name} 翻牌为白痴免疫放逐", "sheriff")
                            await self.emit_event("seat_patched", {"seat_id": victim.seat_id, "patch": patch})
                            await self.emit_event("banner", {"title": "白痴翻牌免死", "subtitle": f"{victim.seat_id}号 {victim.name} 免疫放逐（失去投票权）", "tone": "sheriff", "sound": "day_break"})
                            await self.add_message("system", f"【翻牌免死】{victim.seat_id}号 {victim.name} 是白痴，免疫本次放逐并公开身份！此后失去投票权。")
                        else:
                            self.last_exiled_seat = exiled
                            self._record_timeline("白天放逐", f"{victim.seat_id}号 {victim.name} 被放逐出局", "danger")
                            await self.emit_event("banner", {"title": "放逐出局", "subtitle": f"{victim.seat_id}号 {victim.name} 被放逐", "tone": "danger", "sound": "death"})
                            await self.add_message("system", f"{victim.seat_id}号 {victim.name} 获得最高票被放逐出局。")
                            await self._resolve_death_queue(
                                [DeathEvent(event_id=f"exile_{self.day}_{exiled}", seat_id=exiled, causes={DeathCause.EXILE}, batch_id=self.day)]
                            )
                            # Check winner right after chained triggers BEFORE waiting 30s for testament!
                            if self._check_winner():
                                break
                            await self.add_message("system", f"请 {victim.seat_id}号 {victim.name} 发表遗言。")
                            await self._run_speaker_turn(Phase.TESTAMENT, victim, 30, "放逐遗言")
                    else:
                        self.last_exiled_seat = None
                        await self.add_message("system", "本轮平票或无人投票，无人被放逐。")

                    if self._check_winner():
                        break

                except DetonateInterrupt as intr:
                    self.last_exiled_seat = None
                    self._cancel_active_ai_tasks()
                    self._detonate_event.clear()
                    wolf_seat = self.get_seat(intr.wolf_seat_id)
                    if wolf_seat:
                        await self._resolve_death_queue(
                            [DeathEvent(event_id=f"det_{self.day}_{wolf_seat.seat_id}", seat_id=wolf_seat.seat_id, causes={DeathCause.DETONATE}, batch_id=self.day)]
                        )
                    # CRITICAL: settle frozen night deaths even if detonate interrupted Sheriff election!
                    if self.pending_night_resolution and not self.pending_night_resolution.applied:
                        await self._settle_night_resolution(announce_testament=False)
                    # Handle double detonate voids badge rule
                    if intr.in_sheriff_phase:
                        self.sheriff_detonate_count += 1
                        if self.config.double_detonate_voids_badge and self.sheriff_detonate_count >= 2:
                            self.badge_voided = True
                            self.sheriff_election_pending = False
                            self._record_timeline("双爆吞警徽", "两狼在警上接连自爆，本局警徽流失", "danger")
                            await self.add_message("system", "【双爆吞警徽】两狼于警上接连自爆，本局警徽流失，不再竞选警长！")
                        else:
                            self.sheriff_election_pending = True
                            await self.add_message("system", "警上发生自爆，警长竞选顺延至次日天亮。")
                    if self._check_winner():
                        break
                    await self.clock.sleep(1.2, scale=True, is_human_turn=False)

                self.day += 1

            # === GAME OVER ===
            self.phase = Phase.GAME_OVER
            self.phase_id += 1
            self.phase_deadline = 0.0
            self.phase_duration = 0
            self.ended_at_ts = time.time()
            self.trace.record_finish(self)
            self.clock.reset()
            title = "好人阵营获胜" if self.winner == "good" else "狼人阵营获胜"
            await self.add_message("system", f"【对局结束】{title}！{self.win_reason}")
            await self.broadcast_snapshot()
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.exception("Game loop crashed in room %s: %s", self.code, exc)
            await self.add_message("system", f"对局引擎遇到异常：{exc}")

    # ---------- Sheriff Election & Tally ----------

    async def _clear_sheriff_candidates(self):
        old = list(self.sheriff_candidates)
        self.sheriff_candidates = []
        for cid in old:
            await self.emit_event("seat_patched", {"seat_id": cid, "patch": {"is_candidate": False}})

    async def _run_sheriff_election(self):
        self.sheriff_candidates = []
        self._sheriff_skipped.clear()
        self._sheriff_signup_done.clear()
        try:
            await self._set_phase(
                Phase.SHERIFF_SIGNUP,
                10,
                banner={"title": "警长竞选", "subtitle": "10 秒内点击「上警竞选」报名参选", "tone": "sheriff", "sound": "day_break"},
            )
            await self.add_message("system", "进入警长竞选：想参选警长的玩家请在 10 秒内点击「上警竞选」，或点击「不上警」快速跳过。")

            night_dead_ids = set(self.pending_night_resolution.deaths.keys()) if self.pending_night_resolution else set()
            has_living_human = any(
                s.alive
                and s.can_vote
                and not s.is_ai
                and s.connected
                and (self.config.first_night_dead_can_run_sheriff or s.seat_id not in night_dead_ids)
                for s in self.seats
            )

            async def ai_signup(seat: Seat):
                if not self.config.first_night_dead_can_run_sheriff and seat.seat_id in night_dead_ids:
                    return
                if await self.ai.should_run_for_sheriff(seat):
                    if self.phase == Phase.SHERIFF_SIGNUP and seat.seat_id not in self.sheriff_candidates:
                        self.sheriff_candidates.append(seat.seat_id)
                        await self.emit_event("seat_patched", {"seat_id": seat.seat_id, "patch": {"is_candidate": True}})
                        await self.add_message("system", f"{seat.seat_id}号 {seat.name} 报名竞选警长。")

            signup_tasks = [asyncio.create_task(ai_signup(s)) for s in self.seats if s.is_ai and s.alive]
            self._active_ai_tasks.update(signup_tasks)
            try:
                if has_living_human:
                    await self.clock.wait_for_event(
                        self._sheriff_signup_done,
                        timeout=10,
                        is_human_involved=True,
                        interrupt_event=self._detonate_event,
                    )
                    if self._detonated_wolf is None:
                        await self.clock.sleep(0.45, interrupt_event=self._detonate_event, scale=True, is_human_turn=False)
                else:
                    await self.clock.sleep(10, interrupt_event=self._detonate_event, scale=True, is_human_turn=False)
                if self._detonated_wolf is not None:
                    raise DetonateInterrupt(self._detonated_wolf, in_sheriff_phase=True)
            finally:
                for t in signup_tasks:
                    self._active_ai_tasks.discard(t)
                    if not t.done():
                        t.cancel()

            if not self.sheriff_candidates:
                await self.add_message("system", "无人上警，本局无警长。")
                return

            self.sheriff_candidates.sort()
            cand_str = "、".join(f"{cid}号" for cid in self.sheriff_candidates)
            await self.add_message("system", f"上警名单：{cand_str}，依次开始警上发言。")

            for cid in list(self.sheriff_candidates):
                if cid not in self.sheriff_candidates:
                    continue
                seat = self.get_seat(cid)
                await self._run_speaker_turn(Phase.SHERIFF_SPEECH, seat, 35, "警上竞选发言")

            if len(self.sheriff_candidates) == 1:
                winner_id = self.sheriff_candidates[0]
                await self._assign_sheriff(winner_id)
                await self.add_message("system", f"仅剩 {winner_id}号 参选，自动当选警长！")
                return
            if not self.sheriff_candidates:
                await self.add_message("system", "所有候选人退水，本局无警长。")
                return

            voters = [s.seat_id for s in self.seats if s.alive and s.can_vote and s.seat_id not in self.sheriff_candidates]
            if not voters:
                await self.add_message("system", "全员上警无人可投，本局无警长。")
                return

            await self.add_message("system", "警上发言结束，请警下玩家投票选出警长。")
            votes = await self._collect_actions(
                Phase.SHERIFF_VOTE,
                20,
                voters,
                list(self.sheriff_candidates),
                "sheriff_vote",
                allow_skip=True,
            )
            winner_id, tied = await self._tally_and_announce_votes(votes, weighted=False, title="警长投票结果")

            if winner_id is None and len(tied) >= 2:
                self.current_pk_candidates = list(tied)
                tied_txt = "、".join(f"{tid}号" for tid in tied)
                await self.add_message("system", f"警长投票 {tied_txt} 平票，进入 PK 发言与复投！")
                for tid in tied:
                    ts = self.get_seat(tid)
                    if ts and ts.alive:
                        await self._run_speaker_turn(Phase.SHERIFF_PK_SPEECH, ts, 25, "警长 PK 发言")
                pk_voters = [s.seat_id for s in self.seats if s.alive and s.can_vote and s.seat_id not in tied]
                if pk_voters:
                    pk_votes = await self._collect_actions(
                        Phase.SHERIFF_PK_VOTE,
                        20,
                        pk_voters,
                        list(tied),
                        "sheriff_pk_vote",
                        allow_skip=True,
                    )
                    winner_id, _ = await self._tally_and_announce_votes(pk_votes, weighted=False, title="警长 PK 复投")
                self.current_pk_candidates = []

            if winner_id is not None:
                await self._assign_sheriff(winner_id)
                await self.emit_event("banner", {"title": "警长当选", "subtitle": f"{winner_id}号 {self.get_seat(winner_id).name} 接过警徽", "tone": "sheriff"})
                await self.add_message("system", f"{winner_id}号 {self.get_seat(winner_id).name} 当选本局警长！")
            else:
                await self.add_message("system", "警长投票平票或无人投票，本局无警长。")
        finally:
            await self._clear_sheriff_candidates()

    async def _assign_sheriff(self, seat_id: int):
        for s in self.seats:
            s.sheriff = (s.seat_id == seat_id)
        self.sheriff_id = seat_id
        self._record_timeline("警长当选", f"{seat_id}号 {self.get_seat(seat_id).name} 当选警长", "sheriff")
        await self.emit_event("seat_patched", {"seat_id": seat_id, "patch": {"sheriff": True}})

    async def _tally_and_announce_votes(
        self, votes: Dict[int, Optional[int]], weighted: bool, title: str
    ) -> Tuple[Optional[int], List[int]]:
        tally: Dict[int, float] = {}
        by_target: Dict[int, List[str]] = {}
        abstainers: List[str] = []

        for voter_id, target_id in sorted(votes.items()):
            self.memory.record_vote(self.day, title, voter_id, target_id, [s.seat_id for s in self.seats])
            w = 1.5 if (weighted and voter_id == self.sheriff_id) else 1.0
            label = f"{voter_id}号(1.5)" if w == 1.5 else f"{voter_id}号"
            if target_id is None:
                abstainers.append(label)
            else:
                tally[target_id] = tally.get(target_id, 0.0) + w
                by_target.setdefault(target_id, []).append(label)

        rows = []
        lines = []
        for tid, score in sorted(tally.items(), key=lambda kv: (-kv[1], kv[0])):
            voters_str = "、".join(by_target[tid])
            score_str = f"{score:.1f}" if score % 1 else f"{int(score)}"
            rows.append({"target": tid, "score": score_str, "voters": by_target[tid]})
            lines.append(f"{tid}号（{score_str}票）← {voters_str}")
        if abstainers:
            lines.append(f"弃权：{'、'.join(abstainers)}")
        if not lines:
            lines.append("本轮无人投票。")

        self.vote_history.append({
            "day": self.day,
            "title": title,
            "rows": rows,
            "abstainers": abstainers,
        })
        self.journal.record(self.day, self.phase.value, "vote_tally", visibility="public", data={"title": title, "rows": rows})
        await self.add_message("vote_summary", "\n".join(lines), meta={"title": title, "rows": rows, "abstainers": abstainers})
        await self._emit_public_evidence()

        if not tally:
            return None, []
        max_score = max(tally.values())
        top_targets = sorted(tid for tid, sc in tally.items() if sc == max_score)
        if len(top_targets) == 1:
            return top_targets[0], []
        return None, top_targets


class RoomManager:
    def __init__(self):
        self.rooms: Dict[str, GameRoom] = {}
        self._gc_task: Optional[asyncio.Task] = None

    def _gen_code(self) -> str:
        chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        for _ in range(50):
            code = "".join(random.choices(chars, k=4))
            if code not in self.rooms:
                return code
        return "".join(random.choices(chars, k=6))

    def create_room(
        self,
        host_session_id: str,
        host_name: str,
        preset: str = "6p",
        auto_fill_ai: bool = True,
        spectator: bool = False,
        ai_config: Optional[Dict[str, Any]] = None,
        custom_config: Optional[Dict[str, Any]] = None,
    ) -> GameRoom:
        code = self._gen_code()
        p = PRESETS.get(preset, PRESETS["6p"])
        cfg = RoomConfig(
            preset=preset if preset in PRESETS else ("custom" if preset == "custom" else "6p"),
            player_count=p["player_count"],
            role_counts=dict(p["roles"]),
            witch_self_save_first_night=(False if preset == "12p_masquerade" else True),
        )
        if ai_config:
            cfg.ai = AIConfig(
                enabled=bool(ai_config.get("enabled", False)),
                base_url=str(ai_config.get("base_url") or "https://api.openai.com/v1"),
                api_key=str(ai_config.get("api_key") or ""),
                model=str(ai_config.get("model") or "gpt-4o-mini"),
            )
        room = GameRoom(code, host_session_id, cfg)
        if isinstance(custom_config, dict) and custom_config:
            room.update_config({**custom_config, "auto_fill_ai": False})
        room.join_human(host_session_id, host_name, preferred_seat=1, spectator=spectator)
        if auto_fill_ai:
            room.fill_ai()
        self.rooms[code] = room
        return room

    def get_room(self, code: str) -> Optional[GameRoom]:
        return self.rooms.get((code or "").upper().strip())

    def cleanup_stale_rooms(
        self,
        now: Optional[float] = None,
        lobby_ttl: float = 300.0,
        active_offline_ttl: float = 900.0,
        ended_ttl: float = 1800.0,
    ) -> List[str]:
        ts = now if now is not None else time.time()
        removed: List[str] = []
        for code, room in list(self.rooms.items()):
            has_online = bool(room.connections)
            idle = ts - room.last_activity_ts
            should_remove = False
            if room.phase == Phase.LOBBY and not has_online and idle >= lobby_ttl:
                should_remove = True
            elif room.phase == Phase.GAME_OVER and room.ended_at_ts and (ts - room.ended_at_ts) >= ended_ttl:
                should_remove = True
            elif room.phase not in (Phase.LOBBY, Phase.GAME_OVER) and not has_online and idle >= active_offline_ttl:
                should_remove = True
            if should_remove:
                room._cancel_active_ai_tasks()
                if room.game_task and not room.game_task.done():
                    room.game_task.cancel()
                if room._host_migration_task and not room._host_migration_task.done():
                    room._host_migration_task.cancel()
                self.rooms.pop(code, None)
                removed.append(code)
        return removed

    def start_gc_loop(self, interval: float = 60.0):
        if self._gc_task and not self._gc_task.done():
            return

        async def _gc():
            try:
                while True:
                    await asyncio.sleep(interval)
                    self.cleanup_stale_rooms()
            except asyncio.CancelledError:
                pass

        try:
            self._gc_task = asyncio.get_running_loop().create_task(_gc())
        except RuntimeError:
            pass

    def stop_gc_loop(self):
        if self._gc_task and not self._gc_task.done():
            self._gc_task.cancel()
            self._gc_task = None

    def list_rooms(self) -> List[Dict[str, Any]]:
        result = []
        for code, room in self.rooms.items():
            humans = sum(1 for s in room.seats if s.session_id and not s.is_ai)
            ais = sum(1 for s in room.seats if s.is_ai)
            result.append({
                "code": code,
                "preset": room.config.preset,
                "player_count": room.config.player_count,
                "humans": humans,
                "ais": ais,
                "phase": room.phase.value,
                "day": room.day,
            })
        return result
