export type Phase =
  | 'lobby'
  | 'reveal'
  | 'night_action'
  | 'night_dreamcatcher'
  | 'night_dancer'
  | 'night_masquerade_check'
  | 'night_masquerade_mask'
  | 'night_guard'
  | 'night_wolf'
  | 'night_wolf_beauty'
  | 'night_witch'
  | 'night_seer'
  | 'night_gravekeeper'
  | 'sheriff_signup'
  | 'sheriff_speech'
  | 'sheriff_vote'
  | 'sheriff_pk_speech'
  | 'sheriff_pk_vote'
  | 'sheriff_order'
  | 'day_announce'
  | 'shoot_hunter'
  | 'shoot_wolf_king'
  | 'shoot_white_wolf'
  | 'sheriff_transfer'
  | 'testament'
  | 'day_speech'
  | 'challenge_response'
  | 'day_vote'
  | 'day_pk_speech'
  | 'day_pk_vote'
  | 'game_over'

export type Expression = 'neutral' | 'thinking' | 'surprised' | 'serious' | 'smile'

export type AiDifficulty = 'novice' | 'standard' | 'arbiter'

export interface PhaseProgress {
  stage: 'lobby' | 'night' | 'dawn' | 'speech' | 'vote' | 'exile' | 'over'
  speaking_order: number[]
  current_index: number
  turns_until_me: number | null
  my_submitted: boolean
  masked: boolean
}

export interface PublicClaimEntry {
  event_id?: string
  kind?: 'role_claim' | 'check_claim' | 'support' | 'accuse'
  day: number
  speaker: number
  claim_role: string | null
  claim_label: string
  target: number | null
  verdict: string | null
  source_msg_id: number
  text_excerpt: string
}

export interface PublicContradiction {
  id: string
  kind: 'counter_claim' | 'stance_vote_flip' | 'stance_reversal'
  seats: number[]
  day: number
  summary: string
  evidence_msg_ids: number[]
}

export interface PublicSeatSummary {
  seat_id: number
  name: string
  public_role_claim: string | null
  claimed_checks: Array<{ day: number; target: number; result: string; source_msg_id: number }>
  supported_players: number[]
  accused_players: number[]
  previous_votes: Array<{ day: number; title: string; target: number | null }>
}

export interface PublicEvidence {
  claims: PublicClaimEntry[]
  seat_summaries: PublicSeatSummary[]
  contradictions: PublicContradiction[]
}

export interface ChallengeState {
  challenger_seat: number
  challenger_name: string
  target_seat: number
  target_name: string
  quote_msg_id: number
  quote_excerpt: string
  quote_day: number
  question: string
}

export interface CheckpointSummary {
  id: string
  day: number
  phase: string
  label: string
  trigger_purpose: string
}

export interface BranchOrigin {
  source_code: string
  checkpoint_id: string
  label: string
  day: number
  trigger_purpose: string
}

export interface MatchHighlight {
  seat_id: number
  name: string
  character_id: string
  role: string | null
  role_name: string
  team: string
  alive: boolean
  survived_days: number
  wolf_vote_hits: number
  wolf_vote_total: number
  decisive_votes: number
  skill_hits: number
  title: string
  highlight: string
  score: number
}

export interface RoleInfo {
  key: string
  name: string
  team: 'wolf' | 'god' | 'villager'
  faction: string
  tip: string
}

export interface Seat {
  seat_id: number
  character_id: string
  character_title: string
  name: string
  is_ai: boolean
  ai_persona: string
  occupied: boolean
  connected: boolean
  alive: boolean
  sheriff: boolean
  idiot_revealed: boolean
  can_vote: boolean
  role: string | null
  role_name: string | null
  wolf_ally: boolean
  seer_verdict: 'good' | 'wolf' | null
  eliminated_reason: string
  is_candidate: boolean
  expression: Expression
}

export interface VoteRow {
  target: number
  score: string
  voters: string[]
}

export interface QuoteMeta {
  msg_id: number
  day: number
  seat_id: number | null
  sender_name: string | null
  excerpt: string
}

export interface GameMessage {
  id: number
  kind: 'chat' | 'system' | 'banner' | 'vote_summary' | 'private' | 'admin'
  text: string
  seat_id: number | null
  sender_name: string | null
  channel: 'public' | 'wolf' | 'private'
  meta: {
    streaming?: boolean
    aborted?: boolean
    title?: string
    rows?: VoteRow[]
    abstainers?: string[]
    quote?: QuoteMeta
  }
  day: number
  phase: string
  ts: number
}

export interface Permissions {
  can_speak: boolean
  can_act: boolean
  can_detonate: boolean
  can_end_speech: boolean
  can_sheriff_join: boolean
  can_sheriff_skip?: boolean
  can_sheriff_withdraw: boolean
  can_challenge?: boolean
  challenges_left?: number
  valid_targets: number[]
  allow_skip: boolean
  action_purpose: string
  my_submitted_action: number | null | '__none__'
}

export interface CustomBoardTemplate {
  name: string
  win_rule: 'side' | 'city'
  enable_sheriff: boolean
  witch_self_save_first_night: boolean
  double_detonate_voids_badge: boolean
  competitive_night_mask: boolean
  role_counts: Record<string, number>
}

export interface ClockState {
  speed: number
  paused: boolean
  skip_to_human_turn: boolean
  can_control_clock: boolean
  god_view_enabled: boolean
  can_toggle_god_view: boolean
}

export interface WitchContext {
  save_used: boolean
  poison_used: boolean
  wolf_victim: number | null
}

export interface GuardContext {
  last_guard_target: number | null
}

export interface GravekeeperContext {
  verdicts: Array<{ day: number; seat_id: number; name: string; is_wolf: boolean }>
}

export interface DreamcatcherContext {
  last_dream_target: number | null
}

export interface WolfBeautyContext {
  charm_target: number | null
}

export interface DancerContext {
  danced_seats: number[]
  current_pool: number[]
}

export interface MasqueradeContext {
  last_mask_target: number | null
  checks: Array<{ day: number; seat_id: number; in_pool: boolean }>
  inherited_knife: boolean
}

export interface TimelineEntry {
  day: number
  phase: string
  title: string
  detail: string
  tone: string
}

export interface AIConfigPublic {
  enabled: boolean
  base_url: string
  model: string
  has_api_key: boolean
}

export interface SeatAiOverridePublic {
  enabled: boolean
  base_url: string
  model: string
  persona: string
  has_api_key: boolean
}

export interface RoomConfig {
  preset: string
  player_count: number
  role_counts: Record<string, number>
  win_rule: 'side' | 'city'
  enable_sheriff: boolean
  witch_self_save_first_night: boolean
  double_detonate_voids_badge: boolean
  wwk_drag_disables_hunter: boolean
  first_night_dead_can_run_sheriff: boolean
  competitive_night_mask: boolean
  fixed_night_window: boolean
  solo_god_view_on_death: boolean
  enable_challenges?: boolean
  ai_difficulty?: AiDifficulty
  ai_speed: 'normal' | 'fast'
  speech_seconds: number
  vote_seconds: number
  night_seconds: number
  ai: AIConfigPublic
  seat_ai_overrides: Record<string, SeatAiOverridePublic>
}

export interface ReviewReport {
  room_code: string
  winner: 'good' | 'wolf' | null
  win_reason: string
  days: number
  identities: Array<{
    seat_id: number
    name: string
    character_id: string
    is_ai: boolean
    role: string | null
    role_name: string
    team: string
    alive: boolean
    sheriff: boolean
    idiot_revealed: boolean
    eliminated_reason: string
    public_claim: string | null
    model_used: string
    ai_stats: Record<string, unknown>
  }>
  night_actions: Array<{
    night_id: number
    wolf_target: number | null
    guard_target: number | null
    witch_save: number | null
    witch_poison: number | null
    dream_target: number | null
    charm_target: number | null
    dance_pool?: number[]
    mask_target?: number | null
    deaths: number[]
  }>
  vote_history: Array<{
    day: number
    title: string
    rows: VoteRow[]
    abstainers: string[]
  }>
  ai_decisions: Array<{
    day: number
    phase: string
    seat_id: number
    purpose: string
    target: number | null
    reason: string
    evidence_ids: number[]
    confidence: number
    model: string
    valid: boolean
  }>
  timeline: TimelineEntry[]
  highlights?: MatchHighlight[]
  belief_stats?: { total_shifts: number; unjustified_shifts: number }
}

export interface GameStateSnapshot {
  room_code: string
  is_host: boolean
  is_spectator: boolean
  my_seat_id: number | null
  my_role: RoleInfo | null
  my_preferred_role: string
  phase: Phase
  phase_id: number
  day: number
  remaining_seconds: number
  phase_duration: number
  current_speaker: number | null
  ai_thinking_seat: number | null
  sheriff_id: number | null
  sheriff_candidates: number[]
  vote_progress: { completed: number; total: number }
  wolf_plans: Record<string, number | null>
  phase_progress?: PhaseProgress
  public_evidence?: PublicEvidence
  active_challenge?: ChallengeState | null
  checkpoints?: CheckpointSummary[]
  branch_origin?: BranchOrigin | null
  seats: Seat[]
  config: RoomConfig
  permissions: Permissions
  clock: ClockState
  witch: WitchContext | null
  guard: GuardContext | null
  gravekeeper: GravekeeperContext | null
  dreamcatcher: DreamcatcherContext | null
  wolf_beauty: WolfBeautyContext | null
  dancer?: DancerContext | null
  masquerade?: MasqueradeContext | null
  winner: 'good' | 'wolf' | null
  win_reason: string
  timeline: TimelineEntry[]
  review: ReviewReport | null
  messages: GameMessage[]
}

export interface BannerPayload {
  title: string
  subtitle?: string
  tone?: 'neutral' | 'night' | 'day' | 'sheriff' | 'danger' | 'good'
  sound?: string | null
}

export type GameEvent =
  | { type: 'phase_changed'; phase: Phase; phase_id?: number; day: number; remaining_seconds: number; phase_duration: number; speaking_order?: number[]; banner?: BannerPayload | null }
  | { type: 'speaker_changed'; seat_id: number | null; ai_thinking: boolean }
  | { type: 'speech_start'; message: GameMessage }
  | { type: 'speech_delta'; message_id: number; delta: string }
  | { type: 'speech_finished'; message_id: number; text: string }
  | { type: 'message_added'; message: GameMessage }
  | { type: 'vote_progress'; completed: number; total: number }
  | { type: 'wolf_plan_updated'; plans: Record<string, number | null> }
  | { type: 'evidence_updated'; public_evidence: PublicEvidence }
  | { type: 'challenge_updated'; challenge: ChallengeState | null }
  | { type: 'action_ack'; action_id: string; status: 'accepted' | 'duplicate' | 'rejected' }
  | { type: 'sync_complete' }
  | { type: 'seat_patched'; seat_id: number; patch: Partial<Seat> }
  | { type: 'clock_updated'; clock: ClockState }
  | {
      type: 'permissions_updated'
      permissions: Permissions
      witch: WitchContext | null
      guard: GuardContext | null
      gravekeeper?: GravekeeperContext | null
      dreamcatcher?: DreamcatcherContext | null
      wolf_beauty?: WolfBeautyContext | null
      dancer?: DancerContext | null
      masquerade?: MasqueradeContext | null
    }
  | ({ type: 'banner' } & BannerPayload)

export type WsEnvelope =
  | { type: 'snapshot'; seq: number; state: GameStateSnapshot }
  | { type: 'event'; seq: number; event: GameEvent }

export type NotebookMark = '' | 'good' | 'suspect' | 'wolf' | 'god' | 'villager'

export interface NotebookEntry {
  mark: NotebookMark
  note: string
}

export interface ActiveRoomSummary {
  code: string
  preset: string
  player_count: number
  humans: number
  ais: number
  phase: string
  day: number
}

export interface PresetMeta {
  label: string
  desc: string
  player_count: number
  roles: Record<string, number>
}
