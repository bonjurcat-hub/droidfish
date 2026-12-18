#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Патчи DroidFish. Идемпотентно. Запуск: python patch.py ."""
import re, sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
log = []

def load(rel):
    p = ROOT / rel
    if not p.is_file():
        sys.exit(f"НЕТ ФАЙЛА: {rel}")
    return p, p.read_text(encoding="utf-8")

def save(p, old, new, tag):
    if new != old:
        p.write_text(new, encoding="utf-8")
        log.append(tag)

def sub(t, old, new):
    if old in t: return t.replace(old, new)
    if new in t: return t                      # уже применено
    sys.exit(f"НЕ НАЙДЕНО: {old[:70]!r}")

def resub(t, pat, new):
    out, n = re.subn(pat, new, t)
    if n == 0 and new not in t:
        sys.exit(f"НЕ НАЙДЕНО (regex): {pat}")
    return out

# 1. нативка: убрать модуль Stockfish
p, t = load("DroidFishApp/src/main/cpp/Android.mk")
save(p, t, t.replace("include src/main/cpp/stockfish/Android.mk\n", ""),
     "Android.mk: убран stockfish")

# 2. один ABI
p, t = load("DroidFishApp/src/main/cpp/Application.mk")
save(p, t, sub(t, "APP_ABI := all", "APP_ABI := arm64-v8a"),
     "Application.mk: arm64-v8a")

# 3. gradle: обрезать хвост с copyToAssets, запиннить NDK
p, t = load("DroidFishApp/build.gradle")
orig = t
for marker in ("// Copy Stockfish executables", "task copyToAssets"):
    i = t.find(marker)
    if i >= 0:
        t = t[:i].rstrip() + "\n"
        break
if "ndkVersion" not in t:
    t = sub(t, "compileSdkVersion 28",
            'compileSdkVersion 28\n    ndkVersion "23.1.7779620"')
save(p, orig, t, "build.gradle: -copyToAssets, +ndkVersion")

# 4. DroidFish.java: дефолт cuckoochess, убрать stockfish из списка
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/DroidFish.java")
orig = t
t = t.replace('getString("engine", "stockfish")', 'getString("engine", "cuckoochess")')
t = t.replace('engine = "stockfish";', 'engine = "cuckoochess";')
t = resub(t, r'[ \t]*ids\.add\("stockfish"\);[^\n]*\n', "")
t = resub(t, r'"stockfish"\.equals\(name\)\s*\|\|\s*', "")
save(p, orig, t, "DroidFish.java: дефолт cuckoochess")

# 5. выкинуть сети и бинарники Stockfish из assets
for pat in ("DroidFishApp/src/main/assets/nn-*.nnue",
            "DroidFishApp/src/main/assets/*/stockfish*"):
    for f in ROOT.glob(pat):
        f.unlink()
        log.append(f"удалён {f.name}")

print("\n".join(log) if log else "всё уже применено")
