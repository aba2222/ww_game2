import asyncio
import json
from pathlib import Path
import traceback
import websockets
import os
from openai import AsyncOpenAI

client = AsyncOpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com")

SYSTEM_PROMPT = Path(
    Path(__file__).parent / "new_prompt.txt"
).read_text(encoding="utf-8")

class AIPlayer:
    def __init__(self, player_id, uri):
        self.player_id = player_id
        self.uri = uri
        self.game_memory = []
        self.game_state = {}
        self.tag = []
        self.saved_msg = []

    async def run(self):
        try:
            async with websockets.connect(self.uri) as ws:
                print("AI has connected")
                while True:
                    message = await ws.recv()

                    decision = await self.handle_message(message)

                    if decision:
                        await ws.send(
                            json.dumps(decision, ensure_ascii=False)
                        )
        except asyncio.CancelledError:
            print("AI任务已取消")
            raise

    async def handle_message(self, message):
        msg = json.loads(message)
        if msg.get("type") == "sync":
            self.game_state = msg
            self.tag = msg["players"][self.player_id]["tags"]
            return None
        if msg.get("type") == "stage_start":
            self.game_state["current_stage"] = msg.get("stage")
            self.game_state["current_speaker"] = msg.get("speaker")
        if msg.get("type") == "sound":
            return None
        #自己不用处理自己的发言
        if msg.get("type") == "chat" and msg.get("player") == self.player_id:
            return None

        # 没有轮到自己就不用发言
        if self.game_state["current_stage"] in ("DiscussionStage", "Discussion", "SheriffSpeech"):
            if self.game_state["current_speaker"] not in (self.player_id, -1):
                self.saved_msg.append(message)
                return None
        result_text = await self.ask_ai(message)
        result = json.loads(result_text)

        new_memories = result.get("new_memories", [])

        for memory in new_memories:
            self.game_memory.append(memory)

        return result.get("action")

    async def ask_ai(self, message):
        system_prompt = f"""
{SYSTEM_PROMPT}
{self.get_special_prompt()}
我的ID:
{self.player_id}
我的初始身份:
{json.dumps(self.tag, ensure_ascii=False)}
当前游戏记忆:
{json.dumps(self.game_memory, ensure_ascii=False)}
当前游戏状态：
{json.dumps(self.game_state, ensure_ascii=False)}
"""

        user_prompt = f"""
新游戏输入：
{self.saved_msg}
{message}
"""
        response = await client.chat.completions.create(
                model="deepseek-flash",
                messages = [{"role": "system", "content": system_prompt},
                           {"role": "user", "content": user_prompt}],
                response_format={
                    'type': 'json_object'
                },
                #reasoning_effort="low",
                extra_body={"thinking": {"type": "disabled"}}
        )

        self.saved_msg = []
        print(f"Usage:{response.usage}")
        print(f"Content:{response.choices[0].message.content}")
        return response.choices[0].message.content

    def get_reasoning_config(self):
        state = self.game_state["current_stage"]

        if state == "Waiting":
            return "disabled"

        return "enabled"

    def get_special_prompt(self):
        if "WOLFKING" in self.tag or "WEREWOLF" in self.tag:
            return Path(
                Path(__file__).parent / "ww_prompt.txt"
            ).read_text(encoding="utf-8")

        return ""

id = int(input("请输入ID："))
token = input("请输入Token：")

ai = AIPlayer(
    player_id=id,
    uri=f"wss://2ef98564.r50.cpolar.top/ws/{id}?token={token}"
)

try:
    asyncio.run(ai.run())
except KeyboardInterrupt:
    print("AI已退出")
except Exception as e:
    print(f"遇到错误：{e}")
    traceback.print_exc()
finally:
    print(f"游戏记忆：{ai.game_memory}")
