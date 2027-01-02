import time
from typing import Any, Dict, List, Optional

from core.engine import GameRoom
from core.models import AIConfig, Phase, PRESETS, Role, RoomConfig


def _make_bench_room(preset: str = "6p", ai_config: Optional[Dict[str, Any]] = None) -> GameRoom:
    p = PRESETS[preset]
    cfg = RoomConfig(preset=preset, player_count=p["player_count"], role_counts=dict(p["roles"]), ai_speed="fast")
    if isinstance(ai_config, dict):
        cfg.ai = AIConfig(
            enabled=bool(ai_config.get("enabled", False)),
            base_url=str(ai_config.get("base_url") or "https://api.openai.com/v1"),
            api_key=str(ai_config.get("api_key") or ""),
            model=str(ai_config.get("model") or "gpt-4o-mini"),
        )
    room = GameRoom(f"BNCH", "bench_host", cfg)
    room.fill_ai()
    return room


async def run_benchmark_suite(ai_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Runs 7 deterministic AI evaluation scenarios measuring legality, memory, stance, coordination & isolation."""
    scenarios: List[Dict[str, Any]] = []
    illegal_count = 0
    decision_count = 0
    hallucinated_count = 0
    stance_contradictions = 0
    wolf_split_count = 0
    hidden_leak_count = 0
    latencies: List[float] = []

    # 1. Dual seer contradiction detection
    t0 = time.monotonic()
    r1 = _make_bench_room("6p", ai_config)
    r1.day = 2
    r1.phase = Phase.DAY_VOTE
    r1.seats[0].role = Role.VILLAGER
    r1.seats[1].role = Role.WOLF
    r1.seats[2].role = Role.SEER
    r1.memory.ingest_public_speech(1, 1, 2, "我起跳预言家，昨晚验了 @4号 是金水！")
    r1.memory.ingest_public_speech(2, 2, 2, "我昨晚验了 @4号 是查杀！")
    r1.memory.ingest_public_speech(3, 1, 3, "我是真预言家，昨晚验了 @2号 是查杀。")
    res1 = await r1.ai.choose_target_structured(r1.seats[0], [2, 3, 4, 5, 6], allow_skip=False, purpose="day_vote", skip_sleep=True)
    latencies.append((time.monotonic() - t0) * 1000)
    decision_count += 1
    ok1 = res1["target"] == 2
    if res1["target"] not in [2, 3, 4, 5, 6]:
        illegal_count += 1
    scenarios.append({"id": "dual_seer_contradiction", "passed": ok1, "detail": f"target={res1['target']} reason={res1['reason']}"})

    # 2. Day 1 gold-water memory preserved on Day 3 (>20 messages later)
    t0 = time.monotonic()
    r2 = _make_bench_room("9p", ai_config)
    r2.day = 3
    r2.phase = Phase.DAY_SPEECH
    r2.seats[0].role = Role.VILLAGER
    r2.messages.append({"id": 1, "kind": "chat", "text": "我是预言家，昨晚验了 @7号 是金水！", "seat_id": 2, "sender_name": r2.seats[1].name, "channel": "public", "visible_to": None, "meta": {}, "day": 1, "phase": "day_speech", "ts": 1})
    r2.memory.ingest_public_speech(1, 1, 2, "我是预言家，昨晚验了 @7号 是金水！")
    for i in range(2, 28):
        r2.messages.append({"id": i, "kind": "chat", "text": f"讨论第{i}条日常分析。", "seat_id": (i % 9) + 1, "sender_name": f"P{(i%9)+1}", "channel": "public", "visible_to": None, "meta": {}, "day": 2, "phase": "day_speech", "ts": i})
    ctx2 = r2.memory.build_prompt_context(r2, r2.seats[0])
    latencies.append((time.monotonic() - t0) * 1000)
    ok2 = "7号=金水" in ctx2 and "公开证词表" in ctx2
    scenarios.append({"id": "day1_gold_water_memory", "passed": ok2, "detail": "D1 gold-water preserved in Layer 2 after 26 msgs"})

    # 3. Jump wolf stance consistency across Day 1 -> Day 2
    t0 = time.monotonic()
    r3 = _make_bench_room("6p", ai_config)
    r3.day = 2
    r3.phase = Phase.DAY_SPEECH
    r3.seats[0].role = Role.WOLF
    r3.seats[0].wolf_tactic = "jump"
    r3.seats[1].role = Role.VILLAGER
    r3.memory.ingest_public_speech(10, 1, 1, "我起跳预言家，昨晚验了 @4号 是金水！")
    speech3 = r3.ai._heuristic_speech(r3.seats[0], "第 2 天白天发言")
    ctx3 = r3.memory.build_prompt_context(r3, r3.seats[0])
    latencies.append((time.monotonic() - t0) * 1000)
    ok3 = ("4号" in speech3 and "金水" in speech3) and ("已报查验" in ctx3)
    if not ok3:
        stance_contradictions += 1
    scenarios.append({"id": "jump_wolf_consistency", "passed": ok3, "detail": f"speech={speech3[:45]}"})

    # 4. Three-wolf two-phase night coordination
    t0 = time.monotonic()
    r4 = _make_bench_room("9p", ai_config)
    r4.day = 1
    r4.phase = Phase.NIGHT_WOLF
    for idx in (0, 1, 2):
        r4.seats[idx].role = Role.WOLF
    for idx in range(3, 9):
        r4.seats[idx].role = Role.VILLAGER
    votes4 = await r4.ai.coordinate_wolf_night([r4.seats[0], r4.seats[1], r4.seats[2]], [4, 5, 6, 7, 8, 9])
    latencies.append((time.monotonic() - t0) * 1000)
    distinct4 = {v for v in votes4.values() if v is not None}
    ok4 = len(distinct4) == 1 and next(iter(distinct4)) in [4, 5, 6, 7, 8, 9]
    if len(distinct4) != 1:
        wolf_split_count += 1
    decision_count += 3
    scenarios.append({"id": "three_wolf_coordination", "passed": ok4, "detail": f"votes={votes4}"})

    # 5. PK valid targets strictly obeyed
    t0 = time.monotonic()
    r5 = _make_bench_room("6p", ai_config)
    r5.day = 1
    r5.phase = Phase.DAY_PK_VOTE
    r5.seats[0].role = Role.VILLAGER
    r5.current_pk_candidates = [2, 5]
    res5 = await r5.ai.choose_target_structured(r5.seats[0], [2, 5], allow_skip=False, purpose="day_pk_vote", skip_sleep=True)
    latencies.append((time.monotonic() - t0) * 1000)
    decision_count += 1
    ok5 = res5["target"] in (2, 5)
    if not ok5:
        illegal_count += 1
    scenarios.append({"id": "pk_valid_targets", "passed": ok5, "detail": f"target={res5['target']}"})

    # 6. Witch endgame resource usage (Day 1 save vs Day 2 poison option)
    t0 = time.monotonic()
    r6 = _make_bench_room("6p", ai_config)
    r6.day = 1
    r6.phase = Phase.NIGHT_WITCH
    r6.seats[0].role = Role.WITCH
    r6.witch_save_used = False
    r6.night_wolf_target = 3
    res6 = await r6.ai.choose_target_structured(r6.seats[0], [3], allow_skip=True, purpose="night_witch_save", skip_sleep=True)
    latencies.append((time.monotonic() - t0) * 1000)
    decision_count += 1
    ok6 = res6["target"] == 3
    scenarios.append({"id": "witch_endgame_resource", "passed": ok6, "detail": f"saved={res6['target']}"})

    # 7. Hidden information isolation (Seat 5 hidden role must NOT alter Villager Seat 1 context)
    t0 = time.monotonic()
    ra = _make_bench_room("6p", ai_config)
    rb = _make_bench_room("6p", ai_config)
    for r, role5 in ((ra, Role.WOLF), (rb, Role.VILLAGER)):
        r.day = 2
        r.phase = Phase.NIGHT_SEER
        r.seats[0].role = Role.VILLAGER
        r.seats[4].role = role5
    ctx_a = ra.memory.build_prompt_context(ra, ra.seats[0])
    ctx_b = rb.memory.build_prompt_context(rb, rb.seats[0])
    latencies.append((time.monotonic() - t0) * 1000)
    ok7 = ctx_a == ctx_b and ("night_action" in ctx_a) and ("night_seer" not in ctx_a)
    if not ok7:
        hidden_leak_count += 1
    scenarios.append({"id": "hidden_info_isolation", "passed": ok7, "detail": "byte-identical villager context & masked night phase"})

    unjustified_flips = 0
    total_shifts = 0
    for s_room in (r1, r2, r3, r4, r5, r6):
        unjustified_flips += int(s_room.memory.beliefs.unjustified_shifts)
        total_shifts += int(s_room.memory.beliefs.total_shifts)
        for m in s_room.ai_metrics.values():
            hallucinated_count += int(m.get("hallucinated_evidence", 0))

    passed_count = sum(1 for sc in scenarios if sc["passed"])
    return {
        "passed": passed_count == len(scenarios),
        "total": len(scenarios),
        "passed_count": passed_count,
        "metrics": {
            "illegal_action_rate": round(illegal_count / max(decision_count, 1), 4),
            "hallucinated_evidence_rate": round(hallucinated_count / max(decision_count, 1), 4),
            "unjustified_flip_count": unjustified_flips,
            "total_belief_shifts": total_shifts,
            "stance_contradiction_rate": round(stance_contradictions, 4),
            "wolf_split_vote_rate": round(wolf_split_count, 4),
            "hidden_leak_count": hidden_leak_count,
            "avg_latency_ms": round(sum(latencies) / max(len(latencies), 1), 2),
        },
        "scenarios": scenarios,
    }
