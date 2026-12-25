# PingSense

A website uptime monitor with AI incident reports.

## Features
- Add URLs and see their status and response time on a dashboard
- Checks every 60 seconds
- Opens an incident after 3 failed checks in a row, and resolves it on recovery
- Writes a short AI report (a likely cause, not a confirmed one) for each incident

## Tech stack
React, TypeScript, Vite, FastAPI, SQLModel, SQLite, Groq API

## How it works
`start.py` runs four processes: API (`main.py`), checker (`worker.py`),
AI reporter (`ai.py`) and the dashboard (`frontend/`). They share one SQLite database.

## Run it
Requirements: Python 3.10+ and Node.js LTS.

1. Clone the repository and open its folder.
2. Optional, for AI reports: copy `.env.example` to `.env` and add your
   `GROQ_API_KEY` (get a key at https://console.groq.com). Keep `.env` private.
3. Run `python start.py` (on Windows you can use `py start.py`).
4. Open http://localhost:5173. API docs are at http://127.0.0.1:8000/docs.

The first run installs the dependencies and takes a few minutes. Stop with Ctrl+C.

## Tests

Install the development dependencies with `python -m pip install -r requirements-dev.txt`,
then run `python -m pytest`.

## Limitations
- Runs on one machine with one checker
- No login and no protection against checking internal addresses (SSRF),
  so do not deploy it publicly yet

## Planned
Docker, a job queue with multiple workers, email alerts, CI/CD, AWS