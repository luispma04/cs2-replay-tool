/**
 * Electron preload script — exposes safe IPC APIs to the renderer.
 */

const { contextBridge, ipcRenderer, webUtils } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
  openFileDialog:  () => ipcRenderer.invoke('dialog:openFile'),
  // Resolves a renderer File object to its real filesystem path.
  // Required for drag-and-drop with contextIsolation: true (Electron 32+).
  getPathForFile: (file) => webUtils.getPathForFile(file),
});
