/**
 * PlayerViewRadar — React component that renders all rounds simultaneously
 * for a selected player using PixiJS.
 *
 * Similar to RadarCanvas but drives the RadarRenderer in multi-round mode.
 */

import { useRef, useEffect, useState, useMemo } from 'react';
import { RadarRenderer } from '../pixi/RadarRenderer';
import { useAppStore } from '../stores/useAppStore';
import { radarImageUrl } from '../api/client';
import { TICK_RATE } from '../pixi/constants';

export default function PlayerViewRadar() {
  const containerRef = useRef<HTMLDivElement>(null);
  const rendererRef = useRef<RadarRenderer | null>(null);
  const animFrameRef = useRef<number>(0);
  const [renderId, setRenderId] = useState(0);

  const {
    demoInfo,
    playerViewData,
    frameIndex,
    playing,
    speed,
    selectedSide,
    setFrameIndex,
    setPlaying,
    playerViewMaxFrames,
  } = useAppStore();

  // Filter rounds by side — derive the player's side per round from frame data
  const filteredData = useMemo(() => {
    if (!playerViewData) return null;
    if (selectedSide === 'both') return playerViewData;
    const name = playerViewData.player_name;
    return {
      ...playerViewData,
      rounds: playerViewData.rounds.filter((pvRound) => {
        const firstFrame = pvRound.round_data.frames[0];
        if (!firstFrame) return false;
        const player = firstFrame.players.find((p) => p.name === name);
        return player?.side === selectedSide;
      }),
    };
  }, [playerViewData, selectedSide]);

  // Initialize PixiJS renderer
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let cancelled = false;
    const renderer = new RadarRenderer();
    rendererRef.current = renderer;

    renderer.init(container).then(() => {
      if (!cancelled) {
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

  // Load map when demo changes
  useEffect(() => {
    if (!renderId || !demoInfo || !rendererRef.current) return;
    rendererRef.current.setMap(radarImageUrl(demoInfo.map_name));
  }, [renderId, demoInfo?.map_name]);

  // Render current frame for ALL overlaid rounds
  useEffect(() => {
    if (!renderId || !filteredData || !demoInfo || !rendererRef.current) return;
    rendererRef.current.renderPlayerView(
      filteredData,
      frameIndex,
      demoInfo.map_meta,
    );
  }, [renderId, filteredData, frameIndex, demoInfo]);

  // Playback loop — delta-based timing (higher decimation = slower per-frame)
  const playbackRef = useRef({ speed });
  playbackRef.current = { speed };

  useEffect(() => {
    if (!playing) {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      return;
    }

    // Player view uses decimation=4, so each frame = 4 ticks at 64 tick/s → 62.5ms
    const msPerFrame = (4 / TICK_RATE) * 1000;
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
        const maxF = state.playerViewMaxFrames;
        if (maxF > 0) {
          const nextIdx = Math.min(state.frameIndex + steps, maxF - 1);
          if (nextIdx >= maxF - 1) {
            setPlaying(false);
          }
          setFrameIndex(nextIdx);
        }
      }

      animFrameRef.current = requestAnimationFrame(loop);
    };

    animFrameRef.current = requestAnimationFrame(loop);
    return () => {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
    };
  }, [playing, setFrameIndex, setPlaying]);

  return <div ref={containerRef} className="radar-canvas-container" />;
}
