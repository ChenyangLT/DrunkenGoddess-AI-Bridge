import re, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dgai.installer import find_game_dir
game = find_game_dir()
if not game:
    raise SystemExit('game directory not found')
exe = game / 'Binaries' / 'Win64' / 'PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe'
data = exe.read_bytes()
os.makedirs('analysis', exist_ok=True)
asc = re.findall(rb'[\x20-\x7e]{5,}', data)
with open('analysis/exe_strings.txt', 'w', encoding='utf-8', errors='ignore') as f:
    for s in asc:
        try: f.write(s.decode('ascii') + '\n')
        except Exception: pass
print('ascii strings', len(asc))
utf16 = set()
for m in re.finditer(rb'(?:[\x20-\x7e]\x00){5,}', data):
    try: utf16.add(m.group().decode('utf-16le'))
    except Exception: pass
with open('analysis/exe_strings_utf16.txt', 'w', encoding='utf-8', errors='ignore') as f:
    for s in sorted(utf16): f.write(s + '\n')
print('utf16 strings', len(utf16))