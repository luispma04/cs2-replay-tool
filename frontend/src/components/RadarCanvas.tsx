/**
 * RadarCanvas — React component that hosts the PixiJS radar.
 * Uses a container div; PixiJS creates and owns its own <canvas> inside.
 */

import { useRef, useEffect, useState } from 'react';
import { RadarRenderer } from '../pixi/RadarRenderer';
import { useAppStore } from '../stores/useAppStore';
import { radarImageUrl } from '../api/client';
import { TICK_RATE } from '../pixi/constants';
import RoundTimer from './RoundTimer';

export default function RadarCanvas() {
  const containerRef = useRef<HTMLDivElement>(null);
  const rendererRef = useRef<RadarRenderer | null>(null);
  const animFrameRef = useRef<number>(0);
  const [renderId, setRenderId] = useState(0);

  const {
    demoInfo,
    roundData,
    frameIndex,
    playing,
    speed,
    setFrameIndex,
    setPlaying,
    currentRound,
    selectRound,
    activeDemoIndex,
  } = useAppStore();

  // Initialize PixiJS renderer inside the container div
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let cancelled = false;
    const renderer = new RadarRenderer();
    rendererRef.current = renderer;

    renderer.init(container).then(() => {
      if (!cancelled) {
        // Load map immediately if demo is already loaded
        const info = useAppStore.getState().demoInfo;
        if (info) {
          renderer.setMap(radarImageUrl(info.map_name));
        }
        setRenderId((id) => id + 1);
      }
    });

    return () => {
      cancelled = true;
      renderer.destroy();
      rendererRef.current = null;
    };
  }, []);

  // Load map image when demo changes
  useEffect(() => {
    if (!renderId || !demoInfo || !rendererRef.current) return;
    rendererRef.current.setMap(radarImageUrl(demoInfo.map_name));
  }, [renderId, demoInfo?.map_name]);

  // Render current frame
  useEffect(() => {
    if (!renderId || !roundData || !demoInfo || !rendererRef.current) return;
    const frame = roundData.frames[frameIndex];
    if (!frame) return;
    rendererRef.current.renderFrame(frame, roundData, demoInfo.map_meta);
  }, [renderId, roundData, frameIndex, demoInfo]);

  // Playback loop — delta-based timing
  const playbackRef = useRef({ speed });
  playbackRef.current = { speed };

  useEffect(() => {
    if (!playing) {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      return;
    }

    // Each frame in the data = 2 game ticks at 64 tick/s → 31.25ms of real time
    const msPerFrame = (2 / TICK_RATE) * 1000;
    let accumulator = 0;
    let lastTime = performance.now();

    const loop = (time: number) => {
      const dt = time - lastTime;
      lastTime = time;
      accumulator += dt * playbackRef.current.speed;

      const steps = Math.floor(accumulator / msPerFrame);
      if (steps > 0) {
        accumulator -= steps * msPerFrame;
        const state = useAppStore.getState();
        const rd = state.roundData;
        if (rd) {
          const nextIdx = Math.min(state.frameIndex + steps, rd.frames.length - 1);
          if (nextIdx >= rd.frames.length - 1) {
            // End of round — try to advance to next round
            const info = useAppStore.getState().demoInfo;
            const totalRounds = info?.rounds.length ?? 0;
            const nextRound = state.currentRound + 1;
            if (nextRound <= totalRounds) {
              setFrameIndex(nextIdx);
              state.selectRound(nextRound, state.activeDemoIndex, true);
            } else {
              setPlaying(false);
              setFrameIndex(nextIdx);
            }
          } else {
            setFrameIndex(nextIdx);
          }
        }
      }

      animFrameRef.current = requestAnimationFrame(loop);
    };

    animFrameRef.current = requestAnimationFrame(loop);
    return () => {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
    };
  }, [playing, setFrameIndex, setPlaying]);

  return (
    <div className="radar-canvas-wrapper">
      <RoundTimer />
      <div ref={containerRef} className="radar-canvas-container" />
    </div>
  );
}
