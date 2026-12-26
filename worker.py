import os
import sys
import time

import httpx
from sqlmodel import Session, SQLModel, select

from main import Check, Incident, Monitor, MonitorLimit, engine, now


def check_url(monitor_id, url):
    start = time.perf_counter()
    try:
        response = httpx.get(url, timeout=10, follow_redirects=True)
        ms = (time.perf_counter() - start) * 1000
        error = f"HTTP {response.status_code}" if response.status_code >= 400 else None
        return Check(monitor_id=monitor_id, status_code=response.status_code,
                     response_ms=ms, error=error)
    except httpx.HTTPError as exc:
        return Check(monitor_id=monitor_id, error=f"{type(exc).__name__}: {exc}")


def update_incident(session, monitor_id):
    recent = session.exec(
        select(Check).where(Check.monitor_id == monitor_id)
        .order_by(Check.id.desc()).limit(3)
    ).all()
    open_incident = session.exec(
        select(Incident).where(
            Incident.monitor_id == monitor_id, Incident.resolved_at == None
        )
    ).first()
    if recent[0].error is None:
        if open_incident:
            open_incident.resolved_at = now()
            session.add(open_incident)
    elif not open_incident and len(recent) == 3 and all(c.error for c in recent):
        session.add(Incident(monitor_id=monitor_id))
        print("New incident:", monitor_id)


def expired(limit):
    # Compare both as UTC without a zone
    return limit is not None and limit.until.replace(tzinfo=None) < now().replace(tzinfo=None)


def active_targets():
    with Session(engine) as session:
        return [
            (m.id, m.name, m.url)
            for m in session.exec(select(Monitor)).all()
            if not expired(session.get(MonitorLimit, m.id))
        ]


def check_one(monitor_id):
    with Session(engine) as session:
        monitor = session.get(Monitor, monitor_id)
        if not monitor:
            return
        name, url = monitor.name, monitor.url
    check = check_url(monitor_id, url)
    with Session(engine) as session:
        if not session.get(Monitor, monitor_id):
            return  # deleted while we were checking
        print(name, check.status_code, check.error or "OK", flush=True)
        session.add(check)
        session.commit()
        update_incident(session, monitor_id)
        session.commit()


def run_once():
    """Single process mode, without a queue."""
    for monitor_id, _, _ in active_targets():
        check_one(monitor_id)


def schedule_once(queue):
    for monitor_id, _, _ in active_targets():
        # Only one waiting or running job per monitor. The key expires,
        # so a job lost by a crashed worker is queued again later.
        if queue.set(f"pending:{monitor_id}", 1, nx=True, ex=120):
            queue.lpush("jobs", monitor_id)


def consume_once(queue):
    job = queue.brpop("jobs", timeout=5)
    if not job:
        return
    monitor_id = int(job[1])
    try:
        check_one(monitor_id)
    finally:
        queue.delete(f"pending:{monitor_id}")


def forever(step, pause=0):
    while True:
        try:
            step()
        except Exception as exc:
            print("Worker error:", exc, flush=True)
            time.sleep(5)
        time.sleep(pause)


if __name__ == "__main__":
    role = sys.argv[1] if len(sys.argv) > 1 else "standalone"
    if role == "standalone":
        SQLModel.metadata.create_all(engine)
        forever(run_once, pause=60)
    else:
        import redis

        queue = redis.from_url(os.environ["REDIS_URL"])
        if role == "scheduler":
            forever(lambda: schedule_once(queue), pause=60)
        else:
            forever(lambda: consume_once(queue))