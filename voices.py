"""Voice output with several switchable voices:
   Piper (offline neural, any .onnx in C:\\voice-assistant\\voices),
   Windows built-in voices, and Microsoft Edge neural voices (online, optional)."""
import asyncio, difflib, io, re
from pathlib import Path
import numpy as np
import sounddevice as sd

VOICE_DIR = Path(r"C:\voice-assistant\voices")
STATE = VOICE_DIR / "current_voice.txt"

# Edge neural voices (free, need internet): friendly name -> (voice id, language)
EDGE_VOICES = {
    "neerja": ("en-IN-NeerjaNeural", "en"),
    "prabhat": ("en-IN-PrabhatNeural", "en"),
    "aria": ("en-US-AriaNeural", "en"),
    "guy": ("en-US-GuyNeural", "en"),
    "sonia": ("en-GB-SoniaNeural", "en"),
    "swara": ("hi-IN-SwaraNeural", "hi"),
    "madhur": ("hi-IN-MadhurNeural", "hi"),
}

_voices = {}          # friendly name -> spec dict
_current = None
_piper_cache = {}


def _add(name, spec):
    if name in _voices:
        name = f"{name} {spec['kind']}"
    _voices[name] = spec


def refresh():
    """Find every available voice."""
    global _current
    _voices.clear()
    # 1) Piper voices: any .onnx file in the voices folder
    if VOICE_DIR.exists():
        for f in sorted(VOICE_DIR.glob("*.onnx")):
            parts = f.stem.split("-")                 # en_US-lessac-medium
            friendly = parts[1].replace("_", " ") if len(parts) > 1 else f.stem
            if friendly in _voices and len(parts) > 2:
                friendly = f"{friendly} {parts[2]}"
            _add(friendly, dict(kind="piper", path=str(f),
                                lang=parts[0][:2].lower(), label=f.stem))
    # 2) Edge neural voices (only if the package is installed)
    try:
        import edge_tts  # noqa: F401
        for name, (vid, lang) in EDGE_VOICES.items():
            _add(name, dict(kind="edge", id=vid, lang=lang, label=vid))
    except Exception:
        pass
    # 3) Windows built-in voices
    try:
        import pyttsx3
        for v in pyttsx3.init().getProperty("voices"):
            m = re.search(r"Microsoft\s+(\w+)", v.name)
            name = (m.group(1) if m else v.name).lower()
            lang = "hi" if "hindi" in v.name.lower() else "en"
            _add(name, dict(kind="windows", id=v.id, lang=lang, label=v.name))
    except Exception:
        pass
    # restore last choice
    saved = STATE.read_text(encoding="utf-8").strip() if STATE.exists() else ""
    if saved in _voices:
        _current = saved
    else:
        _current = next(iter(_voices), None)


def names():
    return list(_voices)


def current():
    return _current


def _save():
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(_current or "", encoding="utf-8")
    except Exception:
        pass


def set_voice(spoken):
    """Pick a voice by (possibly misheard) name. Returns the chosen name or None."""
    global _current
    spoken = spoken.lower().strip()
    if spoken in _voices:
        pick = spoken
    else:
        close = difflib.get_close_matches(spoken, list(_voices), n=1, cutoff=0.55)
        if not close:
            return None
        pick = close[0]
    _current = pick
    _save()
    return pick


def cycle(step=1):
    global _current
    keys = list(_voices)
    if not keys:
        return None
    i = keys.index(_current) if _current in keys else 0
    _current = keys[(i + step) % len(keys)]
    _save()
    return _current


# ---------------- playback ----------------
def _say_piper(spec, text):
    from piper import PiperVoice
    v = _piper_cache.get(spec["path"])
    if v is None:
        v = _piper_cache[spec["path"]] = PiperVoice.load(spec["path"])
    chunks, rate = [], 22050
    for ch in v.synthesize(text):
        rate = ch.sample_rate
        chunks.append(np.frombuffer(ch.audio_int16_bytes, dtype=np.int16))
    if chunks:
        sd.play(np.concatenate(chunks), rate)
        sd.wait()


def _say_windows(spec, text):
    import pyttsx3
    e = pyttsx3.init()
    e.setProperty("rate", 170)
    if spec and spec.get("id"):
        e.setProperty("voice", spec["id"])
    e.say(text)
    e.runAndWait()


def _say_edge(spec, text):
    import edge_tts, av

    async def fetch():
        buf = bytearray()
        async for ch in edge_tts.Communicate(text, spec["id"]).stream():
            if ch["type"] == "audio":
                buf += ch["data"]
        return bytes(buf)

    data = asyncio.run(fetch())
    container = av.open(io.BytesIO(data))
    resampler = av.AudioResampler(format="s16", layout="mono", rate=24000)
    parts = []
    for frame in container.decode(audio=0):
        for f in resampler.resample(frame):
            parts.append(f.to_ndarray().reshape(-1))
    if parts:
        sd.play(np.concatenate(parts), 24000)
        sd.wait()


def say(text, lang="en"):
    """Speak text with the current voice (blocks until finished)."""
    if not text.strip():
        return
    spec = _voices.get(_current)
    # Hindi reply with a non-Hindi voice -> borrow a Hindi voice if one exists
    if lang == "hi" and (spec is None or spec["lang"] != "hi"):
        spec = next((s for s in _voices.values() if s["lang"] == "hi"), spec)
    try:
        if spec is None:
            _say_windows(None, text)
        elif spec["kind"] == "piper":
            _say_piper(spec, text)
        elif spec["kind"] == "edge":
            _say_edge(spec, text)
        else:
            _say_windows(spec, text)
    except Exception as e:
        print(f"[voice error: {e}] using the Windows voice instead")
        try:
            _say_windows(None, text)
        except Exception:
            pass


refresh()


if __name__ == "__main__":
    # Run:  venv\Scripts\python.exe voices.py     -> downloads the Piper voices below
    from piper.download_voices import download_voice
    WANT = [
        "en_US-lessac-medium", "en_US-amy-medium", "en_US-ryan-medium",
        "en_US-joe-medium", "en_GB-alan-medium", "en_GB-jenny_dioco-medium",
        "hi_IN-pratham-medium", "hi_IN-priyamvada-medium", "hi_IN-rohan-medium",
    ]
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    for v in WANT:
        if (VOICE_DIR / f"{v}.onnx").exists():
            print("already have", v)
            continue
        try:
            download_voice(v, VOICE_DIR)
            print("OK     ", v)
        except Exception as e:
            print("FAILED ", v, "-", str(e)[:100])
    print("Done. Voices are in", VOICE_DIR)