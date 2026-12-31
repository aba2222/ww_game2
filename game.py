import logging

import stage

order = [
    stage.GuardStage,
    stage.WereWolfStage,
#    stage.WitchStage,
    stage.SeerStage,
#    stage.HunterStage,
    stage.SheriffElectionStage,
    stage.DayStage,
]

async def game_main(state):
    logging.info("game started")
    await StageMachine(state, order).run()
    logging.info("game ended")


class StageMachine:
    def __init__(self, state, stages):
        self.state = state
        self.stages = stages
        self.index = 0

    async def run(self):
        while True:
            stage = self.stages[self.index]
            self.state.current_stage = stage
            if await stage.result(self.state):
                return
            self.index = (self.index + 1) % len(self.stages)
