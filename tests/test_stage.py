import unittest
from unittest.mock import AsyncMock, patch

from constants import Tag
from player import Player
from stage import GuardStage, SeerStage, WitchStage
from state import GameState


def make_state(*tag_sets):
    players = [
        Player(index, f"Player{index}", list(tags), f"token_{index}")
        for index, tags in enumerate(tag_sets)
    ]
    return GameState(players)


class EmptyRoleStageTests(unittest.IsolatedAsyncioTestCase):
    async def test_seer_stage_skips_when_seer_is_dead(self):
        state = make_state([Tag.SEER, Tag.WEREWOLF])

        with (
            patch("stage.asyncio.sleep", new_callable=AsyncMock) as sleep,
            patch("stage.manager.send_personal_message", new_callable=AsyncMock) as send,
            patch.object(state, "start_stage", new_callable=AsyncMock) as start_stage,
        ):
            result = await SeerStage.result(state)

        self.assertEqual(0, result)
        self.assertEqual([], state.active_voters)
        sleep.assert_awaited_once_with(5)
        send.assert_not_awaited()
        start_stage.assert_not_awaited()

    async def test_guard_stage_skips_when_guard_is_dead(self):
        state = make_state([Tag.GUARD])

        with (
            patch("stage.asyncio.sleep", new_callable=AsyncMock) as sleep,
            patch("stage.manager.send_personal_message", new_callable=AsyncMock) as send,
        ):
            result = await GuardStage.result(state)

        self.assertEqual(0, result)
        self.assertEqual([], state.active_voters)
        sleep.assert_awaited_once_with(5)
        send.assert_not_awaited()

    async def test_witch_stage_skips_when_witch_is_dead(self):
        state = make_state([Tag.WITCH])

        with (
            patch("stage.asyncio.sleep", new_callable=AsyncMock) as sleep,
            patch("stage.manager.send_personal_message", new_callable=AsyncMock) as send,
        ):
            result = await WitchStage.result(state)

        self.assertEqual(0, result)
        self.assertEqual([], state.active_voters)
        sleep.assert_awaited_once_with(5)
        send.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
