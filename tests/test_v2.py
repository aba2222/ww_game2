import re
import unittest
from fastapi.testclient import TestClient

import main


class WerewolfV3Tests(unittest.TestCase):
    def setUp(self):
        main.rooms.rooms.clear()

    def test_pages_and_meta_served(self):
        with TestClient(main.app) as client:
            r_home = client.get("/")
            r_admin = client.get("/admin")
            r_meta = client.get("/api/meta")
        self.assertEqual(200, r_home.status_code)
        self.assertIn("星穹议会", r_home.text)
        # Verify built Vite asset bundle is reachable when dist/ is present
        m = re.search(r'src="(/assets/[^"]+\.js)"', r_home.text)
        if m:
            with TestClient(main.app) as client:
                r_asset = client.get(m.group(1))
            self.assertEqual(200, r_asset.status_code)
        self.assertEqual(200, r_admin.status_code)
        self.assertIn("管理员控制台", r_admin.text)
        self.assertEqual(200, r_meta.status_code)
        meta = r_meta.json()
        self.assertEqual(12, len(meta["characters"]))
        self.assertIn("6p", meta["presets"])
        self.assertIn("seer", meta["roles"])

    def test_zero_token_room_snapshot_and_incremental_event(self):
        with TestClient(main.app) as client:
            created = client.post(
                "/api/rooms",
                json={
                    "session_id": "host_1",
                    "name": "房主小明",
                    "preset": "6p",
                    "auto_fill_ai": True,
                },
            )
            self.assertEqual(200, created.status_code)
            payload = created.json()
            code = payload["code"]
            self.assertEqual(6, len(payload["state"]["seats"]))
            self.assertTrue(payload["state"]["is_host"])
            self.assertEqual(1, payload["state"]["my_seat_id"])
            ai_count = sum(1 for s in payload["state"]["seats"] if s["is_ai"])
            self.assertEqual(5, ai_count)

            joined = client.post(
                f"/api/rooms/{code}/join",
                json={"session_id": "guest_2", "name": "好友小红"},
            )
            self.assertEqual(200, joined.status_code)
            self.assertEqual(6, joined.json()["state"]["my_seat_id"])

            with client.websocket_connect(f"/ws/room/{code}?session_id=host_1&name=房主小明") as ws:
                snap = ws.receive_json()
                self.assertEqual("snapshot", snap["type"])
                self.assertGreaterEqual(snap["seq"], 1)
                self.assertEqual(code, snap["state"]["room_code"])
                ws.send_json({"type": "chat", "text": "大家好，准备开局"})
                ev = ws.receive_json()
                self.assertEqual("event", ev["type"])
                self.assertGreater(ev["seq"], snap["seq"])
                self.assertEqual("message_added", ev["event"]["type"])
                self.assertEqual("大家好，准备开局", ev["event"]["message"]["text"])

    def test_config_update_start_role_isolation_and_reset(self):
        with TestClient(main.app) as client:
            created = client.post(
                "/api/rooms",
                json={"session_id": "host_2", "name": "房主", "preset": "6p", "auto_fill_ai": True},
            )
            code = created.json()["code"]

            cfg = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "host_2", "preset": "9p", "win_rule": "city"},
            )
            self.assertEqual(200, cfg.status_code)
            self.assertEqual(9, cfg.json()["config"]["player_count"])
            self.assertEqual("city", cfg.json()["config"]["win_rule"])

            started = client.post(f"/api/rooms/{code}/start", json={"session_id": "host_2"})
            self.assertEqual(200, started.status_code)

            room = main.rooms.get_room(code)
            host_state = room.build_state_for("host_2")
            self.assertIsNotNone(host_state["my_role"])
            visible_roles = [s["role"] for s in host_state["seats"] if s["role"] is not None]
            if host_state["my_role"]["team"] == "wolf":
                self.assertEqual(3, len(visible_roles))
            else:
                self.assertEqual(1, len(visible_roles))

            reset = client.post(f"/api/rooms/{code}/reset", json={"session_id": "host_2"})
            self.assertEqual(200, reset.status_code)
            self.assertEqual("lobby", room.phase.value)

    def test_vote_history_guard_context_and_wolf_plan(self):
        import asyncio
        from core.models import Phase, Role

        with TestClient(main.app) as client:
            created = client.post(
                "/api/rooms",
                json={"session_id": "host_3", "name": "房主", "preset": "6p", "auto_fill_ai": True},
            )
            code = created.json()["code"]
            room = main.rooms.get_room(code)

            # Force guard and wolf roles deterministically to test contexts & wolf_plan
            room.seats[0].role = Role.GUARD
            room.seats[1].role = Role.WOLF
            room.seats[2].role = Role.VILLAGER
            room.last_guard_target = 3
            guard_state = room.build_state_for("host_3")
            self.assertEqual({"last_guard_target": 3}, guard_state["guard"])

            # Verify wolf_plan event handling during NIGHT_WOLF
            room.seats[0].role = Role.WOLF
            room.seats[0].alive = True
            room.phase = Phase.NIGHT_WOLF
            room.valid_targets = [2, 3, 4]
            asyncio.run(room.handle_client_message("host_3", {"type": "wolf_plan", "target": 3}))
            self.assertEqual(3, room.wolf_plans[1])

            # Verify vote_history & vote_progress reset
            room.day = 1
            asyncio.run(room._tally_and_announce_votes({1: 3, 2: 3, 4: None}, weighted=False, title="第 1 天测试投票"))
            self.assertEqual(1, len(room.vote_history))
            self.assertEqual(3, room.vote_history[0]["rows"][0]["target"])
            self.assertEqual(["4号"], room.vote_history[0]["abstainers"])

            asyncio.run(room._set_phase(Phase.DAY_ANNOUNCE, 3))
            self.assertEqual(0, room.build_state_for("host_3")["vote_progress"]["total"])


if __name__ == "__main__":
    unittest.main()
