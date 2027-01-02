import json
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from core.models import AI_DIFFICULTY_PROFILES, Phase, ROLE_INFO, Role, Seat

_ROLE_WORD_TO_KEY = {
    "预言家": "seer",
    "女巫": "witch",
    "守卫": "guard",
    "猎人": "hunter",
    "白痴": "idiot",
    "守墓人": "gravekeeper",
    "摄梦人": "dreamcatcher",
    "舞者": "dancer",
    "村民": "villager",
    "平民": "villager",
    "好人": "good",
}

_RE_ROLE_CLAIM = re.compile(r"(?:我是(?:真)?|起跳|我的?底牌(?:是)?)\s*(预言家|女巫|守卫|猎人|白痴|守墓人|摄梦人|村民|平民)")
_RE_HYPOTHETICAL = re.compile(r"(?:如果|假设|假如|要是|不是|并非|怎么可能|难道|假装|假跳|就会)")
_RE_CHECK_CLAIM = re.compile(r"(?:验了?|查验了?|昨晚验)\s*@?(\d+)\s*号[^。\n]{0,12}?(金水|好人|查杀|狼人)")
_RE_SUPPORT = re.compile(r"(?:保|认|站边|信)\s*@?(\d+)\s*号")
_RE_ACCUSE = re.compile(r"(?:投|点|怀疑|查杀|踩|出|盯紧)\s*@?(\d+)\s*号")


class EventJournal:
    """Chronological authoritative game journal with strict observer filtering."""

    def __init__(self):
        self.entries: List[Dict[str, Any]] = []
        self._seq: int = 0

    def clear(self):
        self.entries = []
        self._seq = 0

    def record(
        self,
        day: int,
        phase: str,
        event_type: str,
        actor_seat: Optional[int] = None,
        target_seat: Optional[int] = None,
        visibility: str = "public",
        visible_to: Optional[Set[int]] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self._seq += 1
        entry = {
            "id": self._seq,
            "day": day,
            "phase": phase,
            "event_type": event_type,
            "actor_seat": actor_seat,
            "target_seat": target_seat,
            "visibility": visibility,
            "visible_to": sorted(visible_to) if visible_to else None,
            "data": data or {},
            "ts": int(time.time() * 1000),
        }
        self.entries.append(entry)
        return entry

    def query_for_viewer(self, seat: Optional[Seat], is_god: bool) -> List[Dict[str, Any]]:
        out = []
        for e in self.entries:
            vis = e["visibility"]
            if is_god or vis == "public":
                out.append({k: v for k, v in e.items() if k != "visible_to"})
            elif seat is not None and vis == "wolf" and seat.is_wolf():
                out.append({k: v for k, v in e.items() if k != "visible_to"})
            elif seat is not None and vis == "private" and e["visible_to"] and seat.seat_id in e["visible_to"]:
                out.append({k: v for k, v in e.items() if k != "visible_to"})
        return out


_UNIQUE_GOD_ROLES = {"seer", "witch", "guard", "hunter", "gravekeeper", "dreamcatcher", "dancer"}
_WOLF_ROLE_KEYS = {"wolf", "wolf_king", "white_wolf_king", "wolf_beauty", "masquerade"}


class BeliefTracker:
    """Per-observer dynamic belief ledger tracking suspicion shifts and evidence citations."""

    def __init__(self):
        self.beliefs: Dict[int, Dict[int, Dict[str, Any]]] = {}
        self.total_shifts: int = 0
        self.unjustified_shifts: int = 0

    def clear(self):
        self.beliefs = {}
        self.total_shifts = 0
        self.unjustified_shifts = 0

    def _entry(self, observer_id: int, target_id: int) -> Dict[str, Any]:
        obs = self.beliefs.setdefault(observer_id, {})
        return obs.setdefault(
            target_id,
            {
                "seat": target_id,
                "suspicion": 0.5,
                "previous_suspicion": 0.5,
                "claimed_role": None,
                "supporting_evidence": [],
                "counter_evidence": [],
                "last_change_reason": "",
                "wolf_public_stance": None,
            },
        )

    def update_from_public_speech(
        self,
        observer_ids: List[int],
        day: int,
        speaker: int,
        msg_id: int,
        claimed_role: Optional[str],
        supports: List[int],
        accuses: List[int],
    ):
        for oid in observer_ids:
            if oid == speaker:
                continue
            ent = self._entry(oid, speaker)
            if claimed_role:
                ent["claimed_role"] = claimed_role
            if msg_id not in ent["supporting_evidence"] and claimed_role:
                ent["supporting_evidence"].append(msg_id)
                ent["supporting_evidence"] = ent["supporting_evidence"][-8:]
            if accuses and msg_id not in ent["counter_evidence"]:
                # Track speaker's own aggressiveness slightly if accusing observer
                if oid in accuses:
                    ent["previous_suspicion"] = ent["suspicion"]
                    ent["suspicion"] = round(min(1.0, ent["suspicion"] + 0.14), 2)
                    ent["counter_evidence"].append(msg_id)
                    ent["counter_evidence"] = ent["counter_evidence"][-8:]
                    ent["last_change_reason"] = f"D{day}公开施压/怀疑你"
            if oid in supports:
                ent["previous_suspicion"] = ent["suspicion"]
                ent["suspicion"] = round(max(0.0, ent["suspicion"] - 0.1), 2)
                ent["last_change_reason"] = f"D{day}公开表态维护你"

    def update_from_vote(self, observer_ids: List[int], day: int, voter: int, target: Optional[int]):
        if target is None:
            return
        for oid in observer_ids:
            if oid == voter:
                continue
            if target == oid:
                ent = self._entry(oid, voter)
                ent["previous_suspicion"] = ent["suspicion"]
                ent["suspicion"] = round(min(1.0, ent["suspicion"] + 0.18), 2)
                ent["last_change_reason"] = f"D{day}投票指向你"

    def record_decision_shift(
        self,
        observer_id: int,
        target_id: Optional[int],
        new_suspicion: float,
        evidence_ids: List[int],
        reason: str,
        wolf_public_stance: Optional[str] = None,
    ):
        if target_id is None:
            return
        ent = self._entry(observer_id, target_id)
        old = float(ent["suspicion"])
        clamped = round(max(0.0, min(1.0, new_suspicion)), 2)
        delta = abs(clamped - old)
        if delta >= 0.12:
            self.total_shifts += 1
            if delta >= 0.25 and not evidence_ids:
                self.unjustified_shifts += 1
        ent["previous_suspicion"] = old
        ent["suspicion"] = clamped
        if evidence_ids:
            for eid in evidence_ids[:4]:
                if eid not in ent["supporting_evidence"]:
                    ent["supporting_evidence"].append(eid)
            ent["supporting_evidence"] = ent["supporting_evidence"][-8:]
        ent["last_change_reason"] = str(reason or "")[:64]
        if wolf_public_stance is not None:
            ent["wolf_public_stance"] = wolf_public_stance

    def build_prompt_summary(self, seat: Seat, max_items: int = 6) -> str:
        obs = self.beliefs.get(seat.seat_id)
        if not obs:
            return ""
        ranked = sorted(
            obs.values(),
            key=lambda e: abs(float(e["suspicion"]) - 0.5),
            reverse=True,
        )[:max_items]
        lines = []
        for ent in ranked:
            eids = ",".join(f"#{i}" for i in ent["supporting_evidence"][-3:])
            ev_txt = f" 证据[{eids}]" if eids else ""
            rsn = f"（{ent['last_change_reason']}）" if ent["last_change_reason"] else ""
            lines.append(
                f"{ent['seat']}号: 怀疑度{int(ent['suspicion'] * 100)}%(前{int(ent['previous_suspicion'] * 100)}%){ev_txt}{rsn}"
            )
        if seat.is_wolf():
            tactic_map = {"jump": "悍跳", "charge": "冲锋", "hook": "倒钩"}
            lines.append(f"【狼队双层立场】真实策略={tactic_map.get(seat.wolf_tactic, '潜伏')}；对外请维持自洽人设。")
        return "【第4.5层·个人信念演化（改变立场须给出新证据或认错）】\n" + "\n".join(lines)

    def to_snapshot_dict(self) -> Dict[str, Any]:
        return {
            "beliefs": {
                str(ok): {str(tk): dict(tv) for tk, tv in ov.items()}
                for ok, ov in self.beliefs.items()
            },
            "total_shifts": self.total_shifts,
            "unjustified_shifts": self.unjustified_shifts,
        }

    def load_snapshot_dict(self, data: Dict[str, Any]):
        self.beliefs = {
            int(ok): {int(tk): dict(tv) for tk, tv in ov.items()}
            for ok, ov in (data.get("beliefs") or {}).items()
        }
        self.total_shifts = int(data.get("total_shifts", 0))
        self.unjustified_shifts = int(data.get("unjustified_shifts", 0))


class AIMemoryStore:
    """Four-layer observer-filtered AI memory + personal public stance ledger + BeliefTracker."""

    def __init__(self):
        self.public_claims: List[Dict[str, Any]] = []
        self.stances: Dict[int, Dict[str, Any]] = {}
        self.ai_decisions: List[Dict[str, Any]] = []
        self.beliefs = BeliefTracker()

    def clear(self):
        self.public_claims = []
        self.stances = {}
        self.ai_decisions = []
        self.beliefs.clear()

    def ensure_stance(self, seat_id: int) -> Dict[str, Any]:
        return self.stances.setdefault(
            seat_id,
            {
                "public_role_claim": None,
                "claimed_checks": [],
                "supported_players": [],
                "accused_players": [],
                "previous_votes": [],
            },
        )

    def ingest_public_speech(self, msg_id: int, day: int, seat_id: int, text: str, all_seat_ids: Optional[List[int]] = None):
        if not text:
            return
        stance = self.ensure_stance(seat_id)
        claimed_role: Optional[str] = None
        new_supports: List[int] = []
        new_accuses: List[int] = []

        role_match = _RE_ROLE_CLAIM.search(text)
        if role_match:
            prefix = text[max(0, role_match.start() - 6) : role_match.start()]
            if not _RE_HYPOTHETICAL.search(prefix):
                word = role_match.group(1)
                role_key = _ROLE_WORD_TO_KEY.get(word, word)
                claimed_role = role_key
                stance["public_role_claim"] = role_key
                self.public_claims.append({
                    "event_id": f"pc_{msg_id}_role",
                    "kind": "role_claim",
                    "day": day,
                    "speaker": seat_id,
                    "claim_role": role_key,
                    "claim_label": word,
                    "target": None,
                    "verdict": None,
                    "verified": False,
                    "source_msg_id": msg_id,
                    "text_excerpt": text[:72],
                })

        for m in _RE_CHECK_CLAIM.finditer(text):
            clause_start = max(text.rfind("。", 0, m.start()), text.rfind("！", 0, m.start()), text.rfind("？", 0, m.start()), -1) + 1
            clause_prefix = text[clause_start : m.start()]
            if _RE_HYPOTHETICAL.search(clause_prefix):
                continue
            target_id = int(m.group(1))
            verdict_word = m.group(2)
            verdict = "wolf" if verdict_word in ("查杀", "狼人") else "good"
            if stance["public_role_claim"] is None:
                stance["public_role_claim"] = "seer"
                claimed_role = "seer"
            record = {"day": day, "target": target_id, "result": verdict, "source_msg_id": msg_id}
            if not any(c["target"] == target_id and c["result"] == verdict and c["day"] == day for c in stance["claimed_checks"]):
                stance["claimed_checks"].append(record)
            self.public_claims.append({
                "event_id": f"pc_{msg_id}_chk_{target_id}",
                "kind": "check_claim",
                "day": day,
                "speaker": seat_id,
                "claim_role": "seer",
                "claim_label": "预言家查验",
                "target": target_id,
                "verdict": verdict,
                "verified": False,
                "source_msg_id": msg_id,
                "text_excerpt": text[:72],
            })

        for m in _RE_SUPPORT.finditer(text):
            tid = int(m.group(1))
            if tid != seat_id:
                new_supports.append(tid)
                if tid not in stance["supported_players"]:
                    stance["supported_players"].append(tid)
                self.public_claims.append({
                    "event_id": f"pc_{msg_id}_sup_{tid}",
                    "kind": "support",
                    "day": day,
                    "speaker": seat_id,
                    "claim_role": None,
                    "claim_label": f"站边/维护 {tid}号",
                    "target": tid,
                    "verdict": "support",
                    "verified": False,
                    "source_msg_id": msg_id,
                    "text_excerpt": text[:72],
                })

        for m in _RE_ACCUSE.finditer(text):
            tid = int(m.group(1))
            if tid != seat_id:
                new_accuses.append(tid)
                if tid not in stance["accused_players"]:
                    stance["accused_players"].append(tid)
                self.public_claims.append({
                    "event_id": f"pc_{msg_id}_acc_{tid}",
                    "kind": "accuse",
                    "day": day,
                    "speaker": seat_id,
                    "claim_role": None,
                    "claim_label": f"怀疑/归票 {tid}号",
                    "target": tid,
                    "verdict": "accuse",
                    "verified": False,
                    "source_msg_id": msg_id,
                    "text_excerpt": text[:72],
                })

        if all_seat_ids:
            self.beliefs.update_from_public_speech(
                all_seat_ids, day, seat_id, msg_id, claimed_role, new_supports, new_accuses
            )

    def record_vote(self, day: int, title: str, voter_id: int, target_id: Optional[int], all_seat_ids: Optional[List[int]] = None):
        stance = self.ensure_stance(voter_id)
        stance["previous_votes"].append({"day": day, "title": title, "target": target_id})
        if all_seat_ids:
            self.beliefs.update_from_vote(all_seat_ids, day, voter_id, target_id)

    def build_public_evidence_projection(self, room: Any) -> Dict[str, Any]:
        """Strictly public-only evidence & contradiction projection. Never exposes hidden roles."""
        contradictions: List[Dict[str, Any]] = []
        seen_cids: Set[str] = set()

        # 1. Counter-claims on unique god roles
        role_claimers: Dict[str, List[Dict[str, Any]]] = {}
        for c in self.public_claims:
            cr = c.get("claim_role")
            if c.get("kind") == "role_claim" and cr in _UNIQUE_GOD_ROLES:
                role_claimers.setdefault(cr, []).append(c)
        for cr, clist in role_claimers.items():
            uniq_speakers = sorted({int(c["speaker"]) for c in clist})
            if len(uniq_speakers) >= 2:
                cid = f"cc_{cr}_{'_'.join(str(x) for x in uniq_speakers)}"
                if cid not in seen_cids:
                    seen_cids.add(cid)
                    role_label = next((k for k, v in _ROLE_WORD_TO_KEY.items() if v == cr), cr)
                    contradictions.append({
                        "id": cid,
                        "kind": "counter_claim",
                        "seats": uniq_speakers,
                        "day": max(int(c.get("day", 1)) for c in clist),
                        "summary": f"{'、'.join(f'{s}号' for s in uniq_speakers)} 均公开起跳【{role_label}】，存在对跳冲突",
                        "evidence_msg_ids": [int(c["source_msg_id"]) for c in clist if c.get("source_msg_id")][-4:],
                    })

        # 2. Supported seat X publicly, yet voted for seat X later / same day
        for seat_id, stance in sorted(self.stances.items()):
            sup_claims = [c for c in self.public_claims if c.get("speaker") == seat_id and c.get("kind") == "support"]
            acc_claims = [c for c in self.public_claims if c.get("speaker") == seat_id and c.get("kind") == "accuse"]
            for sc in sup_claims:
                tid = sc.get("target")
                if tid is None:
                    continue
                for v in stance.get("previous_votes", []):
                    if v.get("target") == tid and int(v.get("day", 0)) >= int(sc.get("day", 0)):
                        cid = f"sup_vote_{seat_id}_{tid}_d{v.get('day')}"
                        if cid not in seen_cids:
                            seen_cids.add(cid)
                            contradictions.append({
                                "id": cid,
                                "kind": "stance_vote_flip",
                                "seats": [seat_id, tid],
                                "day": int(v.get("day", sc.get("day", 1))),
                                "summary": f"{seat_id}号 D{sc.get('day')} 曾公开维护 {tid}号，但 D{v.get('day')} 投票指向 {tid}号",
                                "evidence_msg_ids": [int(sc["source_msg_id"])] if sc.get("source_msg_id") else [],
                            })
                            break
                for ac in acc_claims:
                    if ac.get("target") == tid and int(ac.get("day", 0)) > int(sc.get("day", 0)):
                        cid = f"sup_acc_{seat_id}_{tid}_d{ac.get('day')}"
                        if cid not in seen_cids:
                            seen_cids.add(cid)
                            contradictions.append({
                                "id": cid,
                                "kind": "stance_reversal",
                                "seats": [seat_id, tid],
                                "day": int(ac.get("day", 1)),
                                "summary": f"{seat_id}号 D{sc.get('day')} 维护 {tid}号，D{ac.get('day')} 转为怀疑/归票 {tid}号",
                                "evidence_msg_ids": [
                                    int(x) for x in (sc.get("source_msg_id"), ac.get("source_msg_id")) if x
                                ],
                            })
                            break

        seat_summaries = []
        for s in room.seats:
            st = self.stances.get(s.seat_id, {})
            seat_summaries.append({
                "seat_id": s.seat_id,
                "name": s.name,
                "public_role_claim": st.get("public_role_claim"),
                "claimed_checks": list(st.get("claimed_checks", [])),
                "supported_players": list(st.get("supported_players", [])),
                "accused_players": list(st.get("accused_players", [])),
                "previous_votes": list(st.get("previous_votes", []))[-8:],
            })

        return {
            "claims": self.public_claims[-80:],
            "seat_summaries": seat_summaries,
            "contradictions": contradictions[-24:],
        }

    def record_decision(
        self,
        day: int,
        phase: str,
        seat_id: int,
        purpose: str,
        target: Optional[int],
        reason: str,
        evidence_ids: List[int],
        confidence: float,
        model: str,
        valid: bool = True,
    ):
        self.ai_decisions.append({
            "day": day,
            "phase": phase,
            "seat_id": seat_id,
            "purpose": purpose,
            "target": target,
            "reason": str(reason or "")[:120],
            "evidence_ids": list(evidence_ids or []),
            "confidence": round(max(0.0, min(1.0, float(confidence or 0.5))), 2),
            "model": model,
            "valid": valid,
        })

    def build_prompt_context(self, room: Any, seat: Seat) -> str:
        """Builds strict 4-layer observer-filtered context. NEVER exposes other players' hidden roles."""
        role_meta = ROLE_INFO[seat.role] if seat.role else {"name": "未知", "faction": "未知"}
        alive_ids = [s.seat_id for s in room.seats if s.alive]
        dead_info = [
            f"{s.seat_id}号({s.eliminated_reason or '已出局'})"
            for s in room.seats
            if not s.alive
        ]
        revealed_idiots = [s.seat_id for s in room.seats if s.idiot_revealed]

        # Project phase name so AI obeys same night-masking rules as human players
        projected_phase = room.phase.value
        if room._is_night_subphase(room.phase) and not room._can_see_night_phase(room.phase, seat, False):
            projected_phase = Phase.NIGHT_ACTION.value

        # Layer 1: Hard Engine Facts
        lines = [
            f"【固定人物】你是 {seat.seat_id}号 {seat.name}（{seat.character_title}），性格：{seat.ai_persona}。",
            f"【本局底牌】{role_meta['name']}（{role_meta['faction']}）。请勿在发言中说出「综合以上分析」等AI套话。",
            f"【第1层·规则事实】第 {room.day} 天，阶段：{projected_phase}，存活：{alive_ids}，出局：{dead_info or '无'}，警长：{room.sheriff_id or '无'}。",
        ]
        if revealed_idiots:
            lines.append(f"【明置白痴（无投票权，勿归票）】{revealed_idiots}。")

        if room.vote_history:
            vote_lines = []
            for vh in room.vote_history:
                summary = "；".join(
                    f"{r['target']}号({r['score']}票←{','.join(r['voters'])})"
                    for r in vh.get("rows", [])
                )
                if vh.get("abstainers"):
                    summary += f"；弃权:{','.join(vh['abstainers'])}"
                vote_lines.append(f"D{vh['day']} {vh['title']}: {summary or '无投票'}")
            lines.append("【完整历史票型】\n" + "\n".join(vote_lines))

        # Layer 2: Unverified Public Claims
        if self.public_claims:
            claim_lines = []
            for c in self.public_claims[-30:]:
                if c.get("target") is not None:
                    vlabel = "查杀(狼)" if c.get("verdict") == "wolf" else "金水(好)"
                    claim_lines.append(
                        f"D{c['day']} [#{c['source_msg_id']}] {c['speaker']}号声称验过 {c['target']}号={vlabel}（公开证词，未经证实）"
                    )
                else:
                    claim_lines.append(
                        f"D{c['day']} [#{c['source_msg_id']}] {c['speaker']}号声称自己是【{c['claim_label']}】（公开证词，未经证实）"
                    )
            lines.append("【第2层·公开证词表（未经证实）】\n" + "\n".join(claim_lines))

        # Layer 3: Private Role Knowledge (ONLY own role knowledge)
        priv_lines: List[str] = []
        if seat.is_pack_wolf():
            wolves = [f"{s.seat_id}号({s.name})" for s in room.seats if s.is_pack_wolf()]
            tactic_map = {"jump": "悍跳狼", "charge": "冲锋狼", "hook": "倒钩狼"}
            tactic_label = tactic_map.get(seat.wolf_tactic, "自由发挥")
            priv_lines.append(f"狼队友：{', '.join(wolves)}；你的战术分工：{tactic_label}。")
            if room.wolf_plans and room.phase == Phase.NIGHT_WOLF:
                plans = ", ".join(f"{k}号→{v}号" for k, v in room.wolf_plans.items() if v is not None)
                if plans:
                    priv_lines.append(f"当前狼队拟刀：{plans}。")
            if seat.role == Role.WOLF_BEAUTY and room.night_charm_target:
                priv_lines.append(f"今晚已魅惑：{room.night_charm_target}号。")
        elif seat.role == Role.MASQUERADE:
            inherited = room._masquerade_inherited_knife()
            priv_lines.append(f"你是假面（独狼，{'已接刀' if inherited else '尚未与普狼见面，不可自爆'}，免疫女巫毒药）。")
            priv_lines.append(f"上晚面具目标：{room.last_mask_target or '无'}（不可连戴同一人）。")
            if room.masquerade_checks:
                chk_txt = ", ".join(
                    f"D{c['day']}:{c['seat_id']}号={'在舞池' if c['in_pool'] else '不在舞池'}"
                    for c in room.masquerade_checks[-6:]
                )
                priv_lines.append(f"舞池查验记录：{chk_txt}。")
        if seat.role == Role.DANCER:
            danced = sorted(room.danced_seats)
            priv_lines.append(f"你是舞者（免疫女巫毒药）；已共舞座位：{danced or '无'}；今晚舞池：{room.night_dance_pool or '无'}。")
        if seat.role == Role.SEER and room.seer_checks:
            checks = [f"{k}号={'狼人(查杀)' if v else '好人(金水)'}" for k, v in room.seer_checks.items()]
            priv_lines.append(f"真实查验记录：{', '.join(checks)}。")
        if seat.role == Role.WITCH:
            priv_lines.append(
                f"解药：{'已用' if room.witch_save_used else '可用'}，毒药：{'已用' if room.witch_poison_used else '可用'}。"
            )
            if room.phase == Phase.NIGHT_WITCH and not room.witch_save_used and room.night_wolf_target:
                priv_lines.append(f"今晚刀口：{room.night_wolf_target}号。")
        if seat.role == Role.GUARD:
            priv_lines.append(f"上晚守护：{room.last_guard_target or '无'}（今晚不可连守）。")
        if seat.role == Role.GRAVEKEEPER and room.gravekeeper_verdicts:
            gk_txt = ", ".join(
                f"D{v['day']}放逐{v['seat_id']}号={'狼人阵营' if v['is_wolf'] else '好人阵营'}"
                for v in room.gravekeeper_verdicts
            )
            priv_lines.append(f"守墓人验尸记录：{gk_txt}。")
        if seat.role == Role.DREAMCATCHER:
            priv_lines.append(f"上晚入梦目标：{room.last_dream_target or '无'}（连续两晚摄同一人会梦死）。")
        if priv_lines:
            lines.append("【第3层·私有底牌情报】" + " ".join(priv_lines))

        # Layer 4: Self Public Stance Ledger
        stance = self.stances.get(seat.seat_id)
        if stance:
            st_parts = []
            if stance.get("public_role_claim"):
                st_parts.append(f"曾公开宣称身份={stance['public_role_claim']}")
            if stance.get("claimed_checks"):
                chk_s = ", ".join(
                    f"D{c['day']}:{c['target']}号={'查杀' if c['result'] == 'wolf' else '金水'}"
                    for c in stance["claimed_checks"]
                )
                st_parts.append(f"已报查验=[{chk_s}]")
            if stance.get("supported_players"):
                st_parts.append(f"曾维护={stance['supported_players']}")
            if stance.get("accused_players"):
                st_parts.append(f"曾怀疑/归票={stance['accused_players']}")
            if stance.get("previous_votes"):
                pv = ", ".join(f"D{v['day']}:{v['target'] or '弃权'}" for v in stance["previous_votes"][-6:])
                st_parts.append(f"过往投票=[{pv}]")
            if st_parts:
                lines.append("【第4层·你的过往公开立场（请保持一致或解释改变理由）】" + "；".join(st_parts) + "。")

        # Layer 4.5: BeliefTracker dynamic summary
        belief_txt = self.beliefs.build_prompt_summary(seat)
        if belief_txt:
            lines.append(belief_txt)

        # Difficulty-aware memory window & instruction
        diff_key = getattr(room.config, "ai_difficulty", "standard")
        profile = AI_DIFFICULTY_PROFILES.get(diff_key, AI_DIFFICULTY_PROFILES["standard"])
        lines.append(f"【行为档位·{profile['label']}】{profile['prompt_hint']}")

        # Recent visible speech window (scaled by difficulty, tagged with [#id] for evidence citation)
        recent = room.public_messages_for_ai(seat, limit=int(profile["memory_window"]))
        if recent:
            lines.append("【近期可见发言与事件】\n" + "\n".join(recent))
        return "\n".join(lines)


def build_match_highlights(room: Any) -> List[Dict[str, Any]]:
    """Deterministic post-game highlights, metrics & HSR-themed titles (zero LLM cost)."""
    wolf_ids = {s.seat_id for s in room.seats if s.is_wolf()}
    exile_votes = [vh for vh in room.vote_history if "放逐" in vh.get("title", "") or "PK" in vh.get("title", "")]
    highlights: List[Dict[str, Any]] = []

    for s in room.seats:
        wolf_vote_hits = 0
        wolf_vote_total = 0
        decisive_votes = 0
        for vh in exile_votes:
            rows = vh.get("rows", [])
            top_score = 0.0
            try:
                scores = [float(r.get("score", 0)) for r in rows]
                top_score = max(scores) if scores else 0.0
            except (TypeError, ValueError):
                top_score = 0.0
            for row in rows:
                t = row.get("target")
                for vlabel in row.get("voters", []):
                    num_str = str(vlabel).split("号")[0].strip()
                    if num_str.isdigit() and int(num_str) == s.seat_id:
                        wolf_vote_total += 1
                        if t in wolf_ids:
                            wolf_vote_hits += 1
                        try:
                            rs = float(row.get("score", 0))
                            if top_score > 0 and rs == top_score and t in wolf_ids:
                                decisive_votes += 1
                        except (TypeError, ValueError):
                            pass

        skill_hits = 0
        moment = ""
        if s.role == Role.SEER:
            skill_hits = sum(1 for _, is_w in room.seer_checks.items() if is_w)
            if skill_hits:
                moment = f"夜间查验精准抓出 {skill_hits} 名狼人。"
        elif s.role == Role.WITCH:
            for na in room.night_history:
                if na.get("witch_save") and na.get("wolf_target") == na.get("witch_save"):
                    skill_hits += 1
                    moment = f"D{na['night_id']} 夜解药精准捞回狼刀目标 {na['witch_save']}号。"
                if na.get("witch_poison") in wolf_ids:
                    skill_hits += 1
                    moment = f"D{na['night_id']} 夜毒药精准带走狼人 {na['witch_poison']}号。"
        elif s.role == Role.GUARD:
            for na in room.night_history:
                if na.get("guard_target") and na.get("guard_target") == na.get("wolf_target") and not na.get("witch_save"):
                    skill_hits += 1
                    moment = f"D{na['night_id']} 夜成功守护平安 {na['guard_target']}号。"
        elif s.is_wolf():
            if s.alive:
                skill_hits += 1
                moment = f"潜伏存活至终局（第 {room.day} 天）。"
        if not moment:
            if decisive_votes > 0:
                moment = f"关键放逐轮投中狼人 {decisive_votes} 次，推动局势反转。"
            elif s.sheriff:
                moment = "掌管星穹警徽，主导本局发言顺位与归票节奏。"
            elif s.alive:
                moment = f"冷静生存至第 {room.day} 天终局结算。"
            else:
                moment = f"{s.eliminated_reason or '出局'}前完成了本局阵营任务。"

        is_win = (room.winner == "wolf" and s.is_wolf()) or (room.winner == "good" and not s.is_wolf())
        score = (50 if is_win else 30) + wolf_vote_hits * 12 + decisive_votes * 10 + skill_hits * 15 + (8 if s.alive else 0)
        if s.role == Role.SEER and skill_hits >= 1:
            title = "洞察星轨"
        elif s.role == Role.WITCH and skill_hits >= 1:
            title = "逆命调药师"
        elif s.role == Role.GUARD and skill_hits >= 1:
            title = "银盾守望者"
        elif s.is_wolf() and is_win and s.alive:
            title = "暗影剧作家"
        elif decisive_votes >= 1 and not s.is_wolf():
            title = "破晓执票官"
        elif s.sheriff:
            title = "列车领航员"
        elif s.alive:
            title = "星海幸存者"
        else:
            title = "旅途见证者"

        role_info = ROLE_INFO.get(s.role) if s.role else None
        highlights.append({
            "seat_id": s.seat_id,
            "name": s.name,
            "character_id": s.character_id,
            "role": s.role.value if s.role else None,
            "role_name": role_info["name"] if role_info else "未知",
            "team": role_info["team"] if role_info else "unknown",
            "alive": s.alive,
            "survived_days": room.day if s.alive else max(1, room.day - 1),
            "wolf_vote_hits": wolf_vote_hits,
            "wolf_vote_total": wolf_vote_total,
            "decisive_votes": decisive_votes,
            "skill_hits": skill_hits,
            "title": title,
            "highlight": moment,
            "score": score,
        })
    return highlights


def build_review_report(room: Any) -> Dict[str, Any]:
    identities = []
    for s in room.seats:
        stance = room.memory.stances.get(s.seat_id, {})
        metrics = room.ai_metrics.get(s.seat_id, {})
        role_val = s.role.value if s.role else None
        role_info = ROLE_INFO.get(s.role) if s.role else None
        override = room.config.seat_ai_overrides.get(str(s.seat_id), {})
        model_used = (
            override.get("model")
            if override.get("enabled") and override.get("model")
            else (room.config.ai.model if room.config.ai.enabled else "local-persona")
        )
        identities.append({
            "seat_id": s.seat_id,
            "name": s.name,
            "character_id": s.character_id,
            "is_ai": s.is_ai,
            "role": role_val,
            "role_name": role_info["name"] if role_info else "未知",
            "team": role_info["team"] if role_info else "unknown",
            "alive": s.alive,
            "sheriff": s.sheriff,
            "idiot_revealed": s.idiot_revealed,
            "eliminated_reason": s.eliminated_reason,
            "public_claim": stance.get("public_role_claim"),
            "model_used": model_used if s.is_ai else "human",
            "ai_stats": metrics,
        })
    return {
        "room_code": room.code,
        "winner": room.winner,
        "win_reason": room.win_reason,
        "days": room.day,
        "identities": identities,
        "night_actions": list(room.night_history),
        "vote_history": list(room.vote_history),
        "ai_decisions": list(room.memory.ai_decisions),
        "timeline": list(room.timeline),
        "highlights": build_match_highlights(room),
        "belief_stats": {
            "total_shifts": room.memory.beliefs.total_shifts,
            "unjustified_shifts": room.memory.beliefs.unjustified_shifts,
        },
    }


def export_replay(room: Any, scope: str = "public", session_id: Optional[str] = None, fmt: str = "json") -> Tuple[str, str]:
    clean_scope = scope if scope in ("public", "personal", "full") else "public"
    clean_fmt = fmt if fmt in ("json", "markdown") else "json"

    is_god = bool(
        room.phase == Phase.GAME_OVER
        or (session_id and room._is_god_viewer(session_id))
    )
    if clean_scope == "full" and not is_god:
        raise PermissionError("仅对局结束或观战/上帝视角允许导出全知复盘")

    seat = room.find_seat_by_session(session_id) if session_id else None
    if clean_scope == "full":
        msgs = [{k: v for k, v in m.items() if k != "visible_to"} for m in room.messages]
        timeline = list(room.timeline)
        review = build_review_report(room)
    elif clean_scope == "personal":
        msgs = [
            {k: v for k, v in m.items() if k != "visible_to"}
            for m in room.messages
            if room._can_see_message(m, seat, False)
        ]
        timeline = [t for t in room.timeline if t.get("tone") != "night"]
        review = None
    else:
        msgs = [
            {k: v for k, v in m.items() if k != "visible_to"}
            for m in room.messages
            if m.get("channel") == "public"
        ]
        timeline = [t for t in room.timeline if t.get("tone") != "night"]
        review = None

    payload = {
        "room_code": room.code,
        "scope": clean_scope,
        "phase": room.phase.value,
        "day": room.day,
        "winner": room.winner,
        "win_reason": room.win_reason,
        "vote_history": list(room.vote_history),
        "timeline": timeline,
        "messages": msgs,
    }
    if review is not None:
        payload["review"] = review

    if clean_fmt == "json":
        return json.dumps(payload, ensure_ascii=False, indent=2), "application/json; charset=utf-8"

    # Markdown export
    md = [
        f"# 月蚀议会 · 对局战报（房间 `{room.code}`）",
        f"- 视角范围：`{clean_scope}`",
        f"- 天数：第 {room.day} 天",
        f"- 阶段：`{room.phase.value}`",
    ]
    if room.winner:
        wlabel = "好人阵营获胜" if room.winner == "good" else "狼人阵营获胜"
        md.append(f"- 结果：**{wlabel}** — {room.win_reason}")

    if review is not None:
        md.append("\n## 全员身份与模型对照")
        md.append("| 座位 | 角色名 | 真实身份 | 公开声称 | 存活/死因 | 驱动 |")
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for row in review["identities"]:
            status = "存活" if row["alive"] else (row["eliminated_reason"] or "出局")
            md.append(
                f"| {row['seat_id']}号 | {row['name']} | {row['role_name']} | {row['public_claim'] or '-'} | {status} | {row['model_used']} |"
            )

        if review["night_actions"]:
            md.append("\n## 夜间行动记录")
            for na in review["night_actions"]:
                md.append(
                    f"- **D{na['night_id']}**：狼刀 `{na.get('wolf_target') or '空'}` · 守护 `{na.get('guard_target') or '空'}` · 解药 `{na.get('witch_save') or '无'}` · 毒药 `{na.get('witch_poison') or '无'}` · 摄梦 `{na.get('dream_target') or '无'}` · 魅惑 `{na.get('charm_target') or '无'}` · 死亡 `{na.get('deaths') or []}`"
                )

    if room.vote_history:
        md.append("\n## 历史票型")
        for vh in room.vote_history:
            summary = "；".join(
                f"{r['target']}号({r['score']}票←{','.join(r['voters'])})"
                for r in vh.get("rows", [])
            )
            md.append(f"- **D{vh['day']} {vh['title']}**：{summary or '无人投票'}")

    md.append("\n## 关键发言记录")
    for m in msgs:
        if m.get("kind") == "chat":
            ch = "[狼队]" if m.get("channel") == "wolf" else ""
            md.append(f"- **D{m.get('day')} {ch}{m.get('seat_id')}号 {m.get('sender_name')}**：{m.get('text')}")
        elif m.get("kind") in ("system", "private"):
            md.append(f"- *[{m.get('kind')}] D{m.get('day')}* {m.get('text')}")

    return "\n".join(md) + "\n", "text/markdown; charset=utf-8"
