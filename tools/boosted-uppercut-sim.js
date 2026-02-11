// Boosted Uppercut Physics Simulation v2
// Simulates horizontal distance per phase of the combo.
// Run with: node tools/boosted-uppercut-sim.js
//
// KEY PHYSICS INSIGHT:
//   - seek0/90/180 seek TOWARD target_speed (not toward 0)
//   - surface-clamp-speed clamps to transv_max every frame
//   - fric applies additional deceleration
//   - During auto-chain (no stick input), seek toward target_speed still applies
//   - The animation's align! system also drives velocity (not modeled here,
//     but it means velocity during uppercut is partially animation-driven)

const FPS = 60;
const DT = 1 / FPS;
const GRAVITY = 245760.0; // standard-dynamics gravity-length

// TARGET-bank jump heights for uppercut
const ATTACK_JUMP_HEIGHT_MIN = 12288.0;
const ATTACK_JUMP_HEIGHT_MAX = 49152.0;

// === SURFACE DEFINITIONS (from surface-h.gc) ===
const SURFACES = {
  walk:          { transv_max: 40960,   target_speed: 40960,  seek0: 1.0, fric: 1.0 },
  jump:          { transv_max: 40960,   target_speed: 40960,  seek0: 0.3, fric: 0.2 },
  run_attack:    { transv_max: 91750.4, target_speed: 122880, seek0: 0.0, fric: 0.0 },
  turn_around:   { transv_max: 40960,   target_speed: 40960,  seek0: 0.0, fric: 0.1 },
  uppercut_jump: { transv_max: 32768,   target_speed: 32768,  seek0: 0.3, fric: 0.2 },
  jump_attack:   { transv_max: 24576,   target_speed: 24576,  seek0: 0.9, fric: 0.2 },
};

// === DECKBUILDER OVERRIDES ===
let DECK = {
  height_factor: 1.4,
  forward_vel: 225280.0,
  boost_threshold: 51200.0,
  // Uppercut jump overrides:
  uj_transv_max: 225280.0,
  uj_target_speed: 225280.0,
  uj_fric: 0.08,
  // Spin kick overrides (null = vanilla):
  sk_transv_max: null,
  sk_target_speed: null,
  sk_fric: null,
};

// === CORRECTED PHYSICS MODEL ===
// Per frame: seek toward target_speed, apply friction, clamp to transv_max
function simulateFrame(vel, surface) {
  // 1. Clamp to transv_max (surface-clamp-speed hook)
  vel = Math.min(vel, surface.transv_max);
  // 2. Seek toward target_speed (not 0!)
  const seekDelta = (surface.target_speed - vel) * surface.seek0;
  vel += seekDelta;
  // 3. Friction
  vel *= (1 - surface.fric * DT);
  // 4. Re-clamp
  vel = Math.min(vel, surface.transv_max);
  return Math.max(vel, 0);
}

function computeAirTime(heightFactor, startingHeight) {
  const hMax = ATTACK_JUMP_HEIGHT_MAX * heightFactor;
  const vy0 = Math.sqrt(2 * GRAVITY * hMax);
  const tPeak = vy0 / GRAVITY;
  const peakHeight = startingHeight + hMax;
  const tDown = Math.sqrt(2 * peakHeight / GRAVITY);
  return { vy0, tPeak, totalAirTime: tPeak + tDown, peakHeight };
}

function simulate(label, cfg) {
  let { hSpeed, height, windupFrames, uppercutFrames, useDeck, boostSpin } = cfg;
  let totalDist = 0;
  const log = [];

  // PHASE 1: Wind-up (ground)
  const ws = { ...SURFACES.turn_around };
  if (useDeck) ws.transv_max = DECK.forward_vel; // raise cap only
  let pd = 0;
  for (let f = 0; f < windupFrames; f++) { pd += hSpeed * DT; hSpeed = simulateFrame(hSpeed, ws); }
  log.push(`  Wind-up:   ${windupFrames}f, dist=${pd.toFixed(0)}, exit_v=${hSpeed.toFixed(0)}`);
  totalDist += pd;

  // TRANSITION: deck velocity boost (flat ground only)
  if (useDeck && hSpeed > 0.01 && hSpeed < DECK.boost_threshold) {
    log.push(`  [BOOST] h-speed ${hSpeed.toFixed(0)} < ${DECK.boost_threshold} → set to ${DECK.forward_vel}`);
    hSpeed = DECK.forward_vel;
  } else if (useDeck) {
    log.push(`  [NO BOOST] h-speed ${hSpeed.toFixed(0)} >= ${DECK.boost_threshold} (ledge walk-off)`);
  }

  // PHASE 2: Uppercut jump
  const us = { ...SURFACES.uppercut_jump };
  if (useDeck) { us.transv_max = DECK.uj_transv_max; us.target_speed = DECK.uj_target_speed; us.fric = DECK.uj_fric; }
  const air = computeAirTime(useDeck ? DECK.height_factor : 1.0, height);
  const totalAirFrames = Math.round(air.totalAirTime * FPS);
  const ujFrames = Math.min(uppercutFrames, totalAirFrames);
  pd = 0;
  for (let f = 0; f < ujFrames; f++) { pd += hSpeed * DT; hSpeed = simulateFrame(hSpeed, us); }
  log.push(`  Uppercut:  ${ujFrames}f, dist=${pd.toFixed(0)}, exit_v=${hSpeed.toFixed(0)}`);
  totalDist += pd;

  // PHASE 3: Spin kick
  const ss = { ...SURFACES.jump_attack };
  if (boostSpin && DECK.sk_transv_max !== null) {
    ss.transv_max = DECK.sk_transv_max;
    ss.target_speed = DECK.sk_target_speed ?? ss.target_speed;
    ss.fric = DECK.sk_fric ?? ss.fric;
  }
  const skFrames = Math.max(0, totalAirFrames - ujFrames);
  pd = 0;
  for (let f = 0; f < skFrames; f++) { pd += hSpeed * DT; hSpeed = simulateFrame(hSpeed, ss); }
  log.push(`  Spin kick: ${skFrames}f, dist=${pd.toFixed(0)}, exit_v=${hSpeed.toFixed(0)}`);
  totalDist += pd;

  console.log(`\n${label}`);
  console.log(`  Air: ${totalAirFrames}f (${(totalAirFrames/FPS).toFixed(2)}s), peak=${air.peakHeight.toFixed(0)}`);
  for (const l of log) console.log(l);
  console.log(`  >>> TOTAL: ${totalDist.toFixed(0)} <<<`);
  return totalDist;
}

// Quiet version
function simQ(cfg) {
  let { hSpeed, height, windupFrames, uppercutFrames, useDeck, boostSpin } = cfg;
  let d = 0;
  const ws = { ...SURFACES.turn_around };
  if (useDeck) ws.transv_max = DECK.forward_vel;
  for (let f = 0; f < windupFrames; f++) { d += hSpeed * DT; hSpeed = simulateFrame(hSpeed, ws); }
  if (useDeck && hSpeed > 0.01 && hSpeed < DECK.boost_threshold) hSpeed = DECK.forward_vel;
  const us = { ...SURFACES.uppercut_jump };
  if (useDeck) { us.transv_max = DECK.uj_transv_max; us.target_speed = DECK.uj_target_speed; us.fric = DECK.uj_fric; }
  const air = computeAirTime(useDeck ? DECK.height_factor : 1.0, height);
  const taf = Math.round(air.totalAirTime * FPS);
  const ujf = Math.min(uppercutFrames, taf);
  for (let f = 0; f < ujf; f++) { d += hSpeed * DT; hSpeed = simulateFrame(hSpeed, us); }
  const ss = { ...SURFACES.jump_attack };
  if (boostSpin && DECK.sk_transv_max !== null) {
    ss.transv_max = DECK.sk_transv_max;
    ss.target_speed = DECK.sk_target_speed ?? ss.target_speed;
    ss.fric = DECK.sk_fric ?? ss.fric;
  }
  for (let f = 0; f < taf - ujf; f++) { d += hSpeed * DT; hSpeed = simulateFrame(hSpeed, ss); }
  return d;
}

// === RUN ===
const WF = 4, UF = 8; // wind-up frames, uppercut-to-spin frames

console.log("╔══════════════════════════════════════════════════════════╗");
console.log("║  BOOSTED UPPERCUT SIM v2 (seek toward target_speed)    ║");
console.log("╚══════════════════════════════════════════════════════════╝");

console.log("\n━━━ VANILLA ━━━");
simulate("Vanilla flat ground", { hSpeed: 40960, height: 0, windupFrames: WF, uppercutFrames: UF, useDeck: false, boostSpin: false });
simulate("Vanilla ledge walk-off", { hSpeed: 55000, height: 4096, windupFrames: WF, uppercutFrames: UF, useDeck: false, boostSpin: false });

console.log("\n━━━ DECK: CURRENT (no spin kick boost) ━━━");
simulate("Deck flat ground", { hSpeed: 40960, height: 0, windupFrames: WF, uppercutFrames: UF, useDeck: true, boostSpin: false });
simulate("Deck ledge walk-off", { hSpeed: 55000, height: 4096, windupFrames: WF, uppercutFrames: UF, useDeck: true, boostSpin: false });

console.log("\n━━━ DECK: WITH SPIN KICK BOOST ━━━");
for (const skMax of [40960, 61440, 81920, 122880]) {
  DECK.sk_transv_max = skMax;
  DECK.sk_target_speed = skMax;
  DECK.sk_fric = 0.08;
  console.log(`\n--- spin_kick_max = ${skMax} ---`);
  simulate(`Deck flat (sk=${skMax})`, { hSpeed: 40960, height: 0, windupFrames: WF, uppercutFrames: UF, useDeck: true, boostSpin: true });
  simulate(`Deck ledge (sk=${skMax})`, { hSpeed: 55000, height: 4096, windupFrames: WF, uppercutFrames: UF, useDeck: true, boostSpin: true });
}

// === SWEEP ===
console.log("\n\n━━━ PARAMETER SWEEP ━━━");
console.log("fwd_vel  | sk_max | flat    | ledge   | diff%");
console.log("---------|--------|---------|---------|------");
for (const fwd of [81920, 122880, 163840, 204800]) {
  for (const sk of [24576, 40960, 61440, 81920]) {
    DECK.forward_vel = fwd; DECK.uj_transv_max = fwd; DECK.uj_target_speed = fwd;
    DECK.sk_transv_max = sk; DECK.sk_target_speed = sk; DECK.sk_fric = 0.08;
    const flat = simQ({ hSpeed: 40960, height: 0, windupFrames: WF, uppercutFrames: UF, useDeck: true, boostSpin: true });
    const ledge = simQ({ hSpeed: 55000, height: 4096, windupFrames: WF, uppercutFrames: UF, useDeck: true, boostSpin: true });
    const pct = ((ledge - flat) / flat * 100).toFixed(1);
    console.log(`${String(fwd).padStart(8)} | ${String(sk).padStart(6)} | ${String(flat.toFixed(0)).padStart(7)} | ${String(ledge.toFixed(0)).padStart(7)} | ${pct.padStart(5)}%`);
  }
}
