import json
import unittest
from unittest.mock import AsyncMock

from game_ai.main import AIPlayer


class AIPlayerTests(unittest.IsolatedAsyncioTestCase):
    async def test_speech_stage_asks_ai_only_once(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.ask_ai = AsyncMock(return_value='{"action": {"type": "chat", "msg": "一次发言"}}')

        stage_start = json.dumps({
            "type": "stage_start",
            "stage": "SheriffSpeech",
            "speaker": 0,
        })
        first = await ai.handle_message(stage_start)
        second = await ai.handle_message(json.dumps({
            "type": "chat",
            "player": "System",
            "msg": "轮到你发言",
        }))

        self.assertEqual({"type": "chat", "msg": "一次发言"}, first)
        self.assertIsNone(second)
        ai.ask_ai.assert_awaited_once()

    async def test_ai_ignores_speech_stage_for_another_speaker(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.ask_ai = AsyncMock()

        result = await ai.handle_message(json.dumps({
            "type": "stage_start",
            "stage": "Testament",
            "speaker": 1,
        }))

        self.assertIsNone(result)
        ai.ask_ai.assert_not_awaited()

    async def test_sync_updates_identity_and_game_state(self):
        ai = AIPlayer(0, "ws://example.test")
        sync = {
            "type": "sync",
            "player_id": 0,
            "current_stage": "DiscussionStage",
            "current_speaker": -1,
            "players": [
                {"id": 0, "tags": ["VILLAGER", "ALIVE"]},
                {"id": 1, "tags": []},
            ],
        }

        result = await ai.handle_message(json.dumps(sync))

        self.assertIsNone(result)
        self.assertEqual(["VILLAGER", "ALIVE"], ai.tag)
        self.assertEqual(sync, ai.game_state)

    async def test_ignores_chat_when_another_player_is_speaking(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.game_state = {
            "current_stage": "DiscussionStage",
            "current_speaker": 1,
        }
        ai.ask_ai = AsyncMock()

        result = await ai.handle_message(json.dumps({
            "type": "chat",
            "player": 1,
            "msg": "轮到我发言",
        }))

        self.assertIsNone(result)
        ai.ask_ai.assert_not_awaited()

    async def test_processes_chat_when_it_is_ai_players_turn(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.game_state = {
            "current_stage": "DiscussionStage",
            "current_speaker": 0,
        }
        ai.ask_ai = AsyncMock(return_value='{"action": {"type": "chat", "msg": "AI reply"}}')

        result = await ai.handle_message(json.dumps({
            "type": "chat",
            "player": 1,
            "msg": "轮到我发言",
        }))

        self.assertEqual({"type": "chat", "msg": "AI reply"}, result)
        ai.ask_ai.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
