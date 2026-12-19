"""A short-lived worker invoked every five minutes during the pilot hour."""
import argparse
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import Column, Integer, JSON, String, Table, select
from sqlalchemy.exc import IntegrityError
from . import main, mailer
from .sources import collect

IST = ZoneInfo("Asia/Kolkata")
days = Table("pilot_days", main.metadata,
             Column("day", String(10), primary_key=True),
             Column("tick", Integer, nullable=False),
             Column("attempts", JSON, nullable=False),
             Column("run_id", Integer),
             Column("delivery", String(30), nullable=False),
             Column("sends", Integer, nullable=False))


def retryable(offer):
    return offer["error"] in {"Connection failed", "Timeout", "HTTP 408",
                              "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504"}


def claim(day, slot):
    # The OS also rejects overlapping workers. This guard survives repeated triggers.
    try:
        with main.engine.begin() as db:
            db.execute(days.insert().values(day=day, tick=-1, attempts=[], sends=0,
                                            delivery="pending"))
    except IntegrityError:
        pass
    with main.engine.begin() as db:
        changed = db.execute(days.update().where(days.c.day == day, days.c.tick < slot)
                             .values(tick=slot))
        if changed.rowcount:
            return db.execute(select(days).where(days.c.day == day)).mappings().one()


def tick(start, now=None):
    now = now or datetime.now(IST)
    if not (start <= now.date() < start + timedelta(days=14) and now.hour == 8):
        return "outside schedule"
    day = now.date().isoformat()
    slot = now.minute // 5
    record = claim(day, slot)
    if not record:
        return "already checked"
    owned = days.update().where(days.c.day == day, days.c.tick == slot)
    run_id = record["run_id"]
    if not run_id:
        attempts = record["attempts"]
        latest = {o["url"]: o for batch in attempts for o in batch}
        pending = {url for url, o in latest.items() if retryable(o)}
        if now.minute < 45 and len(attempts) < 3 and (not attempts or pending):
            batch = collect(pending if attempts else None)
            attempts.append(batch)
            latest.update({o["url"]: o for o in batch})
            with main.engine.begin() as db:
                if not db.execute(owned.values(attempts=attempts)).rowcount:
                    return "superseded"
            if len(attempts) < 3 and any(map(retryable, batch)):
                return "retry scheduled"
        if not latest:
            # A late wake-up must never present yesterday's values as current.
            from .sources import STORES, MODELS, listing_url
            for i, store in enumerate(STORES):
                for model in MODELS:
                    url = listing_url(i, model)
                    latest[url] = dict(url=url, store=store, model=model[0], stock="Unknown",
                                       checked=now.isoformat(), error="Missed window", price=None)
        with main.engine.begin() as db:
            if not db.execute(owned.values(delivery="pending")).rowcount:
                return "superseded"
            run_id = main.save(list(latest.values()), "Daily pilot", db)["id"]
            db.execute(owned.values(run_id=run_id))
    if record["delivery"] in ("accepted", "uncertain", "sending", "rejected") or record["sends"] >= 3:
        return record["delivery"]
    config = mailer.settings(main.root.parent / ".env")
    if not config:
        with main.engine.begin() as db:
            db.execute(owned.values(delivery="email disabled"))
        return "email disabled"
    run = main.read(main.runs.c.snapshot, run_id)
    mail = mailer.message(config, day, run, main.read(main.runs.c.xlsx, run_id))
    with main.engine.begin() as db:
        if not db.execute(owned.values(delivery="sending", sends=record["sends"] + 1)).rowcount:
            return "superseded"
    result = mailer.deliver(config, mail)
    with main.engine.begin() as db:
        db.execute(days.update().where(days.c.day == day).values(delivery=result))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    main.metadata.create_all(main.engine)
    if args.status:
        print("Email configured" if mailer.settings(main.root.parent / ".env") else "Email disabled")
        with main.engine.connect() as db:
            for row in db.execute(select(days).order_by(days.c.day)).mappings():
                print(row["day"], "run", row["run_id"], "batches", len(row["attempts"]),
                      "email", row["delivery"], "attempts", row["sends"])
    elif args.start:
        print(tick(args.start))
    else:
        parser.error("Specify --start YYYY-MM-DD or --status")
