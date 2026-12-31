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

    async def test_does_not_process_speech_stage_without_a_speaker(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.game_state = {
            "current_stage": "DiscussionStage",
            "current_speaker": -1,
        }
        ai.ask_ai = AsyncMock()

        result = await ai.handle_message(json.dumps({
            "type": "chat",
            "player": "System",
            "msg": "当前没有发言者",
        }))

        self.assertIsNone(result)
        ai.ask_ai.assert_not_awaited()

    async def test_filters_chat_when_ai_is_not_the_speaker(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.game_state = {
            "current_stage": "DiscussionStage",
            "current_speaker": 1,
        }
        ai.ask_ai = AsyncMock(return_value='{"action": {"type": "chat", "msg": "越权发言"}}')

        result = await ai.handle_message(json.dumps({
            "type": "stage_start",
            "stage": "DiscussionStage",
            "speaker": 1,
        }))

        self.assertIsNone(result)
        ai.ask_ai.assert_not_awaited()

    async def test_filters_chat_after_ai_response_when_speaker_changes(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.tag = ["VILLAGER", "ALIVE"]

        async def change_speaker(*args):
            ai.game_state["current_speaker"] = 1
            return '{"action": {"type": "chat", "msg": "越权发言"}}'

        ai.ask_ai = AsyncMock(side_effect=change_speaker)

        result = await ai.handle_message(json.dumps({
            "type": "stage_start",
            "stage": "DiscussionStage",
            "speaker": 0,
        }))

        self.assertIsNone(result)

    async def test_does_not_speak_during_waiting_stage(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.game_state = {
            "current_stage": "Waiting",
            "current_speaker": -1,
        }
        ai.tag = ["VILLAGER", "ALIVE"]
        ai.ask_ai = AsyncMock(return_value='{"action": {"type": "chat", "msg": "开局闲聊"}}')

        result = await ai.handle_message(json.dumps({
            "type": "chat",
            "player": "System",
            "msg": "等待游戏开始",
        }))

        self.assertIsNone(result)
        ai.ask_ai.assert_not_awaited()

    async def test_does_not_chat_but_can_vote_during_sheriff_election(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.tag = ["VILLAGER", "ALIVE"]
        ai.ask_ai = AsyncMock(return_value='{"action": {"type": "vote", "target": -99, "msg": null}}')

        result = await ai.handle_message(json.dumps({
            "type": "stage_start",
            "stage": "SheriffElectionStage",
            "speaker": -1,
        }))

        self.assertEqual({"type": "vote", "target": -99, "msg": None}, result)
        ai.ask_ai.assert_awaited_once()

        ai.ask_ai = AsyncMock(return_value='{"action": {"type": "chat", "msg": "竞选发言"}}')
        result = await ai.handle_message(json.dumps({
            "type": "chat",
            "player": "System",
            "msg": "请选择是否竞选警长",
        }))

        self.assertIsNone(result)
        ai.ask_ai.assert_awaited_once()

    async def test_passes_vote_stage_decision_to_server(self):
        ai = AIPlayer(0, "ws://example.test")
        ai.game_state = {
            "current_stage": "DiscussionStage",
            "current_speaker": 0,
        }
        ai.tag = ["VILLAGER", "ALIVE"]
        ai.ask_ai = AsyncMock(return_value='{"action": {"type": "vote", "target": 1, "msg": null}}')

        result = await ai.handle_message(json.dumps({
            "type": "stage_start",
            "stage": "EliminationVoteStage",
            "speaker": -1,
        }))

        self.assertEqual({"type": "vote", "target": 1, "msg": None}, result)
        ai.ask_ai.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
