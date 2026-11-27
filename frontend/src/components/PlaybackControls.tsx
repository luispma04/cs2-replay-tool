/**
 * PlaybackControls — Play/pause, speed, frame slider, timer display.
 * Supports both round mode and player-view mode.
 */

import { useMemo } from 'react';
import { useAppStore } from '../stores/useAppStore';
import type { PlaybackSpeed } from '../stores/useAppStore';
import { TICK_RATE } from '../pixi/constants';

// Slider track colors
const SLIDER_PLAYED   = '#58a6ff'; // --accent
const SLIDER_UNPLAYED = '#21262d'; // --bg-tertiary

const SPEEDS: PlaybackSpeed[] = [0.25, 0.5, 1, 2, 4];

function formatTime(tick: number, freezeEnd: number): string {
  const elapsed = Math.max(0, (tick - freezeEnd) / TICK_RATE);
  const mins = Math.floor(elapsed / 60);
  const secs = Math.floor(elapsed % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

/** In player-view mode, format time relative to an approximate frame-based clock. */
function formatPlayerViewTime(frameIdx: number, decimation: number = 4): string {
  const elapsed = (frameIdx * decimation) / TICK_RATE;
  const mins = Math.floor(elapsed / 60);
  const secs = Math.floor(elapsed % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

interface Props {
  mode?: 'round' | 'player';
}

export default function PlaybackControls({ mode = 'round' }: Props) {
  const {
    roundData,
    frameIndex,
    playing,
    speed,
    setFrameIndex,
    togglePlay,
    setSpeed,
    playerViewData,
    playerViewMaxFrames,
  } = useAppStore();

  const isPlayerMode = mode === 'player';

  // ── Freeze frame count ────────────────────────────────────────────────
  const freezeFrameCount = useMemo(() => {
    if (isPlayerMode) {
      const rd = playerViewData?.rounds[0]?.round_data;
      if (!rd) return 0;
      return rd.frames.filter((f) => f.tick < rd.freeze_end_tick).length;
    } else {
      if (!roundData) return 0;
      return roundData.frames.filter((f) => f.tick < roundData.freeze_end_tick).length;
    }
  }, [isPlayerMode, roundData, playerViewData]);

  // Determine total frames and current time
  let totalFrames = 0;
  let timeDisplay = '0:00';

  const inFreeze = frameIndex < freezeFrameCount;

  if (isPlayerMode) {
    totalFrames = playerViewMaxFrames;
    if (totalFrames === 0 && !playerViewData) return null;
    timeDisplay = inFreeze ? 'Freeze' : formatPlayerViewTime(frameIndex - freezeFrameCount, 4);
  } else {
    if (!roundData) return null;
    totalFrames = roundData.frames.length;
    const currentTick = roundData.frames[frameIndex]?.tick ?? 0;
    timeDisplay = inFreeze ? 'Freeze' : formatTime(currentTick, roundData.freeze_end_tick);
  }

  if (totalFrames === 0) return null;

  return (
    <div className="playback-controls">
      <div className="playback-buttons">
        {/* Jump to start */}
        <button onClick={() => setFrameIndex(0)} title="Go to start">
          ⏮
        </button>

        {/* Step back */}
        <button
          onClick={() => setFrameIndex(Math.max(0, frameIndex - 1))}
          title="Step back"
        >
          ◀
        </button>

        {/* Play / Pause */}
        <button onClick={togglePlay} title={playing ? 'Pause' : 'Play'}>
          {playing ? '⏸' : '▶'}
        </button>

        {/* Step forward */}
        <button
          onClick={() => setFrameIndex(Math.min(totalFrames - 1, frameIndex + 1))}
          title="Step forward"
        >
          ▶
        </button>

        {/* Jump to end */}
        <button
          onClick={() => setFrameIndex(totalFrames - 1)}
          title="Go to end"
        >
          ⏭
        </button>
      </div>

      {/* Speed buttons */}
      <div className="speed-buttons">
        {SPEEDS.map((s) => (
          <button
            key={s}
            className={speed === s ? 'active' : ''}
            onClick={() => setSpeed(s)}
          >
            {s}×
          </button>
        ))}
      </div>

      {/* Frame slider */}
      <div className="slider-row">
        <span className="time-label">{timeDisplay}</span>
        <input
          type="range"
          min={0}
          max={Math.max(0, totalFrames - 1)}
          value={Math.min(frameIndex, totalFrames - 1)}
          onChange={(e) => setFrameIndex(Number(e.target.value))}
          className="frame-slider"
          style={{
            background: `linear-gradient(to right, ${SLIDER_PLAYED} 0% ${
              ((Math.min(frameIndex, totalFrames - 1) / Math.max(1, totalFrames - 1)) * 100).toFixed(2)
            }%, ${SLIDER_UNPLAYED} ${
              ((Math.min(frameIndex, totalFrames - 1) / Math.max(1, totalFrames - 1)) * 100).toFixed(2)
            }% 100%)`,
          }}
        />
      </div>

      {isPlayerMode && playerViewData && (
        <div className="player-view-info">
          {playerViewData.player_name} · {playerViewData.rounds.length} rounds overlaid
        </div>
      )}
    </div>
  );
}

