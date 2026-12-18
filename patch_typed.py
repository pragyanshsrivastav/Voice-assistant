import sys
path = "C:\\voice-assistant\\voicechat.py" if len(sys.argv) < 2 else sys.argv[1]
src = open(path, encoding="utf-8").read()
if "TypedAudio" in src:
    print("Already patched. Nothing to do.")
    sys.exit()

BLOCK = '''TEXT = "--text" in sys.argv

# ---- typing while the microphone is open (works in every level) ----
import queue, threading
TYPED = queue.Queue()          # prompts typed into this window


class TypedAudio(np.ndarray):
    """A typed prompt that travels through the same pipeline as spoken audio."""
    def __new__(cls, text):
        obj = np.zeros(SR, dtype=np.float32).view(cls)
        obj.text = text
        return obj


def _read_typed():
    """Background thread: collects lines typed in this window.
    For pasted text, put a line of three double quotes before and after it."""
    triple = '"' * 3
    while True:
        try:
            line = input()
            if line.strip() == triple:
                parts = []
                while True:
                    nxt = input()
                    if nxt.strip() == triple:
                        break
                    parts.append(nxt)
                line = " ".join(parts)
        except (EOFError, KeyboardInterrupt, RuntimeError):
            return
        line = line.strip()
        if line:
            TYPED.put(line)


'''
if "speaker.is_me" in src:
    BLOCK += '''_is_me_real = speaker.is_me          # typed prompts do not need a voice check
speaker.is_me = lambda a, wake=False: (True, None) if isinstance(a, TypedAudio) else _is_me_real(a, wake)

'''
BLOCK += '''if not TEXT:
    threading.Thread(target=_read_typed, daemon=True).start()
    print("[typing] You can also type a prompt here and press Enter, in any level. "
          "For pasted text, put a line with three double quotes before and after it.")
'''

TRANSCRIBE_NEW = '''def transcribe(audio, language=None):
    if isinstance(audio, TypedAudio):         # typed, not spoken
        return (f"{NAME} {audio.text}" if language == "en" else audio.text), "en"
    return _transcribe_audio(audio, language)


def _transcribe_audio(audio, language=None):
'''

edits = [
 ('TEXT = "--text" in sys.argv\n', BLOCK),
 ("def transcribe(audio, language=None):\n", TRANSCRIBE_NEW),
 ("            data, _ = s.read(FRAME)\n",
  "            data, _ = s.read(FRAME)\n"
  "            if not TYPED.empty():\n"
  "                return TypedAudio(TYPED.get())\n"),
]
if "def wait_for_wake" in src:
    edits.append(("            data, _ = s.read(1280)\n",
                  "            data, _ = s.read(1280)\n"
                  "            if not TYPED.empty():\n"
                  "                return \"typed\"          # typing wakes it up too\n"))

ok = True
for i, (old, new) in enumerate(edits, 1):
    n = src.count(old)
    if n != 1:
        print(f"Edit {i}: NOT applied (found {n} matches)")
        ok = False
    else:
        src = src.replace(old, new)
        print(f"Edit {i}: applied")
if ok:
    open(path, "w", encoding="utf-8").write(src)
    print("Done. voicechat.py updated.")
else:
    print("Nothing was written. Send me this output.")