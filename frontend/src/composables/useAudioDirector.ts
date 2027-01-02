// Procedural 4-bus Web Audio director for Astral Council (zero external audio asset dependency)
// Buses: ambience (cabin hum), music (day/night pad), ui (crisp clicks/flip), stinger (phase cues).

let ctx: AudioContext | null = null
let masterGain: GainNode | null = null
let ambienceGain: GainNode | null = null
let musicGain: GainNode | null = null
let uiGain: GainNode | null = null
let stingerGain: GainNode | null = null

let ambienceOsc1: OscillatorNode | null = null
let ambienceOsc2: OscillatorNode | null = null
let padOsc1: OscillatorNode | null = null
let padOsc2: OscillatorNode | null = null
let padFilter: BiquadFilterNode | null = null

let initialized = false
let currentScene: 'off' | 'night' | 'day' | 'pk' = 'off'
let sfxEnabled = true
let ambienceEnabled = true
let ducked = false

function ensureContext(): AudioContext | null {
  if (typeof window === 'undefined') return null
  const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
  if (!AC) return null
  if (!ctx) {
    ctx = new AC()
    masterGain = ctx.createGain()
    ambienceGain = ctx.createGain()
    musicGain = ctx.createGain()
    uiGain = ctx.createGain()
    stingerGain = ctx.createGain()

    masterGain.gain.value = 1.0
    ambienceGain.gain.value = 0.0
    musicGain.gain.value = 0.0
    uiGain.gain.value = 0.12
    stingerGain.gain.value = 0.08

    ambienceGain.connect(masterGain)
    musicGain.connect(masterGain)
    uiGain.connect(masterGain)
    stingerGain.connect(masterGain)
    masterGain.connect(ctx.destination)
  }
  if (ctx.state === 'suspended') {
    ctx.resume().catch(() => {})
  }
  if (!initialized) {
    initialized = true
    try {
      // Train cabin subtle low-frequency hum
      ambienceOsc1 = ctx.createOscillator()
      ambienceOsc1.type = 'sine'
      ambienceOsc1.frequency.value = 55
      ambienceOsc2 = ctx.createOscillator()
      ambienceOsc2.type = 'triangle'
      ambienceOsc2.frequency.value = 82.4
      const ambFilter = ctx.createBiquadFilter()
      ambFilter.type = 'lowpass'
      ambFilter.frequency.value = 140
      ambienceOsc1.connect(ambFilter)
      ambienceOsc2.connect(ambFilter)
      ambFilter.connect(ambienceGain!)
      ambienceOsc1.start()
      ambienceOsc2.start()

      // Soft harmonic atmospheric pad
      padOsc1 = ctx.createOscillator()
      padOsc1.type = 'sine'
      padOsc1.frequency.value = 220
      padOsc2 = ctx.createOscillator()
      padOsc2.type = 'sine'
      padOsc2.frequency.value = 329.63
      padFilter = ctx.createBiquadFilter()
      padFilter.type = 'lowpass'
      padFilter.frequency.value = 420
      padOsc1.connect(padFilter)
      padOsc2.connect(padFilter)
      padFilter.connect(musicGain!)
      padOsc1.start()
      padOsc2.start()
    } catch {
      // Ignore autoplay errors
    }
  }
  return ctx
}

function applyMix() {
  if (!ctx || !ambienceGain || !musicGain || !masterGain) return
  const now = ctx.currentTime
  const duckMul = ducked ? 0.25 : 1.0
  masterGain.gain.setTargetAtTime(duckMul, now, 0.2)
  if (!ambienceEnabled || !sfxEnabled || currentScene === 'off') {
    ambienceGain.gain.setTargetAtTime(0.0, now, 0.25)
    musicGain.gain.setTargetAtTime(0.0, now, 0.25)
    return
  }
  if (currentScene === 'night') {
    ambienceGain.gain.setTargetAtTime(0.022, now, 0.5)
    musicGain.gain.setTargetAtTime(0.01, now, 0.6)
    padOsc1?.frequency.setTargetAtTime(146.83, now, 0.6)
    padOsc2?.frequency.setTargetAtTime(220.0, now, 0.6)
    padFilter?.frequency.setTargetAtTime(280, now, 0.6)
  } else if (currentScene === 'pk') {
    ambienceGain.gain.setTargetAtTime(0.018, now, 0.35)
    musicGain.gain.setTargetAtTime(0.018, now, 0.35)
    padOsc1?.frequency.setTargetAtTime(196.0, now, 0.4)
    padOsc2?.frequency.setTargetAtTime(293.66, now, 0.4)
    padFilter?.frequency.setTargetAtTime(620, now, 0.4)
  } else {
    ambienceGain.gain.setTargetAtTime(0.014, now, 0.5)
    musicGain.gain.setTargetAtTime(0.008, now, 0.6)
    padOsc1?.frequency.setTargetAtTime(220.0, now, 0.6)
    padOsc2?.frequency.setTargetAtTime(329.63, now, 0.6)
    padFilter?.frequency.setTargetAtTime(480, now, 0.6)
  }
}

export function useAudioDirector() {
  function setEnabled(enabled: boolean) {
    sfxEnabled = enabled
    applyMix()
  }

  function setAmbienceEnabled(enabled: boolean) {
    ambienceEnabled = enabled
    if (enabled && sfxEnabled && currentScene !== 'off') ensureContext()
    applyMix()
  }

  function setDucked(val: boolean) {
    ducked = val
    applyMix()
  }

  function syncScene(phase: string, clockSpeed = 1) {
    if (!sfxEnabled || !ambienceEnabled || clockSpeed >= 4 || phase === 'lobby' || phase === 'game_over') {
      currentScene = 'off'
      applyMix()
      return
    }
    if (phase.startsWith('night') || phase === 'reveal') {
      currentScene = 'night'
    } else if (phase.includes('pk') || phase === 'challenge_response') {
      currentScene = 'pk'
    } else {
      currentScene = 'day'
    }
    if (ctx) applyMix()
  }

  function playStinger(effect: string, clockSpeed = 1) {
    if (!sfxEnabled || clockSpeed >= 4) return
    const ac = ensureContext()
    if (!ac || !stingerGain) return
    try {
      const osc = ac.createOscillator()
      const gain = ac.createGain()
      osc.connect(gain)
      gain.connect(stingerGain)
      const now = ac.currentTime
      const map: Record<string, [number, number, number]> = {
        night_fall: [220, 130, 0.36],
        day_break: [392, 523, 0.28],
        death: [190, 98, 0.42],
        gunshot: [620, 86, 0.2],
        detonate: [280, 62, 0.45],
        challenge: [330, 494, 0.22],
      }
      const [f1, f2, dur] = map[effect] ?? [360, 460, 0.2]
      osc.type = effect === 'gunshot' || effect === 'detonate' || effect === 'challenge' ? 'sawtooth' : 'sine'
      osc.frequency.setValueAtTime(f1, now)
      osc.frequency.exponentialRampToValueAtTime(f2, now + dur)
      gain.gain.setValueAtTime(0.75, now)
      gain.gain.exponentialRampToValueAtTime(0.001, now + dur)
      osc.start(now)
      osc.stop(now + dur)
      applyMix()
    } catch {
      // Ignore audio blocks
    }
  }

  function playUi(kind: 'click' | 'flip' | 'confirm' = 'click') {
    if (!sfxEnabled) return
    const ac = ensureContext()
    if (!ac || !uiGain) return
    try {
      const osc = ac.createOscillator()
      const gain = ac.createGain()
      osc.connect(gain)
      gain.connect(uiGain)
      const now = ac.currentTime
      const f = kind === 'confirm' ? 587 : kind === 'flip' ? 440 : 520
      osc.type = 'sine'
      osc.frequency.setValueAtTime(f, now)
      osc.frequency.exponentialRampToValueAtTime(f * 1.18, now + 0.08)
      gain.gain.setValueAtTime(0.4, now)
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.09)
      osc.start(now)
      osc.stop(now + 0.1)
    } catch {
      // Ignore audio blocks
    }
  }

  return {
    setEnabled,
    setAmbienceEnabled,
    setDucked,
    syncScene,
    playStinger,
    playUi,
  }
}
