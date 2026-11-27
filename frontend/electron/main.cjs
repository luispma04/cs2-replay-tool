/**
 * Electron main process.
 * Launches the FastAPI backend as a child process and opens the Vite frontend.
 */

const { app, BrowserWindow, dialog, ipcMain } = require('electron');
const { spawn } = require('child_process');
const path = require('path');
const http = require('http');

let mainWindow = null;
let backendProcess = null;

const isDev = !app.isPackaged;
const BACKEND_PORT = 8000;
const FRONTEND_URL = isDev
  ? 'http://localhost:5173'
  : `file://${path.join(__dirname, 'dist', 'index.html')}`;

function waitForBackend(retries = 30) {
  return new Promise((resolve, reject) => {
    const attempt = () => {
      http.get(`http://127.0.0.1:${BACKEND_PORT}/api/health`, (res) => {
        if (res.statusCode === 200) resolve();
        else if (--retries > 0) setTimeout(attempt, 500);
        else reject(new Error('Backend did not start'));
      }).on('error', () => {
        if (--retries > 0) setTimeout(attempt, 500);
        else reject(new Error('Backend did not start'));
      });
    };
    attempt();
  });
}

function startBackend() {
  const projectRoot = isDev
    ? path.resolve(__dirname, '..', '..')
    : path.resolve(process.resourcesPath, 'backend');

  const pythonExe = isDev
    ? path.join(projectRoot, '.venv', 'Scripts', 'python.exe')
    : path.join(process.resourcesPath, 'python', 'python.exe');

  backendProcess = spawn(pythonExe, [
    '-m', 'uvicorn', 'backend.main:app',
    '--host', '127.0.0.1',
    '--port', String(BACKEND_PORT),
  ], {
    cwd: projectRoot,
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  backendProcess.stdout.on('data', (data) => {
    console.log(`[backend] ${data}`);
  });

  backendProcess.stderr.on('data', (data) => {
    console.error(`[backend] ${data}`);
  });

  backendProcess.on('close', (code) => {
    console.log(`Backend exited with code ${code}`);
  });
}

async function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1000,
    minHeight: 700,
    title: 'CS2 Replay Tool',
    backgroundColor: '#0d1117',
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  });

  mainWindow.loadURL(FRONTEND_URL);

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

// IPC: open file dialog
ipcMain.handle('dialog:openFile', async () => {
  const result = await dialog.showOpenDialog(mainWindow, {
    properties: ['openFile'],
    filters: [{ name: 'CS2 Demo', extensions: ['dem'] }],
  });
  return result.canceled ? null : result.filePaths[0];
});

app.whenReady().then(async () => {
  startBackend();
  try {
    await waitForBackend();
  } catch (e) {
    console.error('Failed to start backend:', e);
  }
  createWindow();
});

app.on('window-all-closed', () => {
  if (backendProcess) {
    backendProcess.kill();
  }
  app.quit();
});

app.on('before-quit', () => {
  if (backendProcess) {
    backendProcess.kill();
  }
});
