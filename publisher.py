import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


QUEUE_PATH = Path("queue/ready.jsonl")
PUBLISHED_PATH = Path("state/published.jsonl")


def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        print(f"Missing required environment variable: {name}", file=sys.stderr)
        sys.exit(1)
    return value


def load_published_ids() -> set[str]:
    if not PUBLISHED_PATH.exists():
        return set()

    result = set()
    with PUBLISHED_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                result.add(json.loads(line)["id"])
    return result


def load_next_item():
    if not QUEUE_PATH.exists():
        print(f"Queue file not found: {QUEUE_PATH}")
        return None

    published_ids = load_published_ids()

    with QUEUE_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            item = json.loads(line)
            status = item.get("telegram_status", item.get("status"))
            if status == "ready" and item.get("id") not in published_ids:
                return item

    print("No unpublished ready items found")
    return None


def normalize_topic(topic: str) -> str:
    normalized = re.sub(r"[^0-9A-Za-zА-Яа-яЁё_]+", "_", topic.strip())
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    return normalized


def format_post(item: dict) -> str:
    topics = " ".join(
        f"#{html.escape(normalized)}"
        for topic in item.get("topics", [])
        if (normalized := normalize_topic(str(topic)))
    )

    insight_blocks = []
    for insight in item.get("insights", []):
        title = html.escape(str(insight.get("title", "")).strip())
        explanation = html.escape(str(insight.get("explanation", "")).strip())
        practical = str(insight.get("practical_implication", "")).strip()
        practical = re.sub(r"^(?:(?:практический вывод|инженерный вывод|на практике)\s*:\s*)+",
                           "", practical, flags=re.IGNORECASE)

        parts = []
        if title:
            parts.append(f"<b>{title}</b>")
        if explanation:
            parts.append(explanation)
        if practical:
            parts.append(html.escape(practical[:1].upper() + practical[1:]))
        if parts:
            insight_blocks.append("\n".join(parts))

    insights = "\n\n".join(insight_blocks)
    scores = item.get("scores", {})
    title = html.escape(str(item.get("headline_ru") or item["title"]))
    url = html.escape(str(item.get("url", "")).strip(), quote=True)
    title_section = f'<a href="{url}"><b>{title}</b></a>' if url else f"<b>{title}</b>"

    sections = [
        title_section,
        html.escape(str(item.get("summary", "")).strip()),
        insights,
        (
            "<b>Оценка</b>\n"
            f"Новизна {scores.get('novelty', '-')}/5\n"
            f"Техническая глубина {scores.get('technical_depth', '-')}/5\n"
            f"Практическая ценность {scores.get('practical_value', '-')}/5"
        ),
        topics,
        "@agenticdigest",
    ]

    return "\n\n".join(section for section in sections if section)


def send_message(text: str) -> int:
    token = require_env("TELEGRAM_BOT_TOKEN")
    chat_id = require_env("TELEGRAM_CHAT_ID")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode("utf-8")

    request = urllib.request.Request(url, data=payload, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError(result)

    return result["result"]["message_id"]


def save_publication(item_id: str, message_id: int):
    PUBLISHED_PATH.parent.mkdir(parents=True, exist_ok=True)
    with PUBLISHED_PATH.open("a", encoding="utf-8") as file:
        file.write(json.dumps({
            "id": item_id,
            "telegram_message_id": message_id,
            "published_at": datetime.now(timezone.utc).isoformat(),
        }, ensure_ascii=False) + "\n")


def main():
    item = load_next_item()
    if not item:
        return

    message_id = send_message(format_post(item))
    save_publication(item["id"], message_id)
    print(f"Published {item['id']} as Telegram message {message_id}")


if __name__ == "__main__":
    main()
