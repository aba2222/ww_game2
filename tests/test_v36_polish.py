import asyncio
import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

import main
from core.models import Phase, Role


class _FakeWS:
    def __init__(self):
        self.sent = []

    async def send_text(self, text: str):
        self.sent.append(json.loads(text))


class WerewolfV36PolishTests(unittest.TestCase):
    def setUp(self):
        main.rooms.rooms.clear()

    def test_custom_board_create_room_and_preset_marker(self):
        with TestClient(main.app) as client:
            # Valid 8p custom board created directly via POST /api/rooms
            ok = client.post(
                "/api/rooms",
                json={
                    "session_id": "cb1",
                    "name": "房主",
                    "preset": "custom",
                    "win_rule": "side",
                    "enable_sheriff": True,
                    "role_counts": {
                        "wolf": 1,
                        "wolf_beauty": 1,
                        "seer": 1,
                        "witch": 1,
                        "gravekeeper": 1,
                        "villager": 3,
                    },
                },
            )
            self.assertEqual(200, ok.status_code)
            state = ok.json()["state"]
            self.assertEqual("custom", state["config"]["preset"])
            self.assertEqual(8, state["config"]["player_count"])
            self.assertEqual(8, len(state["seats"]))

            # Invalid custom board rejected with 400 and NOT leaked into RoomManager
            before_count = len(main.rooms.rooms)
            bad = client.post(
                "/api/rooms",
                json={
                    "session_id": "cb2",
                    "name": "房主",
                    "preset": "custom",
                    "win_rule": "side",
                    "role_counts": {"wolf": 2, "villager": 4},  # missing gods for side rule
                },
            )
            self.assertEqual(400, bad.status_code)
            self.assertEqual(before_count, len(main.rooms.rooms))

            # Updating existing preset room with custom role_counts sets preset='custom'
            r2 = client.post("/api/rooms", json={"session_id": "cb3", "name": "房主", "preset": "6p"})
            code2 = r2.json()["code"]
            upd = client.post(
                f"/api/rooms/{code2}/config",
                json={
                    "session_id": "cb3",
                    "role_counts": {"wolf": 2, "seer": 1, "witch": 1, "villager": 3},
                },
            )
            self.assertEqual(200, upd.status_code)
            self.assertEqual("custom", upd.json()["config"]["preset"])
            self.assertEqual(7, upd.json()["config"]["player_count"])

    def test_sheriff_skip_and_human_window_preservation(self):
        async def run():
            room = main.rooms.create_room("sh1", "真人", preset="6p", auto_fill_ai=True)
            room.config.ai_speed = "fast"
            room.seats[0].connected = True
            room.seats[0].alive = True
            room.seats[0].can_vote = True
            room.clock.set_skip_to_human(True)

            # Start sheriff election with living human & skip_to_human_turn=True
            task = asyncio.create_task(room._run_sheriff_election())
            await asyncio.sleep(0.08)

            # Must pause skip_to_human_turn and keep SHERIFF_SIGNUP open for human!
            self.assertEqual(Phase.SHERIFF_SIGNUP, room.phase)
            self.assertFalse(room.clock.skip_to_human_turn)
            perms, _ = room._compute_permissions_for(room.seats[0])
            self.assertTrue(perms["can_sheriff_join"])
            self.assertTrue(perms["can_sheriff_skip"])

            # Human clicks 「不上警」 -> signup completes immediately
            await room.handle_client_message("sh1", {"type": "sheriff_skip", "phase_id": room.phase_id})
            perms_after, _ = room._compute_permissions_for(room.seats[0])
            self.assertFalse(perms_after["can_sheriff_skip"])
            self.assertTrue(room._sheriff_signup_done.is_set())

            await asyncio.sleep(0.05)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        asyncio.run(run())

    def test_ai_test_endpoint_and_host_fallback_notice(self):
        with TestClient(main.app) as client:
            # Missing params -> 400
            r_bad = client.post("/api/ai/test", json={"base_url": "https://api.example.com/v1"})
            self.assertEqual(400, r_bad.status_code)

            # Connection error must NOT leak api_key
            with patch("main.httpx.AsyncClient.post", side_effect=RuntimeError("boom")):
                r_err = client.post(
                    "/api/ai/test",
                    json={
                        "base_url": "https://api.example.com/v1",
                        "api_key": "sk-secret-v36",
                        "model": "test-model",
                    },
                )
            self.assertEqual(200, r_err.status_code)
            self.assertFalse(r_err.json()["ok"])
            self.assertNotIn("sk-secret-v36", r_err.text)

        # Host fallback notice is rate-limited (30s) and private to host
        room = main.rooms.create_room("fb_host", "H", preset="6p", auto_fill_ai=True)
        ws_host = _FakeWS()
        room.connections["fb_host"] = ws_host
        asyncio.run(room.notify_host_llm_fallback("HTTP 401"))
        asyncio.run(room.notify_host_llm_fallback("HTTP 401"))
        notices = [m for m in room.messages if "自动降级为内置本地 AI" in m["text"]]
        self.assertEqual(1, len(notices))
        self.assertIn("HTTP 401", notices[0]["text"])
        self.assertEqual([1], notices[0]["visible_to"])

    def test_local_good_ai_suspicion_scoring(self):
        room = main.rooms.create_room("sc_h", "H", preset="6p", auto_fill_ai=True)
        room.day = 2
        room.seats[0].role = Role.VILLAGER
        room.seats[1].role = Role.SEER
        room.seats[1].alive = False
        room.seats[1].eliminated_reason = "夜晚出局"
        room.seats[2].role = Role.WOLF
        room.seats[3].role = Role.VILLAGER

        # Dead night-killed Seer checked 3 as wolf (查杀) and 4 as good (金水)
        room.memory.ingest_public_speech(1, 1, 2, "我是预言家，昨晚验了 @3号 是查杀，@4号 是金水。")
        scores = room.ai._compute_good_suspicion_scores(room.seats[0], [3, 4, 5, 6])
        self.assertGreater(scores[3], scores[4])
        self.assertGreater(scores[3], scores[5])

        chosen = room.ai._heuristic_target(room.seats[0], [3, 4, 5, 6], False, "day_vote")
        self.assertEqual(3, chosen)


if __name__ == "__main__":
    unittest.main()
