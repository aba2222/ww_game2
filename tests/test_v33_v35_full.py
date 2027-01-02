import asyncio
import json
import time
import unittest
from fastapi.testclient import TestClient

import main
from core.benchmark import run_benchmark_suite
from core.engine import GameRoom
from core.models import DeathCause, DeathEvent, Phase, Role


class _FakeWS:
    def __init__(self):
        self.sent = []

    async def send_text(self, text: str):
        self.sent.append(json.loads(text))


class WerewolfV33ToV35Tests(unittest.TestCase):
    def setUp(self):
        main.rooms.rooms.clear()

    def test_sheriff_detonate_does_not_swallow_night_kill_or_poison(self):
        # CI #01 & #02: Frozen NightResolution settles both wolf kill & poison even after Sheriff detonate
        room = main.rooms.create_room("h1", "房主", preset="6p", auto_fill_ai=True)
        room.day = 1
        room.seats[0].role = Role.WOLF
        room.seats[1].role = Role.VILLAGER
        room.seats[2].role = Role.SEER
        room.night_wolf_target = 2
        room.night_witch_poison = 3
        res = room._compute_night_resolution()
        self.assertFalse(res.applied)
        self.assertIn(2, res.deaths)
        self.assertIn(3, res.deaths)
        self.assertIn(DeathCause.WOLF_KILL, res.deaths[2])
        self.assertIn(DeathCause.POISON, res.deaths[3])

        # Simulate Sheriff detonate killing seat 1, then settling frozen resolution
        room.seats[0].alive = False
        asyncio.run(room._settle_night_resolution(announce_testament=False))
        self.assertTrue(res.applied)
        self.assertFalse(room.seats[1].alive)
        self.assertFalse(room.seats[2].alive)
        # Idempotent: calling twice does nothing
        second = asyncio.run(room._settle_night_resolution(announce_testament=False))
        self.assertEqual([], second)

    def test_duplicate_death_dedup_wwk_drag_and_night_kill(self):
        # CI #03: Overlapping causes on same seat resolve exactly once
        room = main.rooms.create_room("h2", "房主", preset="12p_wwk", auto_fill_ai=True)
        room.seats[0].role = Role.VILLAGER
        resolved = asyncio.run(
            room._resolve_death_queue([
                DeathEvent(event_id="e1", seat_id=1, causes={DeathCause.WOLF_KILL}),
                DeathEvent(event_id="e2", seat_id=1, causes={DeathCause.WHITE_WOLF_DRAG}),
            ])
        )
        self.assertEqual({1}, resolved)
        self.assertFalse(room.seats[0].alive)
        self.assertEqual(1, len([e for e in room.journal.entries if e["event_type"] == "death" and e["target_seat"] == 1]))

    def test_hunter_poisoned_and_charm_link_cannot_shoot(self):
        # CI #04: Poisoned / charmed Hunter cannot shoot
        room = main.rooms.create_room("h3", "房主", preset="12p_beauty", auto_fill_ai=True)
        room.seats[0].role = Role.HUNTER
        room.seats[1].role = Role.HUNTER
        called = []

        async def fake_collect(*args, **kwargs):
            called.append(args)
            return {}

        room._collect_actions = fake_collect
        asyncio.run(room._resolve_death_queue([
            DeathEvent(event_id="p1", seat_id=1, causes={DeathCause.POISON}),
            DeathEvent(event_id="c1", seat_id=2, causes={DeathCause.CHARM_LINK}),
        ]))
        self.assertEqual([], called)
        self.assertFalse(room.seats[0].alive)
        self.assertFalse(room.seats[1].alive)

    def test_last_wolf_exile_skips_testament_immediately(self):
        # CI #06: Winner check after death queue skips testament when game is already decided
        room = main.rooms.create_room("h4", "房主", preset="6p", auto_fill_ai=True)
        room.seats[0].role = Role.WOLF
        room.seats[1].role = Role.VILLAGER
        room.seats[2].role = Role.SEER
        for s in room.seats[3:]:
            s.role = Role.VILLAGER
            s.alive = True
        asyncio.run(room._resolve_death_queue([DeathEvent(event_id="ex1", seat_id=1, causes={DeathCause.EXILE})]))
        self.assertEqual("good", room._check_winner())

    def test_stale_phase_id_and_duplicate_action_id_rejected(self):
        # CI #09: Stale phase_id & retried action_id do not pollute state
        room = main.rooms.create_room("h5", "房主", preset="6p", auto_fill_ai=True)
        room.phase = Phase.DAY_VOTE
        room.phase_id = 7
        room.eligible_actors = {1}
        room.valid_targets = [2, 3]
        room.submitted_actions = {}

        # Stale phase_id ignored
        asyncio.run(room.handle_client_message("h5", {"type": "action", "phase_id": 6, "action_id": "a1", "target": 2}))
        self.assertNotIn(1, room.submitted_actions)

        # Valid packet accepted
        asyncio.run(room.handle_client_message("h5", {"type": "action", "phase_id": 7, "action_id": "a2", "target": 2}))
        self.assertEqual(2, room.submitted_actions[1])

        # Duplicate action_id ignored even if submitted_actions cleared
        room.submitted_actions.clear()
        asyncio.run(room.handle_client_message("h5", {"type": "action", "phase_id": 7, "action_id": "a2", "target": 3}))
        self.assertNotIn(1, room.submitted_actions)

    def test_detonate_cancels_active_ai_tasks(self):
        # CI #10: Active AI speech task is cancelled immediately on detonate
        async def run():
            room = main.rooms.create_room("h6", "房主", preset="6p", auto_fill_ai=True)
            room.phase = Phase.DAY_SPEECH
            room.phase_id = 3
            room.seats[0].role = Role.WOLF
            room.seats[0].alive = True

            cancelled = False

            async def slow_ai():
                nonlocal cancelled
                try:
                    await asyncio.sleep(10)
                except asyncio.CancelledError:
                    cancelled = True
                    raise

            task = asyncio.create_task(slow_ai())
            room._active_ai_tasks.add(task)
            await asyncio.sleep(0)
            await room.handle_client_message("h6", {"type": "detonate", "phase_id": 3})
            await asyncio.sleep(0.05)
            self.assertTrue(cancelled or task.cancelled())
            self.assertEqual(1, room._detonated_wolf)

        asyncio.run(run())

    def test_night_masking_vote_progress_and_per_client_seq_isolation(self):
        # CI #11 & #12: Two games with different alive gods produce identical public night trace for villager
        async def capture_villager_trace(alive_guard: bool):
            room = main.rooms.create_room("v1", "村民", preset="6p", auto_fill_ai=True)
            room.config.competitive_night_mask = True
            room.day = 1
            room.seats[0].role = Role.VILLAGER
            room.seats[1].role = Role.GUARD
            room.seats[1].alive = alive_guard
            room.seats[2].role = Role.WITCH
            room.seats[3].role = Role.SEER
            room.seats[4].role = Role.WOLF
            room.seats[5].role = Role.WOLF_KING

            ws = _FakeWS()
            room.connections["v1"] = ws
            room.night_duration = 60
            room.night_deadline = time.time() + 60

            room.phase = Phase.NIGHT_GUARD
            room.phase_id = 1
            await room._emit_phase_changed(Phase.NIGHT_GUARD, 20)
            await room._emit_vote_progress(1, 1)

            room.phase = Phase.NIGHT_SEER
            room.phase_id = 2
            await room._emit_phase_changed(Phase.NIGHT_SEER, 20)
            await room._emit_vote_progress(1, 1)

            snap = room.build_state_for("v1")
            # Ensure snapshot masks hidden roles and exact night subphase
            self.assertEqual("night_action", snap["phase"])
            self.assertEqual({"completed": 0, "total": 0}, snap["vote_progress"])
            self.assertIsNone(snap["seats"][4]["role"])
            return [(m["seq"], m["event"]["type"], m["event"].get("phase")) for m in ws.sent]

        trace_alive = asyncio.run(capture_villager_trace(True))
        trace_dead = asyncio.run(capture_villager_trace(False))
        self.assertEqual(trace_alive, trace_dead)
        # Villager receives exactly ONE masked phase_changed event and ZERO night vote_progress events
        self.assertEqual([(1, "phase_changed", "night_action")], trace_alive)

    def test_new_roles_wolf_beauty_dreamcatcher_gravekeeper(self):
        # Wolf Beauty cannot detonate, and charmed player dies with her (no Hunter gun)
        room = main.rooms.create_room("wb1", "狼美人", preset="12p_beauty", auto_fill_ai=True)
        room.phase = Phase.DAY_SPEECH
        room.seats[0].role = Role.WOLF_BEAUTY
        room.seats[1].role = Role.HUNTER
        room.night_charm_target = 2

        perms, _ = room._compute_permissions_for(room.seats[0])
        self.assertFalse(perms["can_detonate"])
        asyncio.run(room.handle_client_message("wb1", {"type": "detonate"}))
        self.assertTrue(room.seats[0].alive)

        gun_called = False

        async def fake_collect(*args, **kwargs):
            nonlocal gun_called
            gun_called = True
            return {}

        room._collect_actions = fake_collect
        asyncio.run(room._resolve_death_queue([DeathEvent(event_id="wb_ex", seat_id=1, causes={DeathCause.EXILE})]))
        self.assertFalse(room.seats[0].alive)
        self.assertFalse(room.seats[1].alive)
        self.assertFalse(gun_called)

        # Dreamcatcher protects against wolf kill & kills on 2-night consecutive dream
        dc_room = main.rooms.create_room("dc1", "摄梦", preset="12p_dream", auto_fill_ai=True)
        dc_room.day = 1
        dc_room.seats[0].role = Role.DREAMCATCHER
        dc_room.seats[1].role = Role.VILLAGER
        dc_room.night_dream_target = 2
        dc_room.night_wolf_target = 2
        res1 = dc_room._compute_night_resolution()
        self.assertEqual({}, res1.deaths)  # Immune!

        dc_room.day = 2
        dc_room.night_dream_target = 2
        dc_room.night_wolf_target = None
        res2 = dc_room._compute_night_resolution()
        self.assertIn(DeathCause.DREAM_OVERDOSE, res2.deaths[2])

    def test_host_migration_clock_and_room_ttl_cleanup(self):
        async def run():
            room = main.rooms.create_room("host_a", "A", preset="6p", auto_fill_ai=True)
            room.join_human("guest_b", "B")
            room.connections["host_a"] = _FakeWS()
            room.connections["guest_b"] = _FakeWS()
            room.host_grace_seconds = 0.05

            # Disconnect host -> auto migrates to guest_b
            room.connections.pop("host_a")
            await room.handle_disconnect("host_a")
            await asyncio.sleep(0.12)
            self.assertEqual("guest_b", room.host_session_id)

            # Room TTL cleanup removes idle lobby room
            room.connections.clear()
            room.last_activity_ts = time.time() - 400
            removed = main.rooms.cleanup_stale_rooms(lobby_ttl=300)
            self.assertIn(room.code, removed)
            self.assertIsNone(main.rooms.get_room(room.code))

        asyncio.run(run())

    def test_quote_seat_model_replay_export_and_benchmark(self):
        with TestClient(main.app) as client:
            created = client.post("/api/rooms", json={"session_id": "h9", "name": "房主", "preset": "12p_beauty"})
            code = created.json()["code"]
            room = main.rooms.get_room(code)

            # Per-seat AI model binding strips api_key from public config
            bound = client.post(
                f"/api/rooms/{code}/seats/2/ai-model",
                json={"session_id": "h9", "enabled": True, "base_url": "https://api.deepseek.com/v1", "model": "deepseek-reasoner", "api_key": "sk-secret-test"},
            )
            self.assertEqual(200, bound.status_code)
            state_json = bound.json()
            self.assertNotIn("sk-secret-test", json.dumps(state_json))
            self.assertTrue(state_json["ai"]["has_api_key"])
            self.assertNotIn("sk-secret-test", json.dumps(room.config.to_dict()))

            # Full replay forbidden during lobby/in-progress for non-god player
            r_forbidden = client.get(f"/api/rooms/{code}/replay?scope=full&format=json&session_id=h9")
            self.assertEqual(403, r_forbidden.status_code)

            # Quote message works
            orig = asyncio.run(room.add_message("chat", "我昨晚验了2号是金水", seat_id=2, sender_name="千早澄", channel="public"))
            asyncio.run(room.handle_client_message("h9", {"type": "chat", "text": "你昨天不是这么说的", "quote_msg_id": orig["id"]}))
            self.assertEqual(orig["id"], room.messages[-1]["meta"]["quote"]["msg_id"])

            # After game over, full Markdown & JSON replay allowed
            room.phase = Phase.GAME_OVER
            room.winner = "good"
            room.win_reason = "测试结束"
            r_md = client.get(f"/api/rooms/{code}/replay?scope=full&format=markdown&session_id=h9")
            self.assertEqual(200, r_md.status_code)
            self.assertIn("月蚀议会", r_md.text)
            self.assertNotIn("sk-secret-test", r_md.text)

            # AI Benchmark Suite runs and passes all 7 scenarios
            bench = client.post("/api/benchmark/run", json={})
            self.assertEqual(200, bench.status_code)
            bdata = bench.json()
            self.assertTrue(bdata["passed"], f"Benchmark failed: {bdata}")
            self.assertEqual(7, bdata["passed_count"])
            self.assertEqual(0, bdata["metrics"]["hidden_leak_count"])

    def test_v351_codex_review_edge_cases(self):
        # 1. Same-batch Wolf Beauty + Hunter: Hunter must NOT shoot regardless of queue order
        room = main.rooms.create_room("cx1", "房主", preset="12p_beauty", auto_fill_ai=True)
        room.seats[0].role = Role.HUNTER
        room.seats[1].role = Role.WOLF_BEAUTY
        room.night_charm_target = 1
        gun_calls = []

        async def fake_collect(*args, **kwargs):
            gun_calls.append(args)
            return {}

        room._collect_actions = fake_collect
        asyncio.run(room._resolve_death_queue([
            DeathEvent(event_id="h_wk", seat_id=1, causes={DeathCause.WOLF_KILL}),
            DeathEvent(event_id="wb_p", seat_id=2, causes={DeathCause.POISON}),
        ]))
        self.assertEqual([], gun_calls)
        self.assertFalse(room.seats[0].alive)
        self.assertFalse(room.seats[1].alive)

        # 2. Wolf chat quote must NOT leak into public DAY_SPEECH channel
        qroom = main.rooms.create_room("cx2", "狼人", preset="6p", auto_fill_ai=True)
        qroom.seats[0].role = Role.WOLF
        wolf_msg = asyncio.run(qroom.add_message("chat", "今晚刀3号预言家", seat_id=1, sender_name="狼人", channel="wolf"))
        qroom.phase = Phase.DAY_SPEECH
        qroom.current_speaker = 1
        asyncio.run(qroom.handle_client_message("cx2", {"type": "chat", "text": "我觉得3号有点奇怪", "quote_msg_id": wolf_msg["id"]}))
        self.assertNotIn("quote", qroom.messages[-1]["meta"])

        # 3. Hypothetical speech must NOT pollute AI stance ledger / public claims
        qroom.memory.clear()
        qroom.memory.ingest_public_speech(99, 1, 2, "如果我是预言家，我昨晚就会验 @3号 是查杀。")
        self.assertEqual([], qroom.memory.public_claims)
        self.assertIsNone(qroom.memory.stances.get(2, {}).get("public_role_claim"))

        # 4. Dreamcatcher skipped night must NOT trigger overdose on Day 3
        dc = main.rooms.create_room("cx3", "摄梦", preset="12p_dream", auto_fill_ai=True)
        dc.seats[0].role = Role.DREAMCATCHER
        dc.seats[1].role = Role.VILLAGER
        dc.day = 1
        dc.night_dream_target = 2
        dc._compute_night_resolution()
        dc.day = 2
        dc.night_dream_target = None
        dc._compute_night_resolution()
        dc.day = 3
        dc.night_dream_target = 2
        res3 = dc._compute_night_resolution()
        self.assertEqual({}, res3.deaths)


if __name__ == "__main__":
    unittest.main()
