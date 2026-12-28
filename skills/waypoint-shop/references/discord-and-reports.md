# Discord, threads, reports

## Live Discord behaviour (config.yaml, checked 2026-11-10)
`require_mention: false`, `thread_require_mention: false`, `auto_thread: true`, one `free_response_channels` id set. Messages are working in threads without @mention.
Don't change these without testing — an earlier setup lost direct-channel messages silently. The profile's `config.yaml` (system prompt included) is Mason-only territory:
agent writes are refused by the config guard; hand him a todo instead.

## Threads
- `auto_thread` names the thread from the first 80 chars of the message. A bare mention or image-only message gets a junk name (`}`).
- **Retitle on capture:** PATCH the thread to `<year> <make> <model> — <VIN>`; do it in the same turn. When he corrects the vehicle, rename in the same turn.
- Token comes from the **profile** `.env`, not the root one (root has none → 401 that looks like a permissions error). `echo ${#DISCORD_BOT_TOKEN}` must be 70+.
  `set -a; . ~/.hermes/profiles/waypoint/.env; set +a; curl -s -X PATCH https://discord.com/api/v10/channels/<thread_id> -H "Authorization: Bot $DISCORD_BOT_TOKEN" -H "Content-Type: application/json" -d '{"name":"<name>"}'`
  Read the name back from the response before claiming success.

## Replying in a thread
POST to the thread channel: `POST /channels/<thread_id>/messages` with the bot token. A `message_reference` built from the thread ID fails with `MESSAGE_REFERENCE_UNKNOWN_MESSAGE` — a thread ID is not a message ID. Use the actual triggering message ID for a reply, or omit `message_reference` and post normally into the thread. Read the response's `id` and `channel_id` before claiming it posted.

**Sending a FILE (PDF, image) — do not rely on the reply's inline media path.** In a voice/short-reply context a file reference in the reply text does not land as an attachment for Mason — he will report he never got it, even though the reply was delivered. Attach the file as multipart form data (`file=@/abs/path/file.pdf`) on the same bot-token POST used to message the thread (auth identical to the PATCH above), and read back `attachments[].filename` from the response before claiming delivery. Do this even when a prior turn already replied with the file path in text — there is no attachment until a multipart POST actually returns one.

## Posting a report to #labs-lounge
Resolve the channel id from `~/.hermes/profiles/waypoint/channel_directory.json` (the profile's channel
map — `labs-lounge` = `1429492091620167807`). Post the PDF with the multipart `file=@` POST described
under "Sending a FILE" above, targeting that channel id instead of a thread id.

## Scheduled jobs (all deliver to `discord:#labs-lounge`; never retarget to #waypoint)
| id | name | schedule |
|---|---|---|
| `22fcbfd024ca` | waypoint-job-check-weekday | `0 8-17 * * 1-5` |
| `5fae00b17071` | waypoint-job-check-saturday | `0 8-17 * * 6` |
| `81c8c32dff9c` | waypoint-eod-check | `0 18 * * 1-5` |
| `6de8dfa43aad` | waypoint-nightly-backup (local only; failures → lounge) | `0 2 * * *` |
| `43b01af433d6` | waypoint-doctor (silent unless a check FAILS) | `45 7 * * 1-6` |

All `no_agent` (pure Python, no tokens). Script: `scripts/waypoint_job_check.py` — one implementation, reads DB and work-week window from `vehicle_db`.
Modes by hour: 8 AM start of day (held-over jobs with age, pace, checklist), 9–5 hourly compact, 6 PM closing (carry-overs).
The report prints **job_number** (`219:`), not the database id — use `#219` in commands.
An active job with `booked_minutes` must appear on the Banked line; if it doesn't, the report is broken, not the data.
Weather: Open-Meteo, Rock Hill (34.99, -81.03); a failed fetch must not crash the report (header builds first). After editing the script, run it by hand.
