import asyncio
import json
import time
import unittest
from fastapi.testclient import TestClient

import main
from core.models import Phase, Role


class FullE2EAuditTests(unittest.TestCase):
    def setUp(self):
        main.rooms.rooms.clear()

    def test_strict_int_rejects_booleans_everywhere(self):
        with TestClient(main.app) as client:
            created = client.post("/api/rooms", json={"session_id": "s1", "name": "P1", "preset": "6p"})
            code = created.json()["code"]
            room = main.rooms.get_room(code)

            # speech_seconds / night_seconds reject booleans
            orig_speech = room.config.speech_seconds
            orig_night = room.config.night_seconds
            r = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "s1", "speech_seconds": True, "night_seconds": True},
            )
            self.assertEqual(200, r.status_code)
            self.assertEqual(orig_speech, room.config.speech_seconds)
            self.assertEqual(orig_night, room.config.night_seconds)

            # role_counts rejects boolean
            bad_rc = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "s1", "role_counts": {"wolf": True, "seer": 1, "villager": 4}},
            )
            self.assertEqual(400, bad_rc.status_code)

        # action, wolf_plan, and quote_msg_id reject booleans
        room.phase = Phase.DAY_VOTE
        room.phase_id = 1
        room.eligible_actors = {1}
        room.valid_targets = [1, 2, 3]
        asyncio.run(room.handle_client_message("s1", {"type": "action", "phase_id": 1, "target": True}))
        self.assertEqual({}, room.submitted_actions)

        room.phase = Phase.NIGHT_WOLF
        room.seats[0].role = Role.WOLF
        asyncio.run(room.handle_client_message("s1", {"type": "wolf_plan", "target": True}))
        self.assertEqual({}, room.wolf_plans)

        orig_msg = asyncio.run(room.add_message("chat", "测试原文", seat_id=2, sender_name="B", channel="public"))
        self.assertEqual(1, orig_msg["id"])
        room.phase = Phase.DAY_SPEECH
        room.current_speaker = 1
        asyncio.run(room.handle_client_message("s1", {"type": "chat", "text": "回应", "quote_msg_id": True}))
        self.assertNotIn("quote", room.messages[-1]["meta"])

    def test_custom_board_validation_and_stale_config_pruning(self):
        with TestClient(main.app) as client:
            created = client.post("/api/rooms", json={"session_id": "h1", "name": "H", "preset": "12p_beauty"})
            code = created.json()["code"]
            room = main.rooms.get_room(code)

            # 0 wolves -> 400
            r0 = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "h1", "role_counts": {"wolf": 0, "seer": 1, "villager": 5}},
            )
            self.assertEqual(400, r0.status_code)

            # >12 players -> 400
            r13 = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "h1", "role_counts": {"wolf": 4, "seer": 1, "villager": 8}},
            )
            self.assertEqual(400, r13.status_code)

            # None role count -> 400 (not 500)
            rnone = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "h1", "role_counts": {"wolf": None, "seer": 1, "villager": 4}},
            )
            self.assertEqual(400, rnone.status_code)

            # 0 gods in side mode -> 400
            rside = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "h1", "win_rule": "side", "role_counts": {"wolf": 2, "villager": 4}},
            )
            self.assertEqual(400, rside.status_code)

            # 0 gods in city mode -> 200 and _check_winner() returns None at start
            rcity = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "h1", "win_rule": "city", "role_counts": {"wolf": 2, "villager": 4}},
            )
            self.assertEqual(200, rcity.status_code)
            for i, role in enumerate([Role.WOLF, Role.WOLF, Role.VILLAGER, Role.VILLAGER, Role.VILLAGER, Role.VILLAGER]):
                room.seats[i].role = role
                room.seats[i].alive = True
            self.assertIsNone(room._check_winner())

            # Defensive check: even if win_rule == 'side' with no gods in board, does not false-win
            room.config.win_rule = "side"
            self.assertIsNone(room._check_winner())

            # Reset to 12p_beauty, set preferred role & seat AI override on seat 10, then switch to 6p
            client.post(f"/api/rooms/{code}/config", json={"session_id": "h1", "preset": "12p_beauty", "auto_fill_ai": True})
            client.post(f"/api/rooms/{code}/prefer-role", json={"session_id": "h1", "role": "wolf_beauty"})
            client.post(
                f"/api/rooms/{code}/seats/10/ai-model",
                json={"session_id": "h1", "enabled": True, "model": "gpt-4o-mini"},
            )
            self.assertEqual("wolf_beauty", room.config.preferred_roles.get("h1"))
            self.assertIn("10", room.config.seat_ai_overrides)

            client.post(f"/api/rooms/{code}/config", json={"session_id": "h1", "preset": "6p", "auto_fill_ai": True})
            self.assertNotIn("h1", room.config.preferred_roles)
            self.assertNotIn("10", room.config.seat_ai_overrides)

    def test_clock_pause_blocks_wait_for_event_even_when_signaled(self):
        async def run():
            room = main.rooms.create_room("cp1", "H", preset="6p", auto_fill_ai=True)
            ev = asyncio.Event()
            room.clock.pause()

            waiter = asyncio.create_task(room.clock.wait_for_event(ev, timeout=5.0, is_human_involved=False))
            await asyncio.sleep(0.03)
            ev.set()
            await asyncio.sleep(0.08)
            self.assertFalse(waiter.done(), "wait_for_event must stay blocked while paused even after event is set")

            room.clock.resume()
            res = await asyncio.wait_for(waiter, timeout=1.0)
            self.assertTrue(res)

        asyncio.run(run())

    def test_sheriff_candidates_cleared_on_finish_and_detonate(self):
        async def run():
            # Case 1: Normal completion clears candidates
            room = main.rooms.create_room("sc1", "H", preset="6p", auto_fill_ai=True)
            room.config.ai_speed = "fast"
            room.clock.set_skip_to_human(True)
            room.seats[0].role = Role.SEER
            for s in room.seats:
                s.is_ai = True
            await room._run_sheriff_election()
            self.assertEqual([], room.sheriff_candidates)

            # Case 2: Detonate abort clears candidates
            room2 = main.rooms.create_room("sc2", "H", preset="6p", auto_fill_ai=True)
            room2.config.ai_speed = "fast"
            room2.seats[0].role = Role.WOLF
            room2.sheriff_candidates = [1, 2]
            room2.phase = Phase.SHERIFF_SIGNUP

            async def trigger_detonate():
                await asyncio.sleep(0.02)
                await room2.handle_client_message("sc2", {"type": "detonate"})

            t = asyncio.create_task(trigger_detonate())
            with self.assertRaises(Exception):
                await room2._run_sheriff_election()
            await t
            self.assertEqual([], room2.sheriff_candidates)

        asyncio.run(run())

    def test_double_detonate_live_loop_voids_badge_and_preserves_night_deaths(self):
        async def run():
            room = main.rooms.create_room("dd1", "H", preset="12p", auto_fill_ai=True)
            room.config.ai_speed = "fast"
            room.config.night_seconds = 1
            room.config.speech_seconds = 2
            room.config.vote_seconds = 2
            room.config.double_detonate_voids_badge = True
            await room.start_game()
            room.clock.set_speed(8.0)

            detonated = 0
            for _ in range(600):
                if room.phase == Phase.SHERIFF_SIGNUP and detonated < 2:
                    wolves = [s for s in room.seats if s.alive and s.is_wolf() and s.role != Role.WOLF_BEAUTY]
                    if wolves:
                        w = wolves[0]
                        old_sid = w.session_id
                        w.session_id = f"det_w_{detonated}"
                        await room.handle_client_message(w.session_id, {"type": "detonate", "phase_id": room.phase_id})
                        w.session_id = old_sid
                        detonated += 1
                if room.badge_voided or room.phase == Phase.GAME_OVER:
                    break
                await asyncio.sleep(0.02)

            self.assertEqual(2, detonated)
            self.assertTrue(room.badge_voided)
            self.assertIsNone(room.sheriff_id)
            self.assertGreaterEqual(len(room.night_history), 1)
            # Confirm every recorded night death was actually applied (not swallowed)
            for nh in room.night_history:
                for did in nh["deaths"]:
                    self.assertFalse(room.get_seat(did).alive)

            if room.game_task and not room.game_task.done():
                room.game_task.cancel()
                await asyncio.gather(room.game_task, return_exceptions=True)

        asyncio.run(run())

    def test_full_e2e_games_complete_across_presets(self):
        async def run_one(preset: str):
            room = main.rooms.create_room(f"e2e_{preset}", "Spec", preset=preset, auto_fill_ai=True, spectator=True)
            room.config.ai_speed = "fast"
            room.config.night_seconds = 1
            room.config.speech_seconds = 2
            room.config.vote_seconds = 2
            room.config.seat_ai_overrides["2"] = {
                "enabled": False,
                "base_url": "https://api.example.com/v1",
                "model": "dummy",
                "api_key": "sk-never-leak-e2e",
                "persona": "",
            }
            await room.start_game()
            room.clock.set_skip_to_human(True)

            for _ in range(900):
                if room.phase == Phase.GAME_OVER or (room.game_task and room.game_task.done()):
                    break
                await asyncio.sleep(0.02)

            if room.game_task and room.game_task.done() and not room.game_task.cancelled():
                self.assertIsNone(room.game_task.exception())
            self.assertEqual(Phase.GAME_OVER, room.phase, f"{preset} did not finish in time (day={room.day})")
            self.assertIn(room.winner, ("good", "wolf"))
            self.assertEqual(0, len([m for m in room.messages if "引擎遇到异常" in m["text"]]))

            # Verify review & replay export
            with TestClient(main.app) as client:
                rev = client.get(f"/api/rooms/{room.code}/review?session_id=e2e_{preset}")
                self.assertEqual(200, rev.status_code)
                self.assertNotIn("sk-never-leak-e2e", rev.text)
                self.assertEqual(room.config.player_count, len(rev.json()["identities"]))

                rep_md = client.get(f"/api/rooms/{room.code}/replay?scope=full&format=markdown&session_id=e2e_{preset}")
                self.assertEqual(200, rep_md.status_code)
                self.assertIn("月蚀议会", rep_md.text)
                self.assertNotIn("sk-never-leak-e2e", rep_md.text)

                rep_json = client.get(f"/api/rooms/{room.code}/replay?scope=full&format=json&session_id=e2e_{preset}")
                self.assertEqual(200, rep_json.status_code)
                self.assertNotIn("sk-never-leak-e2e", rep_json.text)
                parsed = json.loads(rep_json.text)
                self.assertEqual(room.winner, parsed["winner"])

        async def run_all():
            for preset in ("6p", "12p_beauty", "12p_dream"):
                await run_one(preset)

        asyncio.run(run_all())

    def test_ws_reconnect_does_not_disconnect_active_session_and_god_view_guards(self):
        with TestClient(main.app) as client:
            created = client.post("/api/rooms", json={"session_id": "rc1", "name": "P1", "preset": "9p", "auto_fill_ai": True})
            code = created.json()["code"]
            room = main.rooms.get_room(code)

            with client.websocket_connect(f"/ws/room/{code}?session_id=rc1&name=P1") as ws1:
                snap1 = ws1.receive_json()
                self.assertEqual("snapshot", snap1["type"])
                with client.websocket_connect(f"/ws/room/{code}?session_id=rc1&name=P1") as ws2:
                    snap2 = ws2.receive_json()
                    self.assertEqual("snapshot", snap2["type"])
                    ws1.close()
                    time.sleep(0.05)
                    self.assertTrue(room.seats[0].connected)
                    self.assertIn("rc1", room.connections)

            # Dead Hunter cannot enable god_view while pending shot; can enable after
            room.phase = Phase.SHOOT_HUNTER
            room.seats[0].role = Role.HUNTER
            room.seats[0].alive = False
            room.eligible_actors = {1}
            self.assertFalse(room._can_toggle_god_view("rc1"))
            r_deny = client.post(f"/api/rooms/{code}/clock", json={"session_id": "rc1", "action": "toggle_god_view"})
            self.assertEqual(403, r_deny.status_code)

            room.eligible_actors = set()
            self.assertTrue(room._can_toggle_god_view("rc1"))
            r_ok = client.post(f"/api/rooms/{code}/clock", json={"session_id": "rc1", "action": "toggle_god_view"})
            self.assertEqual(200, r_ok.status_code)
            self.assertTrue(r_ok.json()["clock"]["god_view_enabled"])


if __name__ == "__main__":
    unittest.main()
