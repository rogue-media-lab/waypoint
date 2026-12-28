#!/usr/bin/env python3
"""List currently live vision-capable :free models on OpenRouter.

Used when describe_image.py fails through its whole MODELS list (free providers
rotate out or rate-limit): pick a live id from here and rerun with --model.

Usage: python3 list_vision_models.py
Reads OPENROUTER_API_KEY from env or ~/.hermes/profiles/waypoint/.env.
"""
import json, os, urllib.request

env = os.path.expanduser("~/.hermes/profiles/waypoint/.env")
key = os.environ.get("OPENROUTER_API_KEY")
if not key:
    for line in open(env):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            if k.strip() == "OPENROUTER_API_KEY":
                key = v.strip().strip('"').strip("'")

req = urllib.request.Request(
    "https://openrouter.ai/api/v1/models",
    headers={"Authorization": "Bearer " + key})
with urllib.request.urlopen(req, timeout=60) as r:
    data = json.load(r)

vision_free = [m["id"] for m in data.get("data", [])
               if "image" in (m.get("architecture") or {}).get("input_modalities", [])
               and m.get("id", "").endswith(":free")]
print("vision-capable :free models:")
for mid in vision_free:
    print(" ", mid)
print("total:", len(vision_free))
