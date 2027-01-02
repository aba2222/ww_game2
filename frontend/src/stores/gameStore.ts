import { defineStore } from 'pinia'
import { computed, reactive, ref } from 'vue'
import type {
  ActiveRoomSummary,
  BranchOrigin,
  ChallengeState,
  CheckpointSummary,
  ClockState,
  CustomBoardTemplate,
  DancerContext,
  DreamcatcherContext,
  GameEvent,
  GameMessage,
  GameStateSnapshot,
  GravekeeperContext,
  GuardContext,
  MasqueradeContext,
  Permissions,
  Phase,
  PhaseProgress,
  PresetMeta,
  PublicEvidence,
  ReviewReport,
  Seat,
  TimelineEntry,
  WitchContext,
  WolfBeautyContext,
  WsEnvelope,
} from '../types/game'
import { useNotebookStore } from './notebookStore'
import { useUiStore } from './uiStore'
import { useGameFX } from '../composables/useGameFX'
import { getRoleCardMeta } from '../data/roleCards'

export const PHASE_LABELS: Record<Phase, string> = {
  lobby: '议会集结',
  reveal: '底牌揭晓',
  night_action: '暗夜降临',
  night_dreamcatcher: '摄梦入眠',
  night_dancer: '舞者开舞',
  night_masquerade_check: '假面探池',
  night_masquerade_mask: '假面赐具',
  night_guard: '守卫巡夜',
  night_wolf: '狼群暗议',
  night_wolf_beauty: '狼魅低语',
  night_witch: '女巫制药',
  night_seer: '预言查验',
  night_gravekeeper: '守墓验尸',
  sheriff_signup: '警长竞选',
  sheriff_speech: '警上陈词',
  sheriff_vote: '警徽投票',
  sheriff_pk_speech: '警长PK发言',
  sheriff_pk_vote: '警长PK复投',
  sheriff_order: '警长定序',
  day_announce: '黎明公告',
  shoot_hunter: '猎人击发',
  shoot_wolf_king: '狼王击发',
  shoot_white_wolf: '白狼王带人',
  sheriff_transfer: '警徽移交',
  testament: '遗言陈述',
  day_speech: '圆桌辩论',
  challenge_response: '议会质询',
  day_vote: '放逐表决',
  day_pk_speech: '放逐PK辩护',
  day_pk_vote: '放逐PK复投',
  game_over: '终局复盘',
}

export const PHASE_HINTS: Record<Phase, string> = {
  lobby: '等待房主开启议会，空位可由 12 位学院角色 AI 自动补齐',
  reveal: '请记住你的秘密身份，月蚀即将降临',
  night_action: '天黑请闭眼，暗夜行动进行中，请静候黎明到来',
  night_dreamcatcher: '摄梦人请选择今晚入梦目标（连续两晚同目标将梦死）',
  night_dancer: '舞者请点击圆桌选择 3 名未共舞玩家进入舞池（自参时 3 人免疫狼刀）',
  night_masquerade_check: '假面请选择 1 名玩家查验其是否在今晚舞池中',
  night_masquerade_mask: '假面可为 1 名玩家戴上面具（反转其舞池结算阵营，不可连戴）',
  night_guard: '守卫请选择今晚守护的座位（不可连续两晚守护同一人）',
  night_wolf: '狼队夜间协同中：可标记拟击杀目标并统一刀口',
  night_wolf_beauty: '狼美人请选择今晚魅惑一名非狼玩家',
  night_witch: '女巫依次决定是否使用解药或毒药',
  night_seer: '预言家请选择一名存活座位查验阵营',
  night_gravekeeper: '守墓人查看昨日被放逐玩家的阵营',
  sheriff_signup: '想竞选警长的玩家请点击下方「上警竞选」',
  sheriff_speech: '候选人依次陈述，期间可选择退水',
  sheriff_vote: '警下玩家请点击心仪候选人投出警徽票',
  sheriff_pk_speech: '平票候选人依次进行警长 PK 发言',
  sheriff_pk_vote: '警下非 PK 玩家在平票候选人中选择',
  sheriff_order: '请警长选择从警左（顺时针）或警右（逆时针）开始发言',
  day_announce: '正在宣读昨夜发生的事情...',
  shoot_hunter: '猎人可选择开枪带走一名存活玩家，或放弃开枪',
  shoot_wolf_king: '狼王可选择开枪带走一名存活玩家，或放弃开枪',
  shoot_white_wolf: '白狼王自爆，请选择一名存活玩家带走',
  sheriff_transfer: '出局警长请选择移交对象，或撕毁警徽',
  testament: '出局玩家正在发表遗言',
  day_speech: '存活玩家依次发言，轮到你时对话框将解锁（引用公开证据可发起质询）',
  challenge_response: '被质询玩家正在针对公开证据进行回应陈述',
  day_vote: '点击圆桌座位投票放逐（警长拥有 1.5 票）',
  day_pk_speech: '平票玩家依次进行辩护发言',
  day_pk_vote: '非 PK 玩家请在平票座位中选择',
  game_over: '全部底牌已公开，可在复盘面板对照你的推理笔记',
}

function getOrCreateSessionId(): string {
  const key = 'ec-session-id'
  let id = localStorage.getItem(key)
  if (!id) {
    id = `u_${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`
    localStorage.setItem(key, id)
  }
  return id
}

function genActionId(): string {
  return `a_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
}

export const useGameStore = defineStore('game', () => {
  const ui = useUiStore()
  const notebook = useNotebookStore()
  const fx = useGameFX()

  const sessionId = ref(getOrCreateSessionId())
  const nickname = ref(localStorage.getItem('ec-nickname') || `旅人${Math.floor(10 + Math.random() * 89)}`)
  const activeRooms = ref<ActiveRoomSummary[]>([])
  const presets = ref<Record<string, PresetMeta>>({
    '6p': { label: '6人快节奏局', desc: '1狼 1狼王 · 预女守 · 1民', player_count: 6, roles: {} },
    '9p': { label: '9人标准预女猎', desc: '3狼 · 预女猎 · 3民', player_count: 9, roles: {} },
    '12p': { label: '12人预女猎守狼王', desc: '3狼 1狼王 · 预女猎守 · 4民', player_count: 12, roles: {} },
  })

  const savedAi = (() => {
    try {
      return JSON.parse(localStorage.getItem('ec-ai-cfg') || '{}')
    } catch {
      return {}
    }
  })()
  const aiForm = reactive({
    enabled: Boolean(savedAi.enabled),
    base_url: savedAi.base_url || 'https://api.deepseek.com/v1',
    model: savedAi.model || 'deepseek-chat',
    api_key: savedAi.api_key || '',
  })

  const roomCode = ref('')
  const isDemoMode = ref(false)
  const isHydrating = ref(false)
  const busy = ref(false)
  const connected = ref(false)
  const reconnecting = ref(false)
  const reconnectAttempt = ref(0)
  const lastSeq = ref(0)
  const savedCustomBoards = ref<CustomBoardTemplate[]>((() => {
    try {
      const parsed = JSON.parse(localStorage.getItem('ec-custom-boards') || '[]')
      return Array.isArray(parsed) ? parsed : []
    } catch {
      return []
    }
  })())

  const isHost = ref(false)
  const isSpectator = ref(false)
  const mySeatId = ref<number | null>(null)
  const myRole = ref<GameStateSnapshot['my_role']>(null)
  const myPreferredRole = ref('random')
  const phase = ref<Phase>('lobby')
  const phaseId = ref(0)
  const day = ref(0)
  const remainingSeconds = ref(0)
  const phaseDuration = ref(0)
  const currentSpeaker = ref<number | null>(null)
  const aiThinkingSeat = ref<number | null>(null)
  const sheriffId = ref<number | null>(null)
  const sheriffCandidates = ref<number[]>([])
  const voteProgress = reactive({ completed: 0, total: 0 })
  const wolfPlans = ref<Record<string, number | null>>({})
  const seats = ref<Seat[]>([])
  const config = ref<GameStateSnapshot['config']>({
    preset: '6p',
    player_count: 6,
    role_counts: {},
    win_rule: 'side',
    enable_sheriff: true,
    witch_self_save_first_night: true,
    double_detonate_voids_badge: true,
    wwk_drag_disables_hunter: true,
    first_night_dead_can_run_sheriff: true,
    competitive_night_mask: true,
    fixed_night_window: false,
    solo_god_view_on_death: true,
    ai_speed: 'normal',
    speech_seconds: 45,
    vote_seconds: 25,
    night_seconds: 22,
    ai: { enabled: false, base_url: '', model: '', has_api_key: false },
    seat_ai_overrides: {},
  })
  const permissions = ref<Permissions>({
    can_speak: false,
    can_act: false,
    can_detonate: false,
    can_end_speech: false,
    can_sheriff_join: false,
    can_sheriff_skip: false,
    can_sheriff_withdraw: false,
    valid_targets: [],
    allow_skip: false,
    action_purpose: '',
    my_submitted_action: '__none__',
  })
  const clock = ref<ClockState>({
    speed: 1,
    paused: false,
    skip_to_human_turn: false,
    can_control_clock: false,
    god_view_enabled: false,
    can_toggle_god_view: false,
  })
  const witch = ref<WitchContext | null>(null)
  const guard = ref<GuardContext | null>(null)
  const gravekeeper = ref<GravekeeperContext | null>(null)
  const dreamcatcher = ref<DreamcatcherContext | null>(null)
  const wolfBeauty = ref<WolfBeautyContext | null>(null)
  const dancer = ref<DancerContext | null>(null)
  const masquerade = ref<MasqueradeContext | null>(null)
  const winner = ref<'good' | 'wolf' | null>(null)
  const winReason = ref('')
  const timeline = ref<TimelineEntry[]>([])
  const review = ref<ReviewReport | null>(null)
  const messages = ref<GameMessage[]>([])
  const quoteTarget = ref<GameMessage | null>(null)
  const demoNightOverride = ref<boolean | null>(null)
  const activeVoteBallot = ref<GameMessage | null>(null)
  const phaseProgress = ref<PhaseProgress | null>(null)
  const publicEvidence = ref<PublicEvidence>({ claims: [], seat_summaries: [], contradictions: [] })
  const activeChallenge = ref<ChallengeState | null>(null)
  const checkpoints = ref<CheckpointSummary[]>([])
  const branchOrigin = ref<BranchOrigin | null>(null)
  const syncing = ref(false)
  const pendingActionIds = ref<Set<string>>(new Set())
  let lastReadMsgId = 0
  let ballotTimer: number | null = null

  let ws: WebSocket | null = null
  let countdownTimer: number | null = null
  let demoTimer: number | null = null
  let reconnectTimer: number | null = null
  let manualLeave = false
  let lastConnectSpec = false
  let rafId: number | null = null
  const MAX_RECONNECT_ATTEMPTS = 5
  const pendingDeltas = new Map<number, string>()

  const isNightPhase = computed(() => phase.value.startsWith('night'))
  const aliveCount = computed(() => seats.value.filter((s) => s.alive).length)
  const phaseLabel = computed(() => PHASE_LABELS[phase.value] ?? phase.value)
  const phaseHint = computed(() => PHASE_HINTS[phase.value] ?? '')
  const currentSpeakerSeat = computed(() =>
    currentSpeaker.value !== null ? seats.value.find((s) => s.seat_id === currentSpeaker.value) ?? null : null
  )
  const latestDialogue = computed<GameMessage | null>(() => {
    for (let i = messages.value.length - 1; i >= 0; i--) {
      if (messages.value[i].kind === 'chat') return messages.value[i]
    }
    return null
  })
  const latestNotice = computed<GameMessage | null>(() => {
    for (let i = messages.value.length - 1; i >= 0; i--) {
      const k = messages.value[i].kind
      if (k === 'private' || k === 'system' || k === 'admin') return messages.value[i]
    }
    return null
  })
  const voteSummaries = computed(() => messages.value.filter((m) => m.kind === 'vote_summary'))

  function setQuoteTarget(msg: GameMessage | null) {
    quoteTarget.value = msg
  }

  function presentVoteBallot(msg: GameMessage) {
    activeVoteBallot.value = msg
    if (ballotTimer) window.clearTimeout(ballotTimer)
    ballotTimer = window.setTimeout(() => {
      activeVoteBallot.value = null
    }, 8500)
  }

  function dismissVoteBallot() {
    activeVoteBallot.value = null
    if (ballotTimer) {
      window.clearTimeout(ballotTimer)
      ballotTimer = null
    }
  }

  function syncCountdown(sec: number, duration?: number) {
    if (countdownTimer) window.clearInterval(countdownTimer)
    remainingSeconds.value = Math.max(0, sec || 0)
    if (duration !== undefined) phaseDuration.value = duration
    if (remainingSeconds.value <= 0) return
    countdownTimer = window.setInterval(() => {
      if (clock.value.paused) return
      remainingSeconds.value = Math.max(0, remainingSeconds.value - 1)
      if (remainingSeconds.value <= 0 && countdownTimer) {
        window.clearInterval(countdownTimer)
        countdownTimer = null
      }
    }, 1000)
  }

  function flushDeltas() {
    rafId = null
    if (!pendingDeltas.size) return
    for (const [msgId, chunk] of pendingDeltas.entries()) {
      const target = messages.value.find((m) => m.id === msgId)
      if (target) target.text += chunk
    }
    pendingDeltas.clear()
  }

  function enqueueDelta(msgId: number, delta: string) {
    pendingDeltas.set(msgId, (pendingDeltas.get(msgId) ?? '') + delta)
    if (rafId === null) {
      rafId = window.requestAnimationFrame(flushDeltas)
    }
  }

  function applySnapshot(snap: GameStateSnapshot, seq: number) {
    isHydrating.value = true
    lastSeq.value = seq
    roomCode.value = snap.room_code
    isHost.value = snap.is_host
    isSpectator.value = snap.is_spectator
    mySeatId.value = snap.my_seat_id
    myRole.value = snap.my_role
    myPreferredRole.value = snap.my_preferred_role ?? 'random'
    phase.value = snap.phase
    phaseId.value = snap.phase_id ?? 0
    day.value = snap.day
    syncCountdown(snap.remaining_seconds, snap.phase_duration)
    currentSpeaker.value = snap.current_speaker
    aiThinkingSeat.value = snap.ai_thinking_seat
    sheriffId.value = snap.sheriff_id
    sheriffCandidates.value = snap.sheriff_candidates ?? []
    voteProgress.completed = snap.vote_progress?.completed ?? 0
    voteProgress.total = snap.vote_progress?.total ?? 0
    wolfPlans.value = snap.wolf_plans ?? {}
    phaseProgress.value = snap.phase_progress ?? null
    publicEvidence.value = snap.public_evidence ?? { claims: [], seat_summaries: [], contradictions: [] }
    activeChallenge.value = snap.active_challenge ?? null
    checkpoints.value = snap.checkpoints ?? []
    branchOrigin.value = snap.branch_origin ?? null
    syncing.value = false
    ui.pendingTarget = null
    if (snap.messages?.length) {
      lastReadMsgId = Math.max(lastReadMsgId, snap.messages[snap.messages.length - 1].id)
    }

    if (seats.value.length === snap.seats.length) {
      for (let i = 0; i < snap.seats.length; i++) {
        Object.assign(seats.value[i], snap.seats[i])
      }
    } else {
      seats.value = snap.seats.map((s) => ({ ...s }))
    }

    config.value = snap.config
    permissions.value = snap.permissions
    if (snap.clock) clock.value = snap.clock
    witch.value = snap.witch
    guard.value = snap.guard ?? null
    gravekeeper.value = snap.gravekeeper ?? null
    dreamcatcher.value = snap.dreamcatcher ?? null
    wolfBeauty.value = snap.wolf_beauty ?? null
    dancer.value = snap.dancer ?? null
    masquerade.value = snap.masquerade ?? null
    ui.pendingDanceTargets = []
    winner.value = snap.winner
    winReason.value = snap.win_reason
    timeline.value = snap.timeline ?? []
    review.value = snap.review ?? null
    messages.value = snap.messages ?? []
    ui.unreadCount = 0

    if (snap.phase === 'game_over') ui.reviewDismissed = false
    notebook.loadForRoom(snap.room_code)
    window.setTimeout(() => {
      isHydrating.value = false
    }, 60)
  }

  function refreshLocalPhaseProgress(speakingOrder?: number[]) {
    const pVal = phase.value
    const isMasked = pVal === 'night_action' && !isSpectator.value
    if (isMasked) {
      phaseProgress.value = {
        stage: 'night',
        speaking_order: [],
        current_index: -1,
        turns_until_me: null,
        my_submitted: false,
        masked: true,
      }
      return
    }
    let stage: PhaseProgress['stage'] = 'exile'
    if (pVal === 'lobby' || pVal === 'reveal') stage = 'lobby'
    else if (pVal.startsWith('night')) stage = 'night'
    else if (['day_announce', 'sheriff_signup', 'sheriff_speech', 'sheriff_vote', 'sheriff_pk_speech', 'sheriff_pk_vote', 'sheriff_order'].includes(pVal)) stage = 'dawn'
    else if (['day_speech', 'day_pk_speech', 'challenge_response', 'testament'].includes(pVal)) stage = 'speech'
    else if (['day_vote', 'day_pk_vote'].includes(pVal)) stage = 'vote'
    else if (pVal === 'game_over') stage = 'over'
    const order = speakingOrder !== undefined ? speakingOrder : (phaseProgress.value?.speaking_order ?? [])
    const curIdx = currentSpeaker.value !== null ? order.indexOf(currentSpeaker.value) : -1
    let turnsUntilMe: number | null = null
    if (mySeatId.value !== null && curIdx >= 0) {
      const myIdx = order.indexOf(mySeatId.value)
      if (myIdx >= curIdx) turnsUntilMe = myIdx - curIdx
    }
    phaseProgress.value = {
      stage,
      speaking_order: order,
      current_index: curIdx,
      turns_until_me: turnsUntilMe,
      my_submitted: permissions.value.my_submitted_action !== '__none__',
      masked: false,
    }
  }

  function applyEvent(ev: GameEvent, seq: number) {
    if (seq <= lastSeq.value) return
    lastSeq.value = seq

    switch (ev.type) {
      case 'phase_changed': {
        const prevNight = phase.value.startsWith('night')
        const nextNight = ev.phase.startsWith('night')
        phase.value = ev.phase
        if (typeof ev.phase_id === 'number') phaseId.value = ev.phase_id
        day.value = ev.day
        syncCountdown(ev.remaining_seconds, ev.phase_duration)
        refreshLocalPhaseProgress(ev.speaking_order)
        ui.pendingTarget = null
        ui.pendingDanceTargets = []
        if (ev.banner) ui.showBanner(ev.banner)

        // Non-blocking HSR cinematic transitions (state already applied above!)
        if (!prevNight && nextNight) {
          fx.enqueueCinematic(
            {
              kind: 'night_warp',
              title: `第 ${ev.day} 夜 · 星海跃迁`,
              subtitle: '星穹列车驶入暗夜航道',
              tone: 'night',
              durationMs: 750,
            },
            { dedupeKey: `warp_${roomCode.value}_${ev.day}`, clockSpeed: clock.value.speed }
          )
        } else if (prevNight && ev.phase === 'day_announce') {
          fx.enqueueCinematic(
            {
              kind: 'day_dawn',
              title: `第 ${ev.day} 天 · 破晓归航`,
              subtitle: '晨光掠过观景长窗',
              tone: 'day',
              durationMs: 700,
            },
            { dedupeKey: `dawn_${roomCode.value}_${ev.day}`, clockSpeed: clock.value.speed }
          )
        } else if (ev.phase === 'day_pk_speech' || ev.phase === 'sheriff_pk_speech') {
          fx.enqueueCinematic(
            {
              kind: 'pk_duel',
              title: '平票对决',
              subtitle: '候选人进入 PK 辩护陈述',
              tone: 'gold',
              durationMs: 550,
            },
            { dedupeKey: `pk_${roomCode.value}_${ev.day}_${ev.phase}`, clockSpeed: clock.value.speed }
          )
        } else if (ev.phase === 'game_over') {
          fx.enqueueCinematic(
            {
              kind: 'game_victory',
              title: winner.value === 'good' ? '星轨重明 · 好人获胜' : '月蚀降临 · 狼人获胜',
              subtitle: winReason.value || '对局终结',
              tone: winner.value === 'good' ? 'emerald' : 'crimson',
              durationMs: 950,
            },
            { dedupeKey: `end_${roomCode.value}_${ev.day}`, clockSpeed: 1 }
          )
        }
        break
      }
      case 'speaker_changed':
        currentSpeaker.value = ev.seat_id
        aiThinkingSeat.value = ev.ai_thinking ? ev.seat_id : null
        refreshLocalPhaseProgress()
        break
      case 'speech_start':
        if (!messages.value.some((m) => m.id === ev.message.id)) {
          messages.value.push({ ...ev.message })
          if (!ui.drawerOpen) ui.unreadCount += 1
        }
        break
      case 'speech_delta':
        enqueueDelta(ev.message_id, ev.delta)
        break
      case 'speech_finished': {
        flushDeltas()
        const target = messages.value.find((m) => m.id === ev.message_id)
        if (target) {
          target.text = ev.text
          target.meta = { ...target.meta, streaming: false }
        }
        break
      }
      case 'message_added':
        if (!messages.value.some((m) => m.id === ev.message.id)) {
          messages.value.push(ev.message)
          if (!ui.drawerOpen) ui.unreadCount += 1
          if (ev.message.kind === 'vote_summary') presentVoteBallot(ev.message)
        }
        break
      case 'vote_progress':
        voteProgress.completed = ev.completed
        voteProgress.total = ev.total
        break
      case 'wolf_plan_updated':
        wolfPlans.value = ev.plans
        break
      case 'evidence_updated':
        publicEvidence.value = ev.public_evidence
        break
      case 'challenge_updated':
        activeChallenge.value = ev.challenge
        break
      case 'action_ack':
        pendingActionIds.value.delete(ev.action_id)
        if (ev.status === 'rejected') {
          ui.showToast('提交已过期或无效，已同步最新状态')
        }
        break
      case 'sync_complete':
        syncing.value = false
        triggerCatchUpIfNeeded()
        break
      case 'seat_patched': {
        const seat = seats.value.find((s) => s.seat_id === ev.seat_id)
        if (seat) Object.assign(seat, ev.patch)
        break
      }
      case 'clock_updated': {
        const wasSkipping = clock.value.skip_to_human_turn || clock.value.speed >= 4
        clock.value = ev.clock
        const nowNormal = !clock.value.skip_to_human_turn && clock.value.speed < 4
        if (wasSkipping && nowNormal) triggerCatchUpIfNeeded()
        break
      }
      case 'permissions_updated':
        permissions.value = ev.permissions
        witch.value = ev.witch
        guard.value = ev.guard ?? null
        if (ev.gravekeeper !== undefined) gravekeeper.value = ev.gravekeeper
        if (ev.dreamcatcher !== undefined) dreamcatcher.value = ev.dreamcatcher
        if (ev.wolf_beauty !== undefined) wolfBeauty.value = ev.wolf_beauty
        if (ev.dancer !== undefined) dancer.value = ev.dancer
        if (ev.masquerade !== undefined) masquerade.value = ev.masquerade
        if (ev.permissions.can_act || ev.permissions.can_speak) {
          fx.clearBlocking()
        }
        refreshLocalPhaseProgress()
        break
      case 'banner': {
        ui.showBanner(ev)
        const cutInMap: Array<[string, string, string]> = [
          ['白狼王自爆', 'white_wolf_king', '白昼的葬礼'],
          ['白狼王翻牌', 'white_wolf_king', '白昼的葬礼'],
          ['猎人翻牌', 'hunter', '终点站的枪声'],
          ['狼王翻牌', 'wolf_king', '最后的狩猎'],
          ['狼人自爆', 'wolf', '月蚀来客'],
          ['白痴翻牌免死', 'idiot', '愚者的特权'],
          ['警长当选', 'seer', '议会的执权者'],
        ]
        const hit = cutInMap.find(([kw]) => ev.title.includes(kw))
        if (hit) {
          const card = getRoleCardMeta(hit[1])
          fx.enqueueCutIn(
            {
              roleKey: hit[1],
              title: hit[2],
              subtitle: ev.subtitle || ev.title,
              accent: card.accent,
              durationMs: 700,
            },
            { dedupeKey: `cut_${roomCode.value}_${day.value}_${ev.title}_${ev.subtitle || ''}`, clockSpeed: clock.value.speed }
          )
        }
        break
      }
    }
  }

  async function fetchMeta() {
    try {
      const res = await fetch('/api/meta')
      if (res.ok) {
        const data = await res.json()
        if (data.presets) presets.value = data.presets
      }
    } catch {
      // Offline mode still works
    }
  }

  async function fetchRooms() {
    try {
      const res = await fetch('/api/rooms')
      if (res.ok) {
        const data = await res.json()
        activeRooms.value = data.rooms ?? []
      }
    } catch {
      activeRooms.value = []
    }
  }

  function saveCustomBoard(tpl: CustomBoardTemplate) {
    const cleanName = tpl.name.trim().slice(0, 20)
    if (!cleanName) return
    const next = [
      { ...tpl, name: cleanName, role_counts: { ...tpl.role_counts } },
      ...savedCustomBoards.value.filter((t) => t.name !== cleanName),
    ].slice(0, 12)
    savedCustomBoards.value = next
    localStorage.setItem('ec-custom-boards', JSON.stringify(next))
    ui.showToast(`已保存模板：${cleanName}`)
  }

  function deleteCustomBoard(name: string) {
    savedCustomBoards.value = savedCustomBoards.value.filter((t) => t.name !== name)
    localStorage.setItem('ec-custom-boards', JSON.stringify(savedCustomBoards.value))
  }

  async function testAiConnection(): Promise<{ ok: boolean; detail: string; latency_ms?: number }> {
    try {
      const res = await fetch('/api/ai/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          base_url: aiForm.base_url,
          api_key: aiForm.api_key,
          model: aiForm.model,
        }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) return { ok: false, detail: data.detail || `HTTP ${res.status}` }
      if (data.ok) return { ok: true, detail: `连接成功（${data.latency_ms}ms · ${data.model}）`, latency_ms: data.latency_ms }
      return { ok: false, detail: data.detail || '连接失败', latency_ms: data.latency_ms }
    } catch {
      return { ok: false, detail: '无法连接到后端测试接口' }
    }
  }

  async function createRoom(preset: string, spectator: boolean, customConfig?: Record<string, unknown>) {
    busy.value = true
    isDemoMode.value = false
    localStorage.setItem('ec-nickname', nickname.value.trim() || '旅人')
    try {
      const res = await fetch('/api/rooms', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId.value,
          name: nickname.value.trim() || '旅人',
          preset,
          auto_fill_ai: true,
          spectator,
          ai: { ...aiForm },
          ...(customConfig || {}),
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || '创建失败')
      connectRoom(data.code, spectator)
    } catch (err) {
      ui.showToast(err instanceof Error ? err.message : '创建失败')
    } finally {
      busy.value = false
    }
  }

  async function joinRoom(code: string, spectator: boolean) {
    const clean = code.trim().toUpperCase()
    if (!clean) return
    busy.value = true
    isDemoMode.value = false
    localStorage.setItem('ec-nickname', nickname.value.trim() || '旅人')
    try {
      const res = await fetch(`/api/rooms/${encodeURIComponent(clean)}/join`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId.value,
          name: nickname.value.trim() || '旅人',
          spectator,
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || '加入失败')
      connectRoom(data.code, spectator)
    } catch (err) {
      ui.showToast(err instanceof Error ? err.message : '加入失败')
    } finally {
      busy.value = false
    }
  }

  function clearReconnectTimer() {
    if (reconnectTimer) {
      window.clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
  }

  function scheduleReconnect(code: string, spectator: boolean) {
    if (manualLeave || isDemoMode.value || !code) return
    if (reconnectAttempt.value >= MAX_RECONNECT_ATTEMPTS) {
      reconnecting.value = false
      return
    }
    reconnecting.value = true
    const delayMs = Math.min(8000, 1000 * Math.pow(2, reconnectAttempt.value))
    reconnectAttempt.value += 1
    clearReconnectTimer()
    reconnectTimer = window.setTimeout(() => {
      if (!manualLeave && roomCode.value === code) {
        connectRoom(code, spectator, true)
      }
    }, delayMs)
  }

  function retryReconnect() {
    if (!roomCode.value || isDemoMode.value) return
    reconnectAttempt.value = 0
    reconnecting.value = true
    connectRoom(roomCode.value, lastConnectSpec, true)
  }

  function connectRoom(code: string, spectator: boolean, isRetry = false) {
    clearReconnectTimer()
    manualLeave = false
    lastConnectSpec = spectator
    if (!isRetry) {
      reconnectAttempt.value = 0
      reconnecting.value = false
      lastSeq.value = 0
    } else {
      syncing.value = true
    }
    if (ws) {
      const oldWs = ws
      ws = null
      oldWs.onclose = null
      oldWs.close()
    }
    if (demoTimer) {
      window.clearInterval(demoTimer)
      demoTimer = null
    }
    roomCode.value = code
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const query = new URLSearchParams({
      session_id: sessionId.value,
      name: nickname.value.trim() || '旅人',
      spectator: spectator ? '1' : '0',
      last_seq: isRetry ? String(lastSeq.value) : '0',
    })
    const socket = new WebSocket(`${proto}//${location.host}/ws/room/${encodeURIComponent(code)}?${query.toString()}`)
    ws = socket
    socket.onopen = () => {
      if (ws !== socket) return
      connected.value = true
      reconnecting.value = false
      reconnectAttempt.value = 0
    }
    socket.onmessage = (event) => {
      if (ws !== socket) return
      try {
        const envelope = JSON.parse(event.data) as WsEnvelope
        if (envelope.type === 'snapshot') applySnapshot(envelope.state, envelope.seq)
        else if (envelope.type === 'event') applyEvent(envelope.event, envelope.seq)
      } catch {
        // Ignore malformed packets
      }
    }
    socket.onclose = () => {
      if (ws !== socket) return
      connected.value = false
      scheduleReconnect(code, spectator)
    }
  }

  function leaveRoom() {
    manualLeave = true
    clearReconnectTimer()
    reconnecting.value = false
    reconnectAttempt.value = 0
    if (ws) {
      const oldWs = ws
      ws = null
      oldWs.onclose = null
      oldWs.close()
    }
    if (demoTimer) {
      window.clearInterval(demoTimer)
      demoTimer = null
    }
    if (countdownTimer) {
      window.clearInterval(countdownTimer)
      countdownTimer = null
    }
    roomCode.value = ''
    isDemoMode.value = false
    demoNightOverride.value = null
    quoteTarget.value = null
    review.value = null
    dismissVoteBallot()
    connected.value = false
    ui.pendingTarget = null
    ui.inspectedSeatId = null
    ui.unreadCount = 0
    fetchRooms()
  }

  function sendWs(payload: Record<string, unknown>) {
    if (isDemoMode.value) return
    if (ws && ws.readyState === WebSocket.OPEN) {
      const msgType = String(payload.type || '')
      const enriched = { ...payload }
      if (['action', 'detonate', 'sheriff_join', 'sheriff_skip', 'sheriff_withdraw', 'end_speech', 'challenge'].includes(msgType)) {
        if (enriched.phase_id === undefined) enriched.phase_id = phaseId.value
        if (enriched.action_id === undefined) enriched.action_id = genActionId()
        pendingActionIds.value.add(String(enriched.action_id))
      }
      ws.send(JSON.stringify(enriched))
    }
  }

  function triggerCatchUpIfNeeded() {
    if (phase.value === 'lobby' || phase.value === 'game_over') return
    const unread = messages.value.filter(
      (m) => m.id > lastReadMsgId && (m.kind === 'system' || m.kind === 'vote_summary' || m.kind === 'chat')
    )
    if (unread.length >= 2) {
      const keyItems = unread
        .filter((m) => m.kind !== 'chat' || /预言家|查杀|金水|女巫|守卫|自爆|对跳|出局/.test(m.text))
        .slice(-4)
        .map((m) => (m.kind === 'chat' ? `${m.seat_id}号：${m.text.slice(0, 42)}` : m.text.slice(0, 50)))
      if (keyItems.length) {
        ui.catchUpSummary = { day: day.value, count: unread.length, items: keyItems }
      }
    }
    if (messages.value.length) {
      lastReadMsgId = Math.max(lastReadMsgId, messages.value[messages.value.length - 1].id)
    }
  }

  async function changeSeatCharacter(seatId: number, characterId: string) {
    if (isDemoMode.value) {
      const seat = seats.value.find((s) => s.seat_id === seatId)
      const other = seats.value.find((s) => s.seat_id !== seatId && s.character_id === characterId)
      if (seat) {
        const prev = seat.character_id
        seat.character_id = characterId
        if (other) other.character_id = prev
      }
      return
    }
    await postRoomAction(`/seats/${seatId}/character`, { character_id: characterId })
  }

  function sendChallenge(targetSeat: number, quoteMsgId: number, question: string) {
    if (isDemoMode.value) {
      ui.showToast('演示模式：已模拟发起议会质询')
      return
    }
    sendWs({ type: 'challenge', target_seat: targetSeat, quote_msg_id: quoteMsgId, question })
    ui.showToast(`已向 ${targetSeat}号 发起议会质询`)
  }

  async function startBranchReplay(checkpointId: string) {
    if (isDemoMode.value || !roomCode.value) return
    try {
      const res = await fetch(`/api/rooms/${encodeURIComponent(roomCode.value)}/branch`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId.value, checkpoint_id: checkpointId }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(data.detail || '分支推演启动失败')
      ui.reviewDismissed = true
      connectRoom(data.code, false)
      ui.showToast(`已进入命运岔轨房间 ${data.code}`)
    } catch (err) {
      ui.showToast(err instanceof Error ? err.message : '分支推演启动失败')
    }
  }

  function sendClockControl(action: 'pause' | 'resume' | 'speed' | 'skip_to_human_turn' | 'toggle_god_view', value?: unknown) {
    if (isDemoMode.value) return
    sendWs({ type: 'clock_control', action, value })
  }

  async function setSeatAiModel(seatId: number, payload: Record<string, unknown>) {
    await postRoomAction(`/seats/${seatId}/ai-model`, payload)
  }

  async function exportReplay(scope: 'public' | 'personal' | 'full', fmt: 'json' | 'markdown') {
    if (isDemoMode.value || !roomCode.value) return
    try {
      const url = `/api/rooms/${encodeURIComponent(roomCode.value)}/replay?scope=${scope}&format=${fmt}&session_id=${encodeURIComponent(sessionId.value)}`
      const res = await fetch(url)
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail || '导出失败')
      }
      const blob = await res.blob()
      const a = document.createElement('a')
      const objUrl = URL.createObjectURL(blob)
      a.href = objUrl
      a.download = `eclipse_${roomCode.value}_${scope}.${fmt === 'markdown' ? 'md' : 'json'}`
      a.click()
      URL.revokeObjectURL(objUrl)
      ui.showToast(`已导出 ${fmt.toUpperCase()} 战报`)
    } catch (err) {
      ui.showToast(err instanceof Error ? err.message : '导出失败')
    }
  }

  async function postRoomAction(path: string, body: Record<string, unknown> = {}) {
    if (isDemoMode.value || !roomCode.value) return
    const res = await fetch(`/api/rooms/${encodeURIComponent(roomCode.value)}${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionId.value, ...body }),
    })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      ui.showToast(data.detail || '操作失败')
    }
  }

  async function saveAiConfig() {
    localStorage.setItem('ec-ai-cfg', JSON.stringify({ ...aiForm }))
    ui.aiSettingsOpen = false
    if (roomCode.value && isHost.value && !isDemoMode.value) {
      await postRoomAction('/config', { ai: { ...aiForm } })
    }
    ui.showToast(aiForm.enabled ? `已启用大模型：${aiForm.model}` : '已切换为内置本地 AI')
  }

  function loadOfflineDemo() {
    isDemoMode.value = true
    connected.value = true
    const demoSeats: Seat[] = [
      { seat_id: 1, character_id: 'rin', character_title: '崩坏3 · 无瑕之人', name: '爱莉希雅', is_ai: true, ai_persona: '热情明朗、凝聚好人视角', occupied: true, connected: true, alive: true, sheriff: true, idiot_revealed: false, can_vote: true, role: null, role_name: null, wolf_ally: false, seer_verdict: 'good', eliminated_reason: '', is_candidate: true, expression: 'neutral' },
      { seat_id: 2, character_id: 'sumi', character_title: '星穹铁道 · 格拉默铁骑', name: '流萤', is_ai: true, ai_persona: '温和坚定、观察细致', occupied: true, connected: true, alive: true, sheriff: false, idiot_revealed: false, can_vote: true, role: null, role_name: null, wolf_ally: false, seer_verdict: null, eliminated_reason: '', is_candidate: false, expression: 'thinking' },
      { seat_id: 3, character_id: 'ao', character_title: '原神 · 众水女王', name: '芙宁娜', is_ai: true, ai_persona: '戏剧感强、带节奏施压', occupied: true, connected: true, alive: false, sheriff: false, idiot_revealed: false, can_vote: true, role: null, role_name: null, wolf_ally: false, seer_verdict: null, eliminated_reason: '夜晚出局', is_candidate: false, expression: 'surprised' },
      { seat_id: 4, character_id: 'yuzu', character_title: '鸣潮 · 今州令尹', name: '今汐', is_ai: true, ai_persona: '条理清晰、大局观强', occupied: true, connected: true, alive: true, sheriff: false, idiot_revealed: false, can_vote: true, role: null, role_name: null, wolf_ally: false, seer_verdict: null, eliminated_reason: '', is_candidate: false, expression: 'neutral' },
      { seat_id: 5, character_id: 'ritsu', character_title: '星穹铁道 · 星核猎手', name: '卡芙卡', is_ai: true, ai_persona: '从容神秘、反逻辑博弈', occupied: true, connected: true, alive: true, sheriff: false, idiot_revealed: false, can_vote: true, role: null, role_name: null, wolf_ally: false, seer_verdict: 'wolf', eliminated_reason: '', is_candidate: true, expression: 'neutral' },
      { seat_id: 6, character_id: 'shio', character_title: '明日方舟 · 罗德岛领袖', name: '阿米娅', is_ai: false, ai_persona: '', occupied: true, connected: true, alive: true, sheriff: false, idiot_revealed: false, can_vote: true, role: 'seer', role_name: '预言家', wolf_ally: false, seer_verdict: null, eliminated_reason: '', is_candidate: false, expression: 'neutral' },
    ]
    applySnapshot(
      {
        room_code: 'DEMO',
        is_host: true,
        is_spectator: false,
        my_seat_id: 6,
        my_role: { key: 'seer', name: '预言家', team: 'god', faction: '好人神职', tip: '每晚查验一名存活玩家的阵营（金水 / 查杀），带领好人找出狼人。' },
        my_preferred_role: 'random',
        phase: 'day_speech',
        phase_id: 10,
        day: 2,
        remaining_seconds: 38,
        phase_duration: 45,
        current_speaker: 2,
        ai_thinking_seat: 2,
        sheriff_id: 1,
        sheriff_candidates: [1, 5],
        vote_progress: { completed: 3, total: 5 },
        wolf_plans: {},
        phase_progress: {
          stage: 'speech',
          speaking_order: [1, 2, 4, 5, 6],
          current_index: 1,
          turns_until_me: 3,
          my_submitted: false,
          masked: false,
        },
        public_evidence: {
          claims: [
            { day: 1, speaker: 5, kind: 'support', claim_role: null, claim_label: '站边/维护 1号', target: 1, verdict: 'support', source_msg_id: 2, text_excerpt: '我昨天其实很信 1号 的发言。' },
            { day: 2, speaker: 5, kind: 'accuse', claim_role: null, claim_label: '怀疑/归票 1号', target: 1, verdict: 'accuse', source_msg_id: 2, text_excerpt: '今天 1号 退水太急，我改为怀疑 1号。' },
          ],
          seat_summaries: [
            { seat_id: 1, name: '爱莉希雅', public_role_claim: 'guard', claimed_checks: [], supported_players: [6], accused_players: [5], previous_votes: [{ day: 1, title: 'D1放逐', target: 5 }] },
            { seat_id: 2, name: '流萤', public_role_claim: null, claimed_checks: [], supported_players: [], accused_players: [5], previous_votes: [] },
            { seat_id: 3, name: '芙宁娜', public_role_claim: null, claimed_checks: [], supported_players: [], accused_players: [], previous_votes: [] },
            { seat_id: 4, name: '今汐', public_role_claim: null, claimed_checks: [], supported_players: [], accused_players: [], previous_votes: [] },
            { seat_id: 5, name: '卡芙卡', public_role_claim: 'seer', claimed_checks: [], supported_players: [1], accused_players: [1, 2], previous_votes: [{ day: 1, title: 'D1放逐', target: 1 }] },
            { seat_id: 6, name: '阿米娅', public_role_claim: 'seer', claimed_checks: [{ day: 1, target: 5, result: 'wolf', source_msg_id: 1 }], supported_players: [1], accused_players: [5], previous_votes: [{ day: 1, title: 'D1放逐', target: 5 }] },
          ],
          contradictions: [
            {
              id: 'demo_c1',
              kind: 'stance_vote_flip',
              seats: [5, 1],
              day: 1,
              summary: '5号卡芙卡 D1 曾公开维护 1号爱莉希雅，但 D1 投票指向 1号',
              evidence_msg_ids: [2],
            },
          ],
        },
        checkpoints: [
          { id: 'demo_cp1', day: 1, phase: 'night_seer', label: 'D1 夜 · 预言家查验', trigger_purpose: 'night_seer' },
          { id: 'demo_cp2', day: 2, phase: 'day_vote', label: 'D2 昼 · 放逐投票前', trigger_purpose: 'day_vote' },
        ],
        seats: demoSeats,
        config: { ...config.value, enable_challenges: true, ai_difficulty: 'arbiter' },
        permissions: {
          can_speak: true,
          can_act: true,
          can_detonate: false,
          can_end_speech: false,
          can_sheriff_join: false,
          can_sheriff_withdraw: false,
          can_challenge: true,
          challenges_left: 1,
          valid_targets: [1, 2, 4, 5],
          allow_skip: true,
          action_purpose: 'day_vote',
          my_submitted_action: '__none__',
        },
        clock: clock.value,
        witch: null,
        guard: null,
        gravekeeper: null,
        dreamcatcher: null,
        wolf_beauty: null,
        winner: null,
        win_reason: '',
        timeline: [],
        review: null,
        messages: [
          { id: 1, kind: 'system', text: '第 2 天天亮，昨夜 3号 芙宁娜 倒牌出局。', seat_id: null, sender_name: null, channel: 'public', meta: {}, day: 2, phase: 'day_announce', ts: Date.now() - 25000 },
          { id: 2, kind: 'chat', text: '我先把昨晚警徽流与票型对一遍：@5号 卡芙卡 在第 1 天警长竞选最后三秒才急着退水，逻辑有点不对劲。', seat_id: 1, sender_name: '爱莉希雅', channel: 'public', meta: {}, day: 2, phase: 'day_speech', ts: Date.now() - 18000 },
          { id: 3, kind: 'vote_summary', text: '5号（2票）← 1号(1.5)、6号\n2号（1票）← 5号', seat_id: null, sender_name: null, channel: 'public', meta: { title: '第 1 天放逐投票', rows: [{ target: 5, score: '2.5', voters: ['1号(1.5)', '6号'] }, { target: 2, score: '1', voters: ['5号'] }], abstainers: ['4号'] }, day: 1, phase: 'day_vote', ts: Date.now() - 12000 },
          { id: 4, kind: 'chat', text: '等等，我刚才反复听了一遍 @5号 的发言——', seat_id: 2, sender_name: '流萤', channel: 'public', meta: { streaming: true }, day: 2, phase: 'day_speech', ts: Date.now() - 3000 },
        ],
      },
      10
    )

    const extra = '他回避了 3号 出局前点的那个焦点位，而且一直试图把节奏往后置位引。'
    let cursor = 0
    demoTimer = window.setInterval(() => {
      if (cursor >= extra.length) {
        if (demoTimer) window.clearInterval(demoTimer)
        demoTimer = null
        const m = messages.value.find((item) => item.id === 4)
        if (m) m.meta = { streaming: false }
        return
      }
      const chunk = extra.slice(cursor, cursor + 2)
      cursor += 2
      enqueueDelta(4, chunk)
    }, 90)
  }

  function toggleDemoNight() {
    if (!isDemoMode.value) return
    const nextNight = demoNightOverride.value === null ? true : !demoNightOverride.value
    demoNightOverride.value = nextNight
    phase.value = nextNight ? 'night_action' : 'day_speech'
    ui.showBanner({
      title: nextNight ? '第 2 夜 · 暗夜降临' : '第 2 天 · 破晓之时',
      subtitle: nextNight ? '竞争模式夜间遮罩预览' : '暖象牙议会厅光影预览',
      tone: nextNight ? 'night' : 'day',
      sound: nextNight ? 'night_fall' : 'day_break',
    })
  }

  function triggerDemoFlip() {
    if (!isDemoMode.value) return
    demoNightOverride.value = null
    phase.value = 'reveal'
    syncCountdown(5, 5)
    window.setTimeout(() => {
      if (isDemoMode.value && phase.value === 'reveal') {
        phase.value = 'day_speech'
        syncCountdown(38, 45)
      }
    }, 5200)
  }

  function pushDemoVote() {
    if (!isDemoMode.value) return
    const ballot: GameMessage = {
      id: Date.now(),
      kind: 'vote_summary',
      text: '5号（2.5票）← 1号(1.5)、6号\n2号（1票）← 5号',
      seat_id: null,
      sender_name: null,
      channel: 'public',
      meta: {
        title: '第 2 天放逐表决',
        rows: [
          { target: 5, score: '2.5', voters: ['1号(1.5)', '6号'] },
          { target: 2, score: '1', voters: ['5号'] },
        ],
        abstainers: ['4号'],
      },
      day: 2,
      phase: 'day_vote',
      ts: Date.now(),
    }
    messages.value.push(ballot)
    presentVoteBallot(ballot)
  }

  function triggerDemoReview() {
    if (!isDemoMode.value) return
    const revealedRoles: Record<number, [string, string]> = {
      1: ['guard', '守卫'],
      2: ['villager', '村民'],
      3: ['witch', '女巫'],
      4: ['wolf', '狼人'],
      5: ['wolf_king', '狼王'],
      6: ['seer', '预言家'],
    }
    for (const s of seats.value) {
      const pair = revealedRoles[s.seat_id]
      if (pair) {
        s.role = pair[0]
        s.role_name = pair[1]
      }
    }
    winner.value = 'good'
    winReason.value = '演示复盘：所有狼人已被放逐，好人阵营获胜。'
    timeline.value = [
      { day: 1, phase: 'night_guard', title: '守卫守护', detail: '1号爱莉希雅守护了 3号芙宁娜', tone: 'night' },
      { day: 1, phase: 'night_seer', title: '预言家查验', detail: '6号查验 5号卡芙卡（狼王）', tone: 'night' },
      { day: 1, phase: 'sheriff_vote', title: '警长当选', detail: '1号爱莉希雅接过警徽', tone: 'sheriff' },
      { day: 2, phase: 'day_vote', title: '白天放逐', detail: '5号卡芙卡被高票放逐出局', tone: 'danger' },
    ]
    review.value = {
      room_code: 'DEMO',
      winner: 'good',
      win_reason: winReason.value,
      days: 2,
      identities: seats.value.map((s) => ({
        seat_id: s.seat_id,
        name: s.name,
        character_id: s.character_id,
        is_ai: s.is_ai,
        role: s.role,
        role_name: s.role_name || '未知',
        team: s.role === 'wolf' || s.role === 'wolf_king' ? 'wolf' : (s.role === 'villager' ? 'villager' : 'god'),
        alive: s.alive,
        sheriff: s.sheriff,
        idiot_revealed: s.idiot_revealed,
        eliminated_reason: s.eliminated_reason,
        public_claim: s.seat_id === 6 || s.seat_id === 5 ? 'seer' : null,
        model_used: s.is_ai ? 'local-persona' : 'human',
        ai_stats: {},
      })),
      night_actions: [{ night_id: 1, wolf_target: 3, guard_target: 3, witch_save: null, witch_poison: null, dream_target: null, charm_target: null, deaths: [] }],
      vote_history: [],
      ai_decisions: [],
      timeline: timeline.value,
      belief_stats: { total_shifts: 3, unjustified_shifts: 0 },
      highlights: [
        {
          seat_id: 6,
          name: '阿米娅',
          character_id: 'shio',
          role: 'seer',
          role_name: '预言家',
          team: 'god',
          alive: true,
          survived_days: 2,
          wolf_vote_hits: 2,
          wolf_vote_total: 2,
          decisive_votes: 1,
          skill_hits: 1,
          title: '洞察星轨',
          highlight: 'D1 夜查验精准抓出狼王 5号卡芙卡，主导放逐节奏。',
          score: 107,
        },
      ],
    }
    ui.reviewDismissed = false
    phase.value = 'game_over'
  }

  function previewSampleCard(roleKey = 'seer') {
    ui.previewRoleKey = roleKey
    ui.roleCardViewerOpen = true
  }

  function previewDemoCutIn() {
    const card = getRoleCardMeta('white_wolf_king')
    fx.enqueueCutIn(
      {
        roleKey: 'white_wolf_king',
        title: '白昼的葬礼',
        subtitle: '03号 · 白狼王发动自爆带人技能',
        accent: card.accent,
        durationMs: 850,
      },
      { force: true }
    )
  }

  function previewDemoWarp() {
    fx.enqueueCinematic(
      {
        kind: 'night_warp',
        title: '第 2 夜 · 星海跃迁',
        subtitle: '星穹列车驶入暗夜航道',
        tone: 'night',
        durationMs: 850,
      },
      { force: true }
    )
  }

  return {
    sessionId,
    nickname,
    activeRooms,
    presets,
    aiForm,
    roomCode,
    isDemoMode,
    isHydrating,
    busy,
    connected,
    reconnecting,
    reconnectAttempt,
    savedCustomBoards,
    isHost,
    isSpectator,
    mySeatId,
    myRole,
    myPreferredRole,
    phase,
    phaseId,
    day,
    remainingSeconds,
    phaseDuration,
    currentSpeaker,
    aiThinkingSeat,
    sheriffId,
    sheriffCandidates,
    voteProgress,
    wolfPlans,
    seats,
    config,
    permissions,
    clock,
    witch,
    guard,
    gravekeeper,
    dreamcatcher,
    wolfBeauty,
    dancer,
    masquerade,
    winner,
    winReason,
    timeline,
    review,
    messages,
    quoteTarget,
    demoNightOverride,
    activeVoteBallot,
    phaseProgress,
    publicEvidence,
    activeChallenge,
    checkpoints,
    branchOrigin,
    syncing,
    isNightPhase,
    aliveCount,
    phaseLabel,
    phaseHint,
    currentSpeakerSeat,
    latestDialogue,
    latestNotice,
    voteSummaries,
    setQuoteTarget,
    dismissVoteBallot,
    fetchMeta,
    fetchRooms,
    saveCustomBoard,
    deleteCustomBoard,
    testAiConnection,
    createRoom,
    joinRoom,
    retryReconnect,
    leaveRoom,
    sendWs,
    sendClockControl,
    setSeatAiModel,
    changeSeatCharacter,
    sendChallenge,
    startBranchReplay,
    triggerCatchUpIfNeeded,
    exportReplay,
    postRoomAction,
    saveAiConfig,
    loadOfflineDemo,
    toggleDemoNight,
    triggerDemoFlip,
    pushDemoVote,
    triggerDemoReview,
    previewSampleCard,
    previewDemoCutIn,
    previewDemoWarp,
  }
})
