"""sole_allowed_speaker fallback: empty member cache, populated voice_states."""
import sys

sys.path.insert(0, "/home/masonroberts/.hermes/hermes-agent")
from plugins.platforms.discord.voice.speaker import sole_allowed_speaker


class Member:
    def __init__(self, id, bot=False):
        self.id = id
        self.bot = bot


class Channel:
    def __init__(self, voice_states, members):
        self.voice_states = voice_states
        self.members = members


class User:
    id = 999  # the bot


class VC:
    def __init__(self, channel):
        self.channel = channel
        self.user = User()


HIM = 1429491120555163658

# The broken case from 2026-12-19: member cache empty, voice_states populated.
vc = VC(Channel({HIM: object(), 999: object()}, []))  # him + bot in states
assert sole_allowed_speaker(vc, {str(HIM)}) == HIM, "fallback with allowlist"
assert sole_allowed_speaker(vc, set()) == HIM, "fallback with allow-all"

# Old path still works when the member cache IS populated.
vc2 = VC(Channel({HIM: object()}, [Member(HIM)]))
assert sole_allowed_speaker(vc2, {str(HIM)}) == HIM, "populated members"

# Never attribute when someone else might be the source.
vc3 = VC(Channel({HIM: object(), 111: object()}, []))
assert sole_allowed_speaker(vc3, set()) == 0, "two humans present"
vc4 = VC(Channel({HIM: object()}, []))
assert sole_allowed_speaker(vc4, {"123"}) == 0, "not in allowlist, partial cache"

# A bot in members (another audio source) blocks the partial-cache fallback.
vc5 = VC(Channel({HIM: object()}, [Member(777, bot=True)]))
assert sole_allowed_speaker(vc5, set()) == 0, "another bot present, attribution unsafe"

print("RESULT: ALL PASS")
