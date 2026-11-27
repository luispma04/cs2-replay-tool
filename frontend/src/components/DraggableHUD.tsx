/**
 * DraggableHUD — PlayerHUD wrapper that is in-flow by default (sits in the
 * flex row flanking the radar) and switches to position:absolute as soon as
 * the user drags it.  A placeholder div keeps the flex layout intact while
 * floating.  Double-clicking the header resets back to in-flow.
 *
 * Positions (when free) are persisted to localStorage.
 */

import { useRef, useState, useEffect, useCallback } from 'react';
import PlayerHUD from './PlayerHUD';

const HUD_WIDTH = 175;
const STORAGE_KEY = (side: string) => `hud-free-pos-${side}`;

interface StoredState { x: number; y: number }

function loadStored(side: string): StoredState | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY(side));
    if (raw) return JSON.parse(raw);
  } catch {}
  return null;
}

interface Props {
  side: 'ct' | 't';
  /** The radar-area element — used for absolute-position bounds. */
  containerRef: React.RefObject<HTMLDivElement | null>;
}

export default function DraggableHUD({ side, containerRef }: Props) {
  const hudRef = useRef<HTMLDivElement>(null);

  // free = has been dragged off its default in-flow position
  const stored = loadStored(side);
  const [free, setFree] = useState(stored !== null);
  const [pos, setPos] = useState<StoredState>(stored ?? { x: 0, y: 0 });

  // Drag tracking via refs (no re-renders during drag)
  const dragging = useRef(false);
  const startMouse = useRef({ x: 0, y: 0 });
  const startPos = useRef({ x: 0, y: 0 });

  const onMouseDown = useCallback(
    (e: React.MouseEvent) => {
      const target = e.target as HTMLElement;
      if (!target.closest('.phud-header')) return;
      e.preventDefault();
      dragging.current = true;
      startMouse.current = { x: e.clientX, y: e.clientY };

      if (!free) {
        // First drag ever: compute in-flow position relative to container
        const hud = hudRef.current;
        const container = containerRef.current;
        if (hud && container) {
          const hr = hud.getBoundingClientRect();
          const cr = container.getBoundingClientRect();
          const initPos = { x: hr.left - cr.left, y: hr.top - cr.top };
          startPos.current = initPos;
          setPos(initPos);
          setFree(true);
        }
      } else {
        startPos.current = { ...pos };
      }
    },
    [free, pos, containerRef],
  );

  // Double-click header → reset to in-flow
  const onDoubleClick = useCallback(
    (e: React.MouseEvent) => {
      if (!(e.target as HTMLElement).closest('.phud-header')) return;
      setFree(false);
      setPos({ x: 0, y: 0 });
      localStorage.removeItem(STORAGE_KEY(side));
    },
    [side],
  );

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!dragging.current) return;
      const container = containerRef.current;
      const hud = hudRef.current;
      if (!container || !hud) return;

      const bounds = container.getBoundingClientRect();
      const hudH = hud.getBoundingClientRect().height;
      const dx = e.clientX - startMouse.current.x;
      const dy = e.clientY - startMouse.current.y;

      const newX = Math.max(0, Math.min(bounds.width - HUD_WIDTH, startPos.current.x + dx));
      const newY = Math.max(0, Math.min(bounds.height - hudH, startPos.current.y + dy));
      setPos({ x: newX, y: newY });
    };

    const onUp = () => {
      if (!dragging.current) return;
      dragging.current = false;
      setPos((p) => {
        localStorage.setItem(STORAGE_KEY(side), JSON.stringify(p));
        return p;
      });
    };

    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
  }, [side, containerRef]);

  return (
    <>
      {/* Placeholder keeps space in the flex row while HUD is floating */}
      {free && <div className="phud-placeholder" />}

      <div
        ref={hudRef}
        className={`phud-draggable phud-draggable--${side}${free ? ' phud-draggable--free' : ''}`}
        style={free ? { transform: `translate(${pos.x}px, ${pos.y}px)` } : undefined}
        onMouseDown={onMouseDown}
        onDoubleClick={onDoubleClick}
      >
        <PlayerHUD side={side} />
      </div>
    </>
  );
}
