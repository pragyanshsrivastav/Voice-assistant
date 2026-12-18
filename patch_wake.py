import sys
path = "C:\\voice-assistant\\voicechat.py" if len(sys.argv) < 2 else sys.argv[1]
src = open(path, encoding="utf-8").read()

edits = [
 ("import json, re, sys, time, collections",
  "import difflib, json, re, sys, time, collections"),

 ("def transcribe(audio):\n    segs, info = stt.transcribe(audio, beam_size=1)\n",
  "def transcribe(audio, language=None):\n    segs, info = stt.transcribe(audio, beam_size=1, language=language)\n"),

 ("            text, lang = transcribe(audio)\n",
  "            text, lang = transcribe(audio, \"en\" if mode == \"standby\" else None)\n"),

 ("def switch_level(low):",
  "def find_wake(text):\n"
  "    \"\"\"End index of the wake word in text (fuzzy match), or -1.\"\"\"\n"
  "    for m in re.finditer(r\"\\w+\", text):\n"
  "        w = m.group().lower()\n"
  "        if difflib.SequenceMatcher(None, w, NAME.lower()).ratio() >= 0.75:\n"
  "            return m.end()\n"
  "    return -1\n\n\n"
  "def switch_level(low):"),

 ("                m = re.search(re.escape(NAME), text, re.I)\n"
  "                if not m:\n"
  "                    continue\n"
  "                mode = \"active\"\n"
  "                rest = text[m.end():].strip(\" ,.!?\")\n",
  "                end = find_wake(text)\n"
  "                if end < 0:\n"
  "                    continue\n"
  "                mode = \"active\"\n"
  "                rest = text[end:].strip(\" ,.!?\")\n"),
]

ok = True
for i, (old, new) in enumerate(edits, 1):
    if src.count(old) != 1:
        print(f"Edit {i}: NOT applied (found {src.count(old)} matches)")
        ok = False
    else:
        src = src.replace(old, new)
        print(f"Edit {i}: applied")
if ok:
    open(path, "w", encoding="utf-8").write(src)
    print("Done. voicechat.py updated.")
else:
    print("Nothing was written. Send me this output.")