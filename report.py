"""Local cohort report. The demonstration generates all events in memory."""

from collections import defaultdict
from datetime import date, timedelta
from random import Random

from anomalies import detect_anomalies
from retention_contract import OBSERVED_RETENTION_DAYS


def aggregate(events, complete_days):
    """Registration and active events are (day, anonymous key, event type)."""
    registered = {}
    active = defaultdict(set)
    for day, user, event in events:
        if day not in complete_days:
            continue
        if event == "join":
            registered[user] = min(day, registered.get(user, day))
        elif event != "visit":
            raise ValueError(f"Unknown event {event}")
        active[day].add(user)
    cohorts = defaultdict(set)
    for user, day in registered.items():
        cohorts[day].add(user)
    result = []
    for day in sorted(complete_days):
        members = cohorts[day]
        row = {"date": day.isoformat(), "dau": len(active[day]), "new_users": len(members)}
        for n in OBSERVED_RETENTION_DAYS:
            target = day + timedelta(days=n)
            observed = members and target in complete_days
            row[f"d{n}"] = len(members & active[target]) / len(members) if observed else None
        result.append(row)
    return result


def signals(rows):
    if not rows:
        return []
    series = [{"metric_id": key, "name": label, "version": "1",
               "rows": [{"date": r["date"], "value": r[key]} for r in rows]}
              for key, label in (("dau", "日活跃人数"), ("new_users", "新增人数"))]
    return detect_anomalies({"series": series}, requested_start=rows[0]["date"],
                            requested_end=rows[-1]["date"])


def demo():
    rng = Random(42)
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(21)]
    events = []
    for i, day in enumerate(days):
        for j in range(35 if i == 16 else rng.randint(90, 110)):
            key = (i, j)
            events.append((day, key, "join"))
            for age, future in enumerate(days[i+1:], 1):
                if rng.random() < 0.55 / age**0.65:
                    events.append((future, key, "visit"))
    return aggregate(events, set(days))


if __name__ == "__main__":
    rows = demo()
    print("Date         Active   New       D1       D3       D7")
    for row in rows:
        rates = [row[f"d{n}"] for n in OBSERVED_RETENTION_DAYS]
        print(f"{row['date']}   {row['dau']:4}   {row['new_users']:3}  " +
              " ".join(f"{v:8.1%}" if v is not None else "       —" for v in rates))
    for signal in signals(rows):
        print(signal["message_cn"])
