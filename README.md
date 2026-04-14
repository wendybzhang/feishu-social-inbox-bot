# Feishu Social Inbox Bot

A lightweight local-first Feishu bot that turns private chat inputs into daily Markdown files.

It is designed for a workflow like this:

1. Send a link to a Feishu bot from your phone
2. Send one follow-up note
3. Optionally send an image or screenshot
4. Save everything into `raw/social/YYYY-MM-DD.md`
5. Process it later into your own wiki or knowledge base

## Why This Exists

Many personal knowledge systems break at the capture step.

This project focuses on a low-friction inbox:

- phone-first capture
- Feishu private chat as the entry point
- local Markdown storage
- later cleanup by an AI assistant or a personal workflow

This repository intentionally shares the framework and deployment pattern, not the author's private data.

## What It Does

- Receives Feishu private chat events through event subscription
- Treats a link message as the start of a new record
- Treats an image message as the start of a new image record
- Merges one short follow-up text note into the latest pending record
- Writes records into daily Markdown files
- Downloads Feishu images into a local assets folder
- Supports history backfill from Feishu
- Supports checkpoint-based incremental sync

## Example Output

```md
# 2026-04-14 Social Inbox

## 10:22 Xiaohongshu
- Link: https://xhslink.com/o/abcd1234
- Note: Interesting workflow for AI-assisted learning
- Source: Feishu private chat bot

## 12:21 Image
- Note: Screenshot input / Summer knitwear reference
- Image1: ![](assets/2026-04-14/feishu-image-demo.jpg)
- Source: Feishu private chat bot
```

## Project Structure

```text
feishu-social-inbox-bot/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── app.py
├── config.py
├── feishu_handler.py
├── feishu_media.py
├── markdown_store.py
├── text_cleaner.py
├── state.py
├── checkpoint.py
├── backfill_history.py
├── sync_history.py
├── run_local.sh
├── run_sync.sh
├── scripts/
│   └── install_launchd.sh
├── launchd/
│   └── com.example.feishu-social-sync.plist.template
└── data/
    └── .gitkeep
```

## Quick Start

### 1. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Create local config

```bash
cp .env.example .env
```

Fill in:

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `FEISHU_CHAT_ID`
- `FEISHU_VERIFICATION_TOKEN`

### 3. Run the local webhook server

```bash
./run_local.sh
```

Default webhook URL:

`http://127.0.0.1:9321/feishu/events`

### 4. Expose localhost

Use your preferred tunnel tool, for example:

```bash
cloudflared tunnel --url http://127.0.0.1:9321
```

Then configure the generated HTTPS URL in Feishu event subscription.

### 5. Enable Feishu permissions

At minimum:

- message receive event for private chat bot messages
- app identity read access for chat messages

If you want image download and history backfill, also configure the required app credentials and message read scopes.

## Two Ingestion Modes

### Real-time mode

When the local service is running, Feishu pushes new events directly to the webhook.

### Incremental sync mode

When the device is offline, run:

```bash
./run_sync.sh
```

This uses a checkpoint file to pull only new history plus a small overlap window.

## No Private Data Included

This public version does not include:

- personal `.env`
- message history
- generated Markdown inbox files
- image assets
- runtime logs
- checkpoint state

## Suggested Use Cases

- personal wiki capture
- creator research inbox
- AI-assisted knowledge garden
- social media reference collection
- mobile-to-local note pipeline

## License

MIT
