"""Resource modes (Eco / Balanced / Max) for the voice assistant.
Each mode sets the LLM size, speech-recognition size, context window,
conversation memory and how long models stay loaded in memory."""
import re
import ollama
import psutil

PROFILES = {
    "eco": dict(size="3b", whisper="base", ctx=2048, history=6, keep="1m", beam=1,
                desc="small 3B model for chat and PC control, light speech recognition, short memory, models unload after one minute"),
    "balanced": dict(size=None, whisper="small", ctx=4096, history=12, keep="5m", beam=1,
                     desc="7B models, standard speech recognition, normal memory"),
    "max": dict(size=None, whisper="small", ctx=8192, history=20, keep="15m", beam=5,
                desc="7B models with a longer context, longer memory, and more careful speech recognition"),
}

# Levels that need the full 7B model even in Eco (small models are too unreliable for them)
NEEDS_BALANCED = {"scholar", "coding", "cad", "graph", "freeform"}

# Optional: in Max mode, send a model to a stronger one, e.g. after `ollama signin`:
#   MAX_OVERRIDES = {"qwen2.5-coder:7b": "gemma4:cloud"}
MAX_OVERRIDES = {}

AUTO_BATTERY = True          # switch to Eco on low battery, back when plugged in
BATTERY_ECO_BELOW = 30       # percent

_mode = "balanced"
_manual = False              # True once you pick a mode yourself (stops auto switching)
_auto = False                # True while Eco was switched on by the battery rule
_prev = "balanced"
_wh = None
_wh_name = None


def mode():
    return _mode


def history_len():
    return PROFILES[_mode]["history"]


def model_for(name, level=None):
    """Pick the model actually used for this request."""
    eff = _mode
    if eff == "eco" and level in NEEDS_BALANCED:
        eff = "balanced"
    if eff == "max" and name in MAX_OVERRIDES:
        return MAX_OVERRIDES[name]
    size = PROFILES[eff]["size"]
    if size and name.endswith(":7b"):
        return name[:-3] + ":" + size
    return name


def llm(model, messages, tools=None, level=None):
    p = PROFILES[_mode]
    return ollama.chat(model=model_for(model, level), messages=messages,
                       tools=tools, options={"num_ctx": p["ctx"]},
                       keep_alive=p["keep"])


# ---------------- speech recognition ----------------
def get_whisper():
    global _wh, _wh_name
    want = PROFILES[_mode]["whisper"]
    if _wh is None or _wh_name != want:
        from faster_whisper import WhisperModel
        try:
            _wh = WhisperModel(want, device="cpu", compute_type="int8")
            _wh_name = want
        except Exception as e:
            print(f"[speech model '{want}' unavailable: {e}]")
            if _wh is None:
                _wh = WhisperModel("small", device="cpu", compute_type="int8")
                _wh_name = "small"
    return _wh


def transcribe(audio, language=None):
    segs, info = get_whisper().transcribe(
        audio, beam_size=PROFILES[_mode]["beam"], language=language)
    return " ".join(s.text for s in segs).strip(), info.language


# ---------------- switching ----------------
def unload_models():
    """Free GPU memory by unloading whatever Ollama has loaded."""
    try:
        for m in ollama.ps().models:
            ollama.chat(model=m.model, messages=[], keep_alive=0)
    except Exception:
        pass


def set_mode(name, load_speech=True):
    global _mode
    if name not in PROFILES:
        return
    _mode = name
    unload_models()
    if load_speech:
        get_whisper()


def request(name, load_speech=True):
    """You asked for a mode: apply it and stop automatic switching."""
    global _manual, _auto
    _manual, _auto = True, False
    set_mode(name, load_speech)


def release():
    """Go back to automatic (battery-based) switching."""
    global _manual
    _manual = False


def check_battery(load_speech=True):
    """Returns a message when the battery rule changes the mode, otherwise None."""
    global _auto, _prev
    if not AUTO_BATTERY or _manual:
        return None
    try:
        b = psutil.sensors_battery()
    except Exception:
        return None
    if b is None:
        return None
    if not b.power_plugged and b.percent < BATTERY_ECO_BELOW and _mode != "eco":
        _prev, _auto = _mode, True
        set_mode("eco", load_speech)
        return f"Battery is at {b.percent:.0f} percent. Switching to eco mode."
    if _auto and b.power_plugged:
        _auto = False
        set_mode(_prev, load_speech)
        return f"Plugged in. Back to {_prev} mode."
    return None


def describe():
    return f"{_mode.capitalize()} mode: {PROFILES[_mode]['desc']}."


def status(level=None, voice=None):
    parts = [describe()]
    if level:
        parts.append(f"Level: {level}.")
    parts.append("Speech model: %s." % PROFILES[_mode]["whisper"])
    if voice:
        parts.append(f"Voice: {voice}.")
    try:
        b = psutil.sensors_battery()
        if b:
            parts.append(f"Battery {b.percent:.0f} percent, {'charging' if b.power_plugged else 'on battery'}.")
    except Exception:
        pass
    return " ".join(parts)