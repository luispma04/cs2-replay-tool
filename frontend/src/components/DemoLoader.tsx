/**
 * DemoLoader — UI for loading .dem files via drag-and-drop or click.
 * Empty state: large drop zone with "+" icon (click or drag).
 * Loaded state: chip list + smaller drop zone to add more.
 */

import { useState, useCallback } from 'react';
import { useAppStore } from '../stores/useAppStore';

declare global {
  interface Window {
    electronAPI?: {
      openFileDialog: () => Promise<string | null>;
      getPathForFile: (file: File) => string;
    };
  }
}

function isDemFile(name: string) {
  return name.toLowerCase().endsWith('.dem');
}

export default function DemoLoader() {
  const { demos, loadDemo, clearDemos, loading, error, mapName } = useAppStore();
  const [dragOver, setDragOver] = useState(false);
  const [dropError, setDropError] = useState<string | null>(null);

  const hasDemos = demos.length > 0;

  // ── Open file dialog on click ──────────────────────────────────────────────
  const handleClick = async () => {
    if (loading || !window.electronAPI) return;
    const filePath = await window.electronAPI.openFileDialog();
    if (filePath) {
      setDropError(null);
      await loadDemo(filePath);
    }
  };

  // ── Drop handlers ──────────────────────────────────────────────────────────
  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(false);
  }, []);

  const handleDrop = useCallback(async (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(false);
    setDropError(null);

    const files = Array.from(e.dataTransfer.files);
    if (files.length === 0) return;

    const invalid = files.filter(f => !isDemFile(f.name));
    if (invalid.length > 0) {
      setDropError(`Not a .dem file: ${invalid.map(f => f.name).join(', ')}`);
      return;
    }

    for (const file of files) {
      const filePath = window.electronAPI?.getPathForFile(file);
      if (!filePath) {
        setDropError('Could not resolve file path.');
        return;
      }
      await loadDemo(filePath);
    }
  }, [loadDemo]);

  const dropZoneProps = {
    onDragOver:  handleDragOver,
    onDragEnter: handleDragOver,
    onDragLeave: handleDragLeave,
    onDrop:      handleDrop,
  };

  const displayError = dropError || error;

  // ── Empty state: big drop zone ─────────────────────────────────────────────
  if (!hasDemos) {
    return (
      <div className="demo-dropzone-root">
        <div
          className={`demo-dropzone-large${dragOver ? ' demo-dropzone-large--hover' : ''}`}
          onClick={handleClick}
          {...dropZoneProps}
        >
          {loading ? (
            <span className="demo-dropzone-large__label">Parsing…</span>
          ) : (
            <>
              <span className="demo-dropzone-large__plus">+</span>
              <span className="demo-dropzone-large__label">Drop or click to open .dem file</span>
            </>
          )}
        </div>
        {displayError && <div className="error-msg demo-dropzone-error">{displayError}</div>}
      </div>
    );
  }

  // ── Loaded state: chips + compact drop zone ────────────────────────────────
  return (
    <div className="demo-loader">
      <div className="loaded-demos">
        <div className="loaded-demos-header">
          <span className="loaded-demos-label">
            {demos.length} demo{demos.length > 1 ? 's' : ''} — {mapName}
          </span>
          <button className="clear-demos-btn" onClick={clearDemos} title="Remove all demos">
            ✕
          </button>
        </div>
        <div className="demo-chips">
          {demos.map((d, i) => (
            <span key={i} className="demo-chip" title={`${d.rounds.length} rounds`}>
              Demo {i + 1}
              <span className="demo-chip-info">({d.rounds.length}r)</span>
            </span>
          ))}
        </div>
      </div>

      {/* Compact drop-to-add strip */}
      <div
        className={`demo-dropzone-small${dragOver ? ' demo-dropzone-small--hover' : ''}`}
        onClick={handleClick}
        {...dropZoneProps}
      >
        {loading ? (
          <span>Parsing…</span>
        ) : (
          <>
            <span className="demo-dropzone-small__plus">+</span>
            <span>Drop or click to add .dem</span>
          </>
        )}
      </div>

      {displayError && <div className="error-msg">{displayError}</div>}
    </div>
  );
}
