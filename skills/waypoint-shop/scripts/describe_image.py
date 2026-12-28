#!/usr/bin/env python3
"""Describe a local image when the built-in image tool fails (dead/rotated vision model).
Calls OpenRouter directly with the profile .env key. Works for shop photos.

Usage: python3 describe_image.py <image_path> [prompt]
If every model 404s (provider rotation), swap the ids at MODELS for live ones from
https://openrouter.ai/api/v1/models (grep for vision-capable :free entries).
"""
import base64, io, json, os, sys, urllib.request

MODELS = [
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "google/gemma-4-26b-a4b-it:free",
    "google/gemma-4-31b-it:free",
]
DEFAULT_PROMPT = (
    "You are helping an automotive technician. Describe this photo in detail: "
    "what vehicle/engine is shown (make, model, engine family if identifiable), "
    "what components are visible, the viewing angle, and whether any part or sensor "
    "is being pointed at, circled or focused on. Read any label text (VIN, weights, "
    "tire pressures, part numbers) EXACTLY, character for character."
)


def load_key():
    key = os.environ.get("OPENROUTER_API_KEY")
    if key:
        return key
    env = os.path.expanduser("~/.hermes/profiles/waypoint/.env")
    with open(env) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                if k.strip() == "OPENROUTER_API_KEY":
                    return v.strip().strip('"').strip("'")
    return None


def encode(path):
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        im.thumbnail((1568, 1568))  # keep the base64 under OpenRouter limits
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        return base64.b64encode(buf.getvalue()).decode(), im.size
    except ImportError:
        # PIL broken/missing (e.g. venv lost its _imaging C ext): send the raw file.
        # JPEGs from phones are usually fine; guard the size so we don't blow the API limit.
        with open(path, "rb") as f:
            raw = f.read()
        if len(raw) > 8 * 1024 * 1024:
            raise SystemExit("PIL unavailable and image over 8MB - can't downscale")
        return base64.b64encode(raw).decode(), ("raw", len(raw))


def main():
    args = sys.argv[1:]
    models = MODELS
    if args and args[0] == "--model":
        models = [args[1]]
        args = args[2:]
    if not args:
        print("usage: describe_image.py [--model <id>] <image_path> [prompt]", file=sys.stderr)
        sys.exit(2)
    img_path, prompt = args[0], " ".join(args[1:]) or DEFAULT_PROMPT
    key = load_key()
    if not key:
        print("NO OPENROUTER_API_KEY (env or profile .env)", file=sys.stderr)
        sys.exit(1)
    b64, size = encode(img_path)
    last_err = None
    for model in models:
        payload = {"model": model, "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}}]}]}
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.load(r)
            print(f"[model: {data.get('model', model)} | image {size[0]}x{size[1]}]")
            print(data["choices"][0]["message"]["content"])
            return
        except urllib.error.HTTPError as e:
            last_err = f"{model}: HTTP {e.code} {e.read().decode()[:200]}"
            print(last_err, file=sys.stderr)
    print("ALL MODELS FAILED — last: " + str(last_err), file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
