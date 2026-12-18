import sys
path = "C:\\voice-assistant\\voicechat.py" if len(sys.argv) < 2 else sys.argv[1]
src = open(path, encoding="utf-8").read()
if "economy.llm" in src:
    print("Already patched. Nothing to do.")
    sys.exit()

HANDLER = '''def handle_economy_command(low):
    """Spoken commands for resource modes. Returns True if handled."""
    m = re.search(r"\\b(eco|economy|saver|balanced|normal|max|maximum|performance)\\s+mode\\b", low)
    if m:
        name = {"eco": "eco", "economy": "eco", "saver": "eco",
                "balanced": "balanced", "normal": "balanced",
                "max": "max", "maximum": "max", "performance": "max"}[m.group(1)]
        economy.request(name, not TEXT)
        msg = economy.describe()
        print("[economy]", msg)
        speak(msg)
        return True
    if re.search(r"\\bauto(matic)? mode\\b", low):
        economy.release()
        speak("Automatic battery mode is on.")
        return True
    if re.search(r"\\b(system status|what mode|which mode|current mode)\\b", low):
        msg = economy.status(level, voices.current())
        print("[status]", msg)
        speak(msg)
        return True
    return False


'''

edits = [
 ("import modes, tools, cadtools, voices", "import modes, tools, cadtools, voices, economy"),

 ('if not TEXT:\n    from faster_whisper import WhisperModel\n    stt = WhisperModel("small", device="cpu", compute_type="int8")\n',
  'if not TEXT:\n    economy.get_whisper()      # preload speech recognition\n'),

 ('def transcribe(audio, language=None):\n    segs, info = stt.transcribe(audio, beam_size=1, language=language)\n    return " ".join(s.text for s in segs).strip(), info.language\n',
  'def transcribe(audio, language=None):\n    return economy.transcribe(audio, language)\n'),

 ('        resp = ollama.chat(model=cfg["model"],\n                           messages=[history[0]] + history[-10:])\n',
  '        resp = economy.llm(cfg["model"], [history[0]] + history[-economy.history_len():],\n                           None, level)\n'),

 ('        recent = history[-12:]\n', '        recent = history[-economy.history_len():]\n'),

 ('        resp = ollama.chat(model=cfg["model"], messages=[history[0]] + recent,\n                           tools=cfg["tools"] or None)\n',
  '        resp = economy.llm(cfg["model"], [history[0]] + recent,\n                           cfg["tools"] or None, level)\n'),

 ("def switch_level(low):", HANDLER + "def switch_level(low):"),

 ("        if handle_voice_command(low):\n",
  "        if handle_economy_command(low):\n            continue\n        if handle_voice_command(low):\n"),

 ("    while True:\n        if TEXT:\n",
  "    while True:\n"
  "        note = economy.check_battery(not TEXT)\n"
  "        if note:\n"
  "            print(\"[economy]\", note)\n"
  "            speak(note)\n"
  "        if TEXT:\n"),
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