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

# 6.Battle: per-side search limits
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/DroidComputerPlayer.java")
orig = t
t = sub(t, "private EngineState engineState = new EngineState();",
        'private String whiteSearchLimit = "";\n'
        '    private String blackSearchLimit = "";\n'
        '    /** "nodes N", "depth N", "movetime N", or empty = play on the clock. */\n'
        '    public final void setSearchLimits(String white, String black) {\n'
        '        whiteSearchLimit = white.trim();\n'
        '        blackSearchLimit = black.trim();\n'
        '    }\n'
        '\n'
        '    private EngineState engineState = new EngineState();')
m = re.search(r"StringBuilder goStr = new StringBuilder\(96\);.*?"
              r"uciEngine\.writeLineToEngine\(goStr\.toString\(\)\);", t, re.DOTALL)
if not m:
    sys.exit("НЕ НАЙДЕНО: go-блок в DroidComputerPlayer")
new_go = (
 'StringBuilder goStr = new StringBuilder(96);\n'
 'boolean limitWtm = sr.currPos.whiteMove ^ (sr.ponderMove != null);\n'
 'String searchLimit = limitWtm ? whiteSearchLimit : blackSearchLimit;\n'
 'if (searchLimit.length() > 0) {\n'
 'goStr.append("go ");\n'
 'goStr.append(searchLimit);\n'
 '} else {\n'
 'goStr.append(String.format(Locale.US, "go wtime %d btime %d", sr.wTime, sr.bTime));\n'
 'if (sr.wInc > 0)\n'
 'goStr.append(String.format(Locale.US, " winc %d", sr.wInc));\n'
 'if (sr.bInc > 0)\n'
 'goStr.append(String.format(Locale.US, " binc %d", sr.bInc));\n'
 'if (sr.movesToGo > 0)\n'
 'goStr.append(String.format(Locale.US, " movestogo %d", sr.movesToGo));\n'
 'if (sr.ponderMove != null)\n'
 'goStr.append(" ponder");\n'
 '}\n'
 'if (sr.searchMoves != null) {\n'
 'goStr.append(" searchmoves");\n'
 'for (Move m : sr.searchMoves) {\n'
 "goStr.append(' ');\n"
 'goStr.append(TextIO.moveToUCIString(m));\n'
 '}\n'
 '}\n'
 'uciEngine.writeLineToEngine(goStr.toString());')
t = t[:m.start()] + new_go + t[m.end():]
save(p, orig, t, "DroidComputerPlayer: per-side limits")

p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/gamelogic/DroidChessController.java")
orig = t
t = sub(t, "private int numPV = 1;",
        'private int numPV = 1;\n'
        '    private String whiteSearchLimit = "";\n'
        '    private String blackSearchLimit = "";')
t = sub(t, "computerPlayer.setBookOptions(bookOptions);",
        "computerPlayer.setBookOptions(bookOptions);\n"
        "            computerPlayer.setSearchLimits(whiteSearchLimit, blackSearchLimit);")
t = sub(t, "public final synchronized void setMultiPVMode(int numPV) {",
        'public final synchronized void setSearchLimits(String white, String black) {\n'
        '        whiteSearchLimit = white;\n'
        '        blackSearchLimit = black;\n'
        '        if (computerPlayer != null)\n'
        '            computerPlayer.setSearchLimits(white, black);\n'
        '    }\n'
        '\n'
        '    public final synchronized void setMultiPVMode(int numPV) {')
save(p, orig, t, "DroidChessController: setSearchLimits")

p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/DroidFish.java")
orig = t
t = sub(t, "ctrl.setMultiPVMode(numPV);",
        'ctrl.setMultiPVMode(numPV);\n'
        '        ctrl.setSearchLimits(settings.getString("whiteSearchLimit", ""),\n'
        '                settings.getString("blackSearchLimit", ""));')
save(p, orig, t, "DroidFish: read limits from prefs")

p, t = load("DroidFishApp/src/main/res/xml/preferences.xml")
orig = t
frag = ('    <EditTextPreference android:key="whiteSearchLimit"\n'
        '        android:title="White search limit"\n'
        '        android:summary="nodes 1000000 / depth 20 / movetime 5000 / empty = clock"\n'
        '        android:defaultValue="" />\n'
        '    <EditTextPreference android:key="blackSearchLimit"\n'
        '        android:title="Black search limit"\n'
        '        android:summary="nodes 100000 / depth 18 / movetime 3000 / empty = clock"\n'
        '        android:defaultValue="" />\n')
i = t.rfind("</PreferenceScreen>")
if i < 0:
    sys.exit("НЕ НАЙДЕНО: </PreferenceScreen>")
t = t[:i] + frag + t[i:]
save(p, orig, t, "preferences.xml: battle limits")

# 7. Битвы: свой движок на сторону
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/gamelogic/DroidChessController.java")
orig = t
t = sub(t, 'private String engine = "";',
        'private String engine = "";\n    private String engineBlack = "";')
t = sub(t, "/** Set engine strength. Restart computer thinking if appropriate. */",
        '/** Set engine for black moves; empty = same as white engine. */\n'
        '    public final synchronized void setEngineBlack(String engine) {\n'
        '        if (!engine.equals(this.engineBlack)) {\n'
        '            this.engineBlack = engine;\n'
        '            restartSearch();\n'
        '        }\n'
        '    }\n'
        '\n'
        '    private String engineForSide(boolean whiteToMove) {\n'
        '        if (engineBlack.isEmpty())\n'
        '            return engine;\n'
        '        return whiteToMove ? engine : engineBlack;\n'
        '    }\n'
        '\n'
        '    /** Set engine strength. Restart computer thinking if appropriate. */')
t = resub(t, r"game\.haveDrawOffer\(\), engine, numPV\);",
          "game.haveDrawOffer(), engineForSide(game.currPos().whiteMove), numPV);")
t = resub(t, r"gui\.ponderMode\(\), fPonderMove,\s*engine, getEloToUse\(\)\);",
          "gui.ponderMode(), fPonderMove,\n            engineForSide(currPos.whiteMove ^ (fPonderMove != null)), getEloToUse());")
save(p, orig, t, "DroidChessController: per-side engine")

p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/DroidFish.java")
orig = t
t = resub(t, r"String engine = settings\.getString\(\"engine\", \"cuckoochess\"\);\s*setEngine\(engine\);",
          "String engine = settings.getString(\"engine\", \"cuckoochess\");\n        setEngine(engine);\n        setEngineBlackFromPrefs();")
t = sub(t, "private void setEngineTitle(String engine, int elo) {",
        'private void setEngineBlackFromPrefs() {\n'
        '        String eb = settings.getString("engineBlack", "");\n'
        '        if (!storageAvailable())\n'
        '            eb = "";\n'
        '        else if (!eb.isEmpty() && !eb.contains("/"))\n'
        '            eb = Environment.getExternalStorageDirectory() + File.separator + engineDir + File.separator + eb;\n'
        '        ctrl.setEngineBlack(eb);\n'
        '    }\n'
        '\n'
        '    private void setEngineTitle(String engine, int elo) {')
save(p, orig, t, "DroidFish: black engine pref")

p, t = load("DroidFishApp/src/main/res/xml/preferences.xml")
orig = t
frag = ('    <EditTextPreference android:key="engineBlack"\n'
        '        android:title="Black engine (empty = same as white)"\n'
        '        android:summary="File name in DroidFish/uci or full path"\n'
        '        android:defaultValue="" />\n')
i = t.rfind("</PreferenceScreen>")
if i < 0:
    sys.exit("НЕ НАЙДЕНО: </PreferenceScreen>")
t = t[:i] + frag + t[i:]
save(p, orig, t, "preferences.xml: black engine")
