import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

from constants import Tag
from player import Player
from state import GameState


def make_players(*tag_sets):
    return [
        Player(index, f"Player{index}", list(tags), f"token_{index}")
        for index, tags in enumerate(tag_sets)
    ]


class NightSettlementTests(unittest.TestCase):
    def test_guard_and_witch_save_both_on_wolf_target_does_not_save(self):
        state = GameState(make_players(
            [Tag.WEREWOLF, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.night_actions["wolf_kill"] = 1
        state.night_actions["guard_protect"] = 1
        state.night_actions["witch_save"] = 1

        killed = state.settle_night()

        self.assertEqual([1], killed)
        self.assertNotIn(Tag.ALIVE, state.get_player_tags(1))

    def test_guard_or_witch_save_can_prevent_wolf_kill(self):
        for protected_by in ("guard_protect", "witch_save"):
            with self.subTest(protected_by=protected_by):
                state = GameState(make_players(
                    [Tag.WEREWOLF, Tag.ALIVE],
                    [Tag.VILLAGER, Tag.ALIVE],
                ))
                state.night_actions["wolf_kill"] = 1
                state.night_actions[protected_by] = 1

                killed = state.settle_night()

                self.assertEqual([], killed)
                self.assertIn(Tag.ALIVE, state.get_player_tags(1))

    def test_poisoned_hunter_loses_shooting_ability(self):
        state = GameState(make_players(
            [Tag.WEREWOLF, Tag.ALIVE],
            [Tag.HUNTER, Tag.GOD, Tag.GOODPERSON, Tag.ALIVE],
        ))
        state.night_actions["witch_kill"] = 1

        killed = state.settle_night()

        self.assertEqual([1], killed)
        self.assertFalse(state.hunter_shootable)


class WinRuleTests(unittest.TestCase):
    def test_all_wolves_dead_is_good_people_win(self):
        state = GameState(make_players(
            [Tag.WEREWOLF, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.kill(0)

        self.assertEqual(1, state.check())

    def test_town_destroy_rule_ends_game_when_wolves_equal_good_people(self):
        state = GameState(make_players(
            [Tag.WEREWOLF, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.win_rule = 1

        self.assertEqual(2, state.check())

    def test_side_destroy_rule_requires_a_side_to_be_empty(self):
        state = GameState(make_players(
            [Tag.WEREWOLF, Tag.ALIVE],
            [Tag.GOD, Tag.GOODPERSON, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.win_rule = 0

        self.assertEqual(0, state.check())


class MessageAndSnapshotTests(unittest.IsolatedAsyncioTestCase):
    async def test_tag_change_pushes_personal_sync_snapshot(self):
        state = GameState(make_players(
            [Tag.VILLAGER, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))

        with patch("state.manager.send_personal_message", new_callable=AsyncMock) as send:
            state.kill(0)
            await asyncio.sleep(0)

        send.assert_awaited_once()
        message = json.loads(send.await_args.args[0])
        self.assertEqual("sync", message["type"])
        self.assertEqual(["VILLAGER"], message["players"][0]["tags"])
    async def test_sheriff_speech_accepts_end_speech(self):
        state = GameState(make_players(
            [Tag.VILLAGER, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.current_stage = type("SheriffSpeechStage", (), {})
        state.current_speaker = 0

        await state.get_new_message(0, json.dumps({"type": "end_speech"}))

        self.assertTrue(state.speech_ended)

    async def test_testament_accepts_end_speech(self):
        state = GameState(make_players(
            [Tag.VILLAGER],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.current_stage = type("TestamentStage", (), {})
        state.current_speaker = 0

        await state.get_new_message(0, json.dumps({"type": "end_speech"}))

        self.assertTrue(state.speech_ended)

    async def test_chat_rejects_player_when_another_player_is_speaking(self):
        state = GameState(make_players(
            [Tag.VILLAGER, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.current_stage = type("DiscussionStage", (), {})
        state.current_speaker = 1

        with patch("state.manager.broadcast", new_callable=AsyncMock) as broadcast:
            await state.get_new_message(0, json.dumps({"type": "chat", "msg": "not my turn"}))

        broadcast.assert_not_awaited()
        self.assertEqual([], state.message_history)

    async def test_chat_accepts_current_speaker(self):
        state = GameState(make_players(
            [Tag.VILLAGER, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.current_stage = type("DiscussionStage", (), {})
        state.current_speaker = 1

        with patch("state.manager.broadcast", new_callable=AsyncMock) as broadcast:
            await state.get_new_message(1, json.dumps({"type": "chat", "msg": "my turn"}))

        broadcast.assert_awaited_once()

    async def test_chat_broadcast_includes_sender_and_updates_history(self):
        state = GameState(make_players(
            [Tag.VILLAGER, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))

        with patch("state.manager.broadcast", new_callable=AsyncMock) as broadcast:
            await state.get_new_message(0, json.dumps({"type": "chat", "msg": "hello"}))

        message = json.loads(broadcast.await_args.args[0])
        self.assertEqual("chat", message["type"])
        self.assertEqual(0, message["player"])
        self.assertEqual("hello", message["msg"])
        self.assertEqual([message], state.message_history)

    async def test_invalid_json_is_ignored(self):
        state = GameState(make_players([Tag.VILLAGER, Tag.ALIVE]))

        with patch("state.manager.broadcast", new_callable=AsyncMock) as broadcast:
            await state.get_new_message(0, "{")

        broadcast.assert_not_awaited()

    async def test_vote_requires_active_voter_and_valid_live_target(self):
        state = GameState(make_players(
            [Tag.VILLAGER, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.current_stage = object
        state.active_voters = [0]

        await state.get_new_message(0, json.dumps({"type": "vote", "target": 1}))

        self.assertEqual(1, state.vote[0])
        self.assertEqual(1, state.voted_player)

    async def test_vote_rejects_dead_target(self):
        state = GameState(make_players(
            [Tag.VILLAGER, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))
        state.current_stage = object
        state.active_voters = [0]
        state.kill(1)

        await state.get_new_message(0, json.dumps({"type": "vote", "target": 1}))

        self.assertEqual(-1, state.vote[0])
        self.assertEqual(0, state.voted_player)

    def test_snapshot_hides_other_players_tags(self):
        state = GameState(make_players(
            [Tag.WEREWOLF, Tag.ALIVE],
            [Tag.VILLAGER, Tag.ALIVE],
        ))

        snapshot = state.get_snapshot(0)

        self.assertEqual(["WEREWOLF", "ALIVE"], snapshot["players"][0]["tags"])
        self.assertEqual([], snapshot["players"][1]["tags"])


if __name__ == "__main__":
    unittest.main()
