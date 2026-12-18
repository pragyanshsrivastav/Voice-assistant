import sys
path = "C:\\voice-assistant\\voicechat.py" if len(sys.argv) < 2 else sys.argv[1]
src = open(path, encoding="utf-8").read()
if "def greet():" in src:
    print("Already patched. Nothing to do.")
    sys.exit()

NEW_MAIN_START = '''def greet():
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
'''

# the old start of main() differs depending on which earlier patches you applied
old_main = None
for label in ("WAKE_LABEL", "NAME"):
    cand = ('def main():\n'
            '    mode = "active" if TEXT else "standby"\n'
            '    print("Text mode. Type \'exit program\' to quit." if TEXT\n'
            '          else f"Standby. Say \'{' + label + '}\' to start.")\n')
    if src.count(cand) == 1:
        old_main = cand
        break

edits = [
 ('TEXT = "--text" in sys.argv\n',
  'TEXT = "--text" in sys.argv\nUSER_NAME = "Pragyansh"      # how Friday greets you\n'),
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
if old_main is None:
    print("Edit 2: NOT applied (could not find the start of main())")
    ok = False
else:
    src = src.replace(old_main, NEW_MAIN_START)
    print("Edit 2: applied")

if ok:
    open(path, "w", encoding="utf-8").write(src)
    print("Done. voicechat.py updated.")
else:
    print("Nothing was written. Send me this output.")