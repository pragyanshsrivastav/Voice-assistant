import difflib, json, re, sys, time, collections
import numpy as np
import sounddevice as sd
import webrtcvad
import pyttsx3
import ollama
import speaker   # voiceprint check: only your voice is accepted
import modes, tools, cadtools, voices, economy   # cadtools registers the cad + freeform levels

NAME = "Friday"          # wake word
INACTIVITY = 45          # seconds of silence before auto-standby
SR, FRAME = 16000, 480   # 16 kHz, 30 ms frames
TEXT = "--text" in sys.argv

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


_is_me_real = speaker.is_me          # typed prompts do not need a voice check
speaker.is_me = lambda a, wake=False: (True, None) if isinstance(a, TypedAudio) else _is_me_real(a, wake)

if not TEXT:
    threading.Thread(target=_read_typed, daemon=True).start()
    print("[typing] You can also type a prompt here and press Enter, in any level. "
          "For pasted text, put a line with three double quotes before and after it.")
IDLE = [0.0]          # when you were last heard (for the auto-standby timer)
LAST_MODE = [None]
if not TEXT:
    speaker.preload()
USER_NAME = "Pragyansh"      # how Friday greets you

STANDBY_PHRASES = ["go to standby", "standby", "thats all", "stop listening",
                   "bye", "बस इतना ही", "स्टैंडबाई"]
EXIT_PHRASES = ["exit program", "quit program"]
LANG_VOICE = {"en": "english", "hi": "hindi", "es": "spanish",
              "fr": "french", "de": "german"}

if not TEXT:
    economy.get_whisper()      # preload speech recognition

level = "assistant"
cfg = modes.MODES[level]
history = [{"role": "system", "content": cfg["prompt"]}]


def norm(t):
    return re.sub(r"[^\w\s]", "", t.lower()).strip()


def role(m):
    return m["role"] if isinstance(m, dict) else m.role


def record_utterance(timeout=None):
    vad = webrtcvad.Vad(3)      # 3 = strictest about background noise
    ring = collections.deque(maxlen=20)
    frames, triggered, t0 = [], False, time.time()
    with sd.RawInputStream(samplerate=SR, blocksize=FRAME,
                           dtype="int16", channels=1) as s:
        while True:
            data, _ = s.read(FRAME)
            if not TYPED.empty():
                return TypedAudio(TYPED.get())
            frame = bytes(data)
            speech = vad.is_speech(frame, SR)
            if not triggered:
                ring.append((frame, speech))
                if sum(sp for _, sp in ring) > 0.8 * ring.maxlen:
                    triggered = True
                    frames.extend(f for f, _ in ring)
                    ring.clear()
                elif timeout and time.time() - t0 > timeout:
                    return None
            else:
                frames.append(frame)
                ring.append((frame, speech))
                if sum(not sp for _, sp in ring) > 0.9 * ring.maxlen:
                    break
                if len(frames) > SR * 30 / FRAME:
                    break
    return np.frombuffer(b"".join(frames), np.int16).astype(np.float32) / 32768


def transcribe(audio, language=None):
    if isinstance(audio, TypedAudio):         # typed, not spoken
        return (f"{NAME} {audio.text}" if language == "en" else audio.text), "en"
    return _transcribe_audio(audio, language)


def _transcribe_audio(audio, language=None):
    return economy.transcribe(audio, language)


def speak(text, lang="en"):
    if TEXT:
        return
    text = re.sub(r"```.*?```", " The code is on screen. ", text, flags=re.S)
    text = re.sub(r"!\[.*?\]\(.*?\)", " ", text)         # markdown images
    text = re.sub(r"\\[()\[\]]", "", text)               # LaTeX delimiters
    text = re.sub(r"^#+\s*", "", text, flags=re.M)       # markdown headings
    text = text.replace("**", "").replace("`", "").replace("^", " to the power ")
    voices.say(text, lang)


def confirm(prompt):
    if TEXT:
        return input(prompt + " (y/n): ").strip().lower().startswith("y")
    speak(prompt + " Say yes or no.")
    audio = record_utterance(timeout=8)
    if audio is None:
        return False
    if not speaker.is_me(audio)[0]:
        return False
    text, _ = transcribe(audio)
    return any(w in norm(text) for w in ["yes", "yeah", "yep", "sure", "haan", "हाँ", "हां"])


tools.confirm_fn = confirm


def find_wake(text):
    """End index of the wake word in text (fuzzy match), or -1."""
    for m in re.finditer(r"\w+", text):
        w = m.group().lower()
        if difflib.SequenceMatcher(None, w, NAME.lower()).ratio() >= 0.75:
            return m.end()
    return -1


def handle_voice_command(low):
    """Spoken commands that change or list voices. Returns True if handled."""
    if re.search(r"\b(list|show|what)\b.*\bvoices\b", low):
        names = voices.names()
        print("[voices]", ", ".join(names))
        speak("Available voices: " + ", ".join(names))
        return True
    new = None
    if re.search(r"\b(next|another|change)\s+(the\s+)?voice\b", low):
        new = voices.cycle(1)
    elif re.search(r"\bprevious voice\b", low):
        new = voices.cycle(-1)
    else:
        m = re.search(r"\b(?:use|switch to|change to|set|try)\s+(?:the\s+)?(.+?)\s+voice\b", low)
        if not m:
            return False
        new = voices.set_voice(m.group(1))
        if new is None:
            speak("I could not find that voice.")
            print("[voices]", ", ".join(voices.names()))
            return True
    if new:
        print(f"[voice -> {new}]")
        speak(f"This is the {new} voice.")
    return True


def handle_economy_command(low):
    """Spoken commands for resource modes. Returns True if handled."""
    m = re.search(r"\b(eco|economy|saver|balanced|normal|max|maximum|performance)\s+mode\b", low)
    if m:
        name = {"eco": "eco", "economy": "eco", "saver": "eco",
                "balanced": "balanced", "normal": "balanced",
                "max": "max", "maximum": "max", "performance": "max"}[m.group(1)]
        economy.request(name, not TEXT)
        msg = economy.describe()
        print("[economy]", msg)
        speak(msg)
        return True
    if re.search(r"\bauto(matic)? mode\b", low):
        economy.release()
        speak("Automatic battery mode is on.")
        return True
    if re.search(r"\b(system status|what mode|which mode|current mode)\b", low):
        msg = economy.status(level, voices.current())
        print("[status]", msg)
        speak(msg)
        return True
    return False


def switch_level(low):
    global level, cfg, history
    m = re.search(r"(assistant|scholar|study|coding|code|cad|graph|freeform)\s+mode", low)
    if not m:
        return False
    level = {"study": "scholar", "code": "coding"}.get(m.group(1), m.group(1))
    cfg = modes.MODES[level]
    history = [{"role": "system", "content": cfg["prompt"]}]
    print(f"[level -> {level}]")
    speak(f"{level} mode.")
    return True


def extract_code(text):
    """First code block; also unwraps a JSON tool-call block holding the code."""
    for m in re.finditer(r"```[a-zA-Z]*\s*\n(.*?)```", text, re.S):
        block = m.group(1).strip()
        if block.startswith("{"):
            try:
                code = json.loads(block).get("arguments", {}).get("code")
                if code:
                    return code
            except Exception:
                pass
            continue
        return block
    return None


def chat_code(lang):
    """Levels where the model writes code and this script runs it (CAD)."""
    for _ in range(3):                                # first try + 2 fixes
        resp = economy.llm(cfg["model"], [history[0]] + history[-economy.history_len():],
                           None, level)
        content = resp.message.content or ""
        history.append({"role": "assistant", "content": content})
        print(content)
        code = extract_code(content)
        if not code:
            speak(content or "Done.", lang)
            return
        m = re.search(r"#\s*name:\s*([\w\-]+)", code)
        name = m.group(1) if m else "part_" + time.strftime("%H%M%S")
        result = modes.build_cad_part(name, code)
        print(f"[cad] {result}")
        if result.startswith("Built"):
            speak("The part is built and saved.", lang)
            return
        history.append({"role": "user", "content":
                        f"That code failed: {result}\nFix it. Reply with the "
                        "complete corrected code in one ```python block."})
    speak("I could not get the code to run. Check the error on screen.", lang)


def chat(q, lang):
    history.append({"role": "user", "content": q})
    if cfg.get("run_code"):
        return chat_code(lang)
    tool_map = {f.__name__: f for f in cfg["tools"]}
    msg = None
    for _ in range(4):                               # max tool rounds
        recent = history[-economy.history_len():]
        while recent and role(recent[0]) == "tool":
            recent = recent[1:]                      # never start on an orphan tool result
        resp = economy.llm(cfg["model"], [history[0]] + recent,
                           cfg["tools"] or None, level)
        msg = resp.message
        history.append(msg)
        if not msg.tool_calls:
            break
        for call in msg.tool_calls:
            fn = tool_map.get(call.function.name)
            try:
                result = fn(**call.function.arguments) if fn else "Unknown tool."
            except Exception as e:
                result = f"Error: {e}"
            print(f"[tool] {call.function.name} -> {result}")
            history.append({"role": "tool", "content": str(result),
                            "tool_name": call.function.name})
    reply = (msg.content if msg else "") or "Done."
    print(reply)
    speak(reply, lang)


def greet():
    """Spoken welcome when Friday starts."""
    hour = time.localtime().tm_hour
    if 5 <= hour < 12:
        part = "Good morning."
    elif 12 <= hour < 17:
        part = "Good afternoon."
    elif 17 <= hour < 22:
        part = "Good evening."
    else:
        part = "It's late, but I'm here."
    now = time.strftime("%I:%M %p").lstrip("0")
    msg = f"Welcome, {USER_NAME}. {part} It is {now}. What would you like me to do?"
    print("[friday]", msg)
    print(f"Say 'standby' to pause me. Wake me with '{globals().get('WAKE_LABEL', NAME)}'.")
    speak(msg)


def main():
    mode = "active"                # start listening right away, after the welcome
    if TEXT:
        print("Text mode. Type 'exit program' to quit.")
    greet()
    while True:
        note = economy.check_battery(not TEXT)
        if note:
            print("[economy]", note)
            speak(note)
        if TEXT:
            text = input(f"[{level}] you> ").strip()
            lang = "en"
            if not text:
                continue
            low = norm(text)
        else:
            if mode != LAST_MODE[0]:
                LAST_MODE[0] = mode
                IDLE[0] = time.time()
            if mode == "active" and time.time() - IDLE[0] > INACTIVITY:
                audio = None          # quiet for too long (noise and other voices do not count)
            else:
                audio = record_utterance(
                    max(1.0, INACTIVITY - (time.time() - IDLE[0])) if mode == "active" else None)
            if audio is None:
                mode = "standby"
                print("[standby]")
                speak("Going to standby.")
                continue
            ok, spk = speaker.is_me(audio)
            if not ok:
                print(f"[voice] ignored, not you (score {spk:.2f})")
                continue
            if spk is not None:
                print(f"[voice] you ({spk:.2f})")
            IDLE[0] = time.time()
            text, lang = transcribe(audio, "en" if mode == "standby" else None)
            low = norm(text)
            if len(low) < 2:
                continue
            print(f"[{mode}] you: {text}")

        if any(p in low for p in EXIT_PHRASES):
            speak("Goodbye.")
            break

        if not TEXT:
            if mode == "standby":
                end = find_wake(text)
                if end < 0:
                    continue
                mode = "active"
                rest = text[end:].strip(" ,.!?")
                if len(norm(rest)) < 2:
                    speak("Yes?", lang)
                    continue
                text, low = rest, norm(rest)
            elif len(low.split()) <= 5 and any(p in low for p in STANDBY_PHRASES):
                mode = "standby"
                speak("Okay, standby.", lang)
                continue

        if handle_economy_command(low):
            continue
        if handle_voice_command(low):
            continue
        if switch_level(low):
            continue
        chat(text, lang)


main()