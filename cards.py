"""Validate, preview and import completed research cards."""
import argparse
import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from promote import ARTICLES_PATH, MIN_SCORE, QUEUE_PATH, score_total
from publisher import format_post

SCORES = ("novelty", "technical_depth", "practical_value")


def canonical_url(url):
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in {"https", "http"} or not parts.hostname or parts.username or parts.password:
        raise ValueError("Expected an HTTP(S) source URL")
    host = parts.hostname.lower()
    if host in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
        match = re.fullmatch(r"/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?/?", parts.path)
        if match:
            return "https://arxiv.org/abs/" + match[1]
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid"})
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))


def card_id(url):
    canonical = canonical_url(url)
    if re.fullmatch(r"https://arxiv\.org/abs/\d{4}\.\d{4,5}", canonical):
        return "arxiv-" + canonical.rsplit("/", 1)[1].replace(".", "-")
    return "article-" + hashlib.sha256(canonical.encode()).hexdigest()[:24]


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def validate(card):
    if card.get("id") != card_id(card["url"]):
        raise ValueError("Source URL and card id disagree")
    for key in ("title", "summary", "source", "tier"):
        if not nonempty(card.get(key)):
            raise ValueError(f"Missing {key}")
    for key in ("topics", "insights"):
        if not isinstance(card.get(key), list) or not card[key]:
            raise ValueError(f"Empty {key}")
    if not all(nonempty(topic) for topic in card["topics"]):
        raise ValueError("Empty topic")
    for insight in card["insights"]:
        if not all(nonempty(insight.get(k)) for k in ("title", "explanation", "practical_implication")):
            raise ValueError("Incomplete insight")
    for key in SCORES:
        value = card["scores"].get(key)
        if type(value) is not int or not 1 <= value <= 5:
            raise ValueError(f"Invalid score: {key}")
    if "status" in card or "telegram_status" in card:
        raise ValueError("Only the publisher controls publication status")
    visible = html.unescape(re.sub(r"<[^>]+>", "", format_post(card)))
    if len(visible.encode("utf-16-le")) // 2 > 4096:
        raise ValueError("Post exceeds the Telegram message limit")


def read_rows(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_rows(path, rows):
    if rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), file=stream)


def intake(folder, preview=None):
    archive = read_rows(ARTICLES_PATH)
    known = {canonical_url(i["url"]): i for i in archive if i.get("url")}
    ids = {i["id"]: i for i in archive}
    additions, queued, posts = [], [], []
    for path in sorted(folder.glob("*.json")):
        card = json.loads(path.read_text())
        validate(card)
        if path.stem != card["id"]:
            raise ValueError(f"Unexpected filename {path.name}")
        previous = ids.get(card["id"])
        if previous and canonical_url(previous["url"]) != canonical_url(card["url"]):
            raise ValueError(f"Conflicting source for {path.name}")
        if canonical_url(card["url"]) in known:
            continue
        additions.append(card)
        known[canonical_url(card["url"])] = card
        ids[card["id"]] = card
        if score_total(card) >= MIN_SCORE:
            queued.append(dict(card, status="ready"))
            posts.append(format_post(card))
    if preview is None:
        append_rows(ARTICLES_PATH, additions)
        append_rows(QUEUE_PATH, queued)
    else:
        preview.mkdir(parents=True, exist_ok=True)
        for i, post in enumerate(posts, 1):
            (preview / f"post-{i}.html").write_text(post)
        summary = {"accepted": len(additions), "eligible": len(queued)}
        (preview / "intake.json").write_text(json.dumps(summary))
    return len(additions), len(queued)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--incoming", type=Path, default=Path("incoming/cards"))
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    print("Archived and eligible counts:", intake(args.incoming, args.preview))
