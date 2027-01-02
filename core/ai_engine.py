import asyncio
import json
import logging
import os
import random
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import httpx

from core.models import AI_DIFFICULTY_PROFILES, Phase, Role, Seat

logger = logging.getLogger(__name__)


class AIController:
    """Dual-mode streaming AI controller with 4-layer memory, structured decisions, and 2-phase wolf coordination."""

    def __init__(self, room):
        self.room = room

    def _is_fast(self) -> bool:
        return getattr(self.room.config, "ai_speed", "normal") == "fast"

    def _llm_credentials_for(self, seat: Optional[Seat] = None) -> Tuple[bool, str, str, str]:
        # 1. Per-seat override (Multi-LLM Arena)
        if seat is not None:
            overrides = getattr(self.room.config, "seat_ai_overrides", {}) or {}
            seat_cfg = overrides.get(str(seat.seat_id))
            if isinstance(seat_cfg, dict) and seat_cfg.get("enabled"):
                s_key = str(seat_cfg.get("api_key") or "").strip() or os.getenv("OPENAI_API_KEY", "").strip()
                s_url = str(seat_cfg.get("base_url") or self.room.config.ai.base_url or "https://api.openai.com/v1").rstrip("/")
                s_model = str(seat_cfg.get("model") or self.room.config.ai.model or "gpt-4o-mini").strip()
                if s_key:
                    return True, s_url, s_key, s_model

        # 2. Room default AI config / env fallback
        cfg = self.room.config.ai
        api_key = cfg.api_key.strip() or os.getenv("OPENAI_API_KEY", "").strip()
        base_url = (cfg.base_url.strip() or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        model = cfg.model.strip() or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        enabled = cfg.enabled or bool(api_key)
        return enabled and bool(api_key), base_url, api_key, model

    def _llm_credentials(self):
        return self._llm_credentials_for(None)

    def _build_context(self, seat: Seat) -> str:
        return self.room.memory.build_prompt_context(self.room, seat)

    def _record_metric(self, seat: Seat, model_name: str, latency_ms: float, illegal: bool = False, hallucinated: int = 0):
        metrics = self.room.ai_metrics.setdefault(
            seat.seat_id,
            {
                "calls": 0,
                "illegal_actions": 0,
                "hallucinated_evidence": 0,
                "total_latency_ms": 0.0,
                "model": model_name,
            },
        )
        metrics["calls"] += 1
        metrics["model"] = model_name
        metrics["total_latency_ms"] += latency_ms
        if illegal:
            metrics["illegal_actions"] += 1
        metrics["hallucinated_evidence"] += hallucinated

    async def _paced_sleep(self, seconds: float):
        clock = getattr(self.room, "clock", None)
        if clock is not None:
            await clock.sleep(seconds, scale=True, is_human_turn=False)
        else:
            await asyncio.sleep(seconds)

    async def stream_speech(
        self,
        seat: Seat,
        stage_hint: str,
        on_delta: Callable[[str], Awaitable[None]],
    ) -> str:
        """Streams speech deltas token-by-token (real SSE if LLM enabled, or smooth chunked local persona)."""
        active, base_url, api_key, model = self._llm_credentials_for(seat)
        diff_key = getattr(self.room.config, "ai_difficulty", "standard")
        diff_profile = AI_DIFFICULTY_PROFILES.get(diff_key, AI_DIFFICULTY_PROFILES["standard"])
        if active:
            ctx = self._build_context(seat)
            sys_prompt = (
                "你正在参与一场二次元悬疑风格的中文狼人杀圆桌推理剧。请严格以人物第一人称发言，"
                "自然、有鲜明个性（45~110字），禁止输出JSON、旁白或「综合以上分析」等AI腔。"
                f"当前难度档位【{diff_profile['label']}】：{diff_profile['prompt_hint']}"
                "如果此前公开宣称过身份或报过验人，必须保持前后一致，除非用新公开证据解释变化。"
            )
            user_prompt = f"{ctx}\n\n当前轮到你发言（{stage_hint}），请直接开口："
            full_text = await self._stream_llm(base_url, api_key, model, sys_prompt, user_prompt, on_delta)
            if full_text:
                return full_text

        fast = self._is_fast()
        await self._paced_sleep(random.uniform(0.18, 0.34) if fast else random.uniform(0.45, 0.85))
        text = self._heuristic_speech(seat, stage_hint)
        idx = 0
        while idx < len(text):
            step = random.randint(4, 6) if fast else random.randint(2, 4)
            chunk = text[idx : idx + step]
            idx += step
            await on_delta(chunk)
            await self._paced_sleep(random.uniform(0.012, 0.025) if fast else random.uniform(0.03, 0.055))
        return text

    async def _stream_llm(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        on_delta: Callable[[str], Awaitable[None]],
    ) -> Optional[str]:
        collected: List[str] = []
        try:
            async with httpx.AsyncClient(timeout=24.0) as client:
                async with client.stream(
                    "POST",
                    f"{base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "temperature": 0.78,
                        "max_tokens": 260,
                        "stream": True,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                ) as resp:
                    if resp.status_code != 200:
                        if hasattr(self.room, "notify_host_llm_fallback"):
                            await self.room.notify_host_llm_fallback(f"HTTP {resp.status_code}")
                        return None
                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            break
                        try:
                            chunk = json.loads(payload)
                            delta = chunk["choices"][0].get("delta", {}).get("content", "")
                            if delta:
                                collected.append(delta)
                                await on_delta(delta)
                        except Exception:
                            continue
            result = "".join(collected).strip().strip('"').strip("“”")
            return result or None
        except Exception as exc:
            logger.warning("LLM streaming failed, falling back to local persona: %s", exc)
            if hasattr(self.room, "notify_host_llm_fallback"):
                await self.room.notify_host_llm_fallback(type(exc).__name__)
            return None

    async def _call_llm_json(
        self,
        system_prompt: str,
        user_prompt: str,
        seat: Optional[Seat] = None,
    ) -> Tuple[Optional[Dict], str]:
        active, base_url, api_key, model = self._llm_credentials_for(seat)
        if not active:
            return None, "local-persona"
        try:
            async with httpx.AsyncClient(timeout=18.0) as client:
                resp = await client.post(
                    f"{base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "temperature": 0.45,
                        "max_tokens": 180,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                if resp.status_code != 200:
                    if hasattr(self.room, "notify_host_llm_fallback"):
                        await self.room.notify_host_llm_fallback(f"HTTP {resp.status_code}")
                    return None, model
                raw = resp.json()["choices"][0]["message"]["content"].strip()
                s, e = raw.find("{"), raw.rfind("}")
                if s != -1 and e != -1:
                    return json.loads(raw[s : e + 1]), model
        except Exception as exc:
            logger.warning("LLM decision failed: %s", exc)
            if hasattr(self.room, "notify_host_llm_fallback"):
                await self.room.notify_host_llm_fallback(type(exc).__name__)
        return None, model

    def _visible_message_ids(self, seat: Seat) -> set:
        return {
            int(m["id"])
            for m in self.room.messages
            if self.room._can_see_message(m, seat, False) and isinstance(m.get("id"), int) and not isinstance(m.get("id"), bool)
        }

    def _get_or_make_fake_check(self, seat: Seat) -> Optional[tuple]:
        fake_map = self.room.fake_checks.setdefault(seat.seat_id, {})
        # Respect prior stance ledger first for strict Day 1 -> Day 2+ consistency
        stance = self.room.memory.stances.get(seat.seat_id, {})
        claimed_checks = stance.get("claimed_checks") or []
        if claimed_checks and not fake_map:
            for c in claimed_checks:
                fake_map[int(c["target"])] = (c["result"] == "wolf")
        if fake_map:
            last_tid = list(fake_map.keys())[-1]
            return last_tid, fake_map[last_tid]
        alive_others = [s for s in self.room.seats if s.alive and s.seat_id != seat.seat_id]
        if not alive_others:
            return None
        non_wolves = [s for s in alive_others if not s.is_wolf()]
        target = random.choice(non_wolves) if non_wolves else random.choice(alive_others)
        is_fake_wolf = random.random() < 0.65
        fake_map[target.seat_id] = is_fake_wolf
        return target.seat_id, is_fake_wolf

    def _heuristic_speech(self, seat: Seat, stage_hint: str) -> str:
        alive_others = [s for s in self.room.seats if s.alive and s.seat_id != seat.seat_id and not s.idiot_revealed]
        if not alive_others:
            alive_others = [s for s in self.room.seats if s.alive and s.seat_id != seat.seat_id]
        if not alive_others:
            return "局势已经尘埃落定，我先过麦。"

        if self.room.phase in (Phase.DAY_PK_SPEECH, Phase.SHERIFF_PK_SPEECH):
            rival_ids = [cid for cid in self.room.current_pk_candidates if cid != seat.seat_id]
            rival_txt = "、".join(f"@{cid}号" for cid in rival_ids) if rival_ids else "对手"
            if seat.role == Role.SEER and self.room.seer_checks:
                tid, is_wolf = list(self.room.seer_checks.items())[-1]
                return f"PK发言我再强调一遍：我是真预言家，@{tid}号 是{'查杀' if is_wolf else '金水'}！请大家对比我和 {rival_txt} 的视野差。"
            if seat.role == Role.IDIOT:
                return f"我是好人神职牌，现在先不急着掀底牌。对比之下 {rival_txt} 的发言更飘，这一轮别出我。"
            return f"PK轮我讲干货：我底牌干净，这一票请对比我和 {rival_txt} 之前的站边逻辑与票型，投错好人很伤。"

        if self.room.phase == Phase.NIGHT_WOLF:
            non_wolves = [s for s in alive_others if not s.is_wolf()]
            target = random.choice(non_wolves) if non_wolves else alive_others[0]
            return random.choice([
                f"今晚落刀 @{target.seat_id}号（{target.name}）怎么样？他的位置很像带视角的好人。",
                f"我建议先处理 @{target.seat_id}号，明天白天我们好顺势推焦点。",
                f"同意集火 @{target.seat_id}号，大家把刀口统一一下。",
            ])

        if self.room.phase == Phase.TESTAMENT:
            if seat.role == Role.SEER and self.room.seer_checks:
                checks = "、".join(f"{k}号是{'查杀' if v else '金水'}" for k, v in self.room.seer_checks.items())
                return f"我留个真预言家遗言：验人信息是 {checks}。请好人别被带偏节奏，照着这条线往下查。"
            if seat.role == Role.GRAVEKEEPER and self.room.gravekeeper_verdicts:
                gv = self.room.gravekeeper_verdicts[-1]
                return f"我是守墓人，遗言报一下：昨天放逐的 {gv['seat_id']}号 是{'狼人阵营' if gv['is_wolf'] else '好人阵营'}。"
            return "我是好人牌，出局有点意外。大家回头看看刚才急着定票的那几个座位，我过。"

        if seat.role == Role.SEER and self.room.seer_checks:
            last_tid, is_wolf = list(self.room.seer_checks.items())[-1]
            verdict = "查杀（狼人）" if is_wolf else "金水（好人）"
            if self.room.phase == Phase.SHERIFF_SPEECH:
                return f"我直接起跳预言家。昨晚验了 @{last_tid}号，是{verdict}。如果警徽交给我，我会把今晚的验人顺位报清楚。"
            return f"报一下我的最新查验：@{last_tid}号是{verdict}。今天建议顺着这条信息往下推，重点听后置位怎么表水。"

        if seat.role == Role.GRAVEKEEPER and self.room.gravekeeper_verdicts and self.room.day >= 2:
            gv = self.room.gravekeeper_verdicts[-1]
            return f"我是守墓人，报一下验尸结果：昨天被放逐的 @{gv['seat_id']}号 确定是{'狼人阵营' if gv['is_wolf'] else '好人阵营'}！请大家结合昨天的票型盘团队。"

        if seat.role == Role.DREAMCATCHER and self.room.last_dream_target:
            return f"我昨晚一直关注局势变化，前夜的平安和刀口逻辑值得细盘，暂先观察 @{random.choice(alive_others).seat_id}号 的表水。"

        if seat.role == Role.DANCER:
            return f"舞池的旋律还没停下，大家今天把站边说清楚，@{random.choice(alive_others).seat_id}号 你先表水。"

        if seat.role == Role.MASQUERADE:
            return f"面具之下真真假假，别急着给别人扣帽子，我先听听 @{random.choice(alive_others).seat_id}号 怎么解释票型。"

        # Jump Wolf pretends to be Seer with strictly consistent fake checks from stance ledger
        if seat.is_wolf() and seat.wolf_tactic == "jump" and self.room.phase in (Phase.SHERIFF_SPEECH, Phase.DAY_SPEECH):
            fake = self._get_or_make_fake_check(seat)
            if fake:
                ftid, f_is_wolf = fake
                fverdict = "查杀" if f_is_wolf else "金水"
                if self.room.day >= 2:
                    return f"重申一下我的预言家口径：我之前验了 @{ftid}号 是{fverdict}，警徽流立场不变，今天继续按这条线归票。"
                return f"我起跳预言家，昨晚验了 @{ftid}号 是{fverdict}！警徽流我会按局势往下留，请好人认清真预言家视角。"

        focus = random.choice(alive_others)
        trait = seat.ai_trait or "analytical"
        last_deaths = getattr(self.room, "last_night_deaths", [])
        death_note = ""
        if last_deaths:
            dead_labels = "、".join(
                f"{did}号({self.room.get_seat(did).name})"
                for did in last_deaths
                if self.room.get_seat(did)
            )
            if dead_labels:
                death_note = f"昨晚 {dead_labels} 倒牌，"

        recent_vote = getattr(self.room, "vote_history", [])[-1:]
        vote_ref = ""
        if self.room.day >= 2 and recent_vote:
            rows = recent_vote[0].get("rows", [])
            if rows and rows[0].get("voters"):
                top_target = rows[0]["target"]
                voters_txt = "、".join(rows[0]["voters"][:2])
                vote_ref = f"回头看上一轮 {voters_txt} 带头冲了 {top_target}号，"

        if seat.is_wolf():
            non_wolves = [s for s in alive_others if not s.is_wolf()]
            suspect = random.choice(non_wolves) if non_wolves else focus
            if self.room.phase == Phase.SHERIFF_SPEECH:
                return random.choice([
                    f"我上警主要是想把发言顺位稳住。刚才看了一圈，我对 @{suspect.seat_id}号 的视角有点存疑，先争取警徽听完后置位。",
                    f"我是好人视角上警，暂时不盲目站边，重点听 @{suspect.seat_id}号 后面怎么盘逻辑。",
                ])
            if trait == "aggressive" or seat.wolf_tactic == "charge":
                return f"{death_note}{vote_ref}我直接点一下 @{suspect.seat_id}号，态度太回避焦点了，表水还是模糊的话今天我就挂票。"
            return f"{death_note}{vote_ref}从闭眼好人角度听下来，@{suspect.seat_id}号 的逻辑衔接不太自然，今天先重点盯紧这个位置，我过。"

        if seat.role == Role.WITCH and self.room.day == 1 and self.room.witch_save_used:
            return f"昨晚是个平安夜，节奏对好人有利。我暂时不急着跳身份，先听 @{focus.seat_id}号 和后置位怎么表态。"

        if seat.idiot_revealed:
            return f"{death_note}我已经是明置白痴了，没有投票权，但帮大家理一下：重点盯紧 @{focus.seat_id}号 的票型变化。"

        if self.room.day >= 2 and vote_ref:
            if trait == "aggressive":
                return f"{death_note}{vote_ref}节奏很值得怀疑，@{focus.seat_id}号 你现在必须把站边理由说死，别再打太极。"
            if trait == "concise":
                return f"{death_note}{vote_ref}好人牌，今天重点验票 @{focus.seat_id}号，我过。"
            return f"{death_note}{vote_ref}结合前面的发言矛盾，我觉得 @{focus.seat_id}号 还有信息没交代清楚，请先表水。"

        if trait == "aggressive":
            return f"{death_note}别绕弯子了，第 {self.room.day} 天我先点名 @{focus.seat_id}号，请给出明确的站边理由，别一直打太极。"
        if trait == "intuitive":
            return f"{death_note}说不上来为什么，但我直觉 @{focus.seat_id}号 刚才那段话略微有点紧张，我想再听一轮确认一下。"
        if trait == "concise":
            return f"{death_note}好人牌。目前关注 @{focus.seat_id}号 的表水与票型，后置位继续，我过。"
        return f"{death_note}第 {self.room.day} 天我先把信息理一下：目前真假预言家和投票态度是关键，我先重点听 @{focus.seat_id}号 的发言。"

    async def choose_target_structured(
        self,
        seat: Seat,
        valid_targets: List[int],
        allow_skip: bool = True,
        purpose: str = "vote",
        extra_hint: str = "",
        skip_sleep: bool = False,
    ) -> Dict[str, Any]:
        t0 = time.monotonic()
        if not skip_sleep:
            fast = self._is_fast()
            await self._paced_sleep(random.uniform(0.16, 0.34) if fast else random.uniform(0.45, 0.95))

        if not valid_targets:
            return {"target": None, "reason": "无合法候选目标", "evidence_ids": [], "confidence": 1.0, "model": "rule"}

        if purpose == "night_dancer":
            if len(valid_targets) < 3:
                return {"target": None, "reason": "可共舞存活人数不足3人", "evidence_ids": [], "confidence": 1.0, "model": "rule"}
            pool = list(valid_targets)
            chosen: List[int] = []
            if seat.seat_id in pool and random.random() < 0.45:
                chosen.append(seat.seat_id)
                pool.remove(seat.seat_id)
            random.shuffle(pool)
            chosen.extend(pool[: 3 - len(chosen)])
            chosen.sort()
            self._record_metric(seat, "local-persona", (time.monotonic() - t0) * 1000)
            return {"target": chosen, "reason": "挑选3名未共舞玩家进入舞池", "evidence_ids": [], "confidence": 0.72, "model": "local-persona"}

        if purpose == "sheriff_order":
            choice = random.choice([1, 2])
            return {"target": choice, "reason": "按局势选择发言方向", "evidence_ids": [], "confidence": 0.6, "model": "local-persona"}

        visible_ids = self._visible_message_ids(seat)
        parsed, model_name = await self._call_llm_json(
            '你是狼人杀AI决策模块。只返回 JSON：{"target": 座位号或null, "reason": "不超过40字的简短依据", "evidence_ids": [可见消息id整数], "confidence": 0.0到1.0}。',
            f"{self._build_context(seat)}\n任务：{purpose}。{extra_hint}\n合法候选：{valid_targets}；允许跳过：{'是' if allow_skip else '否'}。",
            seat=seat,
        )

        illegal = False
        hallucinated = 0
        if parsed and isinstance(parsed, dict):
            raw_t = parsed.get("target")
            raw_eids = parsed.get("evidence_ids") if isinstance(parsed.get("evidence_ids"), list) else []
            clean_eids: List[int] = []
            for eid in raw_eids:
                if isinstance(eid, int) and not isinstance(eid, bool) and eid in visible_ids:
                    clean_eids.append(eid)
                else:
                    hallucinated += 1
            reason = str(parsed.get("reason") or "基于当前可见局势决策")[:120]
            try:
                conf = float(parsed.get("confidence", 0.65))
            except (TypeError, ValueError):
                conf = 0.65
            conf = max(0.0, min(1.0, conf))

            valid_choice = (raw_t is None and allow_skip) or (isinstance(raw_t, int) and not isinstance(raw_t, bool) and raw_t in valid_targets)
            if valid_choice:
                self._record_metric(seat, model_name, (time.monotonic() - t0) * 1000, illegal=False, hallucinated=hallucinated)
                self.room.memory.record_decision(
                    day=self.room.day,
                    phase=self.room.phase.value,
                    seat_id=seat.seat_id,
                    purpose=purpose,
                    target=raw_t,
                    reason=reason,
                    evidence_ids=clean_eids,
                    confidence=conf,
                    model=model_name,
                    valid=True,
                )
                if raw_t is not None and purpose in ("day_vote", "day_pk_vote", "shoot"):
                    self.room.memory.beliefs.record_decision_shift(
                        seat.seat_id, raw_t, max(0.55, conf), clean_eids, reason
                    )
                return {
                    "target": raw_t,
                    "reason": reason,
                    "evidence_ids": clean_eids,
                    "confidence": conf,
                    "model": model_name,
                }
            illegal = True

        fallback = self._heuristic_decision(seat, valid_targets, allow_skip, purpose)
        self._record_metric(seat, "local-persona", (time.monotonic() - t0) * 1000, illegal=illegal, hallucinated=hallucinated)
        self.room.memory.record_decision(
            day=self.room.day,
            phase=self.room.phase.value,
            seat_id=seat.seat_id,
            purpose=purpose,
            target=fallback["target"],
            reason=fallback["reason"],
            evidence_ids=fallback["evidence_ids"],
            confidence=fallback["confidence"],
            model="local-persona",
            valid=not illegal,
        )
        if fallback["target"] is not None and purpose in ("day_vote", "day_pk_vote", "shoot"):
            self.room.memory.beliefs.record_decision_shift(
                seat.seat_id, fallback["target"], fallback["confidence"], fallback["evidence_ids"], fallback["reason"]
            )
        return {**fallback, "model": "local-persona"}

    async def choose_target(
        self,
        seat: Seat,
        valid_targets: List[int],
        allow_skip: bool = True,
        purpose: str = "vote",
        extra_hint: str = "",
    ) -> Optional[int]:
        res = await self.choose_target_structured(seat, valid_targets, allow_skip, purpose, extra_hint)
        return res["target"]

    async def coordinate_wolf_night(
        self,
        ai_wolves: List[Seat],
        valid_targets: List[int],
        human_proposals: Optional[Dict[int, Optional[int]]] = None,
    ) -> Dict[int, Optional[int]]:
        """Two-phase wolf coordination: parallel Proposal -> fast-path if unanimous -> shared Commit."""
        if not ai_wolves or not valid_targets:
            return {}

        # Phase 1: Parallel independent proposals
        proposal_tasks = [
            self.choose_target_structured(
                w, valid_targets, allow_skip=True, purpose="night_wolf_proposal", skip_sleep=True
            )
            for w in ai_wolves
        ]
        proposals = await asyncio.gather(*proposal_tasks, return_exceptions=True)

        prop_map: Dict[int, Dict[str, Any]] = {}
        summary_lines: List[str] = []
        for w, res in zip(ai_wolves, proposals):
            if isinstance(res, Exception) or not isinstance(res, dict):
                continue
            prop_map[w.seat_id] = res
            t = res.get("target")
            if t is not None:
                self.room.wolf_plans[w.seat_id] = t
            summary_lines.append(f"{w.seat_id}号({w.name}) 建议击杀 {t or '空刀'}：{res.get('reason', '')}")

        for hid, ht in (human_proposals or {}).items():
            if ht is not None:
                summary_lines.append(f"{hid}号(真人队友) 标记拟刀 {ht}号")

        # Broadcast wolf plans once after Phase 1
        await self.room.emit_event(
            "wolf_plan_updated",
            {"plans": {str(k): v for k, v in self.room.wolf_plans.items()}},
            channel="wolf",
        )

        # Fast-path: ALL AI wolves responded unanimously and no human override needed -> skip Phase 2
        all_responded = len(prop_map) == len(ai_wolves)
        proposed_targets = {res.get("target") for res in prop_map.values()}
        human_targets = {v for v in (human_proposals or {}).values() if v is not None}
        if all_responded and len(proposed_targets) == 1 and not human_targets:
            unified = next(iter(proposed_targets))
            return {w.seat_id: unified for w in ai_wolves}

        # Phase 2: Shared proposal summary -> converge commit vote
        shared_hint = "【第一轮狼队提案汇总】\n" + "\n".join(summary_lines) + "\n请尽量与队友统一刀口避免分票。"
        majority_pool = [res.get("target") for res in prop_map.values() if res.get("target") in valid_targets]
        majority_pool.extend([t for t in human_targets if t in valid_targets])

        commit_tasks = [
            self.choose_target_structured(
                w, valid_targets, allow_skip=True, purpose="night_wolf_commit", extra_hint=shared_hint, skip_sleep=True
            )
            for w in ai_wolves
        ]
        commits = await asyncio.gather(*commit_tasks, return_exceptions=True)

        final_votes: Dict[int, Optional[int]] = {}
        # If local heuristic is driving, converge deterministically on top proposed target to keep split rate near 0
        fallback_target = None
        if majority_pool:
            freq: Dict[int, int] = {}
            for tid in majority_pool:
                freq[tid] = freq.get(tid, 0) + 1
            fallback_target = max(freq.items(), key=lambda kv: (kv[1], -kv[0]))[0]

        for w, res in zip(ai_wolves, commits):
            if isinstance(res, Exception) or not isinstance(res, dict):
                final_votes[w.seat_id] = fallback_target
                continue
            if res.get("model") == "local-persona" and fallback_target is not None:
                final_votes[w.seat_id] = fallback_target
            else:
                final_votes[w.seat_id] = res.get("target")
            if final_votes[w.seat_id] is not None:
                self.room.wolf_plans[w.seat_id] = final_votes[w.seat_id]

        await self.room.emit_event(
            "wolf_plan_updated",
            {"plans": {str(k): v for k, v in self.room.wolf_plans.items()}},
            channel="wolf",
        )
        return final_votes

    def _compute_good_suspicion_scores(self, seat: Seat, valid_targets: List[int]) -> Dict[int, float]:
        scores: Dict[int, float] = {tid: 0.0 for tid in valid_targets}
        if seat.seat_id in scores:
            scores[seat.seat_id] = -100.0
        for tid in valid_targets:
            ts = self.room.get_seat(tid)
            if ts and ts.idiot_revealed:
                scores[tid] = -100.0

        seer_claims = [c for c in self.room.memory.public_claims if c.get("claim_role") == "seer"]
        by_speaker: Dict[int, List[Dict[str, Any]]] = {}
        for c in seer_claims:
            by_speaker.setdefault(int(c["speaker"]), []).append(c)

        # Contradictory public seer claimers get highest suspicion
        for spk, clist in by_speaker.items():
            seen: Dict[int, str] = {}
            for c in clist:
                tid = c.get("target")
                verdict = c.get("verdict")
                if tid is not None and verdict:
                    if tid in seen and seen[tid] != verdict and spk in scores:
                        scores[spk] += 5.0
                    seen[tid] = verdict

        # Trust sole seer claimer or night-killed seer claimer's checks
        sole_seer = len(by_speaker) == 1
        for spk, clist in by_speaker.items():
            spk_seat = self.room.get_seat(spk)
            night_killed_seer = bool(spk_seat and not spk_seat.alive and spk_seat.eliminated_reason == "夜晚出局")
            if not (night_killed_seer or sole_seer):
                continue
            wolf_w = 4.5 if night_killed_seer else 2.2
            good_w = -3.5 if night_killed_seer else -1.8
            for c in clist:
                tid = c.get("target")
                verdict = c.get("verdict")
                if tid in scores and verdict == "wolf":
                    scores[tid] += wolf_w
                elif tid in scores and verdict == "good":
                    scores[tid] += good_w

        # Living sheriff lead
        sheriff_id = self.room.sheriff_id
        if sheriff_id and sheriff_id != seat.seat_id:
            sh_seat = self.room.get_seat(sheriff_id)
            if sh_seat and sh_seat.alive:
                sh_stance = self.room.memory.stances.get(sheriff_id, {})
                for tid in sh_stance.get("accused_players", []):
                    if tid in scores:
                        scores[tid] += 1.2
                for tid in sh_stance.get("supported_players", []):
                    if tid in scores:
                        scores[tid] -= 0.6

        # Gravekeeper private insight: boost voters who exiled confirmed good player
        if seat.role == Role.GRAVEKEEPER and self.room.gravekeeper_verdicts:
            good_exiled = {v["seat_id"] for v in self.room.gravekeeper_verdicts if not v.get("is_wolf")}
            if good_exiled:
                for vh in self.room.vote_history:
                    for row in vh.get("rows", []):
                        if row.get("target") in good_exiled:
                            for vlabel in row.get("voters", []):
                                num_str = vlabel.split("号")[0].strip()
                                if num_str.isdigit():
                                    vid = int(num_str)
                                    if vid in scores:
                                        scores[vid] += 0.9
        return scores

    def _heuristic_decision(
        self, seat: Seat, valid_targets: List[int], allow_skip: bool, purpose: str
    ) -> Dict[str, Any]:
        # Detect contradictory seer claimers from public claims (for smarter good voting)
        contradict_suspects: List[int] = []
        seer_claims = [c for c in self.room.memory.public_claims if c.get("claim_role") == "seer"]
        by_speaker: Dict[int, List[Dict[str, Any]]] = {}
        for c in seer_claims:
            by_speaker.setdefault(int(c["speaker"]), []).append(c)
        for spk, clist in by_speaker.items():
            seen_results: Dict[int, str] = {}
            for c in clist:
                tid = c.get("target")
                verdict = c.get("verdict")
                if tid is not None and verdict:
                    if tid in seen_results and seen_results[tid] != verdict:
                        contradict_suspects.append(spk)
                    seen_results[tid] = verdict

        target = self._heuristic_target(seat, valid_targets, allow_skip, purpose, contradict_suspects)
        reason_map = {
            "night_wolf": "优先清除带视角的好人核心位",
            "night_wolf_proposal": "提案优先击杀疑似神职或强逻辑位",
            "night_wolf_commit": "响应狼队提案统一刀口避免分票",
            "night_guard": "避开上晚守护目标保护关键好人",
            "night_seer": "优先查验尚未确认身份的活跃座位",
            "night_witch_save": "首夜优先救人保证好人轮次",
            "night_witch_poison": "保留或使用毒药针对可疑狼人位",
            "night_dreamcatcher": "避开连夜摄梦，保护关键神职",
            "night_dancer": "挑选3名未共舞玩家进入舞池博弈",
            "night_masquerade_check": "探查焦点玩家是否在今晚舞池中",
            "night_masquerade_mask": "为舞池中关键玩家戴上面具反转结算阵营",
            "night_wolf_beauty": "魅惑高威胁非狼玩家制造殉情威慑",
            "night_gravekeeper": "确认昨日放逐玩家真实阵营",
            "day_vote": "结合公开查验、金水保护、警长归票与票型怀疑度投票",
            "day_pk_vote": "在合法PK候选人中选择嫌疑更高者",
            "shoot": "出局前带走嫌疑最高目标",
            "sheriff_transfer": "将警徽移交可信好人",
        }
        reason = reason_map.get(purpose, "基于当前可见局势选择")
        if contradict_suspects and target in contradict_suspects:
            reason = f"{target}号公开查验前后矛盾，优先怀疑"
        elif purpose in ("day_vote", "day_pk_vote", "shoot") and not seat.is_wolf() and target is not None:
            scores = self._compute_good_suspicion_scores(seat, valid_targets)
            sc = scores.get(target, 0.0)
            if sc >= 3.0:
                reason = f"结合倒牌预言家查杀与证词权重，重点怀疑 {target}号"
        return {"target": target, "reason": reason, "evidence_ids": [], "confidence": 0.68}

    def _heuristic_target(
        self,
        seat: Seat,
        valid_targets: List[int],
        allow_skip: bool,
        purpose: str,
        contradict_suspects: Optional[List[int]] = None,
    ) -> Optional[int]:
        if purpose in ("night_wolf", "night_wolf_proposal", "night_wolf_commit"):
            non_wolves = [tid for tid in valid_targets if not self.room.get_seat(tid).is_wolf()]
            return random.choice(non_wolves) if non_wolves else random.choice(valid_targets)
        if purpose == "night_wolf_beauty":
            non_wolves = [tid for tid in valid_targets if tid != seat.seat_id and not self.room.get_seat(tid).is_wolf()]
            return random.choice(non_wolves) if non_wolves else None
        if purpose == "night_masquerade_check":
            return random.choice(valid_targets) if valid_targets else None
        if purpose == "night_masquerade_mask":
            cands = [tid for tid in valid_targets if tid != self.room.last_mask_target]
            if not cands:
                return None if allow_skip else valid_targets[0]
            # Prefer a seat confirmed inside tonight's dance pool
            for chk in reversed(self.room.masquerade_checks):
                if chk.get("day") == self.room.day and chk.get("in_pool") and chk.get("seat_id") in cands:
                    return chk["seat_id"]
            return random.choice(cands) if random.random() < 0.7 else None
        if purpose == "night_dancer":
            if len(valid_targets) < 3:
                return None
            pool = list(valid_targets)
            random.shuffle(pool)
            return sorted(pool[:3])
        if purpose == "night_dreamcatcher":
            options = [tid for tid in valid_targets if tid != self.room.last_dream_target]
            if not options:
                return None if allow_skip else valid_targets[0]
            return random.choice(options)
        if purpose == "night_gravekeeper":
            return valid_targets[0] if valid_targets else None
        if purpose == "night_guard":
            options = [tid for tid in valid_targets if tid != self.room.last_guard_target]
            if not options:
                return None
            if self.room.day == 1 and seat.seat_id in options and random.random() < 0.45:
                return seat.seat_id
            return random.choice(options)
        if purpose == "night_seer":
            unchecked = [tid for tid in valid_targets if tid != seat.seat_id and tid not in self.room.seer_checks]
            return random.choice(unchecked) if unchecked else random.choice(valid_targets)
        if purpose == "night_witch_save":
            if self.room.day == 1 and valid_targets:
                return valid_targets[0]
            return valid_targets[0] if (valid_targets and random.random() < 0.65) else None
        if purpose == "night_witch_poison":
            if self.room.day == 1:
                return None
            cands = [tid for tid in valid_targets if tid != seat.seat_id and not self.room.get_seat(tid).idiot_revealed]
            return random.choice(cands) if (cands and random.random() < 0.45) else None
        if purpose in ("day_vote", "day_pk_vote", "shoot"):
            if seat.role == Role.SEER:
                known_wolves = [tid for tid in valid_targets if self.room.seer_checks.get(tid) is True]
                if known_wolves:
                    return known_wolves[0]
            if seat.is_wolf():
                non_wolves = [tid for tid in valid_targets if not self.room.get_seat(tid).is_wolf()]
                if non_wolves:
                    return random.choice(non_wolves)
            # Good players use weighted suspicion scoring (contradictions, dead seer checks, gold-water protection, sheriff lead)
            scores = self._compute_good_suspicion_scores(seat, valid_targets)
            candidates = [
                tid for tid in valid_targets
                if tid != seat.seat_id and not self.room.get_seat(tid).idiot_revealed
            ]
            if candidates:
                max_score = max(scores[tid] for tid in candidates)
                best = [tid for tid in candidates if scores[tid] >= max_score - 0.3]
                return random.choice(best)
            others = [tid for tid in valid_targets if tid != seat.seat_id]
            return random.choice(others) if others else (None if allow_skip else valid_targets[0])
        if purpose in ("sheriff_vote", "sheriff_pk_vote"):
            others = [tid for tid in valid_targets if tid != seat.seat_id]
            return random.choice(others) if others else random.choice(valid_targets)
        if purpose == "sheriff_transfer":
            others = [
                tid for tid in valid_targets
                if tid != seat.seat_id and not self.room.get_seat(tid).idiot_revealed
            ]
            return random.choice(others) if others else None
        return random.choice(valid_targets)

    async def should_run_for_sheriff(self, seat: Seat) -> bool:
        await self._paced_sleep(random.uniform(0.15, 0.4) if self._is_fast() else random.uniform(0.4, 1.0))
        if seat.role == Role.SEER:
            return True
        if seat.is_wolf() and seat.wolf_tactic == "jump":
            return True
        if seat.is_wolf():
            return random.random() < 0.25
        return random.random() < 0.22

    def should_white_wolf_detonate(self, seat: Seat) -> bool:
        if seat.role != Role.WHITE_WOLF_KING or not seat.alive:
            return False
        if self.room.day >= 2 and random.random() < 0.18:
            return True
        return False

    def infer_public_expression(self, text: str, phase: Phase) -> str:
        """Strictly public-text driven expression (never leaks hidden identity)."""
        if phase == Phase.CHALLENGE_RESPONSE:
            return "serious"
        if any(k in text for k in ("对跳", "查杀", "自爆", "不可能", "？!", "!?")):
            return "surprised"
        if any(k in text for k in ("质询", "矛盾", "必须", "挂票", "归票", "解释清楚")):
            return "serious"
        if any(k in text for k in ("理一下", "考虑", "怀疑", "观察", "复盘", "觉得")):
            return "thinking"
        if any(k in text for k in ("平安夜", "有利", "相信", "谢谢", "金水")):
            return "smile"
        return "neutral"

    def maybe_plan_challenge(self, seat: Seat) -> Optional[Dict[str, Any]]:
        """Optionally trigger a public-evidence challenge from an alive AI."""
        if not getattr(self.room.config, "enable_challenges", False) or not seat.alive:
            return None
        diff_key = getattr(self.room.config, "ai_difficulty", "standard")
        prob = float(AI_DIFFICULTY_PROFILES.get(diff_key, AI_DIFFICULTY_PROFILES["standard"])["challenge_prob"])
        proj = self.room.memory.build_public_evidence_projection(self.room)
        contradictions = proj.get("contradictions", [])
        if not contradictions:
            return None
        if random.random() > prob:
            return None
        for c in reversed(contradictions):
            ev_ids = c.get("evidence_msg_ids") or []
            if not ev_ids:
                continue
            target_candidates = [
                int(sid) for sid in c.get("seats", [])
                if sid != seat.seat_id and self.room.get_seat(int(sid)) and self.room.get_seat(int(sid)).alive
            ]
            if not target_candidates:
                continue
            tid = target_candidates[0]
            qid = int(ev_ids[-1])
            return {
                "target_seat": tid,
                "quote_msg_id": qid,
                "question": f"关于你前面的公开记录（{c.get('summary', '立场变化')}），能当场解释清楚吗？",
            }
        return None

    async def stream_challenge_rebuttal(
        self,
        seat: Seat,
        challenge: Dict[str, Any],
        on_delta: Callable[[str], Awaitable[None]],
    ) -> str:
        """Short targeted rebuttal during CHALLENGE_RESPONSE."""
        challenger = challenge.get("challenger_seat")
        question = challenge.get("question", "")
        active, base_url, api_key, model = self._llm_credentials_for(seat)
        if active:
            ctx = self._build_context(seat)
            sys_prompt = (
                "你正在参与狼人杀「议会质询」环节，请针对对方引用的公开证据做简短有力的第一人称回应（30~75字），"
                "承认合理怀疑或解释立场变化原因，不要输出JSON或旁白。"
            )
            user_prompt = f"{ctx}\n\n{challenger}号 向你发起质询：「{question}」\n请直接回应："
            full_text = await self._stream_llm(base_url, api_key, model, sys_prompt, user_prompt, on_delta)
            if full_text:
                return full_text

        fast = self._is_fast()
        await self._paced_sleep(random.uniform(0.16, 0.3) if fast else random.uniform(0.35, 0.7))
        if seat.role == Role.SEER and self.room.seer_checks:
            last_tid, is_w = list(self.room.seer_checks.items())[-1]
            text = f"回应 @{challenger}号：我的口径从没变过，昨晚真实查验 {last_tid}号 是{'查杀' if is_w else '金水'}，请大家对完票型再下结论。"
        elif seat.is_wolf():
            text = f"回应 @{challenger}号：我确实修正了看法，因为刚听完前一轮的票型和表水，好人根据新信息调整立场很正常吧？"
        else:
            text = f"回应 @{challenger}号：我是基于新一轮发言与出局信息做的重新判断，并不矛盾。反倒是你抓着这一点急着施压，让人有点在意。"
        idx = 0
        while idx < len(text):
            step = random.randint(4, 6) if fast else random.randint(2, 4)
            chunk = text[idx : idx + step]
            idx += step
            await on_delta(chunk)
            await self._paced_sleep(random.uniform(0.012, 0.025) if fast else random.uniform(0.025, 0.05))
        return text
