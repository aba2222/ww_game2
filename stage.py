import asyncio
import logging
import json
import random
from collections import Counter
from player import Tag, manager

class DetonateInterrupt(Exception):
    """用于处理狼人自爆的中断异常"""
    pass

class StageBase:
    def who_can_talk():
        return []

    def can_enter(state):
        return True
    
    async def result(state):
        return 0

    async def enter(state, stage_type, duration, stage_name=None, tags=None, announce=True):
        state.current_stage = stage_type
        if announce:
            await state.start_stage(
                stage_name or stage_type.__name__,
                duration,
                stage_type.who_can_talk() if tags is None else tags,
            )
    
    async def wait_vote(state, voter_number, candidate_list=None, weighted=False):
        """
        等待投票并结算结果。
        """
        voter_ids = list(state.active_voters)
        if not voter_ids:
            voter_ids = list(range(state.pl_count))
        required_votes = len(voter_ids) if state.active_voters else voter_number

        def tally_votes():
            vote_tally = Counter()
            for player_id in voter_ids:
                target = state.vote[player_id]
                if target != -1 and target != -2:
                    if candidate_list and target not in candidate_list:
                        continue
                    weight = state.get_vote_weight(player_id) if weighted else 1.0
                    vote_tally[target] += weight
            return vote_tally

        try:
            while sum(state.vote[player_id] != -1 for player_id in voter_ids) < required_votes:
                if state.detonated_wolf != -1:
                    raise DetonateInterrupt()
                await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            # wait_for 超时会取消此协程；保留已投票结果，未投票者按弃权处理。
            vote_tally = tally_votes()
        else:
            vote_tally = tally_votes()
        finally:
            state.reset_votes()

        if not vote_tally:
            return -1

        max_votes = max(vote_tally.values())
        results = [player for player, count in vote_tally.items() if count == max_votes]

        if len(results) > 1:
            return results

        return results[0]


async def broadcast_chat(text):
    await manager.broadcast(json.dumps({
        "type": "chat",
        "player": "System",
        "msg": text,
    }))


async def broadcast_sound(effect):
    await manager.broadcast(json.dumps({"type": "sound", "effect": effect}))


async def send_personal_chat(player_id, text):
    await manager.send_personal_message(json.dumps({
        "type": "chat",
        "player": "System",
        "msg": text,
    }), player_id)


async def wait_for_vote(state, timeout, voter_number=1, **kwargs):
    return await asyncio.wait_for(
        StageBase.wait_vote(state, voter_number, **kwargs),
        timeout=timeout,
    )


async def transfer_sheriff(state, voter_id, timeout=30):
    state.active_voters = [voter_id]
    await StageBase.enter(state, SheriffTransferStage, timeout)
    try:
        transfer_result = await wait_for_vote(state, timeout)
    except TimeoutError:
        transfer_result = -1

    state.set_sheriff(
        transfer_result
        if isinstance(transfer_result, int)
        and 0 <= transfer_result < state.pl_count
        else -1
    )


async def wait_for_speaker(state, speaker_id, duration, interrupt_on_detonation=False):
    """Wait for the current speaker or for a stage-specific detonation interrupt."""
    for _ in range(duration * 10):
        if interrupt_on_detonation and state.detonated_wolf != -1:
            raise DetonateInterrupt()
        if state.speech_ended or state.current_speaker != speaker_id:
            break
        await asyncio.sleep(0.1)
    state.speech_ended = False


def find_players(state, required_tags):
    return [
        player_id
        for player_id in range(state.pl_count)
        if all(tag in state.get_player_tags(player_id) for tag in required_tags)
    ]

async def handle_hunter_shoot(state, hunter_id):
    """处理猎人开枪逻辑"""
    if Tag.HUNTER in state.get_player_tags(hunter_id) and state.hunter_shootable:
        await broadcast_sound("gunshot")
        await broadcast_chat(f"玩家 {hunter_id} 是猎人，由于死亡，可以翻牌发动技能！")
        try:
            state.active_voters = [hunter_id]
            await StageBase.enter(state, HunterStage, 60, "HunterShoot", [])
            vote_result = await wait_for_vote(state, 60)
            
            if isinstance(vote_result, int) and vote_result >= 0 and vote_result < state.pl_count:
                await broadcast_chat(f"【砰！】猎人开枪带走了玩家 {vote_result}。")
                state.kill(vote_result)
                await broadcast_sound("death")
            else:
                await broadcast_chat("猎人选择了不开枪。")
        except TimeoutError:
            await broadcast_chat("操作超时，猎人没能开出这枪。")

async def handle_wolfking_shoot(state, wolfking_id):
    """处理狼王开枪逻辑"""
    if Tag.WOLFKING in state.get_player_tags(wolfking_id):
        if state.night_actions["witch_kill"] == wolfking_id:
             await broadcast_chat(f"玩家 {wolfking_id} 是狼王，但由于被毒杀，无法发动开枪技能。")
             return

        await broadcast_sound("gunshot")
        await broadcast_chat(f"玩家 {wolfking_id} 是狼王，由于死亡，可以翻牌发动技能！")
        try:
            state.active_voters = [wolfking_id]
            await StageBase.enter(state, WolfKingStage, 60, "WolfKingShoot", [])
            vote_result = await wait_for_vote(state, 60)
            
            if isinstance(vote_result, int) and vote_result >= 0 and vote_result < state.pl_count:
                await broadcast_chat(f"【砰！】狼王开枪带走了玩家 {vote_result}。")
                state.kill(vote_result)
                await broadcast_sound("death")
            else:
                await broadcast_chat("狼王选择了不开枪。")
        except TimeoutError:
            await broadcast_chat("操作超时，狼王没能开出这枪。")

class SheriffElectionStage(StageBase):
    async def result(state):
        if state.get_turn() != 1:
            return 0
        state.candidates = []
        state.active_voters = []
        await StageBase.enter(state, SheriffElectionStage, 15)
        await broadcast_chat("【警长竞选】想要上警竞选警长的玩家，请在 15 秒内点击“上警”确认。")
        
        await asyncio.sleep(15)
        candidates = state.candidates
        if not candidates:
            await broadcast_chat("无人上警，本局无警长。")
            return 0

        await broadcast_chat(f"参选玩家为：{candidates}。进入警上发言环节。")
        try:
            for pid in list(candidates):
                if pid not in state.candidates: continue
                state.current_speaker = pid
                state.speech_ended = False
                duration = 45
                await StageBase.enter(state, SheriffSpeechStage, duration, "SheriffSpeech")
                await broadcast_chat(f"现在由竞选玩家 {pid} 发言。退水请点击“弃权”。")
                await wait_for_speaker(
                    state,
                    pid,
                    duration,
                    interrupt_on_detonation=True,
                )
                if pid not in state.candidates:
                    break
            
            state.current_speaker = -1
            candidates = state.candidates
            if len(candidates) == 1:
                winner = candidates[0]
                await broadcast_chat(f"仅剩玩家 {winner} 参选，自动当选警长！")
                state.set_sheriff(winner)
                return 0
            elif not candidates:
                await broadcast_chat("候选人全部退水，本局无警长。")
                return 0

            voters = [i for i in range(state.pl_count) if i not in candidates and Tag.ALIVE in state.get_player_tags(i)]
            if not voters:
                await broadcast_chat("所有存活玩家均已上警，无法投票，本局无警长。")
                return 0
                
            state.active_voters = voters
            await StageBase.enter(state, SheriffVoteStage, 60, "SheriffVote")
            await broadcast_chat("发言结束，请警下玩家投票。")
            try:
                vote_result = await wait_for_vote(state, 60, len(voters), candidate_list=candidates)
            except TimeoutError:
                vote_result = -1
                await broadcast_chat("投票超时，未投票的玩家视为弃权。")
            finally:
                state.active_voters = []
            
            if isinstance(vote_result, int) and vote_result != -1:
                await broadcast_chat(f"竞选结束，玩家 {vote_result} 当选警长！")
                state.set_sheriff(vote_result)
            else:
                await broadcast_chat("由于平票或无人投票，本局无警长。")
        except DetonateInterrupt:
            await broadcast_chat("【自爆】由于狼人自爆，警徽消失，本局无警长。")
            return 0
        return 0


class SheriffVoteStage(StageBase):
    """警下玩家投票选出警长。"""

    def who_can_talk():
        return []


class SheriffSpeechStage(StageBase):
    def who_can_talk():
        return []


class DiscussionStage(StageBase):
    def who_can_talk():
        return []


class EliminationVoteStage(StageBase):
    def who_can_talk():
        return []


class SheriffTransferStage(StageBase):
    def who_can_talk():
        return []


class TestamentStage(StageBase):
    def who_can_talk():
        return []

class GuardStage(StageBase):
    def who_can_talk():
        return [Tag.GUARD, Tag.ALIVE]

    async def result(state):
        state.active_voters = []
        await broadcast_sound("night_fall")
        duration = 30
        await StageBase.enter(state, GuardStage, duration)
        voters = find_players(state, GuardStage.who_can_talk())
        if not voters:
            await asyncio.sleep(5); return 0
            
        guard_id = voters[0]
        state.active_voters = [guard_id]
        await send_personal_chat(guard_id, f"请选择要守护的目标（上轮：{state.last_guard_target}）：")
        try:
            vote_result = await wait_for_vote(state, duration)
            if isinstance(vote_result, int) and vote_result >= 0:
                if vote_result == state.last_guard_target:
                    await send_personal_chat(guard_id, "不能连守，操作无效。")
                else:
                    state.night_actions["guard_protect"] = vote_result
                    state.last_guard_target = vote_result
                    await send_personal_chat(guard_id, f"你守护了 {vote_result} 号玩家")
            else:
                state.last_guard_target = -1
        except TimeoutError:
            state.last_guard_target = -1
        return 0

class WereWolfStage(StageBase):
    def who_can_talk():
        return [Tag.WEREWOLF, Tag.WOLFKING, Tag.ALIVE]

    @staticmethod
    def voter_ids(state):
        return [
            player_id for player_id in range(state.pl_count)
            if Tag.ALIVE in state.get_player_tags(player_id)
            and (
                Tag.WEREWOLF in state.get_player_tags(player_id)
                or Tag.WOLFKING in state.get_player_tags(player_id)
            )
        ]
    
    async def result(state):
        duration = 60
        await broadcast_chat("请狼人先交流统一意见，再选择要杀谁")
        await StageBase.enter(state, WereWolfStage, duration)
        state.reset_night_actions() 
        try:
            state.active_voters = WereWolfStage.voter_ids(state)
            voter_number = len(state.active_voters)
            vote_result = await wait_for_vote(state, duration, voter_number)
            if isinstance(vote_result, list):
                vote_result = random.choice(vote_result)
            if vote_result != -1:
                state.night_actions["wolf_kill"] = vote_result
        except TimeoutError: pass
        return 0

class WitchStage(StageBase):
    def who_can_talk():
        return [Tag.WITCH, Tag.ALIVE]

    async def result(state):
        duration = 60
        await StageBase.enter(state, WitchStage, duration)
        voters = find_players(state, WitchStage.who_can_talk())
        if not voters:
            await asyncio.sleep(5); return 0
        
        witch_id = voters[0]
        state.active_voters = [witch_id]
        potion_used_tonight = False
        if not state.witch_save_used:
            target = state.night_actions["wolf_kill"]
            if target != -1 and target != witch_id:
                await send_personal_chat(witch_id, f"今晚 {target} 号中刀。要救吗？")
                try:
                    vote_result = await wait_for_vote(state, 30)
                    if vote_result == target:
                        state.night_actions["witch_save"] = target
                        state.witch_save_used = True
                        potion_used_tonight = True
                        await send_personal_chat(witch_id, f"你救活了 {target}")
                except TimeoutError: pass
        
        if not potion_used_tonight and not state.witch_kill_used:
            await send_personal_chat(witch_id, "要用毒药吗？")
            try:
                vote_result = await wait_for_vote(state, 30)
                if isinstance(vote_result, int) and vote_result >= 0:
                    state.night_actions["witch_kill"] = vote_result
                    state.witch_kill_used = True
                    await send_personal_chat(witch_id, f"你毒杀了 {vote_result}")
            except TimeoutError: pass
        return 0

class SeerStage(StageBase):
    def who_can_talk():
        return [Tag.SEER, Tag.ALIVE]

    async def result(state):
        duration = 30
        voters = find_players(state, SeerStage.who_can_talk())
        if not voters:
            await asyncio.sleep(5); return 0
        state.active_voters = voters
        await send_personal_chat(voters[0], "请选择要预言的玩家：")
        await StageBase.enter(state, SeerStage, duration)
        try:
            vote_result = await wait_for_vote(state, duration)
            if isinstance(vote_result, int) and vote_result != -1:
                is_wolf = Tag.WEREWOLF in state.get_player_tags(vote_result) or Tag.WOLFKING in state.get_player_tags(vote_result)
                await send_personal_chat(voters[0], f"{vote_result} 号是：{'狼人' if is_wolf else '好人'}")
        except TimeoutError: pass
        return 0

class HunterStage(StageBase):
    def who_can_talk():
        return [Tag.HUNTER, Tag.ALIVE]
    async def result(state):
        await StageBase.enter(state, HunterStage, 5)
        await asyncio.sleep(5)
        return 0

class WolfKingStage(StageBase):
    def who_can_talk():
        return [Tag.WOLFKING, Tag.ALIVE]
    async def result(state):
        await StageBase.enter(state, WolfKingStage, 5)
        await asyncio.sleep(5)
        state.settle_night()
        return 0

class DayStage(StageBase):
    def who_can_talk():
        return [Tag.ALIVE]
    
    async def result(state):
        state.active_voters = []
        await StageBase.enter(state, DayStage, 0, announce=False)
        state.settle_night()
        await broadcast_sound("day_break")
        try:
            killed_ids = state.last_night_killed
            if killed_ids:
                deaths = ", ".join(map(str, killed_ids))
                await broadcast_chat(f"昨晚，玩家 {deaths} 牺牲了。")
                await broadcast_sound("death")
                for pid in killed_ids:
                    if Tag.HUNTER in state.get_player_tags(pid) and pid != state.night_actions["witch_kill"]:
                        await handle_hunter_shoot(state, pid)
                    if Tag.WOLFKING in state.get_player_tags(pid) and pid != state.night_actions["witch_kill"]:
                        await handle_wolfking_shoot(state, pid)
                
                for pid in killed_ids:
                    if pid == state.sheriff_id:
                        await broadcast_chat("【重要】警长牺牲了！请移交或撕掉警徽。")
                        await transfer_sheriff(state, pid)

                testament_ids = [pid for pid in killed_ids if pid != state.night_actions["witch_kill"] and state.get_turn() == 1]
                if testament_ids:
                    await broadcast_chat("请死亡玩家发表遗言。")
                    for pid in testament_ids:
                        state.active_voters = []
                        state.current_speaker = pid
                        state.speech_ended = False
                        await StageBase.enter(state, TestamentStage, 30, "Testament")
                        await wait_for_speaker(state, pid, 30)
                    state.current_speaker = -1
                state.last_night_killed = []
            else:
                await broadcast_chat("昨晚是一个平安夜。")

            if state.check() != 0:
                await broadcast_chat(f"游戏结束！获胜状态{state.check()}")
                return 1

            await broadcast_chat("进入白天讨论环节。")
            alive_players = [i for i in range(state.pl_count) if Tag.ALIVE in state.get_player_tags(i)]
            if state.sheriff_id != -1 and state.sheriff_id in alive_players:
                idx = alive_players.index(state.sheriff_id)
                alive_players = alive_players[idx+1:] + alive_players[:idx+1]

            for pid in alive_players:
                if state.detonated_wolf != -1: raise DetonateInterrupt()
                state.current_speaker = pid
                state.active_voters = []
                state.speech_ended = False
                duration = 60
                await StageBase.enter(state, DiscussionStage, duration, "Discussion")
                await broadcast_chat(f"现在由玩家 {pid} 发言。")
                await wait_for_speaker(state, pid, duration)
            state.current_speaker = -1

            await broadcast_chat("讨论结束，开始处决投票。")
            duration = 60
            state.active_voters = [i for i in range(state.pl_count) if Tag.ALIVE in state.get_player_tags(i)]
            await StageBase.enter(state, EliminationVoteStage, duration, "EliminationVote")
            voter_number = state.count_players_with_tags(DayStage.who_can_talk())
            try:
                vote_result = await wait_for_vote(state, duration, voter_number, weighted=True)
            except TimeoutError:
                vote_result = -1
                await broadcast_chat("投票超时，未投票的玩家视为弃权。")
            finally:
                state.active_voters = []
            
            if isinstance(vote_result, int) and vote_result != -1:
                await broadcast_chat(f"玩家 {vote_result} 被处决。")
                await broadcast_sound("death")
                state.kill(vote_result)
                if Tag.HUNTER in state.get_player_tags(vote_result): await handle_hunter_shoot(state, vote_result)
                if Tag.WOLFKING in state.get_player_tags(vote_result): await handle_wolfking_shoot(state, vote_result)
                
                if vote_result == state.sheriff_id:
                    await broadcast_chat("【重要】警长被处决！请移交或撕掉警徽。")
                    await transfer_sheriff(state, vote_result)

                if state.get_turn() == 1:
                    await broadcast_chat("请被处决玩家发表遗言。")
                    state.active_voters = []
                    await StageBase.enter(state, TestamentStage, 30, "Testament")
                    state.current_speaker = vote_result
                    await asyncio.sleep(30)
                    state.current_speaker = -1

                if state.check() != 0:
                    await broadcast_chat(f"游戏结束！获胜状态{state.check()}")
                    return 1
            
        except DetonateInterrupt:
            await broadcast_chat("阶段中断，立即入夜。")
            await broadcast_sound("detonate")
            
        state.add_turn()
        return 0
