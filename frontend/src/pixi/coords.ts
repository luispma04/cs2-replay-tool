/**
 * Coordinate conversion: CS2 world coords → radar pixel coords.
 * Mirrors backend/utils/coordinate_transform.py
 */

import type { MapMeta } from '../types/demo';

export function worldToRadar(
  x: number,
  y: number,
  meta: MapMeta,
): [number, number] {
  const px = (x - meta.pos_x) / meta.scale;
  const py = (meta.pos_y - y) / meta.scale;
  return [px, py];
}
