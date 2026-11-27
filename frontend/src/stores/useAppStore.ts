/**
 * Global application state using Zustand.
 */

import { create } from 'zustand';
import type { DemoInfo, RoundData, PlayerViewData } from '../types/demo';
import * as api from '../api/client';

export type ViewMode = 'round' | 'player' | 'stats';
export type PlaybackSpeed = 0.25 | 0.5 | 1 | 2 | 4;

interface AppState {
  // ── Multi-demo ──────────────────────────────────────────────
  demos: DemoInfo[];
  mapName: string | null;
  loading: boolean;
  error: string | null;

  /** Convenience: first loaded demo (used by round view UI). */
  demoInfo: DemoInfo | null;

  // ── View ────────────────────────────────────────────────────
  viewMode: ViewMode;
  setViewMode: (mode: ViewMode) => void;

  // ── Round replay (works on the first demo) ──────────────────
  activeDemoIndex: number;
  currentRound: number;
  roundData: RoundData | null;
  roundLoading: boolean;
  frameIndex: number;
  playing: boolean;
  speed: PlaybackSpeed;

  // ── Player view ─────────────────────────────────────────────
  selectedPlayer: string | null;
  selectedSide: 'both' | 'ct' | 't';
  playerViewData: PlayerViewData | null;
  playerViewLoading: boolean;
  /** Computed max frame count across all rounds in player view. */
  playerViewMaxFrames: number;

  /** All unique player names across all loaded demos. */
  allPlayers: string[];

  // ── Actions ─────────────────────────────────────────────────
  loadDemo: (path: string) => Promise<void>;
  clearDemos: () => Promise<void>;
  selectRound: (roundNum: number, demoIndex?: number, autoPlay?: boolean) => Promise<void>;
  setFrameIndex: (idx: number) => void;
  togglePlay: () => void;
  setPlaying: (playing: boolean) => void;
  setSpeed: (speed: PlaybackSpeed) => void;
  setSelectedPlayer: (name: string | null) => void;
  setSelectedSide: (side: 'both' | 'ct' | 't') => void;
  loadPlayerView: (playerName: string) => Promise<void>;
}

export const useAppStore = create<AppState>((set, get) => ({
  // Multi-demo
  demos: [],
  mapName: null,
  loading: false,
  error: null,
  demoInfo: null,

  // View
  viewMode: 'round',
  setViewMode: (mode) => set({ viewMode: mode }),

  // Round replay
  activeDemoIndex: 0,
  currentRound: 1,
  roundData: null,
  roundLoading: false,
  frameIndex: 0,
  playing: false,
  speed: 1,

  // Player view
  selectedPlayer: null,
  selectedSide: 'both',
  playerViewData: null,
  playerViewLoading: false,
  playerViewMaxFrames: 0,
  allPlayers: [],

  // Actions
  loadDemo: async (path: string) => {
    set({ loading: true, error: null });
    try {
      const { demo, demo_index } = await api.loadDemo(path);
      const currentDemos = get().demos;
      const updatedDemos = [...currentDemos, demo];

      // Merge player names (deduplicated + sorted)
      const playerSet = new Set<string>();
      for (const d of updatedDemos) {
        for (const p of d.players) playerSet.add(p);
      }
      const allPlayers = [...playerSet].sort();

      set({
        demos: updatedDemos,
        demoInfo: updatedDemos[0],
        mapName: demo.map_name,
        loading: false,
        allPlayers,
        selectedPlayer: allPlayers[0] ?? null,
      });

      // Auto-load round 1 of the first demo when first demo is loaded
      if (demo_index === 0) {
        get().selectRound(1, 0);
      }
    } catch (e: any) {
      set({ loading: false, error: e.message });
    }
  },

  clearDemos: async () => {
    await api.clearDemos();
    set({
      demos: [],
      demoInfo: null,
      mapName: null,
      roundData: null,
      playerViewData: null,
      allPlayers: [],
      selectedPlayer: null,
      frameIndex: 0,
      playing: false,
    });
  },

  selectRound: async (roundNum: number, demoIndex?: number, autoPlay?: boolean) => {
    const idx = demoIndex ?? get().activeDemoIndex;
    set({
      roundLoading: true,
      playing: false,
      frameIndex: 0,
      currentRound: roundNum,
      activeDemoIndex: idx,
    });
    try {
      const rd = await api.getRound(roundNum, 2, idx);
      set({ roundData: rd, roundLoading: false, ...(autoPlay ? { playing: true } : {}) });
    } catch (e: any) {
      set({ roundLoading: false, error: e.message });
    }
  },

  setFrameIndex: (idx) => set({ frameIndex: idx }),
  togglePlay: () => set((s) => ({ playing: !s.playing })),
  setPlaying: (playing) => set({ playing }),
  setSpeed: (speed) => set({ speed }),
  setSelectedPlayer: (name) => set({ selectedPlayer: name }),
  setSelectedSide: (side) => set({ selectedSide: side }),

  loadPlayerView: async (playerName: string) => {
    set({
      playerViewLoading: true,
      playerViewData: null,
      playing: false,
      frameIndex: 0,
      selectedPlayer: playerName,
      error: null,
    });
    try {
      const data = await api.getPlayerView(playerName, 4);
      // Compute max frames across all rounds
      const maxFrames = Math.max(
        ...data.rounds.map((r) => r.round_data.frames.length),
        0,
      );
      set({
        playerViewData: data,
        playerViewLoading: false,
        playerViewMaxFrames: maxFrames,
      });
    } catch (e: any) {
      set({ playerViewLoading: false, error: e.message });
    }
  },
}));
