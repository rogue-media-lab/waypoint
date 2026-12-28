# Voice-channel diagnostics (tested probes, no special privileges)

Use when the bot is joined but a voice session misbehaves and gateway.log
alone doesn't say which hop died. Run these IN ORDER — each one splits the
failure space in half.

## 1. Is audio flowing at the box? — /proc/net/snmp counters

No tcpdump on this box (no CAP_NET_RAW). The kernel's global UDP counters
work instead:

```
A=$(grep -A1 '^Udp:' /proc/net/snmp | tail -1 | awk '{print $2}')  # InDatagrams
sleep 6; B=$(...same...)
```

LAYOUT GOTCHA: the values row REPEATS the `Udp:` label, shifting awk fields
by one — on the values row $1 is `Udp:`, $2=InDatagrams, $5=OutDatagrams.
A joined channel with an open mic streams ~40-50 packets/s inbound and a
playing TTS sends ~50/s outbound (a 45 s reply ≈ 2300 packets). A ~15/s
sustained outbound baseline is keepalive-scale, not audio.

- Zero inbound while the user swears they're talking -> their client isn't
  transmitting (mic muted, push-to-talk not keyed, or Discord not relaying).
- Inbound flowing but no `Voice input` lines -> see SKILL.md teardown triage.

## 2. What does the voice session say about itself? — Discord REST

The gateway's own token works for this; it lives in
`~/.hermes/profiles/waypoint/.env` as `DISCORD_BOT_TOKEN` (root-config token
401s). Source it, never echo it. Bot user id is discoverable via
`GET /users/@me`.

- `GET /guilds/{gid}/voice-states/{uid}` — for BOTH the bot and the human:
  confirms `channel_id` matches (both really in the same channel), and that
  nobody is `mute`/`deaf`/`self_mute`/`self_deaf`. A muted bot connects fine,
  receives fine, and its speech is silently discarded server-side.
- `GET /guilds/{gid}/channels/{cid}` — `permission_overwrites` (empty = role
  perms apply). `GET /guilds/{gid}/members/{bot_id}` + `GET .../roles` -> OR
  the role permission bits: CONNECT=1<<20, SPEAK=1<<21, ADMIN=1<<3.
- `GET /guilds/{gid}/members/@me` is NOT valid on the members endpoint — use
  the bot's numeric id.

## 3. Which side is the talk-back failure on?

When the user hears thread clips (media audio) but not channel speech (call
audio): count OutDatagrams across one reply playback. If the audio provably
  leaves at ~50/s for the reply's duration and the user still hears nothing
  while unmuted with Speak granted, the failure is past this box — Discord's
  voice relay or the client's call-audio path. Don't keep patching ours;
  have a second device/person listen in the channel to split those two.

## Never

- Never conclude "no audio" from a quiet gateway.log alone — the INFO-only
  handler hides the receiver's debug lines; check the teardown counters and
  snmp before writing prose about silence.
