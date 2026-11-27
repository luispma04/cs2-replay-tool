"""
run_dev.py — Launch both the FastAPI backend and Vite frontend for development.

Run from project root:  python run_dev.py
"""

import subprocess
import sys
import os
import signal
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV_PYTHON = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
FRONTEND_DIR = os.path.join(ROOT, "frontend")

processes = []


def start_backend():
    """Start the FastAPI backend server."""
    proc = subprocess.Popen(
        [VENV_PYTHON, "-m", "uvicorn", "backend.main:app",
         "--host", "127.0.0.1", "--port", "8000", "--reload"],
        cwd=ROOT,
    )
    processes.append(proc)
    print(f"[dev] Backend started (PID {proc.pid})")
    return proc


def start_frontend():
    """Start the Vite dev server."""
    proc = subprocess.Popen(
        ["npx", "vite"],
        cwd=FRONTEND_DIR,
        shell=True,
    )
    processes.append(proc)
    print(f"[dev] Frontend started (PID {proc.pid})")
    return proc


def cleanup(*args):
    print("\n[dev] Shutting down...")
    for p in processes:
        try:
            p.terminate()
            p.wait(timeout=5)
        except Exception:
            p.kill()
    sys.exit(0)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    print("[dev] Starting CS2 Replay Tool (dev mode)")
    print("[dev] Backend: http://127.0.0.1:8000")
    print("[dev] Frontend: http://localhost:5173")
    print("[dev] Press Ctrl+C to stop\n")

    start_backend()
    time.sleep(2)  # Give backend time to start
    start_frontend()

    # Wait for either process to exit
    try:
        while True:
            for p in processes:
                if p.poll() is not None:
                    print(f"[dev] Process {p.pid} exited with code {p.returncode}")
                    cleanup()
            time.sleep(1)
    except KeyboardInterrupt:
        cleanup()
