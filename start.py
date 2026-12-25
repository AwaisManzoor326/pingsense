"""Run the whole PingSense app with one command: python start.py"""

import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
BIN = "Scripts/python.exe" if os.name == "nt" else "bin/python"
PYTHON = ROOT / "venv" / BIN


def load_env():
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.startswith("#"):
            os.environ[key.strip()] = value.strip()


def setup(npm):
    if not PYTHON.exists():
        subprocess.run([sys.executable, "-m", "venv", "venv"], cwd=ROOT, check=True)
    subprocess.run([str(PYTHON), "-m", "pip", "install", "-q", "-r",
                    "requirements.txt"], cwd=ROOT, check=True)
    if not (FRONTEND / "node_modules").exists():
        subprocess.run([npm, "install"], cwd=FRONTEND, check=True)
    # Create the tables once, before the processes start
    subprocess.run([str(PYTHON), "-c",
                    "import main; main.SQLModel.metadata.create_all(main.engine)"],
                   cwd=ROOT, check=True)


def main():
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Node.js not found. Install it from https://nodejs.org")
    load_env()
    setup(npm)

    python = [str(PYTHON), "-u"]
    commands = [
        (python + ["-m", "uvicorn", "main:app", "--port", "8000"], ROOT),
        (python + ["worker.py"], ROOT),
        ([npm, "run", "dev"], FRONTEND),
    ]
    if os.environ.get("GROQ_API_KEY"):
        commands.append((python + ["ai.py"], ROOT))
    else:
        print("GROQ_API_KEY not set: AI reports are off.")

    processes = [subprocess.Popen(cmd, cwd=cwd) for cmd, cwd in commands]
    threading.Timer(5, webbrowser.open, ["http://localhost:5173"]).start()
    print("PingSense is starting. Press Ctrl+C to stop.")
    try:
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        print("A process stopped. Check the error above.")
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            process.terminate()


if __name__ == "__main__":
    main()