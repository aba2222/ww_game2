# 星穹议会 · 月蚀列车 | Astral Council（WW_GAME v4.0）

免 Token 即开即玩的崩坏：星穹铁道风格 AI 狼人杀网页游戏，支持真人与 12 位二游角色 AI / 外部大模型（OpenAI 兼容接口）同桌博弈。

## 核心特性

- **免 Token 多房间架构**：打开即输入昵称一键建房、观战全 AI 对局或输入 4 位房间号加入，支持大厅换座、自由选角（12 角色唯一互换）、预约身份、房主掉线 30s 自动顺延与空闲房间自动 TTL 回收。
- **14 大角色、8 套预设版型与自定义版型构建器**（参考 `xiokuai/werewolf-guide`）：
  - 角色：狼人、狼王、白狼王、狼美人、假面、预言家、女巫、猎人、守卫、白痴、守墓人、摄梦人、舞者、村民。
  - 版型：`6p`、`9p`、`12p_idiot`、`12p`、`12p_wwk`、`12p_beauty`（狼美人守墓人）、`12p_dream`（摄梦人狼王）、`12p_masquerade`（假面舞会），另有内联自定义版型构建器与本地模板保存。
- **崩铁风格视觉、14 张光锥身份卡与 12 位二游立绘**：
  - 黑曜黄铜玻璃质感与星穹列车观测车厢昼夜双静态背景切换，纯 `transform`/`opacity` 零闪烁动效。
  - 全 14 张 2:3 命途光锥身份卡（3D 倾斜与全息流光、开局翻牌演出、终局双卡揭晓）及全 12 位 `864x1152` 二游角色立绘（爱莉希雅、流萤、芙宁娜、今汐、卡芙卡、阿米娅、星见雅、砂狼白子、守岸人、黄泉、维尔汀、雷电将军），角色形象与秘密身份严格解耦。
  - 列车阶段轨 `PhaseRail`、快进/重连摘要补读卡片 `CatchUpPanel`、技能 Cut-In、星海跃迁/破晓/PK 转场、五态聚光灯表情演出及四总线 Web Audio 动态声场。
- **严谨状态机与防泄露设计**：
  - `NightResolution` 冻结夜间结果（警上自爆不再吞首夜刀/毒）、FIFO 死亡结算队列（同批合并死因与狼美人殉情）、连锁技能结束后立刻判胜跳过无意义遗言。
  - 可配置规则：议会质询（`CHALLENGE_RESPONSE`）、双爆吞警徽、白狼王带走猎人禁枪、首夜倒牌者能否上警、女巫首夜自救、屠边/屠城。
  - 竞技夜间遮罩、独立客户端 `seq` 环形缓冲增量同步与 `action_ack`（`accepted`/`duplicate`/`rejected`）。
- **智能 AI 引擎与推理证据链（v4.0）**：
  - 四层观察者过滤记忆 + `BeliefTracker` 个人信念演化与无证据大幅改口统计 + 狼队两段式夜间协商（Proposal → Commit 统一刀口）。
  - 三档 AI 行为强度预设（见习乘客 / 正式议员 / 星穹仲裁者），支持按座位绑定独立大模型（多模型混战）与 `POST /api/ai/test` 连通测试。
  - 智库档案五标签（记录 / 承诺与矛盾冲突 / 双座位并排对照 / 票型 / 私人笔记），支持引用公开证据发起「议会质询」。
  - `POST /api/benchmark/run` 内置 7 场景 AI 评测与信念一致性指标。
- **结算、复盘与命运岔轨**：
  - 单人局统一 `GameClock` 节奏控制条（暂停/继续、1x/2x/4x/极速、跳到我的行动、出局后上帝视角）。
  - 确定性个人战绩与名场面「星轨结算」卡（支持导出脱敏 PNG 战报图）、4-Tab 终局全知复盘（双卡揭晓、夜行与时间线、票型与 AI 思路、命运岔轨）及 JSON / Markdown 战报导出。
  - 单人局自动保存决策前检查点，支持「命运岔轨」平行分支推演（`POST /api/rooms/{code}/branch`，零未来信息泄露）。
  - 内置 `GameTrace` 确定性回放引擎与 4 套 Golden Games 回归测试。

## 启动方式

```bash
# 1. 构建前端静态资源
cd frontend
npm install
npm run build
cd ..

# 2. 启动后端服务
pip install -r requirements.txt
uvicorn main:app --reload
```

访问 `http://127.0.0.1:8000` 即可游玩（首页亦提供离线演示剧场）；`/admin` 为房间巡检与法官广播面板。

## 前端开发与构建

```bash
cd frontend
npm run dev      # 开发热更新（自动代理 /api 与 /ws 到 127.0.0.1:8000）
npm run typecheck
npm run build    # 构建产物输出到 frontend/dist/
```

## 测试

```bash
python -m unittest discover -s tests -v   # 39 条单元/E2E/Golden Games 回归测试
npm run check:vue
```
