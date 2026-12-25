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


def run_once():
    with Session(engine) as session:
        targets = [
            (m.id, m.name, m.url)
            for m in session.exec(select(Monitor)).all()
            if not expired(session.get(MonitorLimit, m.id))
        ]
    for monitor_id, name, url in targets:
        check = check_url(monitor_id, url)
        with Session(engine) as session:
            if not session.get(Monitor, monitor_id):
                continue  # deleted while we were checking
            print(name, check.status_code, check.error or "OK")
            session.add(check)
            session.commit()
            update_incident(session, monitor_id)
            session.commit()


if __name__ == "__main__":
    SQLModel.metadata.create_all(engine)
    while True:
        try:
            run_once()
        except Exception as exc:
            print("Check round failed:", exc)
        time.sleep(60)