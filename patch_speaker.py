import sys
path = "C:\\voice-assistant\\voicechat.py" if len(sys.argv) < 2 else sys.argv[1]
src = open(path, encoding="utf-8").read()
if "speaker.is_me" in src:
    print("Already patched. Nothing to do.")
    sys.exit()

REC_OLD = '            audio = record_utterance(INACTIVITY if mode == "active" else None)\n'
REC_NEW = '''            if mode != LAST_MODE[0]:
                LAST_MODE[0] = mode
                IDLE[0] = time.time()
            if mode == "active" and time.time() - IDLE[0] > INACTIVITY:
                audio = None          # quiet for too long (noise and other voices do not count)
            else:
                audio = record_utterance(
                    max(1.0, INACTIVITY - (time.time() - IDLE[0])) if mode == "active" else None)
'''

TR_OLD = '            text, lang = transcribe(audio, "en" if mode == "standby" else None)\n'
TR_NEW = '''            ok, spk = speaker.is_me(audio)
            if not ok:
                print(f"[voice] ignored, not you (score {spk:.2f})")
                continue
            if spk is not None:
                print(f"[voice] you ({spk:.2f})")
            IDLE[0] = time.time()
            text, lang = transcribe(audio, "en" if mode == "standby" else None)
'''

WAKE_OLD = '''        while True:
            data, _ = s.read(1280)
            scores = WAKE.predict(np.frombuffer(bytes(data), dtype=np.int16))
            if scores and max(scores.values()) >= WAKE_THRESHOLD:
                break
'''
WAKE_NEW = '''        recent = collections.deque(maxlen=25)          # the last ~2 seconds
        while True:
            data, _ = s.read(1280)
            frame = np.frombuffer(bytes(data), dtype=np.int16)
            recent.append(frame)
            scores = WAKE.predict(frame)
            if scores and max(scores.values()) >= WAKE_THRESHOLD:
                clip = np.concatenate(list(recent)).astype(np.float32) / 32768
                ok, spk = speaker.is_me(clip, wake=True)
                if ok:
                    break
                print(f"[WUW] heard, but not your voice (score {spk:.2f}), ignoring")
                try:
                    WAKE.reset()
                except Exception:
                    pass
                recent.clear()
'''

edits = [
 ("import modes, tools, cadtools",
  "import speaker   # voiceprint check: only your voice is accepted\nimport modes, tools, cadtools"),
 ('TEXT = "--text" in sys.argv\n',
  'TEXT = "--text" in sys.argv\n'
  'IDLE = [0.0]          # when you were last heard (for the auto-standby timer)\n'
  'LAST_MODE = [None]\n'
  'if not TEXT:\n    speaker.preload()\n'),
 ("    vad = webrtcvad.Vad(2)\n", "    vad = webrtcvad.Vad(3)      # 3 = strictest about background noise\n"),
 (REC_OLD, REC_NEW),
 (TR_OLD, TR_NEW),
 ("    text, _ = transcribe(audio)\n",
  "    if not speaker.is_me(audio)[0]:\n        return False\n    text, _ = transcribe(audio)\n"),
]
if "def wait_for_wake" in src:
    edits.append((WAKE_OLD, WAKE_NEW))
else:
    print("Note: no instant WUW engine in this file, so the voice check applies to commands only.")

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