import asyncio
import unittest
from fastapi.testclient import TestClient

import main
from core.models import PRESETS, ROLE_INFO, Phase, Role


class WerewolfV3GameplayTests(unittest.TestCase):
    def setUp(self):
        main.rooms.rooms.clear()

    def test_all_presets_and_roles_consistent(self):
        self.assertEqual(14, len(ROLE_INFO))
        expected_presets = {"6p", "9p", "12p_idiot", "12p", "12p_wwk", "12p_beauty", "12p_dream", "12p_masquerade"}
        self.assertEqual(expected_presets, set(PRESETS.keys()))
        for key, preset in PRESETS.items():
            total = sum(preset["roles"].values())
            self.assertEqual(preset["player_count"], total, f"Preset {key} sum mismatch")

    def test_preferred_role_assignment_and_seat_switch(self):
        with TestClient(main.app) as client:
            created = client.post(
                "/api/rooms",
                json={"session_id": "h1", "name": "房主", "preset": "12p_idiot", "auto_fill_ai": True},
            )
            code = created.json()["code"]

            # Switch seat to #4
            sat = client.post(
                f"/api/rooms/{code}/seats/4/sit",
                json={"session_id": "h1", "name": "房主"},
            )
            self.assertEqual(200, sat.status_code)
            self.assertEqual(4, sat.json()["state"]["my_seat_id"])

            # Reserve Idiot role
            pref = client.post(
                f"/api/rooms/{code}/prefer-role",
                json={"session_id": "h1", "role": "idiot"},
            )
            self.assertEqual(200, pref.status_code)
            self.assertEqual("idiot", pref.json()["preferred_role"])

            # Set fast AI speed
            cfg = client.post(
                f"/api/rooms/{code}/config",
                json={"session_id": "h1", "ai_speed": "fast"},
            )
            self.assertEqual(200, cfg.status_code)
            self.assertEqual("fast", cfg.json()["config"]["ai_speed"])

            started = client.post(f"/api/rooms/{code}/start", json={"session_id": "h1"})
            self.assertEqual(200, started.status_code)

            room = main.rooms.get_room(code)
            self.assertEqual(Role.IDIOT, room.seats[3].role)

            # Cleanup background game loop cleanly
            client.post(f"/api/rooms/{code}/reset", json={"session_id": "h1"})

    def test_tie_break_tally_and_sheriff_direction_order(self):
        room = main.rooms.create_room("h2", "房主", preset="6p", auto_fill_ai=True)
        room.day = 1

        # Tie between seat 2 and seat 3
        winner, tied = asyncio.run(room._tally_and_announce_votes({1: 2, 4: 2, 5: 3, 6: 3}, weighted=False, title="平票测试"))
        self.assertIsNone(winner)
        self.assertEqual([2, 3], tied)

        # Single winner
        winner2, tied2 = asyncio.run(room._tally_and_announce_votes({1: 4, 2: 4, 3: 5}, weighted=False, title="单胜测试"))
        self.assertEqual(4, winner2)
        self.assertEqual([], tied2)

        # Sheriff order (sheriff = seat 3)
        room.sheriff_id = 3
        alive = list(room.seats)
        left_ids = [s.seat_id for s in room._order_speech_seats(alive, direction=1)]
        right_ids = [s.seat_id for s in room._order_speech_seats(alive, direction=2)]
        self.assertEqual([4, 5, 6, 1, 2, 3], left_ids)
        self.assertEqual([2, 1, 6, 5, 4, 3], right_ids)

    def test_white_wolf_king_detonate_and_chained_death_triggers(self):
        room = main.rooms.create_room("h3", "房主", preset="12p_wwk", auto_fill_ai=True)
        room.seats[0].role = Role.WHITE_WOLF_KING
        room.seats[0].is_ai = True
        room.seats[1].role = Role.HUNTER
        room.seats[1].is_ai = True
        room.seats[2].role = Role.WOLF_KING
        room.seats[2].is_ai = True
        room.seats[3].role = Role.VILLAGER
        room.seats[3].alive = True
        room.sheriff_id = 2
        room.seats[1].sheriff = True

        # Verify White Wolf King detonate path sets _detonated_wolf and marks dead
        room.phase = Phase.DAY_SPEECH
        room.seats[0].alive = True
        asyncio.run(room.handle_client_message("h3", {"type": "detonate"}))
        self.assertFalse(room.seats[0].alive)
        self.assertEqual(1, room._detonated_wolf)

        # Verify Idiot state excludes from voter list and reveals role publicly
        room.seats[4].role = Role.IDIOT
        room.seats[4].idiot_revealed = True
        room.seats[4].can_vote = False
        self.assertNotIn(5, room._alive_voter_ids())
        snap = room.build_state_for("h3")
        self.assertEqual("idiot", snap["seats"][4]["role"])
        self.assertTrue(snap["seats"][4]["idiot_revealed"])
        self.assertFalse(snap["seats"][4]["can_vote"])

        # Verify chained trigger guard prevents infinite loop & runs shoot deterministically
        async def run_chain():
            visited = set()
            room.seats[0].alive = False
            await room._handle_death_triggers(room.seats[0], poisoned=False, detonated=True, visited=visited)
            return visited

        # Test chained triggers when wwk_drag_disables_hunter=False (Hunter shoots Wolf King)
        room.config.wwk_drag_disables_hunter = False
        calls = []

        async def fake_collect(phase, duration, actors, valid_targets, purpose, **kwargs):
            calls.append((phase, actors[0]))
            if phase == Phase.SHOOT_WHITE_WOLF:
                return {1: 2}  # White Wolf King shoots Hunter #2
            if phase == Phase.SHOOT_HUNTER:
                return {2: 3}  # Hunter shoots Wolf King #3
            if phase == Phase.SHERIFF_TRANSFER:
                return {2: 4}  # Hunter (Sheriff) passes badge to #4
            if phase == Phase.SHOOT_WOLF_KING:
                return {3: None}  # Wolf King holds fire
            return {}

        room._collect_actions = fake_collect
        visited = asyncio.run(run_chain())
        self.assertEqual({1, 2, 3}, visited)
        self.assertFalse(room.seats[1].alive)
        self.assertFalse(room.seats[2].alive)
        self.assertEqual(4, room.sheriff_id)
        self.assertTrue(room.seats[3].sheriff)
        self.assertEqual(
            [
                (Phase.SHOOT_WHITE_WOLF, 1),
                (Phase.SHOOT_HUNTER, 2),
                (Phase.SHERIFF_TRANSFER, 2),
                (Phase.SHOOT_WOLF_KING, 3),
            ],
            calls,
        )

        # Also test default wwk_drag_disables_hunter=True (Hunter cannot shoot when dragged by WWK)
        room2 = main.rooms.create_room("h3b", "房主", preset="12p_wwk", auto_fill_ai=True)
        room2.config.wwk_drag_disables_hunter = True
        room2.seats[0].role = Role.WHITE_WOLF_KING
        room2.seats[1].role = Role.HUNTER
        room2.seats[0].alive = False
        calls2 = []

        async def fake_collect2(phase, duration, actors, valid_targets, purpose, **kwargs):
            calls2.append((phase, actors[0]))
            if phase == Phase.SHOOT_WHITE_WOLF:
                return {1: 2}
            return {}

        room2._collect_actions = fake_collect2
        asyncio.run(room2._handle_death_triggers(room2.seats[0], poisoned=False, detonated=True))
        self.assertFalse(room2.seats[1].alive)
        self.assertEqual([(Phase.SHOOT_WHITE_WOLF, 1)], calls2)


if __name__ == "__main__":
    unittest.main()
