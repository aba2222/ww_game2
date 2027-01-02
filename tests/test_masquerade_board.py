import asyncio
import unittest

from fastapi.testclient import TestClient

from core.engine import GameRoom, RoomManager
from core.models import DeathCause, PRESETS, Phase, Role, RoomConfig
from main import app


class MasqueradeBoardTests(unittest.IsolatedAsyncioTestCase):
    def _make_masq_room(self) -> GameRoom:
        p = PRESETS["12p_masquerade"]
        cfg = RoomConfig(
            preset="12p_masquerade",
            player_count=12,
            role_counts=dict(p["roles"]),
            witch_self_save_first_night=False,
            enable_sheriff=False,
        )
        room = GameRoom("MASQ", "h1", cfg)
        room.join_human("h1", "Player1", preferred_seat=1)
        room.fill_ai()
        # Deterministic seat assignment:
        # 1..3 pack wolves, 4 masquerade, 5 dancer, 6 seer, 7 witch, 8 idiot, 9..12 villagers
        roles = [
            Role.WOLF, Role.WOLF, Role.WOLF,
            Role.MASQUERADE,
            Role.DANCER, Role.SEER, Role.WITCH, Role.IDIOT,
            Role.VILLAGER, Role.VILLAGER, Role.VILLAGER, Role.VILLAGER,
        ]
        for idx, r in enumerate(roles, start=1):
            room.get_seat(idx).role = r
            room.get_seat(idx).alive = True
        room.day = 2
        return room

    def test_preset_defaults_witch_no_self_save(self):
        client = TestClient(app)
        res = client.post("/api/rooms", json={"session_id": "mq_host", "name": "Host", "preset": "12p_masquerade"})
        self.assertEqual(res.status_code, 200)
        state = res.json()["state"]
        self.assertEqual(state["config"]["player_count"], 12)
        self.assertFalse(state["config"]["witch_self_save_first_night"])
        self.assertEqual(state["config"]["role_counts"]["dancer"], 1)
        self.assertEqual(state["config"]["role_counts"]["masquerade"], 1)

    def test_dance_pool_same_faction_and_minority_elimination(self):
        room = self._make_masq_room()
        # 3 goods -> no death
        room.night_dance_pool = [9, 10, 11]
        nr = room._compute_night_resolution()
        self.assertEqual(nr.deaths, {})

        # 2 goods (9,10) + 1 wolf (1) -> wolf 1 dies
        room.night_dance_pool = [9, 10, 1]
        nr = room._compute_night_resolution()
        self.assertIn(1, nr.deaths)
        self.assertIn(DeathCause.DANCE_ELIMINATION, nr.deaths[1])
        self.assertEqual(set(nr.deaths.keys()), {1})

        # 2 wolves (1,2) + 1 good (9) -> good 9 dies
        room.night_dance_pool = [1, 2, 9]
        nr = room._compute_night_resolution()
        self.assertEqual(set(nr.deaths.keys()), {9})
        self.assertIn(DeathCause.DANCE_ELIMINATION, nr.deaths[9])

    def test_masquerade_mask_flips_faction_in_dance_pool(self):
        room = self._make_masq_room()
        # 2 goods (9, 10) + 1 wolf (1), mask on good 9 -> effective: {1(W), 9(W), 10(G)} => good 10 dies!
        room.night_dance_pool = [9, 10, 1]
        room.night_mask_target = 9
        nr = room._compute_night_resolution()
        self.assertEqual(set(nr.deaths.keys()), {10})
        self.assertIn(DeathCause.DANCE_ELIMINATION, nr.deaths[10])

    def test_dancer_self_in_pool_shields_all_three_from_wolf_kill(self):
        room = self._make_masq_room()
        room.night_dance_pool = [5, 9, 10]  # Dancer 5 + two goods
        room.night_wolf_target = 9
        nr = room._compute_night_resolution()
        self.assertEqual(nr.deaths, {})

    def test_witch_poison_immunity_for_dancer_and_masquerade(self):
        room = self._make_masq_room()
        room.night_witch_poison = 5  # Dancer immune
        nr = room._compute_night_resolution()
        self.assertNotIn(5, nr.deaths)

        room.night_witch_poison = 4  # Masquerade immune
        nr = room._compute_night_resolution()
        self.assertNotIn(4, nr.deaths)

        room.night_witch_poison = 9  # Normal villager dies to poison
        nr = room._compute_night_resolution()
        self.assertIn(9, nr.deaths)

    def test_pack_wolf_isolation_and_masquerade_knife_inheritance(self):
        room = self._make_masq_room()
        room.phase = Phase.NIGHT_WOLF
        # While pack wolves alive:
        self.assertFalse(room._masquerade_inherited_knife())
        self.assertTrue(room._can_seat_use_wolf_channel(room.get_seat(1)))
        self.assertFalse(room._can_seat_use_wolf_channel(room.get_seat(4)))  # Masquerade isolated!

        # Pack wolf 1 cannot see Masquerade 4 as wolf ally
        snap_w1 = room.build_state_for("h1")
        seat4_view = next(s for s in snap_w1["seats"] if s["seat_id"] == 4)
        self.assertFalse(seat4_view["wolf_ally"])
        self.assertIsNone(seat4_view["role"])

        # Once all 3 pack wolves die, Masquerade inherits knife and wolf channel
        for wid in (1, 2, 3):
            room.get_seat(wid).alive = False
        self.assertTrue(room._masquerade_inherited_knife())
        self.assertTrue(room._can_seat_use_wolf_channel(room.get_seat(4)))

    async def test_multi_target_dancer_action_validation(self):
        room = self._make_masq_room()
        room.get_seat(1).role = Role.DANCER
        room.phase = Phase.NIGHT_DANCER
        room.phase_id = 7
        room.eligible_actors = {1}
        room.valid_targets = [1, 2, 3, 9, 10]
        room.action_purpose = "night_dancer"
        room.allow_skip_action = False

        # Reject duplicate or wrong-length targets
        await room.handle_client_message("h1", {"type": "action", "phase_id": 7, "targets": [1, 1, 2], "action_id": "d_bad1"})
        self.assertNotIn(1, room.submitted_actions)
        await room.handle_client_message("h1", {"type": "action", "phase_id": 7, "targets": [1, 2], "action_id": "d_bad2"})
        self.assertNotIn(1, room.submitted_actions)

        # Accept 3 distinct valid targets
        await room.handle_client_message("h1", {"type": "action", "phase_id": 7, "targets": [1, 9, 10], "action_id": "d_ok"})
        self.assertEqual(room.submitted_actions.get(1), [1, 9, 10])

    async def test_full_e2e_masquerade_game_completes(self):
        rm = RoomManager()
        room = rm.create_room("mq_e2e", "Spec", preset="12p_masquerade", auto_fill_ai=True, spectator=True)
        room.config.ai_speed = "fast"
        room.config.speech_seconds = 2
        room.config.vote_seconds = 2
        room.config.night_seconds = 1
        room.config.enable_sheriff = False
        await room.start_game()
        room.clock.set_skip_to_human(True)
        try:
            await asyncio.wait_for(room.game_task, timeout=25.0)
        finally:
            if room.game_task and not room.game_task.done():
                room.game_task.cancel()
                await asyncio.gather(room.game_task, return_exceptions=True)
        self.assertEqual(room.phase, Phase.GAME_OVER, f"ended in {room.phase} (day={room.day})")
        self.assertIn(room.winner, ("good", "wolf"))
        self.assertEqual(0, len([m for m in room.messages if "引擎遇到异常" in m["text"]]))


if __name__ == "__main__":
    unittest.main()
