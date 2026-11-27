/**
 * Visual constants for the PixiJS renderer.
 * Mirrors the old config.py rendering constants.
 */

// Team colors
export const CT_COLOR = 0x5B9BD5;   // Blue
export const T_COLOR = 0xDBB330;    // Red-orange
export const DEAD_COLOR = 0x888888; // Grey

export const CT_BORDER = 0x2A5FA8;
export const T_BORDER = 0x876f1e;

// Opacity
export const ALIVE_ALPHA = 1.0;
export const DEAD_ALPHA = 0.30;

// Player dot sizing
export const PLAYER_RADIUS = 7;     // pixels on the radar
export const PLAYER_EDGE_WIDTH = 1.5;

// Facing direction line
export const FACING_LINE_LENGTH = 6; // pixels

// Name label
export const NAME_FONT_SIZE = 9;

// Tick rate
export const TICK_RATE = 64;

// Grenade effect constants (from effects.py)
export const TRACE_LINGER_TICKS = 128;  // 2 seconds
export const SMOKE_WORLD_RADIUS = 144;
export const SMOKE_BLOOM_TICKS = 38;
export const SMOKE_FADE_TICKS = 38;

// HE-in-smoke dispersal: smoke opens when HE detonates inside it
export const SMOKE_OPEN_DURATION_TICKS = 160;  // ~2.5 sec fully open
export const SMOKE_OPEN_FADE_IN_TICKS = 12;    // ticks for smoke to disperse
export const SMOKE_REFORM_TICKS = 40;           // ticks for smoke to reform after
export const INFERNO_WORLD_RADIUS = 115;
export const HE_EXPAND_TICKS = 8;
export const HE_FADE_TICKS = 24;
export const HE_WORLD_RADIUS = 105;  // ~actual CS2 lethal radius
export const HE_FRAGMENT_COUNT = 8;
export const FLASH_EXPAND_TICKS = 6;
export const FLASH_HOLD_TICKS = 32;
export const FLASH_FADE_TICKS = 26;
export const FLASH_WORLD_RADIUS = 80;  // visual indicator only
export const FLASH_RAY_COUNT = 8;

// Decoy
export const DECOY_WORLD_RADIUS = 40;  // small pulsing indicator
export const DECOY_PULSE_PERIOD = 20;  // ticks between "shots"
export const DECOY_LINGER_TICKS = 64;  // fade after land

// Kill feed
export const KILLFEED_VISIBLE_COUNT = 5;

// Fire (inferno) color palettes per side
export const MOLOTOV_COLORS = [0xFF6600, 0xFF8800, 0xFFAA00, 0xFFCC00, 0xDD4400]; // warm orange/amber
export const INCENDIARY_COLORS = [0xDD2222, 0xFF3333, 0xCC0000, 0xFF5555, 0xBB1111]; // crimson/red
export const MOLOTOV_CORE_COLOR = 0xFFDD44;
export const INCENDIARY_CORE_COLOR = 0xFF8888;
export const MOLOTOV_RING_COLOR = 0xFF6600;
export const INCENDIARY_RING_COLOR = 0xCC2222;

