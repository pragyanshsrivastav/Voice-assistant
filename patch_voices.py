import sys
path = "C:\\voice-assistant\\voicechat.py" if len(sys.argv) < 2 else sys.argv[1]
src = open(path, encoding="utf-8").read()
if "voices.say" in src:
    print("Already patched. Nothing to do.")
    sys.exit()

OLD_SPEAK = '''    engine = pyttsx3.init()          # fresh engine each time avoids silent-TTS bug
    engine.setProperty("rate", 170)
    key = LANG_VOICE.get(lang)
    if key:
        for v in engine.getProperty("voices"):
            if key in v.name.lower():
                engine.setProperty("voice", v.id)
                break
    engine.say(text)
    engine.runAndWait()
'''

HANDLER = '''def handle_voice_command(low):
    """Spoken commands that change or list voices. Returns True if handled."""
    if re.search(r"\\b(list|show|what)\\b.*\\bvoices\\b", low):
        names = voices.names()
        print("[voices]", ", ".join(names))
        speak("Available voices: " + ", ".join(names))
        return True
    new = None
    if re.search(r"\\b(next|another|change)\\s+(the\\s+)?voice\\b", low):
        new = voices.cycle(1)
    elif re.search(r"\\bprevious voice\\b", low):
        new = voices.cycle(-1)
    else:
        m = re.search(r"\\b(?:use|switch to|change to|set|try)\\s+(?:the\\s+)?(.+?)\\s+voice\\b", low)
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


'''

edits = [
 ("import modes, tools, cadtools", "import modes, tools, cadtools, voices"),
 (OLD_SPEAK, "    voices.say(text, lang)\n"),
 ("def switch_level(low):", HANDLER + "def switch_level(low):"),
 ("        if switch_level(low):\n",
  "        if handle_voice_command(low):\n            continue\n        if switch_level(low):\n"),
]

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