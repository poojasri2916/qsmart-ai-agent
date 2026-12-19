import json
import os

DATA_FILE = "queue_data.json"


def _load_data():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def check_queue_status() -> str:
    """Check the current live queue status, waiting count, crowd-gating level, and average wait time."""
    data = _load_data()
    capacity_pct = int((data["current_waiting_count"] / data["hall_capacity"]) * 100)
    crowd_alert = (
        "CROWD-GATING ACTIVE (>=80% full). Advise new visitors to wait remotely."
        if capacity_pct >= 80
        else "Normal crowd level. Visitors may arrive."
    )
    est_wait = data["current_waiting_count"] * data["avg_wait_per_person_mins"]
    return json.dumps({
        "now_serving": data["now_serving"],
        "waiting_count": data["current_waiting_count"],
        "hall_capacity_percent": f"{capacity_pct}%",
        "estimated_wait_for_new_token_mins": est_wait,
        "crowd_status": crowd_alert
    }, indent=2)


def book_token(name: str, service: str = "General") -> str:
    """Book a new queue token for a visitor. Provide visitor's name and optional service type."""
    data = _load_data()
    tokens = data["tokens"]
    if tokens:
        last_num = int(tokens[-1]["token_id"][1:])
        new_id = f"A{last_num + 1:02d}"
    else:
        new_id = "A09"

    eta = (len(tokens) + 1) * data["avg_wait_per_person_mins"]
    new_token = {
        "token_id": new_id,
        "name": name,
        "service": service,
        "status": "waiting",
        "eta_mins": eta
    }
    tokens.append(new_token)
    data["current_waiting_count"] += 1
    _save_data(data)

    return json.dumps({
        "message": f"Token {new_id} booked successfully for {name}.",
        "token": new_token,
        "alert_channel": "WhatsApp (no SMS)"
    }, indent=2)


def reschedule_token(token_id: str, delay_mins: int) -> str:
    """Reschedule an existing token by delaying it by 10 to 60 minutes."""
    if delay_mins < 10 or delay_mins > 60:
        return json.dumps({"error": "Delay must be between 10 and 60 minutes."})

    data = _load_data()
    for t in data["tokens"]:
        if t["token_id"].upper() == token_id.upper():
            t["eta_mins"] += delay_mins
            _save_data(data)
            return json.dumps({
                "message": f"Token {t['token_id']} rescheduled by +{delay_mins} minutes.",
                "updated_token": t
            }, indent=2)

    return json.dumps({"error": f"Token {token_id} not found."})