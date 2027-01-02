import unittest

from fastapi.testclient import TestClient

from core.benchmark import run_benchmark_suite
from core.engine import GameRoom, RoomManager
from core.journal import build_match_highlights
from core.models import AI_DIFFICULTY_PROFILES, Phase, PRESETS, Role, RoomConfig
from core.trace import capture_checkpoint, create_branch_room, replay_trace_scenario
from main import app


class V4GoldenAndFeaturesTests(unittest.IsolatedAsyncioTestCase):
    async def test_golden_game_guard_witch_conflict(self):
        res = await replay_trace_scenario({
            "roles": ["villager", "wolf", "witch", "guard", "seer", "villager"],
            "role_counts": {"wolf": 1, "witch": 1, "guard": 1, "seer": 1, "villager": 2},
            "night": {"wolf_target": 1, "guard_target": 1, "witch_save": 1},
        })
        self.assertTrue(res["ok"])
        self.assertEqual(res["resolved_deaths"], [1])
        self.assertEqual(res["hidden_leaks"], 0)
        self.assertTrue(res["dup_blocked"])
        self.assertTrue(res["stale_blocked"])

    async def test_golden_game_double_detonate_and_charm_merge(self):
        res = await replay_trace_scenario({
            "roles": ["villager", "wolf_beauty", "hunter", "seer", "witch", "villager"],
            "role_counts": {"wolf_beauty": 1, "hunter": 1, "seer": 1, "witch": 1, "villager": 2},
            "night": {"charm_target": 3},
            "death_events": [{"seat_id": 2, "causes": ["exile"]}],
        })
        self.assertTrue(res["ok"])
        self.assertIn(2, res["resolved_deaths"])
        self.assertEqual(res["winner"], "good")
        self.assertEqual(res["hidden_leaks"], 0)

    async def test_golden_game_wolf_king_and_wwk_invariants(self):
        res = await replay_trace_scenario({
            "roles": ["villager", "white_wolf_king", "wolf", "seer", "witch", "guard"],
            "role_counts": {"white_wolf_king": 1, "wolf": 1, "seer": 1, "witch": 1, "guard": 1, "villager": 1},
            "death_events": [{"seat_id": 2, "causes": ["detonate"]}],
        })
        self.assertTrue(res["ok"])
        self.assertEqual(res["resolved_deaths"], [2])
        self.assertTrue(res["dup_blocked"])
        self.assertTrue(res["stale_blocked"])

    async def test_golden_game_dream_overdose(self):
        res = await replay_trace_scenario({
            "roles": ["dreamcatcher", "wolf", "villager", "seer", "witch", "guard"],
            "role_counts": {"dreamcatcher": 1, "wolf": 1, "seer": 1, "witch": 1, "guard": 1, "villager": 1},
            "night": {"wolf_target": 3, "dream_target": 3},
        })
        self.assertTrue(res["ok"])
        self.assertEqual(res["resolved_deaths"], [])

    async def test_lobby_character_swap_and_uniqueness(self):
        client = TestClient(app)
        created = client.post("/api/rooms", json={"session_id": "host_c", "name": "Host", "preset": "6p"})
        self.assertEqual(created.status_code, 200)
        code = created.json()["code"]
        seats = created.json()["state"]["seats"]
        self.assertEqual(seats[0]["character_id"], "rin")
        self.assertEqual(seats[1]["character_id"], "sumi")

        sw = client.post(
            f"/api/rooms/{code}/seats/1/character",
            json={"session_id": "host_c", "character_id": "sumi"},
        )
        self.assertEqual(sw.status_code, 200)
        after = sw.json()["state"]["seats"]
        self.assertEqual(after[0]["character_id"], "sumi")
        self.assertEqual(after[1]["character_id"], "rin")

        sw2 = client.post(
            f"/api/rooms/{code}/seats/1/character",
            json={"session_id": "host_c", "character_id": "mashiro"},
        )
        self.assertEqual(sw2.status_code, 200)
        self.assertEqual(sw2.json()["state"]["seats"][0]["character_id"], "mashiro")

    async def test_public_evidence_contradictions_and_belief_tracker(self):
        cfg = RoomConfig(preset="6p", player_count=6, role_counts=dict(PRESETS["6p"]["roles"]), ai_difficulty="arbiter")
        room = GameRoom("EV01", "h1", cfg)
        room.join_human("h1", "P1", preferred_seat=1)
        room.fill_ai()
        for idx, r in enumerate([Role.VILLAGER, Role.SEER, Role.WOLF, Role.WOLF_KING, Role.WITCH, Role.GUARD], start=1):
            room.get_seat(idx).role = r

        room.day = 1
        room.phase = Phase.DAY_SPEECH
        await room.add_message("chat", "我起跳预言家，昨晚验了 3号 是查杀", seat_id=2, sender_name="P2", channel="public")
        await room.add_message("chat", "我起跳预言家，我保 4号", seat_id=3, sender_name="P3", channel="public")
        room.memory.record_vote(1, "第 1 天放逐投票", 3, 4, [1, 2, 3, 4, 5, 6])

        proj = room.memory.build_public_evidence_projection(room)
        kinds = {c["kind"] for c in proj["contradictions"]}
        self.assertIn("counter_claim", kinds)
        self.assertIn("stance_vote_flip", kinds)
        self.assertNotIn("wolf_king", str(proj))

        room.memory.beliefs.record_decision_shift(1, 3, 0.9, [], "无证据突然改口")
        self.assertGreaterEqual(room.memory.beliefs.unjustified_shifts, 1)
        ctx = room.memory.build_prompt_context(room, room.get_seat(1))
        self.assertIn(AI_DIFFICULTY_PROFILES["arbiter"]["label"], ctx)

    async def test_challenge_flow_caps_and_quote_validation(self):
        cfg = RoomConfig(preset="6p", player_count=6, role_counts=dict(PRESETS["6p"]["roles"]), enable_challenges=True)
        room = GameRoom("CH01", "h1", cfg)
        room.join_human("h1", "P1", preferred_seat=1)
        room.fill_ai()
        for idx, r in enumerate([Role.VILLAGER, Role.SEER, Role.WOLF, Role.WOLF_KING, Role.WITCH, Role.GUARD], start=1):
            room.get_seat(idx).role = r
        room.day = 1
        room.phase = Phase.DAY_SPEECH
        room.phase_id = 5
        m = await room.add_message("chat", "我保 4号 绝对好人", seat_id=2, sender_name="P2", channel="public")

        await room.handle_client_message("h1", {
            "type": "challenge",
            "phase_id": 5,
            "action_id": "ch_1",
            "target_seat": 2,
            "quote_msg_id": m["id"],
            "question": "你为什么这么确定？",
        })
        self.assertIsNotNone(room._pending_challenge)
        self.assertEqual(room._challenges_used_today.get(1), 1)
        self.assertEqual(room._round_challenges_count, 1)

        await room.handle_client_message("h1", {
            "type": "challenge",
            "phase_id": 5,
            "action_id": "ch_2",
            "target_seat": 3,
            "quote_msg_id": m["id"],
            "question": "再质询一次",
        })
        self.assertEqual(room._round_challenges_count, 1)

        ch = room._pending_challenge
        room._pending_challenge = None
        await room._run_challenge_response(ch)
        self.assertIsNone(room.active_challenge)

    async def test_branch_checkpoint_and_match_highlights(self):
        rm = RoomManager()
        cfg = RoomConfig(preset="6p", player_count=6, role_counts=dict(PRESETS["6p"]["roles"]))
        room = GameRoom("BR01", "h1", cfg)
        room.join_human("h1", "P1", preferred_seat=1)
        room.fill_ai()
        for idx, r in enumerate([Role.SEER, Role.WOLF, Role.WOLF_KING, Role.WITCH, Role.GUARD, Role.VILLAGER], start=1):
            room.get_seat(idx).role = r
        room.day = 2
        room.phase = Phase.DAY_VOTE
        room.seer_checks = {2: True}
        room.winner = "good"
        room.win_reason = "好人获胜"
        room.vote_history = [{
            "day": 2,
            "title": "第 2 天放逐投票",
            "rows": [{"target": 2, "score": "3", "voters": ["1号", "4号", "5号"]}],
            "abstainers": [],
        }]

        highlights = build_match_highlights(room)
        self.assertEqual(len(highlights), 6)
        self.assertEqual(highlights[0]["title"], "洞察星轨")
        self.assertEqual(highlights[0]["wolf_vote_hits"], 1)

        cp = capture_checkpoint(room, "D2 放逐前", Phase.DAY_VOTE.value, "day_vote", 1)
        room.messages.append({"id": 999, "kind": "chat", "text": "FUTURE_SECRET", "channel": "public"})

        branch = await create_branch_room(rm, room, cp["id"], "h1")
        try:
            self.assertNotEqual(branch.code, room.code)
            self.assertEqual(branch.branch_origin["source_code"], "BR01")
            self.assertFalse(any("FUTURE_SECRET" in str(m.get("text", "")) for m in branch.messages))
        finally:
            if branch.game_task and not branch.game_task.done():
                branch.game_task.cancel()

    async def test_missed_events_ring_buffer_and_benchmark(self):
        cfg = RoomConfig(preset="6p", player_count=6, role_counts=dict(PRESETS["6p"]["roles"]))
        room = GameRoom("SY01", "h1", cfg)
        room.join_human("h1", "P1", preferred_seat=1)
        await room._send_json("h1", {"type": "event", "seq": 1, "event": {"type": "banner", "title": "A"}})
        room._client_seq["h1"] = 2
        await room._send_json("h1", {"type": "event", "seq": 2, "event": {"type": "banner", "title": "B"}})
        missed = room.get_missed_events("h1", 1)
        self.assertEqual(len(missed), 1)
        self.assertEqual(missed[0]["seq"], 2)
        self.assertIsNone(room.get_missed_events("h1", 99))

        bench = await run_benchmark_suite()
        self.assertTrue(bench["passed"])
        self.assertEqual(bench["metrics"]["hidden_leak_count"], 0)
        self.assertIn("unjustified_flip_count", bench["metrics"])


if __name__ == "__main__":
    unittest.main()
