/**
 * RadarRenderer — PixiJS-based 2D radar rendering engine.
 *
 * Manages a PixiJS Application that renders:
 * - Static radar background image
 * - Player dots with team colors, names, facing direction
 * - Grenade traces, smoke circles, inferno circles
 * - Kill indicators
 */

import {
  Application,
  Container,
  Sprite,
  Graphics,
  Text,
  TextStyle,
  Texture,
  Assets,
} from 'pixi.js';
import type { Frame, RoundData, SmokeEvent, InfernoEvent, GrenadeTrajectory, MapMeta, PlayerViewData, BombDropEvent } from '../types/demo';
import { worldToRadar } from './coords';
import {
  CT_COLOR, T_COLOR, DEAD_COLOR,
  CT_BORDER, T_BORDER,
  ALIVE_ALPHA, DEAD_ALPHA,
  PLAYER_RADIUS, PLAYER_EDGE_WIDTH,
  FACING_LINE_LENGTH,
  NAME_FONT_SIZE,
  TRACE_LINGER_TICKS,
  SMOKE_WORLD_RADIUS,
  SMOKE_OPEN_DURATION_TICKS, SMOKE_OPEN_FADE_IN_TICKS, SMOKE_REFORM_TICKS,
  INFERNO_WORLD_RADIUS,
  HE_EXPAND_TICKS, HE_FADE_TICKS, HE_WORLD_RADIUS, HE_FRAGMENT_COUNT,
  FLASH_EXPAND_TICKS, FLASH_HOLD_TICKS, FLASH_FADE_TICKS, FLASH_WORLD_RADIUS, FLASH_RAY_COUNT,
  DECOY_WORLD_RADIUS, DECOY_PULSE_PERIOD, DECOY_LINGER_TICKS,
  MOLOTOV_COLORS, INCENDIARY_COLORS,
  MOLOTOV_CORE_COLOR, INCENDIARY_CORE_COLOR,
  MOLOTOV_RING_COLOR, INCENDIARY_RING_COLOR,
} from './constants';
const RADAR_SIZE = 1024; // Radar images are 1024x1024

const C4_SVG_URL = '/icons/panorama/images/icons/equipment/c4.svg';

export class RadarRenderer {
  private app!: Application;
  private mapBg!: Sprite;
  private playersContainer!: Container;
  private effectsContainer!: Container;
  private initialized = false;
  private currentMapUrl: string | null = null;
  private containerEl: HTMLElement | null = null;
  private c4Texture: Texture | null = null;


  async init(container: HTMLElement): Promise<void> {
    this.containerEl = container;
    this.app = new Application();
    await this.app.init({
      width: RADAR_SIZE,
      height: RADAR_SIZE,
      backgroundColor: 0x0d1117,
      antialias: true,
      resolution: 1,
    });

    // Append the PixiJS canvas to the container
    const canvas = this.app.canvas as HTMLCanvasElement;
    container.appendChild(canvas);

    // Map background sprite (empty until loaded)
    this.mapBg = new Sprite();
    this.mapBg.width = RADAR_SIZE;
    this.mapBg.height = RADAR_SIZE;
    this.app.stage.addChild(this.mapBg);

    // Effects layer (grenades, smokes, infernos) — below players
    this.effectsContainer = new Container();
    this.app.stage.addChild(this.effectsContainer);

    // Players layer (dots, names, facing lines) — on top
    this.playersContainer = new Container();
    this.app.stage.addChild(this.playersContainer);

    // Preload C4 icon for dropped-bomb rendering
    try {
      this.c4Texture = await Assets.load<Texture>(C4_SVG_URL);
    } catch {
      console.warn('Could not load C4 SVG texture');
    }

    this.initialized = true;
  }

  async setMap(radarUrl: string): Promise<void> {
    this.currentMapUrl = radarUrl;
    try {
      // Clear asset cache to ensure fresh load
      Assets.cache.remove(radarUrl);
      const texture = await Assets.load<Texture>(radarUrl);
      this.mapBg.texture = texture;
      this.mapBg.width = RADAR_SIZE;
      this.mapBg.height = RADAR_SIZE;
    } catch {
      console.warn('Failed to load radar image:', radarUrl);
    }
  }

  renderFrame(
    frame: Frame,
    roundData: RoundData,
    mapMeta: MapMeta,
  ): void {
    if (!this.initialized) return;

    this.playersContainer.removeChildren();
    this.effectsContainer.removeChildren();

    // Reset any stage shake from previous frame
    this.app.stage.x = 0;
    this.app.stage.y = 0;

    const currentTick = frame.tick;

    // ── Smoke effects ─────────────────────────────────────────
    for (const smoke of roundData.smokes) {
      this.drawSmoke(smoke, currentTick, mapMeta, roundData.grenades);
    }

    // ── Inferno effects ───────────────────────────────────────
    for (const inferno of roundData.infernos) {
      this.drawInferno(inferno, currentTick, mapMeta);
    }

    // ── Grenade traces ────────────────────────────────────────
    for (const gren of roundData.grenades) {
      this.drawGrenadeTrace(gren, currentTick, mapMeta);
    }

    // ── Grenade landing effects (HE, Flash) ───────────────────
    for (const gren of roundData.grenades) {
      this.drawGrenadeLandingEffect(gren, currentTick, mapMeta);
    }

    // ── Dropped bomb ──────────────────────────────────────────
    for (const bombDrop of roundData.bomb_drops ?? []) {
      this.drawDroppedBomb(bombDrop, currentTick, mapMeta);
    }

    // ── Planted bomb + detonation ─────────────────────────────
    this.drawPlantedBomb(roundData, currentTick, mapMeta);

    // ── Player dots ───────────────────────────────────────────
    for (const p of frame.players) {
      const [rx, ry] = worldToRadar(p.x, p.y, mapMeta);
      const isCt = p.side === 'ct';
      const fillColor = p.alive ? (isCt ? CT_COLOR : T_COLOR) : DEAD_COLOR;
      const borderColor = p.alive ? (isCt ? CT_BORDER : T_BORDER) : DEAD_COLOR;
      const alpha = p.alive ? ALIVE_ALPHA : DEAD_ALPHA;

      // ── Flash / blindness intensity ─────────────────────────
      // Use the ground-truth player_blind events parsed from the demo.
      // Each blind event has: tick (when flash hit), duration (total blind seconds).
      // We compute how many seconds remain at currentTick for this player and
      // map that to a 0-1 intensity: fully blind while > FULL_BLIND_S, then fades.
      const TICK_RATE = 64;
      const FULL_BLIND_S = 1.5; // above this threshold player is shown fully blinded
      let flashIntensity = 0;
      if (p.alive) {
        for (const blind of roundData.blinds) {
          if (blind.player !== p.name) continue;
          const elapsedSec = (currentTick - blind.tick) / TICK_RATE;
          if (elapsedSec < 0 || elapsedSec >= blind.duration) continue;
          const remaining = blind.duration - elapsedSec;
          const intensity =
            remaining >= FULL_BLIND_S
              ? 1.0
              : remaining / FULL_BLIND_S;
          if (intensity > flashIntensity) flashIntensity = intensity;
        }
      }

      // Player circle
      const gfx = new Graphics();
      gfx.circle(0, 0, PLAYER_RADIUS);
      gfx.fill({ color: fillColor, alpha });
      gfx.stroke({ color: borderColor, width: PLAYER_EDGE_WIDTH, alpha });
      gfx.x = rx;
      gfx.y = ry;
      this.playersContainer.addChild(gfx);

      // ── Flash blindness effect overlay ─────────────────────
      if (flashIntensity > 0) {
        // White glow ring around player
        const glowRadius = PLAYER_RADIUS + 4 + flashIntensity * 6;
        const glow = new Graphics();
        glow.circle(0, 0, glowRadius);
        glow.fill({ color: 0xFFFFFF, alpha: flashIntensity * 0.25 });
        glow.x = rx;
        glow.y = ry;
        this.playersContainer.addChild(glow);

        // White overlay on the player dot itself
        const overlay = new Graphics();
        overlay.circle(0, 0, PLAYER_RADIUS);
        overlay.fill({ color: 0xFFFFFF, alpha: flashIntensity * 0.6 });
        overlay.x = rx;
        overlay.y = ry;
        this.playersContainer.addChild(overlay);

        // Pulsing outer ring (subtle)
        const pulsePhase = Math.sin(currentTick * 0.5) * 0.5 + 0.5;
        const outerRing = new Graphics();
        outerRing.circle(0, 0, glowRadius + pulsePhase * 3);
        outerRing.stroke({ color: 0xFFFFDD, width: 1.2, alpha: flashIntensity * 0.3 });
        outerRing.x = rx;
        outerRing.y = ry;
        this.playersContainer.addChild(outerRing);
      }

      // Small aiming triangle attached to circle edge
      if (p.alive && p.yaw !== undefined) {
        const angleRad = (p.yaw * Math.PI) / 180;
        const r = PLAYER_RADIUS;
        const triLen = FACING_LINE_LENGTH * 0.8;
        const triHalf = r * 0.5;

        // Base sits on circle edge, tip points outward
        const baseX = rx + Math.cos(angleRad) * r;
        const baseY = ry - Math.sin(angleRad) * r;
        const tipX = rx + Math.cos(angleRad) * (r + triLen);
        const tipY = ry - Math.sin(angleRad) * (r + triLen);
        const leftX = baseX + Math.sin(angleRad) * triHalf;
        const leftY = baseY + Math.cos(angleRad) * triHalf;
        const rightX = baseX - Math.sin(angleRad) * triHalf;
        const rightY = baseY - Math.cos(angleRad) * triHalf;

        const tri = new Graphics();
        tri.moveTo(tipX, tipY);
        tri.lineTo(leftX, leftY);
        tri.lineTo(rightX, rightY);
        tri.closePath();
        tri.fill({ color: fillColor, alpha: 0.85 });
        this.playersContainer.addChild(tri);
      }

      // Name label
      if (p.alive) {
        const nameText = new Text({
          text: p.name,
          style: new TextStyle({
            fontSize: NAME_FONT_SIZE,
            fill: '#ffffff',
            fontFamily: 'Consolas, monospace',
            dropShadow: {
              alpha: 0.8,
              blur: 2,
              distance: 1,
              color: '#000000',
            },
          }),
        });
        nameText.anchor.set(0.5, 0);
        nameText.x = rx;
        nameText.y = ry + PLAYER_RADIUS + 2;
        this.playersContainer.addChild(nameText);
      }

      // ── Bomb carrier indicator ─────────────────────────────
      if (p.alive && p.inventory?.includes('C4 Explosive')) {
        if (this.c4Texture) {
          const bombIcon = new Sprite(this.c4Texture);
          const sz = 14;
          bombIcon.width  = sz;
          bombIcon.height = sz;
          bombIcon.anchor.set(0.5);
          bombIcon.tint = 0xFFCC00;
          bombIcon.x = rx + PLAYER_RADIUS - 1;
          bombIcon.y = ry - PLAYER_RADIUS + 1;
          this.playersContainer.addChild(bombIcon);
        } else {
          const dot = new Graphics();
          dot.circle(0, 0, 3);
          dot.fill({ color: 0xFFCC00, alpha: 1 });
          dot.x = rx + PLAYER_RADIUS - 1;
          dot.y = ry - PLAYER_RADIUS + 1;
          this.playersContainer.addChild(dot);
        }
      }
    }
  }

  private drawSmoke(
    smoke: SmokeEvent,
    currentTick: number,
    mapMeta: MapMeta,
    grenades: GrenadeTrajectory[],
  ): void {
    // Timing: actual game duration from start_tick to end_tick
    const BLOOM_DURATION = 40;   // ticks to reach full size
    const FADE_DURATION = 50;    // ticks to fade out after end_tick

    if (currentTick < smoke.start_tick || currentTick > smoke.end_tick + FADE_DURATION) return;

    const [sx, sy] = worldToRadar(smoke.x, smoke.y, mapMeta);
    const baseRadius = SMOKE_WORLD_RADIUS / mapMeta.scale;

    // Bloom-in: grows from 0 to full over BLOOM_DURATION
    const elapsed = currentTick - smoke.start_tick;
    let sizeT = Math.min(1, elapsed / BLOOM_DURATION);
    sizeT = 1 - (1 - sizeT) * (1 - sizeT); // easeOutQuad

    // Fade-out after end_tick
    let masterAlpha = 1.0;
    if (currentTick > smoke.end_tick) {
      const fadeElapsed = currentTick - smoke.end_tick;
      masterAlpha = Math.max(0, 1 - fadeElapsed / FADE_DURATION);
      masterAlpha *= masterAlpha; // easeInQuad for faster fade finish
    }

    if (masterAlpha <= 0) return;

    // ── HE dispersal: check if any HE detonated inside this smoke ──
    // Compute dispersal factor (0 = normal smoke, 1 = fully dispersed)
    let dispersal = 0;
    const smokeWorldR = SMOKE_WORLD_RADIUS;
    const heWorldR = HE_WORLD_RADIUS;

    for (const gren of grenades) {
      if (gren.grenade_type !== 'CHEGrenade') continue;
      const heLandTick = gren.land_tick;

      // Only consider HE that landed while this smoke is active (and fully bloomed)
      if (heLandTick < smoke.start_tick + BLOOM_DURATION) continue;
      if (heLandTick > smoke.end_tick) continue;

      // Check if HE landed inside smoke radius (world coordinates)
      const hePos = gren.path[gren.path.length - 1];
      const dx = hePos[0] - smoke.x;
      const dy = hePos[1] - smoke.y;
      const dist = Math.sqrt(dx * dx + dy * dy);
      if (dist > smokeWorldR + heWorldR * 0.5) continue;

      // HE is inside the smoke — compute dispersal timing
      const ticksSinceHE = currentTick - heLandTick;
      const totalOpenWindow = SMOKE_OPEN_FADE_IN_TICKS + SMOKE_OPEN_DURATION_TICKS + SMOKE_REFORM_TICKS;

      if (ticksSinceHE < 0 || ticksSinceHE > totalOpenWindow) continue;

      let heDispersal: number;
      if (ticksSinceHE < SMOKE_OPEN_FADE_IN_TICKS) {
        // Opening: smoke quickly disperses
        heDispersal = ticksSinceHE / SMOKE_OPEN_FADE_IN_TICKS;
      } else if (ticksSinceHE < SMOKE_OPEN_FADE_IN_TICKS + SMOKE_OPEN_DURATION_TICKS) {
        // Fully open
        heDispersal = 1.0;
      } else {
        // Reforming: smoke gradually returns
        const reformElapsed = ticksSinceHE - SMOKE_OPEN_FADE_IN_TICKS - SMOKE_OPEN_DURATION_TICKS;
        const reformT = reformElapsed / SMOKE_REFORM_TICKS;
        heDispersal = 1.0 - reformT * reformT; // easeInQuad reform
      }

      // Scale dispersal by how centered the HE was (closer = more dispersal)
      const centerFactor = 1.0 - Math.min(1, dist / smokeWorldR) * 0.4;
      dispersal = Math.max(dispersal, heDispersal * centerFactor);
    }

    // Apply dispersal to master alpha (dispersal=1 → smoke nearly invisible)
    const dispersedAlpha = masterAlpha * (1.0 - dispersal * 0.9);
    if (dispersedAlpha <= 0.01) return;

    // Draw multiple offset blobs for organic cloud shape
    const seed = Math.abs(smoke.x * 7 + smoke.y * 13) % 1000;
    const blobCount = 7;
    for (let i = 0; i < blobCount; i++) {
      const angle = ((seed + i * 137.508) % 360) * (Math.PI / 180); // golden angle
      const dist = (i === 0) ? 0 : baseRadius * 0.35 * ((seed + i * 37) % 100) / 100;
      const blobRadius = baseRadius * (0.55 + 0.2 * ((seed + i * 53) % 100) / 100);

      // When dispersed, blobs push outward (expanding cloud edge)
      const dispersePush = dispersal * baseRadius * 0.3;
      const bx = sx + Math.cos(angle) * (dist * sizeT + (i > 0 ? dispersePush : 0));
      const by = sy + Math.sin(angle) * (dist * sizeT + (i > 0 ? dispersePush : 0));

      const gfx = new Graphics();
      gfx.circle(0, 0, blobRadius * sizeT);
      gfx.fill({ color: 0xCCCCCC, alpha: 0.22 * dispersedAlpha });
      gfx.x = bx;
      gfx.y = by;
      this.effectsContainer.addChild(gfx);
    }

    // Outer halo/border ring
    const ring = new Graphics();
    ring.circle(0, 0, baseRadius * sizeT);
    ring.stroke({ color: 0xBBBBBB, width: 1.5, alpha: 0.15 * dispersedAlpha });
    ring.x = sx;
    ring.y = sy;
    this.effectsContainer.addChild(ring);

    // Circumference countdown timer
    if (currentTick >= smoke.start_tick && currentTick <= smoke.end_tick) {
      const duration = smoke.end_tick - smoke.start_tick;
      const remaining = smoke.end_tick - currentTick;
      const progress = duration > 0 ? Math.max(0, remaining / duration) : 0;
      if (progress > 0.01) {
        const timerColor = smoke.thrower_side === 't' ? T_COLOR : CT_COLOR;
        const startAngle = -Math.PI / 2;
        const endAngle = startAngle + progress * Math.PI * 2;
        const timerRing = new Graphics();
        timerRing.arc(0, 0, baseRadius * sizeT + 3, startAngle, endAngle);
        timerRing.stroke({ color: timerColor, width: 2, alpha: 0.75 * masterAlpha });
        timerRing.x = sx;
        timerRing.y = sy;
        this.effectsContainer.addChild(timerRing);
      }
    }

    // When dispersing, show a subtle orange tint in the center (HE residue)
    if (dispersal > 0.3) {
      const residueAlpha = (dispersal - 0.3) / 0.7 * 0.12 * masterAlpha;
      const residue = new Graphics();
      residue.circle(0, 0, baseRadius * 0.4 * sizeT);
      residue.fill({ color: 0xFFAA44, alpha: residueAlpha });
      residue.x = sx;
      residue.y = sy;
      this.effectsContainer.addChild(residue);
    }
  }

  private drawInferno(inferno: InfernoEvent, currentTick: number, mapMeta: MapMeta): void {
    // Exact game timing
    const WARMUP_TICKS = 20;    // ticks to reach full intensity
    const EXTINGUISH_TICKS = 30; // ticks to die out at end

    if (currentTick < inferno.start_tick || currentTick > inferno.end_tick + EXTINGUISH_TICKS) return;

    const [ix, iy] = worldToRadar(inferno.x, inferno.y, mapMeta);
    const baseRadius = INFERNO_WORLD_RADIUS / mapMeta.scale;

    // Warmup: fire grows
    const elapsed = currentTick - inferno.start_tick;
    let sizeT = Math.min(1, elapsed / WARMUP_TICKS);

    // Extinguish: fire shrinks and fades
    let masterAlpha = 1.0;
    if (currentTick > inferno.end_tick) {
      const extElapsed = currentTick - inferno.end_tick;
      masterAlpha = Math.max(0, 1 - extElapsed / EXTINGUISH_TICKS);
      sizeT *= masterAlpha;
    }

    if (masterAlpha <= 0) return;

    // Pick color palette by side: T = molotov (orange/amber), CT = incendiary (crimson/red)
    const isMolotov = inferno.thrower_side === 't';
    const fireColors = isMolotov ? MOLOTOV_COLORS : INCENDIARY_COLORS;
    const coreColor = isMolotov ? MOLOTOV_CORE_COLOR : INCENDIARY_CORE_COLOR;
    const ringColor = isMolotov ? MOLOTOV_RING_COLOR : INCENDIARY_RING_COLOR;

    // Draw multiple fire blobs with varying colors
    const seed = Math.abs(inferno.x * 11 + inferno.y * 17) % 1000;
    const blobCount = 13;

    for (let i = 0; i < blobCount; i++) {
      const angle = ((seed + i * 137.508) % 360) * (Math.PI / 180);
      const maxDist = baseRadius * 0.88;
      const dist = (i === 0) ? 0 : maxDist * ((seed + i * 41) % 100) / 100;
      const blobRadius = baseRadius * (0.35 + 0.3 * ((seed + i * 59) % 100) / 100);

      // Per-blob flicker — deterministic wobble based on tick
      const flickerSpeed = isMolotov ? 0.4 : 0.25; // molotov flickers faster (more chaotic)
      const flicker = 0.8 + 0.2 * Math.sin((currentTick + i * 17) * flickerSpeed);
      const color = fireColors[i % fireColors.length];

      const bx = ix + Math.cos(angle) * dist * sizeT;
      const by = iy + Math.sin(angle) * dist * sizeT;

      const gfx = new Graphics();
      gfx.circle(0, 0, blobRadius * sizeT * flicker);
      gfx.fill({ color, alpha: 0.28 * masterAlpha * flicker });
      gfx.x = bx;
      gfx.y = by;
      this.effectsContainer.addChild(gfx);
    }

    // Bright inner core
    const core = new Graphics();
    const coreFlicker = 0.85 + 0.15 * Math.sin(currentTick * 0.6);
    core.circle(0, 0, baseRadius * 0.25 * sizeT * coreFlicker);
    core.fill({ color: coreColor, alpha: 0.35 * masterAlpha });
    core.x = ix;
    core.y = iy;
    this.effectsContainer.addChild(core);

    // Outer glow ring with side-specific color
    const ring = new Graphics();
    ring.circle(0, 0, baseRadius * sizeT);
    ring.stroke({ color: ringColor, width: 1.5, alpha: 0.15 * masterAlpha });
    ring.x = ix;
    ring.y = iy;
    this.effectsContainer.addChild(ring);

    // Side indicator: small colored marker at center to identify team
    const marker = new Graphics();
    const markerColor = isMolotov ? T_COLOR : CT_COLOR;
    marker.circle(0, 0, 3);
    marker.fill({ color: markerColor, alpha: 0.6 * masterAlpha });
    marker.x = ix;
    marker.y = iy;
    this.effectsContainer.addChild(marker);

    // Circumference countdown timer
    if (currentTick >= inferno.start_tick && currentTick <= inferno.end_tick) {
      const duration = inferno.end_tick - inferno.start_tick;
      const remaining = inferno.end_tick - currentTick;
      const progress = duration > 0 ? Math.max(0, remaining / duration) : 0;
      if (progress > 0.01) {
        const timerColor = isMolotov ? T_COLOR : CT_COLOR;
        const startAngle = -Math.PI / 2;
        const endAngle = startAngle + progress * Math.PI * 2;
        const timerRing = new Graphics();
        timerRing.arc(0, 0, baseRadius * sizeT + 3, startAngle, endAngle);
        timerRing.stroke({ color: timerColor, width: 2, alpha: 0.8 * masterAlpha });
        timerRing.x = ix;
        timerRing.y = iy;
        this.effectsContainer.addChild(timerRing);
      }
    }
  }

  private drawGrenadeTrace(
    gren: GrenadeTrajectory,
    currentTick: number,
    mapMeta: MapMeta,
  ): void {
    // Only show trace within 2-second window ending at current tick
    const traceStart = Math.max(gren.start_tick, currentTick - TRACE_LINGER_TICKS);
    if (currentTick < gren.start_tick) return;

    const points = gren.path.filter(
      ([, , t]) => t >= traceStart && t <= currentTick,
    );
    if (points.length < 2) return;

    const color = gren.thrower_side === 't' ? T_COLOR : CT_COLOR;
    const gfx = new Graphics();

    const [x0, y0] = worldToRadar(points[0][0], points[0][1], mapMeta);
    gfx.moveTo(x0, y0);

    for (let i = 1; i < points.length; i++) {
      const [px, py] = worldToRadar(points[i][0], points[i][1], mapMeta);
      gfx.lineTo(px, py);
    }

    // Fade older traces
    const age = currentTick - gren.land_tick;
    const traceAlpha = age > 0 ? Math.max(0, 1 - age / TRACE_LINGER_TICKS) : 0.8;
    gfx.stroke({ color, width: 2, alpha: traceAlpha });

    this.effectsContainer.addChild(gfx);
  }

  private drawGrenadeLandingEffect(
    gren: GrenadeTrajectory,
    currentTick: number,
    mapMeta: MapMeta,
  ): void {
    const grenType = gren.grenade_type;
    const landTick = gren.land_tick;
    const elapsed = currentTick - landTick;

    // ── HE Grenade: shockwave ring + fragment particles + flash center ──
    if (grenType === 'CHEGrenade') {
      const totalTicks = HE_EXPAND_TICKS + HE_FADE_TICKS;
      if (elapsed < 0 || elapsed > totalTicks) return;

      const [hx, hy] = worldToRadar(
        gren.path[gren.path.length - 1][0],
        gren.path[gren.path.length - 1][1],
        mapMeta,
      );
      const radiusPx = HE_WORLD_RADIUS / mapMeta.scale;

      // Phase calculations
      const expanding = elapsed < HE_EXPAND_TICKS;
      const t = expanding ? elapsed / HE_EXPAND_TICKS : 1;
      const easeT = 1 - (1 - t) * (1 - t) * (1 - t); // easeOutCubic
      const fadeT = expanding ? 0 : (elapsed - HE_EXPAND_TICKS) / HE_FADE_TICKS;
      const alpha = expanding ? 0.5 : 0.5 * (1 - fadeT);

      // Inner flash (bright white-yellow, fades quickly)
      const flashAlpha = expanding ? 0.7 * (1 - t) : 0;
      if (flashAlpha > 0) {
        const flash = new Graphics();
        flash.circle(0, 0, radiusPx * 0.35 * easeT);
        flash.fill({ color: 0xFFFFCC, alpha: flashAlpha });
        flash.x = hx;
        flash.y = hy;
        this.effectsContainer.addChild(flash);
      }

      // Main explosion fill (yellow, semi-transparent)
      const fill = new Graphics();
      fill.circle(0, 0, radiusPx * easeT);
      fill.fill({ color: 0xFFDD44, alpha: alpha * 0.35 });
      fill.x = hx;
      fill.y = hy;
      this.effectsContainer.addChild(fill);

      // Expanding shockwave ring (golden-yellow)
      const ring = new Graphics();
      ring.circle(0, 0, radiusPx * easeT);
      ring.stroke({ color: 0xFFCC22, width: 2.5, alpha: alpha * 0.7 });
      ring.x = hx;
      ring.y = hy;
      this.effectsContainer.addChild(ring);

      // Second ring (slightly behind, orange-yellow)
      if (easeT > 0.2) {
        const ring2 = new Graphics();
        ring2.circle(0, 0, radiusPx * easeT * 0.75);
        ring2.stroke({ color: 0xFFAA22, width: 1.5, alpha: alpha * 0.4 });
        ring2.x = hx;
        ring2.y = hy;
        this.effectsContainer.addChild(ring2);
      }

      // Fragment particles radiating outward (yellow-orange sparks)
      const seed = Math.abs(gren.path[0][0] * 7 + gren.path[0][1] * 13) % 1000;
      for (let i = 0; i < HE_FRAGMENT_COUNT; i++) {
        const angle = ((seed + i * 137.508) % 360) * (Math.PI / 180);
        const fragDist = radiusPx * easeT * (0.5 + 0.5 * ((seed + i * 37) % 100) / 100);
        const fragSize = 1.5 + ((seed + i * 53) % 100) / 100;
        const fx = hx + Math.cos(angle) * fragDist;
        const fy = hy + Math.sin(angle) * fragDist;

        const frag = new Graphics();
        frag.circle(0, 0, fragSize);
        frag.fill({ color: 0xFFCC44, alpha: alpha * 0.8 });
        frag.x = fx;
        frag.y = fy;
        this.effectsContainer.addChild(frag);
      }
    }

    // ── Flashbang: white burst + radiating rays + strobe ──
    if (grenType === 'CFlashbang') {
      const totalTicks = FLASH_EXPAND_TICKS + FLASH_HOLD_TICKS + FLASH_FADE_TICKS;
      if (elapsed < 0 || elapsed > totalTicks) return;

      const [fx, fy] = worldToRadar(
        gren.path[gren.path.length - 1][0],
        gren.path[gren.path.length - 1][1],
        mapMeta,
      );
      const radiusPx = FLASH_WORLD_RADIUS / mapMeta.scale;
      let radius: number;
      let alpha: number;

      if (elapsed < FLASH_EXPAND_TICKS) {
        const t = elapsed / FLASH_EXPAND_TICKS;
        radius = radiusPx * t;
        alpha = 0.6;
      } else if (elapsed < FLASH_EXPAND_TICKS + FLASH_HOLD_TICKS) {
        radius = radiusPx;
        // Subtle strobe during hold phase
        const holdElapsed = elapsed - FLASH_EXPAND_TICKS;
        alpha = 0.35 + 0.15 * Math.sin(holdElapsed * 1.2);
      } else {
        radius = radiusPx;
        const fadeT = (elapsed - FLASH_EXPAND_TICKS - FLASH_HOLD_TICKS) / FLASH_FADE_TICKS;
        alpha = 0.35 * (1 - fadeT * fadeT); // easeInQuad
      }

      // Outer glow (white, large)
      const glow = new Graphics();
      glow.circle(0, 0, radius);
      glow.fill({ color: 0xFFFFFF, alpha: alpha * 0.2 });
      glow.x = fx;
      glow.y = fy;
      this.effectsContainer.addChild(glow);

      // Bright core (smaller, more intense)
      const core = new Graphics();
      const coreRadius = radius * 0.4;
      core.circle(0, 0, coreRadius);
      core.fill({ color: 0xFFFFDD, alpha: alpha * 0.8 });
      core.x = fx;
      core.y = fy;
      this.effectsContainer.addChild(core);

      // Radiating rays during expand + hold
      if (elapsed < FLASH_EXPAND_TICKS + FLASH_HOLD_TICKS) {
        const rayAlpha = alpha * 0.3;
        const seed = Math.abs(gren.path[0][0] * 3 + gren.path[0][1] * 7) % 1000;

        for (let i = 0; i < FLASH_RAY_COUNT; i++) {
          const angle = ((seed + i * (360 / FLASH_RAY_COUNT)) % 360) * (Math.PI / 180);
          const rayLen = radius * (0.8 + 0.2 * ((seed + i * 29) % 100) / 100);

          const ray = new Graphics();
          ray.moveTo(fx, fy);
          ray.lineTo(
            fx + Math.cos(angle) * rayLen,
            fy + Math.sin(angle) * rayLen,
          );
          ray.stroke({ color: 0xFFFFCC, width: 1.5, alpha: rayAlpha });
          this.effectsContainer.addChild(ray);
        }
      }

      // Fading ring outline
      const ring = new Graphics();
      ring.circle(0, 0, radius);
      ring.stroke({ color: 0xFFFF88, width: 1.5, alpha: alpha * 0.4 });
      ring.x = fx;
      ring.y = fy;
      this.effectsContainer.addChild(ring);
    }

    // ── Decoy: pulsing blue indicator with periodic "gunshot" ripples ──
    if (grenType === 'CDecoyGrenade') {
      if (elapsed < 0 || elapsed > DECOY_LINGER_TICKS) return;

      const [dx, dy] = worldToRadar(
        gren.path[gren.path.length - 1][0],
        gren.path[gren.path.length - 1][1],
        mapMeta,
      );
      const radiusPx = DECOY_WORLD_RADIUS / mapMeta.scale;

      // Overall fade-out near end
      const fadeStart = DECOY_LINGER_TICKS * 0.7;
      const masterAlpha = elapsed > fadeStart
        ? Math.max(0, 1 - (elapsed - fadeStart) / (DECOY_LINGER_TICKS - fadeStart))
        : 1.0;

      if (masterAlpha <= 0) return;

      // Pulsing core (blue team-neutral indicator)
      const pulse = 0.7 + 0.3 * Math.sin(elapsed * 0.3);
      const dot = new Graphics();
      dot.circle(0, 0, radiusPx * 0.5 * pulse);
      dot.fill({ color: 0x66AAFF, alpha: 0.4 * masterAlpha });
      dot.x = dx;
      dot.y = dy;
      this.effectsContainer.addChild(dot);

      // Periodic "shot" ripple rings radiating outward
      const shotPhase = elapsed % DECOY_PULSE_PERIOD;
      if (shotPhase < DECOY_PULSE_PERIOD * 0.8) {
        const rippleT = shotPhase / (DECOY_PULSE_PERIOD * 0.8);
        const ripple = new Graphics();
        ripple.circle(0, 0, radiusPx * rippleT);
        ripple.stroke({ color: 0x88CCFF, width: 1.2, alpha: 0.35 * (1 - rippleT) * masterAlpha });
        ripple.x = dx;
        ripple.y = dy;
        this.effectsContainer.addChild(ripple);
      }

      // Small "X" marker at center for identification
      const markerSize = 3;
      const xMark = new Graphics();
      xMark.moveTo(dx - markerSize, dy - markerSize);
      xMark.lineTo(dx + markerSize, dy + markerSize);
      xMark.moveTo(dx + markerSize, dy - markerSize);
      xMark.lineTo(dx - markerSize, dy + markerSize);
      xMark.stroke({ color: 0x88CCFF, width: 1.5, alpha: 0.6 * masterAlpha });
      this.effectsContainer.addChild(xMark);
    }
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // Player View — render all rounds simultaneously with one player highlighted
  // ═══════════════════════════════════════════════════════════════════════════

  renderPlayerView(
    data: PlayerViewData,
    frameIndex: number,
    mapMeta: MapMeta,
  ): void {
    if (!this.initialized) return;

    this.playersContainer.removeChildren();
    this.effectsContainer.removeChildren();

    const playerName = data.player_name;

    for (let ri = 0; ri < data.rounds.length; ri++) {
      const pvRound = data.rounds[ri];
      const rd = pvRound.round_data;

      // Clamp frame index — if this round is shorter, use its last frame
      const clampedIdx = Math.min(frameIndex, rd.frames.length - 1);
      const roundEnded = frameIndex >= rd.frames.length;
      const frame = rd.frames[clampedIdx];
      if (!frame) continue;

      const currentTick = frame.tick;

      // ── Draw players ─────────────────────────────────────────────
      for (const p of frame.players) {
        const isTarget = p.name === playerName;
        if (!isTarget) continue; // Only draw the selected player in the overlay

        const [rx, ry] = worldToRadar(p.x, p.y, mapMeta);
        const dotRadius = PLAYER_RADIUS * 1.1;
        // Always use the team color for the side played this round
        const sideColor = p.side === 'ct' ? CT_COLOR : T_COLOR;

        if (p.alive && !roundEnded) {
          // ── Alive: draw colored dot with side color ───────────
          const gfx = new Graphics();
          gfx.circle(0, 0, dotRadius);
          gfx.fill({ color: sideColor, alpha: 0.85 });
          gfx.stroke({ color: 0xFFFFFF, width: 1.5, alpha: 0.6 });
          gfx.x = rx;
          gfx.y = ry;
          this.playersContainer.addChild(gfx);

          // Facing triangle
          if (p.yaw !== undefined) {
            const angleRad = (p.yaw * Math.PI) / 180;
            const r = dotRadius;
            const triLen = FACING_LINE_LENGTH * 0.8;
            const triHalf = r * 0.5;

            const baseX = rx + Math.cos(angleRad) * r;
            const baseY = ry - Math.sin(angleRad) * r;
            const tipX = rx + Math.cos(angleRad) * (r + triLen);
            const tipY = ry - Math.sin(angleRad) * (r + triLen);
            const leftX = baseX + Math.sin(angleRad) * triHalf;
            const leftY = baseY + Math.cos(angleRad) * triHalf;
            const rightX = baseX - Math.sin(angleRad) * triHalf;
            const rightY = baseY - Math.cos(angleRad) * triHalf;

            const tri = new Graphics();
            tri.moveTo(tipX, tipY);
            tri.lineTo(leftX, leftY);
            tri.lineTo(rightX, rightY);
            tri.closePath();
            tri.fill({ color: sideColor, alpha: 0.75 });
            this.playersContainer.addChild(tri);
          }
        } else {
          // ── Dead or round ended: draw X at last position ──────
          const xSize = 5;
          const xMark = new Graphics();
          xMark.moveTo(rx - xSize, ry - xSize);
          xMark.lineTo(rx + xSize, ry + xSize);
          xMark.moveTo(rx + xSize, ry - xSize);
          xMark.lineTo(rx - xSize, ry + xSize);
          xMark.stroke({ color: sideColor, width: 2, alpha: 0.6 });
          this.playersContainer.addChild(xMark);
        }

        // Round number label
        const label = new Text({
          text: `R${pvRound.round_num}`,
          style: new TextStyle({
            fontSize: 9,
            fill: '#' + sideColor.toString(16).padStart(6, '0'),
            fontFamily: 'Consolas, monospace',
            fontWeight: 'bold',
            dropShadow: {
              alpha: 0.9,
              blur: 2,
              distance: 1,
              color: '#000000',
            },
          }),
        });
        label.anchor.set(0.5, 0);
        label.x = rx;
        label.y = ry + dotRadius + 2;
        this.playersContainer.addChild(label);
      }
    }
  }

  private drawPlantedBomb(
    roundData: RoundData,
    currentTick: number,
    mapMeta: MapMeta,
  ): void {
    const plant_tick   = roundData.bomb_plant_tick;
    const plant_x      = roundData.bomb_plant_x;
    const plant_y      = roundData.bomb_plant_y;
    const defuse_tick  = roundData.bomb_defuse_tick ?? null;
    if (plant_tick == null || plant_x == null || plant_y == null) return;
    if (currentTick < plant_tick) return;

    const TICK_RATE      = 64;
    const DETONATE_TICKS = 40 * TICK_RATE;  // 2560
    const det_tick       = plant_tick + DETONATE_TICKS;
    const [rx, ry]       = worldToRadar(plant_x, plant_y, mapMeta);

    // ── Bomb defused: draw static grey C4, no animation ──────────────────
    if (defuse_tick !== null && currentTick >= defuse_tick) {
      if (this.c4Texture) {
        const icon = new Sprite(this.c4Texture);
        icon.width  = 18;
        icon.height = 18;
        icon.anchor.set(0.5);
        icon.tint   = 0x888888;
        icon.alpha  = 0.55;
        icon.x = rx;
        icon.y = ry;
        this.effectsContainer.addChild(icon);
      } else {
        const fb = new Graphics();
        fb.circle(0, 0, 7);
        fb.fill({ color: 0x888888, alpha: 0.55 });
        fb.x = rx; fb.y = ry;
        this.effectsContainer.addChild(fb);
      }
      return;
    }

    // ── Before detonation: red C4 icon with linearly-accelerating LED ring ──
    if (currentTick < det_tick) {
      const BLINK_SLOW     = 128;   // period at plant (ticks ≈ 2 s)
      const BLINK_FAST     = 8;     // period at detonation (ticks ≈ 0.125 s)
      const FLASH_FRACTION = 0.35;  // portion of each cycle used for the ring animation

      // Chirp phase: integrate 1/period(t) from 0 to elapsed.
      // period(t) = BLINK_SLOW + (BLINK_FAST - BLINK_SLOW) * t / DETONATE_TICKS
      // integral  = T/(b-a) * ln(1 + (b-a)*elapsed / (T*a))
      // This is strictly increasing → fractional part produces smooth slow→fast blinks.
      const elapsed_plant   = currentTick - plant_tick;
      const bDiff           = BLINK_FAST - BLINK_SLOW;  // = -120
      const cumulativePhase = (DETONATE_TICKS / bDiff) *
        Math.log(1 + bDiff * elapsed_plant / (DETONATE_TICKS * BLINK_SLOW));
      const ledPhase = cumulativePhase % 1.0;  // 0..1 within each blink cycle

      if (this.c4Texture) {
        const icon = new Sprite(this.c4Texture);
        icon.width  = 20;
        icon.height = 20;
        icon.anchor.set(0.5);
        icon.tint = 0xFF3333;
        icon.x = rx;
        icon.y = ry;
        this.effectsContainer.addChild(icon);
      } else {
        const fb = new Graphics();
        fb.circle(0, 0, 8);
        fb.fill({ color: 0xFF3333, alpha: 1 });
        fb.x = rx; fb.y = ry;
        this.effectsContainer.addChild(fb);
      }

      // LED flash ring — fires at the start of each blink cycle
      if (ledPhase < FLASH_FRACTION) {
        const t      = ledPhase / FLASH_FRACTION;
        const alpha  = (1 - t) * 0.95;
        const radius = 11 + t * 12;
        const flash  = new Graphics();
        flash.circle(0, 0, radius);
        flash.stroke({ color: 0xFF3333, width: 2.5, alpha });
        flash.x = rx;
        flash.y = ry;
        this.effectsContainer.addChild(flash);
      }
      return;
    }

    // ── Detonation: explosion rings + map shake ───────────────────────────────
    const elapsed        = currentTick - det_tick;
    const EXPLODE_TICKS  = 180;   // linger ~2.8 s at 64 tps
    const SHAKE_TICKS    = 112;   // shake ~1.75 s at 64 tps
    const SHAKE_AMPLITUDE = 9;

    if (elapsed <= EXPLODE_TICKS) {
      const p = elapsed / EXPLODE_TICKS;

      // Core flash: brief intense fill at blast centre
      if (p < 0.12) {
        const coreP     = p / 0.12;
        const coreAlpha = (1 - coreP) * 0.75;
        const coreR     = 30 + coreP * 30;
        const core      = new Graphics();
        core.circle(0, 0, coreR);
        core.fill({ color: 0xFFBB00, alpha: coreAlpha });
        core.x = rx; core.y = ry;
        this.effectsContainer.addChild(core);
      }

      // Ring 1: fast-expanding primary ring
      const r1 = p * 200;
      const a1 = Math.max(0, 1 - p * 1.6);
      if (a1 > 0) {
        const ring1 = new Graphics();
        ring1.circle(0, 0, r1);
        ring1.stroke({ color: 0xFF6600, width: 3.5, alpha: a1 });
        ring1.x = rx; ring1.y = ry;
        this.effectsContainer.addChild(ring1);
      }

      // Ring 2: slower secondary ring
      const r2 = p * 310;
      const a2 = Math.max(0, 0.65 - p * 1.1);
      if (a2 > 0) {
        const ring2 = new Graphics();
        ring2.circle(0, 0, r2);
        ring2.stroke({ color: 0xFF3300, width: 2, alpha: a2 });
        ring2.x = rx; ring2.y = ry;
        this.effectsContainer.addChild(ring2);
      }

      // Ring 3: slowest outer shockwave
      const r3 = p * 420;
      const a3 = Math.max(0, 0.35 - p * 0.7);
      if (a3 > 0) {
        const ring3 = new Graphics();
        ring3.circle(0, 0, r3);
        ring3.stroke({ color: 0xFF2200, width: 1.5, alpha: a3 });
        ring3.x = rx; ring3.y = ry;
        this.effectsContainer.addChild(ring3);
      }
    }

    // Map shake — decaying oscillation centred on the blast
    if (elapsed <= SHAKE_TICKS) {
      const decay = 1 - elapsed / SHAKE_TICKS;
      this.app.stage.x = Math.sin(elapsed * 0.38) * SHAKE_AMPLITUDE * decay;
      this.app.stage.y = Math.cos(elapsed * 0.27) * SHAKE_AMPLITUDE * decay;
    }
  }

  private drawDroppedBomb(
    bombDrop: BombDropEvent,
    currentTick: number,
    mapMeta: MapMeta,
  ): void {
    // Only draw while bomb is on the ground
    if (currentTick < bombDrop.from_tick || currentTick >= bombDrop.until_tick) return;

    // ── Drop animation: slide from dropper position to landing spot ───────────
    const ANIM_TICKS = 20; // ~0.31 s at 64 tps
    const elapsed = currentTick - bombDrop.from_tick;
    let wx: number, wy: number;
    if (elapsed < ANIM_TICKS && (bombDrop.drop_x !== bombDrop.x || bombDrop.drop_y !== bombDrop.y)) {
      const t = elapsed / ANIM_TICKS;
      const ease = 1 - (1 - t) * (1 - t); // easeOutQuad
      wx = bombDrop.drop_x + (bombDrop.x - bombDrop.drop_x) * ease;
      wy = bombDrop.drop_y + (bombDrop.y - bombDrop.drop_y) * ease;
    } else {
      wx = bombDrop.x;
      wy = bombDrop.y;
    }
    const [rx, ry] = worldToRadar(wx, wy, mapMeta);

    // ── C4 icon ───────────────────────────────────────────────────────────────
    if (this.c4Texture) {
      const icon = new Sprite(this.c4Texture);
      const iconSize = 20;
      icon.width  = iconSize;
      icon.height = iconSize;
      icon.anchor.set(0.5);
      icon.tint   = 0xFFCC00;   // yellow
      icon.x = rx;
      icon.y = ry;
      this.effectsContainer.addChild(icon);
    } else {
      // Fallback: filled circle if SVG didn't load
      const fb = new Graphics();
      fb.circle(0, 0, 8);
      fb.fill({ color: 0xFFCC00, alpha: 1 });
      fb.x = rx; fb.y = ry;
      this.effectsContainer.addChild(fb);
    }

    // ── LED flash ring ────────────────────────────────────────────────────────
    // Fires a brief bright ring every 64 ticks (~1 s at 64 tps).
    const ledPhase = currentTick % 64;
    if (ledPhase < 6) {
      const t = ledPhase / 6;
      const alpha  = (1 - t) * 0.95;
      const radius = 11 + t * 10;          // 11 → 21 px expanding ring
      const flash = new Graphics();
      flash.circle(0, 0, radius);
      flash.stroke({ color: 0xFF9900, width: 2.5, alpha });
      flash.x = rx;
      flash.y = ry;
      this.effectsContainer.addChild(flash);
    }
  }

  destroy(): void {
    if (this.initialized) {
      if (this.containerEl && this.app.canvas.parentNode === this.containerEl) {
        this.containerEl.removeChild(this.app.canvas);
      }
      this.app.destroy();
      this.initialized = false;
      this.containerEl = null;
    }
  }
}
