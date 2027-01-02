from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set


class Role(str, Enum):
    WOLF = "wolf"
    WOLF_KING = "wolf_king"
    WHITE_WOLF_KING = "white_wolf_king"
    WOLF_BEAUTY = "wolf_beauty"
    MASQUERADE = "masquerade"
    SEER = "seer"
    WITCH = "witch"
    HUNTER = "hunter"
    GUARD = "guard"
    IDIOT = "idiot"
    GRAVEKEEPER = "gravekeeper"
    DREAMCATCHER = "dreamcatcher"
    DANCER = "dancer"
    VILLAGER = "villager"


class Phase(str, Enum):
    LOBBY = "lobby"
    REVEAL = "reveal"
    NIGHT_ACTION = "night_action"
    NIGHT_DREAMCATCHER = "night_dreamcatcher"
    NIGHT_DANCER = "night_dancer"
    NIGHT_MASQUERADE_CHECK = "night_masquerade_check"
    NIGHT_MASQUERADE_MASK = "night_masquerade_mask"
    NIGHT_GUARD = "night_guard"
    NIGHT_WOLF = "night_wolf"
    NIGHT_WOLF_BEAUTY = "night_wolf_beauty"
    NIGHT_WITCH = "night_witch"
    NIGHT_SEER = "night_seer"
    NIGHT_GRAVEKEEPER = "night_gravekeeper"
    SHERIFF_SIGNUP = "sheriff_signup"
    SHERIFF_SPEECH = "sheriff_speech"
    SHERIFF_VOTE = "sheriff_vote"
    SHERIFF_PK_SPEECH = "sheriff_pk_speech"
    SHERIFF_PK_VOTE = "sheriff_pk_vote"
    SHERIFF_ORDER = "sheriff_order"
    DAY_ANNOUNCE = "day_announce"
    SHOOT_HUNTER = "shoot_hunter"
    SHOOT_WOLF_KING = "shoot_wolf_king"
    SHOOT_WHITE_WOLF = "shoot_white_wolf"
    SHERIFF_TRANSFER = "sheriff_transfer"
    TESTAMENT = "testament"
    DAY_SPEECH = "day_speech"
    CHALLENGE_RESPONSE = "challenge_response"
    DAY_VOTE = "day_vote"
    DAY_PK_SPEECH = "day_pk_speech"
    DAY_PK_VOTE = "day_pk_vote"
    GAME_OVER = "game_over"


class DeathCause(str, Enum):
    WOLF_KILL = "wolf_kill"
    POISON = "poison"
    EXILE = "exile"
    HUNTER_SHOT = "hunter_shot"
    WOLF_KING_SHOT = "wolf_king_shot"
    WHITE_WOLF_DRAG = "white_wolf_drag"
    DETONATE = "detonate"
    GUARD_WITCH_CONFLICT = "guard_witch_conflict"
    DREAM_LINK = "dream_link"
    DREAM_OVERDOSE = "dream_overdose"
    CHARM_LINK = "charm_link"
    DANCE_ELIMINATION = "dance_elimination"


DEATH_CAUSE_LABELS: Dict[DeathCause, str] = {
    DeathCause.WOLF_KILL: "夜晚出局",
    DeathCause.POISON: "夜晚出局",
    DeathCause.GUARD_WITCH_CONFLICT: "夜晚出局",
    DeathCause.DREAM_LINK: "夜晚出局",
    DeathCause.DREAM_OVERDOSE: "夜晚出局",
    DeathCause.EXILE: "放逐出局",
    DeathCause.HUNTER_SHOT: "被猎人带走",
    DeathCause.WOLF_KING_SHOT: "被狼王带走",
    DeathCause.WHITE_WOLF_DRAG: "被白狼王带走",
    DeathCause.DETONATE: "翻牌自爆",
    DeathCause.CHARM_LINK: "殉情出局",
    DeathCause.DANCE_ELIMINATION: "夜晚出局",
}


@dataclass
class NightResolution:
    night_id: int
    deaths: Dict[int, Set[DeathCause]] = field(default_factory=dict)
    wolf_target: Optional[int] = None
    guard_target: Optional[int] = None
    witch_save: Optional[int] = None
    witch_poison: Optional[int] = None
    dream_target: Optional[int] = None
    charm_target: Optional[int] = None
    dance_pool: List[int] = field(default_factory=list)
    mask_target: Optional[int] = None
    gravekeeper_verdict: Optional[Dict[str, Any]] = None
    applied: bool = False
    announced: bool = False


@dataclass
class DeathEvent:
    event_id: str
    seat_id: int
    causes: Set[DeathCause] = field(default_factory=set)
    source_id: Optional[int] = None
    batch_id: int = 0


ROLE_INFO: Dict[Role, Dict[str, str]] = {
    Role.WOLF: {
        "name": "狼人",
        "team": "wolf",
        "faction": "狼人阵营",
        "tip": "夜晚与狼队友密聊并统一落刀；白天或警长竞选阶段可翻牌自爆。",
    },
    Role.WOLF_KING: {
        "name": "狼王",
        "team": "wolf",
        "faction": "狼人阵营",
        "tip": "夜晚参与狼队落刀；被放逐或被猎人带走时可开枪带走一人，自爆或被毒不可开枪。",
    },
    Role.WHITE_WOLF_KING: {
        "name": "白狼王",
        "team": "wolf",
        "faction": "狼人阵营",
        "tip": "夜晚与狼队落刀；白天或警上主动翻牌自爆时可带走一名存活玩家，被放逐或被毒不可开枪。",
    },
    Role.WOLF_BEAUTY: {
        "name": "狼美人",
        "team": "wolf",
        "faction": "狼人阵营",
        "tip": "夜晚参与狼队落刀后可魅惑一名非狼玩家；狼美人出局时被魅惑者殉情且不可开枪，狼美人不可自爆。",
    },
    Role.MASQUERADE: {
        "name": "假面",
        "team": "wolf",
        "faction": "狼人阵营",
        "tip": "独狼不入狼队、不可自爆、免疫女巫毒药；第2夜起在舞者后睁眼查验1人是否在舞池，并可为1人戴面具（不可连戴）反转其舞池结算阵营；普狼全出局后接刀。",
    },
    Role.SEER: {
        "name": "预言家",
        "team": "god",
        "faction": "好人神职",
        "tip": "每晚查验一名存活玩家的阵营（金水 / 查杀），第一天通常上警报验人并留警徽流。",
    },
    Role.WITCH: {
        "name": "女巫",
        "team": "god",
        "faction": "好人神职",
        "tip": "拥有解药与毒药各一瓶，每晚最多用一瓶；同守同救会奶穿，被毒者不可开枪。",
    },
    Role.HUNTER: {
        "name": "猎人",
        "team": "god",
        "faction": "好人神职",
        "tip": "非被毒杀、殉情或梦死出局时可翻牌开枪带走一名存活玩家。",
    },
    Role.GUARD: {
        "name": "守卫",
        "team": "god",
        "faction": "好人神职",
        "tip": "每晚守护一名存活玩家免受狼刀，不能连续两晚守护同一目标；同守同救会奶穿。",
    },
    Role.IDIOT: {
        "name": "白痴",
        "team": "god",
        "faction": "好人神职",
        "tip": "白天被放逐投票出局时自动翻牌免死并公开身份，此后失去投票权与警长资格，但仍可发言。",
    },
    Role.GRAVEKEEPER: {
        "name": "守墓人",
        "team": "god",
        "faction": "好人神职",
        "tip": "从第 2 夜起自动得知上一个白天被放逐出局的玩家属于好人还是狼人阵营。",
    },
    Role.DREAMCATCHER: {
        "name": "摄梦人",
        "team": "god",
        "faction": "好人神职",
        "tip": "每晚令一名玩家入梦免疫狼刀与毒药；摄梦人夜死则梦游者连带死亡，连续两晚摄同一人则其梦死。",
    },
    Role.DANCER: {
        "name": "舞者",
        "team": "god",
        "faction": "好人神职",
        "tip": "免疫女巫毒药；第2夜起每晚选3名未共舞玩家入舞池（每人限一次），阵营少数者出局，舞者自参时舞池3人免疫当夜狼刀。",
    },
    Role.VILLAGER: {
        "name": "村民",
        "team": "villager",
        "faction": "好人平民",
        "tip": "无夜间技能，通过白天听发言、盘逻辑与放逐投票帮助好人阵营获胜。",
    },
}


def _zero_roles(**overrides: int) -> Dict[str, int]:
    base = {r.value: 0 for r in Role}
    base.update(overrides)
    return base


PRESETS: Dict[str, Dict] = {
    "6p": {
        "label": "6人快节奏局",
        "desc": "1狼 1狼王 · 预女守 · 1民",
        "player_count": 6,
        "roles": _zero_roles(wolf=1, wolf_king=1, seer=1, witch=1, guard=1, villager=1),
    },
    "9p": {
        "label": "9人标准预女猎",
        "desc": "3狼 · 预女猎 · 3民",
        "player_count": 9,
        "roles": _zero_roles(wolf=3, seer=1, witch=1, hunter=1, villager=3),
    },
    "12p_idiot": {
        "label": "12人标准预女猎白",
        "desc": "4狼 · 预女猎白 · 4民",
        "player_count": 12,
        "roles": _zero_roles(wolf=4, seer=1, witch=1, hunter=1, idiot=1, villager=4),
    },
    "12p": {
        "label": "12人预女猎守狼王",
        "desc": "3狼 1狼王 · 预女猎守 · 4民",
        "player_count": 12,
        "roles": _zero_roles(wolf=3, wolf_king=1, seer=1, witch=1, guard=1, hunter=1, villager=4),
    },
    "12p_wwk": {
        "label": "12人预女猎守白狼王",
        "desc": "3狼 1白狼王 · 预女猎守 · 4民",
        "player_count": 12,
        "roles": _zero_roles(wolf=3, white_wolf_king=1, seer=1, witch=1, guard=1, hunter=1, villager=4),
    },
    "12p_beauty": {
        "label": "12人狼美人守墓人",
        "desc": "3狼 1狼美人 · 预女猎守墓 · 4民",
        "player_count": 12,
        "roles": _zero_roles(wolf=3, wolf_beauty=1, seer=1, witch=1, hunter=1, gravekeeper=1, villager=4),
    },
    "12p_dream": {
        "label": "12人摄梦人狼王",
        "desc": "3狼 1狼王 · 预女猎摄梦 · 4民",
        "player_count": 12,
        "roles": _zero_roles(wolf=3, wolf_king=1, seer=1, witch=1, hunter=1, dreamcatcher=1, villager=4),
    },
    "12p_masquerade": {
        "label": "12人假面舞会",
        "desc": "3狼 1假面 · 预女白舞 · 4民",
        "player_count": 12,
        "roles": _zero_roles(wolf=3, masquerade=1, seer=1, witch=1, idiot=1, dancer=1, villager=4),
    },
}


# 12 fixed anime characters (appearance & personality strictly decoupled from game role!)
ANIME_CHARACTERS: List[Dict[str, str]] = [
    {"id": "rin", "name": "爱莉希雅", "title": "崩坏3 · 无瑕之人", "style": "热情明朗、感染力极强，擅长凝聚好人视角与敏锐点破矛盾", "trait": "empathetic"},
    {"id": "sumi", "name": "流萤", "title": "星穹铁道 · 格拉默铁骑", "style": "温和坚定、观察细致，善于捕捉语气停顿与站边变化", "trait": "intuitive"},
    {"id": "ao", "name": "芙宁娜", "title": "原神 · 众水女王", "style": "表现力十足、戏剧感强，擅长带节奏施压与检验对手反应", "trait": "probing"},
    {"id": "yuzu", "name": "今汐", "title": "鸣潮 · 今州令尹", "style": "条理清晰、大局观强，习惯按时间轴整理焦点位与票型", "trait": "structured"},
    {"id": "ritsu", "name": "卡芙卡", "title": "星穹铁道 · 星核猎手", "style": "从容神秘、反逻辑推理，擅长心理博弈与精准试探", "trait": "trickster"},
    {"id": "shio", "name": "阿米娅", "title": "明日方舟 · 罗德岛领袖", "style": "沉稳温和、注重全场平衡，善于倾听后置位并保护关键位", "trait": "calm"},
    {"id": "saku", "name": "星见雅", "title": "绝区零 · 对空六课课长", "style": "冷静克制、言辞干脆，倾向快速排除划水位并果断归票", "trait": "direct"},
    {"id": "suzu", "name": "砂狼白子", "title": "蔚蓝档案 · 阿拜多斯对策委", "style": "简明扼要、行动果决，只讲最关键的逻辑支点", "trait": "concise"},
    {"id": "haru", "name": "守岸人", "title": "鸣潮 · 黑海岸守望者", "style": "细腻克制、逻辑严密，擅长捕捉投票细节与信息链", "trait": "analytical"},
    {"id": "aoi", "name": "黄泉", "title": "星穹铁道 · 巡海游侠", "style": "寡言犀利、直击要害，敢于直接点杀矛盾发言", "trait": "aggressive"},
    {"id": "toru", "name": "维尔汀", "title": "重返未来：1999 · 司辰", "style": "谨慎理性、偏爱排除法与时间线比对，不轻易下结论", "trait": "skeptical"},
    {"id": "mashiro", "name": "雷电将军", "title": "原神 · 稻妻鸣神", "style": "威严庄重、洞察细微，善于审视承诺一致性与站边逻辑", "trait": "observant"},
]


@dataclass
class AIConfig:
    enabled: bool = False
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o-mini"

    def to_public_dict(self) -> Dict:
        return {
            "enabled": self.enabled,
            "base_url": self.base_url,
            "model": self.model,
            "has_api_key": bool(self.api_key),
        }


def sanitize_seat_ai_overrides(overrides: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    public: Dict[str, Dict[str, Any]] = {}
    for k, cfg in (overrides or {}).items():
        if not isinstance(cfg, dict):
            continue
        public[str(k)] = {
            "enabled": bool(cfg.get("enabled", False)),
            "base_url": str(cfg.get("base_url") or ""),
            "model": str(cfg.get("model") or ""),
            "persona": str(cfg.get("persona") or ""),
            "has_api_key": bool(str(cfg.get("api_key") or "").strip()),
        }
    return public


AI_DIFFICULTY_PROFILES: Dict[str, Dict[str, Any]] = {
    "novice": {
        "label": "见习乘客",
        "desc": "直接陈述、聚焦近轮",
        "memory_window": 14,
        "require_evidence": False,
        "challenge_prob": 0.12,
        "wolf_hook_prob": 0.1,
        "prompt_hint": "发言简洁直接，优先关注最近一轮事件，不刻意做复杂反逻辑。",
    },
    "standard": {
        "label": "正式议员",
        "desc": "多轮分析、团队配合",
        "memory_window": 26,
        "require_evidence": True,
        "challenge_prob": 0.35,
        "wolf_hook_prob": 0.35,
        "prompt_hint": "结合多轮发言与历史票型推理，站边变化时说明依据，狼队注意配合掩护。",
    },
    "arbiter": {
        "label": "星穹仲裁者",
        "desc": "严密对照、主动质询",
        "memory_window": 40,
        "require_evidence": True,
        "challenge_prob": 0.65,
        "wolf_hook_prob": 0.55,
        "prompt_hint": "严密对照跨轮次承诺与实际票型，主动点破发言矛盾并引用 [#消息ID] 证据；推翻旧站边必须给出新证据或认错；狼队善于条件式倒钩与组织冲票。",
    },
}


@dataclass
class RoomConfig:
    preset: str = "6p"
    player_count: int = 6
    role_counts: Dict[str, int] = field(default_factory=lambda: dict(PRESETS["6p"]["roles"]))
    win_rule: str = "side"  # "side" (屠边) | "city" (屠城)
    enable_sheriff: bool = True
    witch_self_save_first_night: bool = True
    double_detonate_voids_badge: bool = True
    wwk_drag_disables_hunter: bool = True
    first_night_dead_can_run_sheriff: bool = True
    competitive_night_mask: bool = True
    fixed_night_window: bool = False
    solo_god_view_on_death: bool = True
    enable_challenges: bool = False
    ai_difficulty: str = "standard"  # "novice" | "standard" | "arbiter"
    ai_speed: str = "normal"  # "normal" | "fast"
    preferred_roles: Dict[str, str] = field(default_factory=dict)  # session_id -> role key
    speech_seconds: int = 45
    vote_seconds: int = 25
    night_seconds: int = 22
    ai: AIConfig = field(default_factory=AIConfig)
    seat_ai_overrides: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "preset": self.preset,
            "player_count": self.player_count,
            "role_counts": dict(self.role_counts),
            "win_rule": self.win_rule,
            "enable_sheriff": self.enable_sheriff,
            "witch_self_save_first_night": self.witch_self_save_first_night,
            "double_detonate_voids_badge": self.double_detonate_voids_badge,
            "wwk_drag_disables_hunter": self.wwk_drag_disables_hunter,
            "first_night_dead_can_run_sheriff": self.first_night_dead_can_run_sheriff,
            "competitive_night_mask": self.competitive_night_mask,
            "fixed_night_window": self.fixed_night_window,
            "solo_god_view_on_death": self.solo_god_view_on_death,
            "enable_challenges": self.enable_challenges,
            "ai_difficulty": self.ai_difficulty,
            "ai_speed": self.ai_speed,
            "speech_seconds": self.speech_seconds,
            "vote_seconds": self.vote_seconds,
            "night_seconds": self.night_seconds,
            "ai": self.ai.to_public_dict(),
            "seat_ai_overrides": sanitize_seat_ai_overrides(self.seat_ai_overrides),
        }


@dataclass
class Seat:
    seat_id: int  # 1-indexed
    character_id: str = "rin"
    character_title: str = ""
    name: str = ""
    is_ai: bool = False
    ai_persona: str = ""
    ai_trait: str = "analytical"
    wolf_tactic: str = ""  # "jump" | "charge" | "hook"
    session_id: Optional[str] = None
    connected: bool = False
    disconnected_at: Optional[float] = None
    ai_takeover: bool = False
    role: Optional[Role] = None
    alive: bool = True
    sheriff: bool = False
    idiot_revealed: bool = False
    can_vote: bool = True
    eliminated_reason: str = ""
    expression: str = "neutral"  # "neutral" | "thinking" | "surprised"

    def is_wolf(self) -> bool:
        return self.role in (Role.WOLF, Role.WOLF_KING, Role.WHITE_WOLF_KING, Role.WOLF_BEAUTY, Role.MASQUERADE)

    def is_pack_wolf(self) -> bool:
        return self.role in (Role.WOLF, Role.WOLF_KING, Role.WHITE_WOLF_KING, Role.WOLF_BEAUTY)

    def is_god(self) -> bool:
        return self.role in (
            Role.SEER,
            Role.WITCH,
            Role.HUNTER,
            Role.GUARD,
            Role.IDIOT,
            Role.GRAVEKEEPER,
            Role.DREAMCATCHER,
            Role.DANCER,
        )

    def is_occupied(self) -> bool:
        return self.is_ai or bool(self.session_id)
