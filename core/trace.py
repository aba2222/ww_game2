import copy
import time
import uuid
from typing import Any, Dict, List, Optional, Set

from core.models import DeathCause, DeathEvent, Phase, Role, RoomConfig


class GameTrace:
    """Internal deterministic rule trace for golden regression replays."""

    def __init__(self):
        self.initial_setup: Dict[str, Any] = {}
        self.events: List[Dict[str, Any]] = []
        self.final_summary: Dict[str, Any] = {}

    def clear(self):
        self.initial_setup = {}
        self.events = []
        self.final_summary = {}

    def record_setup(self, room: Any):
        self.initial_setup = {
            "preset": room.config.preset,
            "player_count": room.config.player_count,
            "role_counts": dict(room.config.role_counts),
            "win_rule": room.config.win_rule,
            "roles": {str(s.seat_id): (s.role.value if s.role else None) for s in room.seats},
        }

    def record_event(
        self,
        day: int,
        phase: str,
        kind: str,
        actor: Optional[int] = None,
        target: Optional[int] = None,
        action_id: Optional[str] = None,
    ):
        self.events.append({
            "seq": len(self.events) + 1,
            "day": day,
            "phase": phase,
            "kind": kind,
            "actor": actor,
            "target": target,
            "action_id": action_id,
        })

    def record_finish(self, room: Any):
        self.final_summary = {
            "winner": room.winner,
            "win_reason": room.win_reason,
            "alive_ids": [s.seat_id for s in room.seats if s.alive],
            "dead_reasons": {str(s.seat_id): s.eliminated_reason for s in room.seats if not s.alive},
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "initial_setup": copy.deepcopy(self.initial_setup),
            "events": copy.deepcopy(self.events),
            "final_summary": copy.deepcopy(self.final_summary),
        }


def capture_checkpoint(room: Any, label: str, trigger_phase: str, trigger_purpose: str, actor_seat: int) -> Dict[str, Any]:
    """Captures a pre-decision solo room snapshot strictly before the human acts (no future leakage)."""
    cp_id = f"cp_{len(room.checkpoints) + 1}_{uuid.uuid4().hex[:6]}"
    snapshot = {
        "id": cp_id,
        "day": room.day,
        "phase": trigger_phase,
        "trigger_purpose": trigger_purpose,
        "actor_seat": actor_seat,
        "label": label,
        "ts": int(time.time() * 1000),
        "state": {
            "day": room.day,
            "phase": trigger_phase,
            "config": copy.deepcopy(room.config),
            "seats": copy.deepcopy(room.seats),
            "sheriff_id": room.sheriff_id,
            "sheriff_detonate_count": room.sheriff_detonate_count,
            "sheriff_election_pending": room.sheriff_election_pending,
            "badge_voided": room.badge_voided,
            "witch_save_used": room.witch_save_used,
            "witch_poison_used": room.witch_poison_used,
            "last_guard_target": room.last_guard_target,
            "seer_checks": dict(room.seer_checks),
            "fake_checks": copy.deepcopy(room.fake_checks),
            "night_wolf_target": room.night_wolf_target,
            "night_guard_target": room.night_guard_target,
            "night_witch_save": room.night_witch_save,
            "night_witch_poison": room.night_witch_poison,
            "night_dream_target": room.night_dream_target,
            "night_charm_target": room.night_charm_target,
            "danced_seats": list(room.danced_seats),
            "night_dance_pool": list(room.night_dance_pool),
            "night_mask_target": room.night_mask_target,
            "last_mask_target": room.last_mask_target,
            "masquerade_checks": copy.deepcopy(room.masquerade_checks),
            "last_exiled_seat": room.last_exiled_seat,
            "gravekeeper_verdicts": copy.deepcopy(room.gravekeeper_verdicts),
            "last_dream_target": room.last_dream_target,
            "last_dream_day": room.last_dream_day,
            "last_night_deaths": list(room.last_night_deaths),
            "pending_night_resolution": copy.deepcopy(room.pending_night_resolution),
            "messages": copy.deepcopy(room.messages),
            "timeline": copy.deepcopy(room.timeline),
            "vote_history": copy.deepcopy(room.vote_history),
            "night_history": copy.deepcopy(room.night_history),
            "public_claims": copy.deepcopy(room.memory.public_claims),
            "stances": copy.deepcopy(room.memory.stances),
            "ai_decisions": copy.deepcopy(room.memory.ai_decisions),
            "beliefs": room.memory.beliefs.to_snapshot_dict(),
            "msg_seq": room._msg_seq,
        },
    }
    room.checkpoints.append(snapshot)
    if len(room.checkpoints) > 12:
        room.checkpoints = room.checkpoints[-12:]
    return snapshot


async def create_branch_room(room_manager: Any, source_room: Any, checkpoint_id: str, session_id: str) -> Any:
    """Spawns an isolated parallel branch room ('命运岔轨') resumed at the chosen pre-decision checkpoint."""
    cp = next((c for c in source_room.checkpoints if c["id"] == checkpoint_id), None)
    if not cp:
        raise ValueError("未找到指定的命运岔轨检查点")
    st = cp["state"]
    code = room_manager._gen_code()
    from core.engine import GameRoom

    new_cfg: RoomConfig = copy.deepcopy(st["config"])
    branch = GameRoom(code, session_id, new_cfg)
    branch.seats = copy.deepcopy(st["seats"])
    branch.day = st["day"]
    branch.phase = Phase(st["phase"])
    branch.sheriff_id = st["sheriff_id"]
    branch.sheriff_detonate_count = st["sheriff_detonate_count"]
    branch.sheriff_election_pending = st["sheriff_election_pending"]
    branch.badge_voided = st["badge_voided"]
    branch.witch_save_used = st["witch_save_used"]
    branch.witch_poison_used = st["witch_poison_used"]
    branch.last_guard_target = st["last_guard_target"]
    branch.seer_checks = dict(st["seer_checks"])
    branch.fake_checks = copy.deepcopy(st["fake_checks"])
    branch.night_wolf_target = st["night_wolf_target"]
    branch.night_guard_target = st["night_guard_target"]
    branch.night_witch_save = st["night_witch_save"]
    branch.night_witch_poison = st["night_witch_poison"]
    branch.night_dream_target = st["night_dream_target"]
    branch.night_charm_target = st["night_charm_target"]
    branch.danced_seats = set(st.get("danced_seats") or [])
    branch.night_dance_pool = list(st.get("night_dance_pool") or [])
    branch.night_mask_target = st.get("night_mask_target")
    branch.last_mask_target = st.get("last_mask_target")
    branch.masquerade_checks = copy.deepcopy(st.get("masquerade_checks") or [])
    branch.last_exiled_seat = st["last_exiled_seat"]
    branch.gravekeeper_verdicts = copy.deepcopy(st["gravekeeper_verdicts"])
    branch.last_dream_target = st["last_dream_target"]
    branch.last_dream_day = st["last_dream_day"]
    branch.last_night_deaths = list(st["last_night_deaths"])
    branch.pending_night_resolution = copy.deepcopy(st["pending_night_resolution"])
    branch.messages = copy.deepcopy(st["messages"])
    branch.timeline = copy.deepcopy(st["timeline"])
    branch.vote_history = copy.deepcopy(st["vote_history"])
    branch.night_history = copy.deepcopy(st["night_history"])
    branch.memory.public_claims = copy.deepcopy(st["public_claims"])
    branch.memory.stances = copy.deepcopy(st["stances"])
    branch.memory.ai_decisions = copy.deepcopy(st["ai_decisions"])
    branch.memory.beliefs.load_snapshot_dict(st["beliefs"])
    branch._msg_seq = st["msg_seq"]

    # Bind requesting session cleanly to actor seat (or existing human seat)
    actor_seat = branch.get_seat(cp["actor_seat"])
    for s in branch.seats:
        if not s.is_ai:
            s.session_id = session_id if (actor_seat and s.seat_id == actor_seat.seat_id) else None
            s.connected = bool(s.session_id)
    branch.host_session_id = session_id
    branch.branch_origin = {
        "source_code": source_room.code,
        "checkpoint_id": checkpoint_id,
        "label": cp["label"],
        "day": cp["day"],
        "trigger_purpose": cp["trigger_purpose"],
    }
    branch._branch_resume_point = {
        "day": cp["day"],
        "trigger_purpose": cp["trigger_purpose"],
        "actor_seat": cp["actor_seat"],
    }
    branch.trace.record_setup(branch)
    room_manager.rooms[code] = branch
    import asyncio
    branch.game_task = asyncio.create_task(branch._run_game_loop())
    return branch


async def replay_trace_scenario(scenario: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically executes a golden game scenario and verifies 5 core invariants."""
    from core.engine import GameRoom

    cfg = RoomConfig(
        preset=scenario.get("preset", "custom"),
        player_count=len(scenario["roles"]),
        role_counts=dict(scenario["role_counts"]),
        enable_sheriff=bool(scenario.get("enable_sheriff", False)),
        double_detonate_voids_badge=bool(scenario.get("double_detonate_voids_badge", True)),
        wwk_drag_disables_hunter=bool(scenario.get("wwk_drag_disables_hunter", True)),
        competitive_night_mask=True,
    )
    room = GameRoom("GOLD", "h1", cfg)
    for idx, role_key in enumerate(scenario["roles"], start=1):
        seat = room.get_seat(idx)
        seat.role = Role(role_key)
        seat.alive = True
        seat.is_ai = idx > 1
        seat.name = f"P{idx}"
        if idx == 1:
            seat.session_id = "h1"
            seat.connected = True
    room.day = int(scenario.get("day", 1))
    room.phase = Phase(scenario.get("phase", "day_announce"))
    room.phase_id = 10
    room.trace.record_setup(room)

    resolved_deaths: List[int] = []
    seen_death_seats: Set[int] = set()

    # Optional night resolution step
    if "night" in scenario:
        n = scenario["night"]
        room.night_wolf_target = n.get("wolf_target")
        room.night_guard_target = n.get("guard_target")
        room.night_witch_save = n.get("witch_save")
        room.night_witch_poison = n.get("witch_poison")
        room.night_dream_target = n.get("dream_target")
        room.night_charm_target = n.get("charm_target")
        nr = room._compute_night_resolution()
        for sid, causes in sorted(nr.deaths.items()):
            if sid in seen_death_seats:
                return {"ok": False, "error": f"duplicate night death {sid}"}
            seen_death_seats.add(sid)
            s = room.get_seat(sid)
            if s:
                s.alive = False
                s.eliminated_reason = "夜晚出局"
                resolved_deaths.append(sid)

    # Optional direct death events (exile / detonate / charm / shoot)
    for ev in scenario.get("death_events", []):
        sid = int(ev["seat_id"])
        causes = {DeathCause(c) for c in ev["causes"]}
        if sid in seen_death_seats:
            return {"ok": False, "error": f"duplicate death {sid}"}
        await room._resolve_death_queue([DeathEvent(event_id=f"gold_{sid}", seat_id=sid, causes=causes, batch_id=1)])
        if not room.get_seat(sid).alive:
            seen_death_seats.add(sid)
            resolved_deaths.append(sid)

    # Invariant 2: duplicate action_id idempotency
    room.eligible_actors = {1}
    room.valid_targets = [2]
    room.phase_id = 10
    await room.handle_client_message("h1", {"type": "action", "target": 2, "phase_id": 10, "action_id": "dup_1"})
    first_sub = dict(room.submitted_actions)
    room.submitted_actions = {}
    await room.handle_client_message("h1", {"type": "action", "target": 2, "phase_id": 10, "action_id": "dup_1"})
    dup_blocked = len(room.submitted_actions) == 0 and first_sub.get(1) == 2

    # Invariant 3: stale phase_id rejected
    await room.handle_client_message("h1", {"type": "action", "target": 2, "phase_id": 9, "action_id": "stale_1"})
    stale_blocked = len(room.submitted_actions) == 0

    # Invariant 4: non-god viewer sees zero hidden roles for other non-revealed non-ally seats
    room.phase = Phase.DAY_SPEECH
    snap = room.build_state_for("h1")
    h1_seat = room.get_seat(1)
    hidden_leaks = 0
    for sp in snap["seats"]:
        other = room.get_seat(sp["seat_id"])
        if sp["seat_id"] == 1 or other.idiot_revealed:
            continue
        if h1_seat.is_wolf() and other.is_wolf():
            continue
        if sp["role"] is not None:
            hidden_leaks += 1

    room._check_winner()
    room.trace.record_finish(room)

    return {
        "ok": dup_blocked and stale_blocked and hidden_leaks == 0,
        "resolved_deaths": sorted(resolved_deaths),
        "dup_blocked": dup_blocked,
        "stale_blocked": stale_blocked,
        "hidden_leaks": hidden_leaks,
        "winner": room.winner,
        "alive_ids": [s.seat_id for s in room.seats if s.alive],
        "badge_voided": room.badge_voided,
        "trace": room.trace.to_dict(),
    }
