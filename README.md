# Agentic Digest

Pipeline for collecting, enriching and publishing AI agent engineering materials.

## Architecture

```text
Research output
      |
      v
incoming/raw.jsonl
      |
      v
promote workflow + promote.py
      |
      +----------------+
      |                |
      v                v
data/articles.jsonl  queue/ready.jsonl
                         |
                         v
               publish workflow + publisher.py
                         |
                         v
                    Telegram
```

## Data lifecycle

- `incoming/raw.jsonl` — new unprocessed materials.
- `data/articles.jsonl` — accumulated knowledge base.
- `queue/ready.jsonl` — approved materials waiting for publication.
- `state/published.jsonl` — Telegram publication history.

## Card format

Each material contains:

- metadata: title, URL, source, author
- topics and tier
- summary
- structured insights
- scoring

Schema: `schemas/article.schema.json`.

## Research intake and preview

The private research workflow delivers complete English-titled, Russian-language
cards to `incoming/cards/<id>.json`. The publisher validates and imports these
before each publication slot. An arXiv identifier or canonical source URL
identifies the material across research runs. Eligible cards score at least
10 across novelty, technical depth and practical value.

Preview a directory of cards with `python cards.py --incoming DIR --preview OUT`.
The command writes Telegram HTML and intake counts to OUT. It does not modify
the archive, queue or publication state or contact Telegram.

Each send is reserved in `state/attempts.jsonl` on main before calling Telegram.
If a reservation has no matching publication receipt, check the channel before
retrying. Record the observed message ID in `state/published.jsonl` if delivered,
or remove the reservation only after confirming the post was never delivered.
