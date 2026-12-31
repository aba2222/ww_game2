import unittest

from constants import Tag
from game import StageMachine
from player import Player
from protocol import ProtocolPermissions, StageName
from state import GameState


class ProtocolTests(unittest.TestCase):
    def test_stage_name_is_normalized_to_explicit_enum(self):
        state = GameState([Player(0, "Player0", [Tag.ALIVE], "token")])

        state.current_stage = type("DiscussionStage", (), {})

        self.assertEqual(StageName.DISCUSSION, state.current_stage)

    def test_speech_permission_is_scoped_to_current_speaker(self):
        state = GameState([
            Player(0, "Player0", [Tag.ALIVE], "token0"),
            Player(1, "Player1", [Tag.ALIVE], "token1"),
        ])
        state.current_stage = StageName.DISCUSSION
        state.current_speaker = 1

        self.assertFalse(ProtocolPermissions.can_chat(state, 0))
        self.assertTrue(ProtocolPermissions.can_chat(state, 1))


class StageMachineTests(unittest.IsolatedAsyncioTestCase):
    async def test_machine_advances_stages_and_stops_on_result(self):
        calls = []

        class FirstStage:
            async def result(state):
                calls.append("first")
                return 0

        class SecondStage:
            async def result(state):
                calls.append("second")
                return 1

        class State:
            current_stage = None

        state = State()
        await StageMachine(state, [FirstStage, SecondStage]).run()

        self.assertEqual(["first", "second"], calls)
        self.assertIs(SecondStage, state.current_stage)

