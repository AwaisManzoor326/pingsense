import os
import time

import httpx
from sqlmodel import Session, select

from main import Check, Incident, Monitor, engine

API_KEY = os.environ["GROQ_API_KEY"]
MODEL = "openai/gpt-oss-120b"


def ask_ai(prompt):
    response = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}"},
        json={"model": MODEL, "messages": [{"role": "user", "content": prompt}]},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def build_prompt(session, incident):
    monitor = session.get(Monitor, incident.monitor_id)
    checks = session.exec(
        select(Check).where(Check.monitor_id == incident.monitor_id)
        .order_by(Check.id.desc()).limit(5)
    ).all()
    lines = "\n".join(
        f"status={c.status_code} time_ms={c.response_ms} error={c.error}"
        for c in checks
    )
    return (
        f"A website monitor reported an incident for {monitor.url}.\n"
        f"Recent checks, newest first:\n{lines}\n"
        "In under 120 words give: what happened, likely cause (say it is a guess), "
        "and 3 things to check first. Use only this data."
    )


def run_once():
    with Session(engine) as session:
        ids = [i.id for i in session.exec(
            select(Incident).where(Incident.ai_report == None))]
    for incident_id in ids:
        with Session(engine) as session:
            incident = session.get(Incident, incident_id)
            if not incident:
                continue
            report = ask_ai(build_prompt(session, incident))
        with Session(engine) as session:
            incident = session.get(Incident, incident_id)
            if incident:  # it may have been deleted meanwhile
                incident.ai_report = report
                session.add(incident)
                session.commit()
                print("Report saved for incident", incident_id)


if __name__ == "__main__":
    while True:
        try:
            run_once()
        except Exception as exc:
            print("AI report failed:", exc)
        time.sleep(30)