# PingSense

A website uptime monitor with AI incident reports.

## Features
- Add or delete websites from a dashboard
- Monitor for a set time (30 minutes to 7 days) or until deleted
- Checks every 60 seconds and shows status, response time and recent history
- Opens an incident after 3 failed checks in a row, and resolves it on recovery
- Writes a short AI report (a likely cause, not a confirmed one) for each incident

## Tech stack
React, TypeScript, Vite, FastAPI, SQLModel, PostgreSQL, Redis, Groq API,
Docker Compose, nginx, pytest, GitHub Actions

## Architecture
    Dashboard -> API -> PostgreSQL
    Scheduler -> Redis queue -> Workers -> PostgreSQL
    AI reporter -> PostgreSQL + Groq API

- The scheduler queues a check for each website every minute
- Two or more workers take jobs from the queue: `docker compose up -d --scale worker=3`
- A website has only one pending job at a time
- AI reports run separately, so monitoring does not wait for AI

Without Docker, one worker checks websites directly and SQLite is used.

## Run with Docker
1. Optional, for AI reports: create a `.env` file containing `GROQ_API_KEY=your_key`
   (create a key at https://console.groq.com).
2. Run `docker compose up --build`
3. Open http://localhost:8080

To monitor something running on your own computer, use `host.docker.internal`
instead of `localhost`.

## Run without Docker
Requires Python 3.10+ and Node.js LTS.

Run `python start.py`, then open http://localhost:5173.
API docs: http://127.0.0.1:8000/docs

## Tests
    pip install -r requirements.txt pytest
    python -m pytest -q

GitHub Actions runs the tests, builds the frontend and smoke tests the Docker setup on every push.

## Limitations
- Runs on a single host; the scheduler, Redis and database are single points of failure
- No login and no protection against checking internal addresses (SSRF),
  so do not deploy it publicly yet

## Planned
SSRF protection, email alerts, cloud deployment