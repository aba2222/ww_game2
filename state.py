import asyncio
import json
import logging

from constants import Tag
from player import manager
from protocol import MessageType, ProtocolPermissions, StageName, stage_name

class GameState:
    def __init__(self, players):
        self.__turn = 1
        self.__players = players
        self.vote = [-1] * len(players)
        self.voted_player = 0
        self.pl_count = len(players)
        self.current_stage = None
        self.last_night_killed = []
        self.message_history = []
        self.admin_message_history = []
        self.witch_save_used = False
        self.witch_kill_used = False
        self.night_actions = {
            "wolf_kill": -1,
            "witch_save": -1,
            "witch_kill": -1,
            "guard_protect": -1,
        }
        self.last_guard_target = -1 # 守卫不能连续两晚守同一人
        self.hunter_shootable = True # 猎人是否能开枪（被毒不能开枪）
        self.players_with_testament = [] # 记录有遗言权的死者ID
        self.current_speaker = -1 # 当前发言者ID，-1表示自由发言或非发言阶段
        self.speech_ended = False # 当前发言者是否主动结束发言
        self.sheriff_id = -1 # 警长ID，-1表示无警长
        self.detonated_wolf = -1 # 记录当前自爆的狼人ID，-1表示无自爆
        self.candidates = [] # 警长竞选候选人名单
        self.active_voters = [] # 当前环节需要投票的人员名单
        self.win_rule = 1 # 获胜规则，0为屠边，1为屠城

        self._current_stage = None

    @property
    def current_stage(self):
        return self._current_stage

    @current_stage.setter
    def current_stage(self, stage):
        if isinstance(stage, StageName):
            self._current_stage = stage
            return
        name = stage_name(stage)
        try:
            self._current_stage = StageName(name)
        except ValueError:
            self._current_stage = stage

    def set_sheriff(self, player_id):
        """设置警长"""
        self.sheriff_id = player_id

    def get_vote_weight(self, player_id):
        """获取玩家投票权重：警长为 1.5，其他为 1.0"""
        return 1.5 if player_id == self.sheriff_id else 1.0

    def reset_night_actions(self):
        """重置夜晚行动记录"""
        self.night_actions = {
            "wolf_kill": -1,
            "witch_save": -1,
            "witch_kill": -1,
            "guard_protect": -1,
        }
        self.detonated_wolf = -1 # 入夜后重置自爆状态

    def settle_night(self):
        """结算夜晚的所有行动，计算最终死亡名单"""
        killed_this_night = set()
        
        wolf_target = self.night_actions["wolf_kill"]
        witch_save = self.night_actions["witch_save"]
        witch_kill = self.night_actions["witch_kill"]
        guard_protect = self.night_actions["guard_protect"]
        
        # 1. 处理狼刀、解药和守护
        if wolf_target != -1:
            # 同守同救 (奶穿) 逻辑：守卫守了且女巫救了，人还是会死
            if wolf_target == guard_protect and wolf_target == witch_save:
                logging.info(f"Player {wolf_target} was milked-through (Guard + Witch) and died.")
                killed_this_night.add(wolf_target)
            # 正常守护成功
            elif wolf_target == guard_protect:
                logging.info(f"Player {wolf_target} was protected by Guard.")
            # 正常解药救成功
            elif wolf_target == witch_save:
                logging.info(f"Player {wolf_target} was saved by Witch.")
            # 无人保护
            else:
                killed_this_night.add(wolf_target)
        
        # 2. 处理毒药 (毒药无视守护)
        if witch_kill != -1:
            killed_this_night.add(witch_kill)
            # 被毒杀的猎人不能开枪
            if Tag.HUNTER in self.get_player_tags(witch_kill):
                self.hunter_shootable = False
                logging.info(f"Hunter {witch_kill} was poisoned and lost shooting ability.")
            
        # 3. 执行死亡
        self.last_night_killed = list(killed_this_night)
        for pid in self.last_night_killed:
            self.kill(pid)
            
        return self.last_night_killed

    def get_snapshot(self, player_id):
        """获取当前游戏快照用于断线重连同步"""
        players_info = []
        for i in range(self.pl_count):
            players_info.append({
                "id": i,
                "alive": Tag.ALIVE in self.get_player_tags(i),
                "sheriff": i == self.sheriff_id,
                "tags": [tag.name for tag in self.get_player_tags(i)] if i == player_id else [] # 只发自己的身份标签
            })
        
        return {
            "type": "sync",
            "player_id": player_id,
            "current_stage": stage_name(self.current_stage),
            "turn": self.__turn,
            "players": players_info,
            "history": self.message_history[-10:],
            "detonated_wolf": self.detonated_wolf,
            "current_speaker": self.current_speaker
        }
    
    async def start_stage(self, stage_name, duration, tags=None):
        """通知前端一个新阶段开始，包含倒计时信息"""
        msg = {
            "type": "stage_start",
            "stage": stage_name,
            "duration": duration,
            "speaker": self.current_speaker,
            "allowed_tags": [tag.name for tag in tags] if tags else []
        }
        await manager.broadcast(json.dumps(msg))
    
    def get_turn(self):
        return self.__turn
    
    def add_turn(self):
        self.__turn += 1
    
    def kill(self, id):
        if 0 <= id < self.pl_count:
            self.__players[id].die()
            self._schedule_tag_update(id)
    
    def revive(self, id):
        if 0 <= id < self.pl_count:
            self.__players[id].revive()
            self._schedule_tag_update(id)

    def _schedule_tag_update(self, id):
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self._push_tag_update(id))

    async def _push_tag_update(self, id):
        snapshot = self.get_snapshot(id)
        await manager.send_personal_message(json.dumps(snapshot, ensure_ascii=False), id)

    def reset_votes(self):
        self.vote = [-1] * self.pl_count
        self.voted_player = 0

    def get_player_tags(self, id):
        return self.__players[id].get_tags();

    def count_players_with_tags(self, tags):
        """计算同时拥有所有给定标签的玩家数量"""
        count = 0
        for i in range(self.pl_count):
            player_tags = self.get_player_tags(i)
            if all(tag in player_tags for tag in tags):
                count += 1
        return count

    def check(self):
        """检查胜负条件。返回 0 继续，1 好人胜，2 狼人胜 (采用屠边规则)"""
        wolves_alive : int = 0
        gods_alive : int = 0
        villagers_alive : int = 0

        for i in range(self.pl_count):
            tags = self.get_player_tags(i)
            if Tag.ALIVE not in tags:
                continue
            
            if Tag.WEREWOLF in tags or Tag.WOLFKING in tags:
                wolves_alive += 1
            elif Tag.GOD in tags:
                gods_alive += 1
            elif Tag.VILLAGER in tags:
                villagers_alive += 1
        
        # 1. 如果狼人全灭，好人获胜
        if wolves_alive == 0:
            logging.info("Good people won the game! All wolves eliminated.")
            return 1
            
        # 2. 如果神职全灭 或 平民全灭，狼人获胜 (屠边规则)
        if self.win_rule == 0:
            if gods_alive == 0:
                logging.info("Werewolves won the game! All gods eliminated.")
                return 2
            if villagers_alive == 0:
                logging.info("Werewolves won the game! All villagers eliminated.")
                return 2
        # 屠城规则：狼人数量>=好人数量，则狼人获胜
        else:
            # FIXME!!! It's bool!!!
            if wolves_alive >= gods_alive + villagers_alive:
                return 2    

        return 0
    
    async def get_new_message(self, player_id : int, data : str):
        try:
            msg = json.loads(data)
        except json.JSONDecodeError:
            logging.warning(f"Invalid JSON received from player {player_id}")
            return

        if not isinstance(msg, dict) or not isinstance(msg.get("type"), str):
            logging.warning(f"Invalid message from player {player_id}")
            return

        player_tags = self.get_player_tags(player_id)
        
        if Tag.ALIVE not in player_tags:
            if not ProtocolPermissions.can_send_while_dead(self, player_id):
                logging.info(f"Dead player {player_id} attempted to send a message without permission")
                return

        message_type = msg["type"]
        if message_type == MessageType.CHAT:
            await self._handle_chat(player_id, msg)
        elif message_type == MessageType.END_SPEECH:
            self._handle_end_speech(player_id)
        elif message_type == MessageType.VOTE:
            await self._handle_vote(player_id, msg, player_tags)
        elif message_type == MessageType.DETONATE:
            await self._handle_detonate(player_id, player_tags)

    async def _handle_chat(self, player_id, msg):
        if not isinstance(msg.get("msg"), str):
            logging.warning(f"Invalid chat message from player {player_id}")
            return
        if not ProtocolPermissions.can_chat(self, player_id):
            logging.info(f"Player {player_id} attempted to speak out of turn")
            return

        logging.info(f"{player_id}: {msg['msg']}")
        msg["player"] = player_id
        formatted_msg = json.dumps(msg)
        self.admin_message_history.append({
            **msg,
            "scope": "public",
            "at": asyncio.get_running_loop().time(),
        })

        if stage_name(self.current_stage) == StageName.WEREWOLF.value:
            wolf_team_ids = [
                target_id for target_id in range(self.pl_count)
                if Tag.ALIVE in self.get_player_tags(target_id)
                and (
                    Tag.WEREWOLF in self.get_player_tags(target_id)
                    or Tag.WOLFKING in self.get_player_tags(target_id)
                )
            ]
            await asyncio.gather(*(
                manager.send_personal_message(formatted_msg, target_id)
                for target_id in wolf_team_ids
            ))
            self.admin_message_history[-1]["scope"] = "wolf_team"
            self.admin_message_history[-1]["recipients"] = wolf_team_ids
            return

        self.message_history.append(msg)
        await manager.broadcast(formatted_msg)

    def _handle_end_speech(self, player_id):
        if ProtocolPermissions.can_end_speech(self, player_id):
            self.speech_ended = True

    async def _handle_vote(self, player_id, msg, player_tags):
        if self.current_stage is None:
            return

        target = msg.get("target", -1)
        current_stage = stage_name(self.current_stage)

        if target == -99 and current_stage == StageName.SHERIFF_ELECTION.value:
                if Tag.ALIVE not in player_tags:
                    logging.info(f"Dead player {player_id} attempted to register for sheriff election")
                    return
                if player_id not in self.candidates:
                    self.candidates.append(player_id)
                    await manager.broadcast(json.dumps({"type": "chat", "player": "System", "msg": f"玩家 {player_id} 已报名竞选警长。"}))
                return

        if target == -2 and current_stage in {
            StageName.SHERIFF_ELECTION.value,
            StageName.SHERIFF_SPEECH.value,
        }:
            if player_id == self.current_speaker and player_id in self.candidates:
                self.candidates.remove(player_id)
                await manager.broadcast(json.dumps({"type": "chat", "player": "System", "msg": f"玩家 {player_id} 宣布退水，退出竞选。"}))
            return

        if self.vote[player_id] != -1:
            logging.info(f"{player_id} attempted to vote again")
            return

        if player_id not in self.active_voters:
            logging.info(f"Player {player_id} attempted to vote without proper tags/permission")
            return

        if not isinstance(target, int) or isinstance(target, bool):
            logging.info(f"Player {player_id} selected non-integer target {target}")
            return
        if target != -2 and (target < 0 or target >= self.pl_count):
            logging.info(f"Player {player_id} selected invalid target {target}")
            return
        if target != -2 and Tag.ALIVE not in self.get_player_tags(target):
            logging.info(f"Player {player_id} selected dead target {target}")
            return

        logging.info(f"{player_id} voted {target}")
        self.vote[player_id] = target
        self.voted_player += 1

    async def _handle_detonate(self, player_id, player_tags):
        if ProtocolPermissions.can_detonate(self, player_id, player_tags):
            self.detonated_wolf = player_id
            await manager.broadcast(json.dumps({"type": "chat", "player": "System", "msg": f"【！！！】玩家 {player_id} 翻牌自爆！当前阶段立即终止。"}))
            self.kill(player_id)

    async def send_message(self, text, tags):
        tasks = []
        for i in range(self.pl_count):
            player_tags = self.get_player_tags(i)
            if not all(tag in player_tags for tag in tags):
                continue
            msg_obj = {"type": "chat", "player": "System", "msg": text}
            msg = json.dumps(msg_obj)
            if i == 0:
                self.message_history.append(msg_obj)
            tasks.append(manager.send_personal_message(msg, self.__players[i].id))
        if tasks:
            await asyncio.gather(*tasks)
