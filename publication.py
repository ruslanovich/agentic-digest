"""Durably reserve one Telegram delivery before the network request."""
import argparse
import json
from pathlib import Path

import publisher

ATTEMPTS = Path("state/attempts.jsonl")
RESERVATION = Path(".send-reservation.json")


def reserve():
    seen = publisher.load_published_ids()
    if ATTEMPTS.exists():
        seen.update(json.loads(line)["id"] for line in ATTEMPTS.read_text().splitlines() if line.strip())
    if not publisher.QUEUE_PATH.exists():
        return
    for line in publisher.QUEUE_PATH.read_text().splitlines():
        if not line.strip():
            continue
        card = json.loads(line)
        if card.get("telegram_status", card.get("status")) == "ready" and card["id"] not in seen:
            with ATTEMPTS.open("a", encoding="utf-8") as stream:
                print(json.dumps({"id": card["id"]}), file=stream)
            RESERVATION.write_text(json.dumps(card))
            return


def send_reserved():
    if RESERVATION.exists():
        card = json.loads(RESERVATION.read_text())
        message_id = publisher.send_message(publisher.format_post(card))
        publisher.save_publication(card["id"], message_id)
        print(f"Published {card['id']} as Telegram message {message_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["reserve", "send"])
    args = parser.parse_args()
    (reserve if args.operation == "reserve" else send_reserved)()
