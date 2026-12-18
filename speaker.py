"""Voiceprint check: only YOUR voice is accepted, everyone else and background noise is ignored.
   Enroll:  venv\\Scripts\\python.exe speaker.py enroll
   Tune:    venv\\Scripts\\python.exe speaker.py test"""
import json, os, sys, tempfile, wave
from pathlib import Path
import numpy as np

SPK_DIR = Path(r"C:\voice-assistant\voiceprint")
PRINT_FILE = SPK_DIR / "me.npy"
CONF_FILE = SPK_DIR / "config.json"
MODEL = "wespeaker-resnet34"      # speakeronnx model alias
SR = 16000
DEFAULT_THRESHOLD = 0.45          # how similar a voice must be to yours (0 to 1)
WAKE_SLACK = 0.10                 # the WUW phrase is short, so it is checked more leniently
SHORT_SLACK = 0.07                # same for very short commands (under 1.5 seconds)

_embedder = None
_embedder_failed = False
_print = None
_threshold = DEFAULT_THRESHOLD
_enabled = False


# ---------------- voiceprint file ----------------
def load():
    """Read your saved voiceprint. Returns True if one exists."""
    global _print, _threshold, _enabled
    _enabled = False
    if PRINT_FILE.exists():
        try:
            p = np.load(PRINT_FILE).astype(np.float32).reshape(-1)
            _print = p / (np.linalg.norm(p) + 1e-9)
            if CONF_FILE.exists():
                _threshold = float(json.loads(CONF_FILE.read_text(encoding="utf-8"))
                                   .get("threshold", DEFAULT_THRESHOLD))
            _enabled = True
        except Exception as e:
            print(f"[voice] could not read your voiceprint: {e}")
    return _enabled


def _get_embedder():
    global _embedder, _embedder_failed
    if _embedder is None and not _embedder_failed:
        try:
            from speakeronnx import SpeakerEmbedder
            _embedder = SpeakerEmbedder(model=MODEL)
        except Exception as e:
            _embedder_failed = True
            print(f"[voice] speaker model unavailable ({e}). Accepting every voice until it is fixed.")
    return _embedder


def preload():
    """Load everything at startup so the first check is not slow."""
    if load():
        print(f"[voice] voiceprint loaded (threshold {_threshold:.2f}). Only your voice is accepted.")
        _get_embedder()
    else:
        print("[voice] no voiceprint yet, so every voice is accepted. "
              "Enroll with: venv\\Scripts\\python.exe speaker.py enroll")


# ---------------- embeddings ----------------
def _write_wav(path, audio):
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def embed(audio):
    """Voice embedding of a float32 mono 16 kHz clip, or None if it could not be computed."""
    emb = _get_embedder()
    if emb is None:
        return None
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    need = int(SR * 1.2)                       # the model needs about a second of audio
    if len(audio) < need:
        audio = np.tile(audio, int(np.ceil(need / max(len(audio), 1))))[:need]
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        _write_wav(path, audio)
        v = np.asarray(emb.embed(path), dtype=np.float32).reshape(-1)
    except Exception as e:
        print(f"[voice] could not check this clip: {e}")
        return None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    return v / (np.linalg.norm(v) + 1e-9)


def score(audio):
    """Cosine similarity between this clip and your voiceprint, or None."""
    v = embed(audio)
    if v is None or _print is None:
        return None
    return float(np.dot(v, _print))


def is_me(audio, wake=False):
    """(accepted, score). Accepts everything when no voiceprint is enrolled or the check fails."""
    if not _enabled:
        return True, None
    n = len(audio)
    if n < SR * 0.3:                           # a tiny blip, not speech
        return False, 0.0
    s = score(audio)
    if s is None:
        return True, None
    thr = _threshold - (WAKE_SLACK if wake else 0.0) - (SHORT_SLACK if n < SR * 1.5 else 0.0)
    return s >= thr, s


# ---------------- enrolling and tuning (command line) ----------------
PROMPTS = [
    "The quick brown fox jumps over the lazy dog near the river bank.",
    "Friday, open my notes and switch to study mode, please.",
    "Physical chemistry covers reaction rates, electrode potentials and chromatography.",
    "I am recording my voice so that this assistant only listens to me.",
    "Now say anything you like, in your normal voice, for a few seconds.",
]


def _record(seconds=7):
    import sounddevice as sd
    a = sd.rec(int(seconds * SR), samplerate=SR, channels=1, dtype="float32")
    sd.wait()
    return a[:, 0]


def _template(embs):
    t = np.mean(embs, axis=0)
    return t / (np.linalg.norm(t) + 1e-9)


def enroll():
    print("Voice enrollment. Sit where you normally talk to the assistant, in a quiet room.")
    print("You will read 5 short lines, 7 seconds each. Speak naturally.\n")
    clips, embs = [], []
    for i, p in enumerate(PROMPTS, 1):
        input(f"[{i}/{len(PROMPTS)}] Press Enter, then read aloud:\n    \"{p}\"\n")
        print("    recording for 7 seconds...")
        a = _record(7)
        if float(np.sqrt(np.mean(a ** 2))) < 0.005:
            print("    That was very quiet. Move closer to the microphone next time.")
        v = embed(a)
        if v is None:
            print("Could not compute a voice embedding, so enrollment stopped. "
                  "Check that speakeronnx is installed and the model downloaded.")
            return
        clips.append(a)
        embs.append(v)
    # how consistent are you with yourself? (each clip against the average of the others)
    loo = [float(np.dot(embs[i], _template([e for j, e in enumerate(embs) if j != i])))
           for i in range(len(embs))]
    avg, low = float(np.mean(loo)), float(np.min(loo))
    thr = float(min(0.55, max(0.35, 0.55 * avg)))
    print(f"\nYour clips matched each other with scores from {low:.2f} to {max(loo):.2f} (average {avg:.2f}).")
    if avg < 0.5:
        print("These scores are low. Your clips were inconsistent or noisy. "
              "Consider running enrollment again in a quieter room.")
    ans = input("\nOptional: have someone else read one line so I can tune the threshold. Do it now? (y/N) ")
    if ans.strip().lower().startswith("y"):
        input("Hand over the keyboard. Press Enter, then they read any sentence aloud for 7 seconds. ")
        v = embed(_record(7))
        if v is not None:
            other = float(np.dot(v, _template(embs)))
            print(f"The other voice scored {other:.2f} against yours (yours: {low:.2f} or more).")
            if other < low:
                thr = float(min(0.65, max(0.35, (low + other) / 2)))
            else:
                print("That voice sounded too similar to yours. The check may let it through.")
    SPK_DIR.mkdir(parents=True, exist_ok=True)
    np.save(PRINT_FILE, _template(embs))
    CONF_FILE.write_text(json.dumps({"threshold": round(thr, 3), "model": MODEL}), encoding="utf-8")
    print(f"\nSaved your voiceprint. Threshold set to {thr:.2f}.")
    print("Run  venv\\Scripts\\python.exe speaker.py test  to see live scores and fine-tune it.")


def test():
    load()
    if not _enabled:
        print("No voiceprint yet. Run:  venv\\Scripts\\python.exe speaker.py enroll")
        return
    _get_embedder()
    print(f"Threshold is {_threshold:.2f}. Talk, then let someone else or the TV talk. Ctrl+C to stop.\n")
    try:
        while True:
            a = _record(3)
            level = float(np.sqrt(np.mean(a ** 2)))
            if level < 0.003:
                print("(silence)")
                continue
            s = score(a)
            if s is None:
                print("could not score that clip")
                continue
            print(f"score {s:.2f}  ->  {'YOU' if s >= _threshold else 'not you'}   "
                  f"(threshold {_threshold:.2f}, level {level:.3f})")
    except KeyboardInterrupt:
        print("\nDone. To change the threshold, edit C:\\voice-assistant\\voiceprint\\config.json")


load()

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "enroll":
        enroll()
    elif cmd == "test":
        test()
    else:
        print("Usage:  venv\\Scripts\\python.exe speaker.py enroll   |   speaker.py test")