#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DroidFish patches: Maia3 ONNX engine, pro UCI options, lc0 args, battles."""
import re, sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
log = []

def load(rel):
    p = ROOT / rel
    if not p.is_file():
        sys.exit(f"NO FILE: {rel}")
    return p, p.read_text(encoding="utf-8")

def save(p, old, new, tag):
    if new != old:
        p.write_text(new, encoding="utf-8")
        log.append(tag)

def sub(t, old, new):
    if old in t: return t.replace(old, new)
    if new in t: return t
    sys.exit(f"NOT FOUND: {old[:70]!r}")

def resub(t, pat, new, flags=0):
    out, n = re.subn(pat, new, t, flags=flags)
    if n == 0 and new not in t:
        sys.exit(f"NOT FOUND (re): {pat[:70]}")
    return out

def write(rel, content, tag):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    log.append(tag)

# ---------- 1. gradle: minSdk, ORT, ABI, ndk, no copyToAssets ----------
p, t = load("DroidFishApp/build.gradle")
o = t
t = sub(t, "minSdkVersion 16", "minSdkVersion 21")
if "ndkVersion" not in t:
    t = sub(t, "compileSdkVersion 28", 'compileSdkVersion 28\n    ndkVersion "23.1.7779620"')
t = resub(t, r'testInstrumentationRunner "androidx\.test\.runner\.AndroidJUnitRunner"',
          'ndk { abiFilters \'arm64-v8a\' }\n        testInstrumentationRunner "androidx.test.runner.AndroidJUnitRunner"')
if "onnxruntime" not in t:
    t = sub(t, "implementation 'com.caverock:androidsvg-aar:1.4'",
            "implementation 'com.caverock:androidsvg-aar:1.4'\n    implementation 'com.microsoft.onnxruntime:onnxruntime-android:1.16.3'")
if "aaptOptions" not in t:
    t = sub(t, "lintOptions {", "aaptOptions { noCompress 'onnx' }\n    lintOptions {")
i = t.find("task copyToAssets")
if i >= 0:
    t = t[:i].rstrip() + "\n"
save(p, o, t, "build.gradle")

# ---------- 2. Android.mk / Application.mk ----------
p, t = load("DroidFishApp/src/main/cpp/Android.mk")
save(p, t, t.replace("include src/main/cpp/stockfish/Android.mk\n", ""), "Android.mk")
p, t = load("DroidFishApp/src/main/cpp/Application.mk")
save(p, t, sub(t, "APP_ABI := all", "APP_ABI := arm64-v8a"), "Application.mk")

# ---------- 3. UCIEngineBase: proMode + maia3 dispatch ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/UCIEngineBase.java")
o = t
t = resub(t, r'if \("cuckoochess"\.equals\(engine\)\)\s*\n\s*return new CuckooChessEngine\(\);',
          'if ("cuckoochess".equals(engine))\n            return new CuckooChessEngine();\n        else if ("maia3".equals(engine))\n            return new Maia3Engine();')
t = resub(t, r'protected boolean editableOption\(String name\) \{.*?\n    \}',
          '/** Pro mode: expose all UCI options (incl. UCI_*) in the options dialog. */\n'
          '    public static boolean proMode = true;\n'
          '\n'
          '    private static final String[] MANAGED_OPTS = { "hash", "ponder", "multipv",\n'
          '            "gaviotatbpath", "syzygypath" };\n'
          '\n'
          '    protected boolean editableOption(String name) {\n'
          '        name = name.toLowerCase(Locale.US);\n'
          '        if (java.util.Arrays.asList(MANAGED_OPTS).contains(name))\n'
          '            return false;\n'
          '        if (name.equals("uci_limitstrength") || name.equals("uci_elo"))\n'
          '            return false;\n'
          '        if (name.startsWith("uci_"))\n'
          '            return proMode;\n'
          '        return true;\n'
          '    }', flags=re.DOTALL)
save(p, o, t, "UCIEngineBase")

# ---------- 4. ExternalEngine: command line args from <engine>.args ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/ExternalEngine.java")
o = t
t = sub(t, "ProcessBuilder pb = new ProcessBuilder(exePath);",
        "java.util.List<String> cmd = new java.util.ArrayList<>(readArgs());\n"
        "            cmd.add(0, exePath);\n"
        "            storedArgsStamp = argsStamp();\n"
        "            ProcessBuilder pb = new ProcessBuilder(cmd);")
t = sub(t, "public boolean optionsOk(EngineOptions engineOptions) {",
        "private long storedArgsStamp = -1;\n"
        "\n"
        "    /** Read engine command line arguments from <engine>.args, one per line. */\n"
        "    private java.util.List<String> readArgs() {\n"
        "        java.util.List<String> args = new java.util.ArrayList<>();\n"
        "        File f = new File(engineFileName.getAbsolutePath() + \".args\");\n"
        "        try (BufferedReader br = new BufferedReader(\n"
        "                new InputStreamReader(new FileInputStream(f), \"UTF-8\"))) {\n"
        "            String line;\n"
        "            while ((line = br.readLine()) != null) {\n"
        "                line = line.trim();\n"
        "                if (!line.isEmpty() && !line.startsWith(\"#\"))\n"
        "                    args.add(line);\n"
        "            }\n"
        "        } catch (IOException ignore) {\n"
        "        }\n"
        "        return args;\n"
        "    }\n"
        "\n"
        "    private long argsStamp() {\n"
        "        File f = new File(engineFileName.getAbsolutePath() + \".args\");\n"
        "        return f.exists() ? f.length() * 31 + f.lastModified() : 0;\n"
        "    }\n"
        "\n"
        "    @Override\n"
        "    public boolean optionsOk(EngineOptions engineOptions) {")
t = resub(t, r'if \(!optionsInitialized\)\s*\n\s*return true;\s*\n\s*if \(hashMB',
          'if (!optionsInitialized)\n            return true;\n        if (argsStamp() != storedArgsStamp)\n            return false;\n        if (hashMB')
save(p, o, t, "ExternalEngine args")

# ---------- 5. DroidComputerPlayer: per-side search limits ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/DroidComputerPlayer.java")
o = t
t = sub(t, "private EngineState engineState = new EngineState();",
        'private String whiteSearchLimit = "";\n'
        '    private String blackSearchLimit = "";\n'
        '    /** "nodes N", "depth N", "movetime N", or empty = clock. */\n'
        '    public final void setSearchLimits(String white, String black) {\n'
        '        whiteSearchLimit = white.trim();\n'
        '        blackSearchLimit = black.trim();\n'
        '    }\n'
        '\n'
        '    private EngineState engineState = new EngineState();')
m = re.search(r"StringBuilder goStr = new StringBuilder\(96\);.*?"
              r"uciEngine\.writeLineToEngine\(goStr\.toString\(\)\);", t, re.DOTALL)
if not m:
    sys.exit("NOT FOUND: go-block")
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
save(p, o, t, "DroidComputerPlayer limits")

# ---------- 6. DroidChessController: limits + per-side engine ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/gamelogic/DroidChessController.java")
o = t
t = sub(t, "private int numPV = 1;",
        'private int numPV = 1;\n'
        '    private String whiteSearchLimit = "";\n'
        '    private String blackSearchLimit = "";\n'
        '    private String engineBlack = "";')
t = sub(t, "computerPlayer.setBookOptions(bookOptions);",
        "computerPlayer.setBookOptions(bookOptions);\n            computerPlayer.setSearchLimits(whiteSearchLimit, blackSearchLimit);")
t = sub(t, "public final synchronized void setMultiPVMode(int numPV) {",
        'public final synchronized void setSearchLimits(String white, String black) {\n'
        '        whiteSearchLimit = white;\n'
        '        blackSearchLimit = black;\n'
        '        if (computerPlayer != null)\n'
        '            computerPlayer.setSearchLimits(white, black);\n'
        '    }\n'
        '\n'
        '    /** Engine for black moves; empty = same as white engine. */\n'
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
        '    public final synchronized void setMultiPVMode(int numPV) {')
t = resub(t, r"game\.haveDrawOffer\(\), engine, numPV\);",
          "game.haveDrawOffer(), engineForSide(game.currPos().whiteMove), numPV);")
t = resub(t, r"gui\.ponderMode\(\), fPonderMove,\s*engine, getEloToUse\(\)\);",
          "gui.ponderMode(), fPonderMove,\n            engineForSide(currPos.whiteMove ^ (fPonderMove != null)), getEloToUse());")
save(p, o, t, "DroidChessController")

# ---------- 7. DroidFish: defaults, maia3 in UI, proMode pref, engineBlack ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/DroidFish.java")
o = t
t = t.replace('getString("engine", "stockfish")', 'getString("engine", "cuckoochess")')
t = t.replace('engine = "stockfish";', 'engine = "cuckoochess";')
t = resub(t, r'[ \t]*ids\.add\("stockfish"\);[^\n]*\n', "")
t = resub(t, r'"stockfish"\.equals\(name\)\s*\|\|\s*', "")
t = resub(t, r'if \(!"stockfish"\.equals\(engine\) && !"cuckoochess"\.equals\(engine\)\s*\n\s*engine = "(?:stockfish|cuckoochess)";',
          'if (!"maia3".equals(engine) && !"cuckoochess".equals(engine))\n                engine = "cuckoochess";')
t = sub(t, 'ids.add("cuckoochess"); items.add(getString(R.string.cuckoochess_engine));',
        'ids.add("cuckoochess"); items.add(getString(R.string.cuckoochess_engine));\n        ids.add("maia3"); items.add("Maia3 (NN)");')
t = resub(t, r'eName = getString\("cuckoochess"\.equals\(engine\) \?[\s\S]*?R\.string\.stockfish_engine\);',
          'if ("maia3".equals(engine)) {\n            eName = "Maia3";\n        } else {\n            eName = getString("cuckoochess".equals(engine) ?\n                    R.string.cuckoochess_engine :\n                    R.string.stockfish_engine);\n        }')
t = sub(t, "ctrl.setMultiPVMode(numPV);",
        "ctrl.setMultiPVMode(numPV);\n"
        "        org.petero.droidfish.engine.UCIEngineBase.proMode =\n"
        "                settings.getBoolean(\"proEngineOptions\", true);\n"
        '        ctrl.setSearchLimits(settings.getString("whiteSearchLimit", ""),\n'
        '                settings.getString("blackSearchLimit", ""));\n'
        '        setEngineBlackFromPrefs();')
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
save(p, o, t, "DroidFish")

# ---------- 8. preferences.xml ----------
p, t = load("DroidFishApp/src/main/res/xml/preferences.xml")
o = t
frag = ('    <CheckBoxPreference android:key="proEngineOptions"\n'
        '        android:title="Pro engine options"\n'
        '        android:summary="Show all UCI options (incl. UCI_*) in engine options dialog"\n'
        '        android:defaultValue="true" />\n'
        '    <EditTextPreference android:key="whiteSearchLimit"\n'
        '        android:title="White search limit"\n'
        '        android:summary="nodes 1000000 / depth 20 / movetime 5000 / empty = clock"\n'
        '        android:defaultValue="" />\n'
        '    <EditTextPreference android:key="blackSearchLimit"\n'
        '        android:title="Black search limit"\n'
        '        android:summary="nodes 100000 / depth 18 / movetime 3000 / empty = clock"\n'
        '        android:defaultValue="" />\n'
        '    <EditTextPreference android:key="engineBlack"\n'
        '        android:title="Black engine (empty = same as white)"\n'
        '        android:summary="File name in DroidFish/uci or full path"\n'
        '        android:defaultValue="" />\n')
i = t.rfind("</PreferenceScreen>")
if i < 0:
    sys.exit("NOT FOUND: </PreferenceScreen>")
t = t[:i] + frag + t[i:]
save(p, o, t, "preferences.xml")

# ---------- 9. Maia3Engine.java ----------
JAVA = r'''package org.petero.droidfish.engine;

import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtSession;

import android.os.Environment;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Locale;
import java.util.Random;

import org.petero.droidfish.DroidFishApp;
import org.petero.droidfish.EngineOptions;
import org.petero.droidfish.gamelogic.ChessParseError;
import org.petero.droidfish.gamelogic.Move;
import org.petero.droidfish.gamelogic.MoveGen;
import org.petero.droidfish.gamelogic.Piece;
import org.petero.droidfish.gamelogic.Position;
import org.petero.droidfish.gamelogic.TextIO;

/** Maia-3 chess engine running in-process through ONNX Runtime. */
public class Maia3Engine extends UCIEngineBase {
    private static final int HISTORY = 8;
    private static final int VOCAB = 4352;
    private static final int TDIM = 12 * HISTORY + 1;

    private final LocalPipe guiToEngine = new LocalPipe();
    private final LocalPipe engineToGui = new LocalPipe();
    private Thread engineThread;
    private final Random rnd = new Random();

    private OrtEnvironment env;
    private OrtSession session;
    private long sessionStamp = -1;

    private int threads = 2;
    private float temperature = 1.0f;
    private float topP = 1.0f;
    private int selfElo = 1500;
    private int oppoElo = 1500;
    private boolean limitStrength = false;
    private int uciElo = 1500;
    private int multiPV = 3;
    private String weightsFile = "";

    private String fenStr = TextIO.startPosFEN;
    private ArrayList<String> uciMoves = new ArrayList<>();
    private boolean pendingSearch = false;
    private String pendingBest = null;
    private boolean quit = false;

    @Override
    protected void startProcess() {
        engineThread = new Thread(this::mainLoop);
        engineThread.setPriority(Thread.NORM_PRIORITY - 1);
        engineThread.start();
    }

    @Override
    protected File getOptionsFile() {
        return new File(Environment.getExternalStorageDirectory(),
                "/DroidFish/uci/maia3.ini");
    }

    @Override
    public boolean optionsOk(EngineOptions engineOptions) {
        return true;
    }

    @Override
    public String readLineFromEngine(int timeoutMillis) {
        if ((engineThread != null) && !engineThread.isAlive())
            return null;
        return engineToGui.readLine(timeoutMillis);
    }

    @Override
    public void writeLineToEngine(String data) {
        guiToEngine.addLine(data);
    }

    @Override
    public void shutDown() {
        super.shutDown();
        guiToEngine.close();
    }

    private void mainLoop() {
        String line;
        while ((line = guiToEngine.readLine()) != null) {
            handleCommand(line);
            if (quit)
                break;
        }
        closeSession();
    }

    private void handleCommand(String cmdLine) {
        String[] tokens = cmdLine.trim().split("\\s+");
        if (tokens.length == 0)
            return;
        String cmd = tokens[0];
        if (cmd.equals("uci")) {
            engineToGui.printLine("id name Maia3 (ONNX)");
            engineToGui.printLine("id author CSSLab, DroidFish port");
            engineToGui.printLine("option name WeightsFile type string default ");
            engineToGui.printLine("option name Threads type spin default 2 min 1 max 8");
            engineToGui.printLine("option name Temperature type string default 1.0");
            engineToGui.printLine("option name TopP type string default 1.0");
            engineToGui.printLine("option name SelfElo type spin default 1500 min 0 max 5000");
            engineToGui.printLine("option name OppoElo type spin default 1500 min 0 max 5000");
            engineToGui.printLine("option name UCI_LimitStrength type check default false");
            engineToGui.printLine("option name UCI_Elo type spin default 1500 min 0 max 5000");
            engineToGui.printLine("option name MultiPV type spin default 3 min 1 max 20");
            engineToGui.printLine("option name Ponder type check default false");
            engineToGui.printLine("uciok");
        } else if (cmd.equals("isready")) {
            ensureSession();
            engineToGui.printLine("readyok");
        } else if (cmd.equals("setoption")) {
            cmdSetoption(cmdLine);
        } else if (cmd.equals("ucinewgame")) {
            fenStr = TextIO.startPosFEN;
            uciMoves.clear();
            pendingSearch = false;
        } else if (cmd.equals("position")) {
            cmdPosition(tokens);
        } else if (cmd.equals("go")) {
            cmdGo(tokens);
        } else if (cmd.equals("stop")) {
            if (pendingSearch) {
                pendingSearch = false;
                engineToGui.printLine("bestmove " + pendingBest);
            }
        } else if (cmd.equals("ponderhit")) {
            // Not supported; ignored.
        } else if (cmd.equals("quit")) {
            quit = true;
        }
    }

    private void cmdSetoption(String line) {
        String[] tokens = line.trim().split("\\s+");
        StringBuilder name = new StringBuilder();
        StringBuilder value = new StringBuilder();
        int i = 1;
        while (i < tokens.length && !tokens[i].equals("name"))
            i++;
        i++;
        for (; i < tokens.length && !tokens[i].equals("value"); i++) {
            if (name.length() > 0) name.append(' ');
            name.append(tokens[i]);
        }
        if (i < tokens.length) {
            i++;
            for (; i < tokens.length; i++) {
                if (value.length() > 0) value.append(' ');
                value.append(tokens[i]);
            }
        }
        String n = name.toString().toLowerCase(Locale.US);
        String v = value.toString();
        if (v.equals("<empty>"))
            v = "";
        try {
            if (n.equals("threads")) threads = Integer.parseInt(v);
            else if (n.equals("temperature")) temperature = Float.parseFloat(v);
            else if (n.equals("topp")) topP = Float.parseFloat(v);
            else if (n.equals("selfelo")) selfElo = Integer.parseInt(v);
            else if (n.equals("oppoelo")) oppoElo = Integer.parseInt(v);
            else if (n.equals("uci_limitstrength")) limitStrength = v.equals("true");
            else if (n.equals("uci_elo")) uciElo = Integer.parseInt(v);
            else if (n.equals("multipv")) multiPV = Math.max(1, Math.min(20, Integer.parseInt(v)));
            else if (n.equals("weightsfile")) weightsFile = v;
        } catch (NumberFormatException ignore) {
        }
    }

    private void cmdPosition(String[] tokens) {
        int i = 1;
        if (i < tokens.length && tokens[i].equals("startpos")) {
            fenStr = TextIO.startPosFEN;
            i++;
        } else if (i < tokens.length && tokens[i].equals("fen")) {
            i++;
            StringBuilder sb = new StringBuilder();
            while (i < tokens.length && !tokens[i].equals("moves"))
                sb.append(tokens[i++]).append(' ');
            fenStr = sb.toString().trim();
        } else {
            return;
        }
        uciMoves.clear();
        if (i < tokens.length && tokens[i].equals("moves")) {
            i++;
            while (i < tokens.length)
                uciMoves.add(tokens[i++]);
        }
        pendingSearch = false;
    }

    private void cmdGo(String[] tokens) {
        boolean infinite = Arrays.asList(tokens).contains("infinite");
        ArrayList<Move> searchMoves = null;
        for (int i = 0; i < tokens.length; i++)
            if (tokens[i].equals("searchmoves")) {
                searchMoves = new ArrayList<>();
                for (int j = i + 1; j < tokens.length; j++) {
                    Move m = TextIO.UCIstringToMove(tokens[j]);
                    if (m != null)
                        searchMoves.add(m);
                }
                break;
            }
        ensureSession();
        if (session == null) {
            engineToGui.printLine("bestmove 0000");
            return;
        }
        Position pos;
        try {
            pos = TextIO.readFEN(fenStr);
        } catch (ChessParseError e) {
            engineToGui.printLine("bestmove 0000");
            return;
        }
        for (String ms : uciMoves) {
            Move m = TextIO.UCIstringToMove(ms);
            if (m == null || !TextIO.isValid(pos, m))
                break;
            pos.makeMove(m, new org.petero.droidfish.gamelogic.UndoInfo());
        }
        ArrayList<Move> legal = new MoveGen().legalMoves(pos);
        if (searchMoves != null) {
            ArrayList<Move> f = new ArrayList<>();
            for (Move m : legal)
                if (searchMoves.contains(m))
                    f.add(m);
            legal = f;
        }
        if (legal.isEmpty()) {
            engineToGui.printLine("bestmove 0000");
            return;
        }
        ArrayDeque<float[]> frames = buildFrames(pos);
        try {
            float[] logits = runPolicy(frames);
            boolean[] ok = new boolean[VOCAB];
            for (Move m : legal)
                ok[moveIndex(pos, m)] = true;
            int chosen = sample(logits, ok);
            Move best = moveFromIndex(pos, chosen, legal);
            ArrayList<Move> cands = topCandidates(logits, ok, legal,
                    Math.min(multiPV, legal.size()));
            int[] wdls = runValueBatch(pos, frames, cands);
            for (int r = 0; r < cands.size(); r++) {
                int win = wdls[r * 3], draw = wdls[r * 3 + 1], loss = wdls[r * 3 + 2];
                engineToGui.printLine("info depth 1 multipv %d score cp %d pv %s",
                        r + 1, cpFromWdl(win, draw, loss),
                        TextIO.moveToUCIString(cands.get(r)));
            }
            String bm = TextIO.moveToUCIString(best);
            if (infinite) {
                pendingBest = bm;
                pendingSearch = true;
            } else {
                engineToGui.printLine("bestmove " + bm);
            }
        } catch (Exception e) {
            engineToGui.printLine("info string Maia3 error: " + e.getMessage());
            engineToGui.printLine("bestmove " + TextIO.moveToUCIString(legal.get(0)));
        }
    }

    // ---------------- neural core ----------------

    private int effSelfElo() { return limitStrength ? uciElo : selfElo; }
    private int effOppoElo() { return limitStrength ? uciElo : oppoElo; }

    private ArrayDeque<float[]> buildFrames(Position finalPos) {
        ArrayDeque<float[]> frames = new ArrayDeque<>();
        Position p;
        try {
            p = TextIO.readFEN(fenStr);
        } catch (ChessParseError e) {
            frames.add(tokenize(finalPos));
            return frames;
        }
        frames.add(tokenize(p));
        for (String ms : uciMoves) {
            Move m = TextIO.UCIstringToMove(ms);
            if (m == null || !TextIO.isValid(p, m))
                break;
            p.makeMove(m, new org.petero.droidfish.gamelogic.UndoInfo());
            frames.add(tokenize(p));
            while (frames.size() > HISTORY)
                frames.pollFirst();
        }
        return frames;
    }

    private static final int[] MAIA_TYPE = new int[Piece.nPieceTypes];
    static {
        MAIA_TYPE[Piece.WPAWN] = MAIA_TYPE[Piece.BPAWN] = 1;
        MAIA_TYPE[Piece.WKNIGHT] = MAIA_TYPE[Piece.BKNIGHT] = 2;
        MAIA_TYPE[Piece.WBISHOP] = MAIA_TYPE[Piece.BBISHOP] = 3;
        MAIA_TYPE[Piece.WROOK] = MAIA_TYPE[Piece.BROOK] = 4;
        MAIA_TYPE[Piece.WQUEEN] = MAIA_TYPE[Piece.BQUEEN] = 5;
        MAIA_TYPE[Piece.WKING] = MAIA_TYPE[Piece.BKING] = 6;
    }

    /** 64x12 one-hot frame in Maia perspective (mirrored when black to move). */
    private static float[] tokenize(Position pos) {
        float[] t = new float[64 * 12];
        boolean blackFrame = !pos.whiteMove;
        for (int sq = 0; sq < 64; sq++) {
            int p = pos.getPiece(sq);
            if (p == Piece.EMPTY)
                continue;
            int s = blackFrame ? (sq ^ 56) : sq;
            boolean own = Piece.isWhite(p) == !blackFrame;
            int ch = MAIA_TYPE[p] - 1 + (own ? 0 : 6);
            t[s * 12 + ch] = 1f;
        }
        return t;
    }

    private static float[][][] tokensTensor(ArrayDeque<float[]> framesIn, int batchExtra,
            ArrayList<ArrayDeque<float[]>> batchFrames) {
        int batch = 1 + batchExtra;
        float[][][] x = new float[batch][64][TDIM];
        ArrayList<ArrayDeque<float[]>> list = new ArrayList<>();
        list.add(framesIn);
        if (batchFrames != null)
            list.addAll(batchFrames);
        for (int b = 0; b < batch; b++) {
            ArrayDeque<float[]> fr = list.get(b);
            float[][] padded = new float[HISTORY][];
            int n = fr.size();
            int k = 0;
            for (float[] f : fr)
                padded[HISTORY - n + k++] = f;
            float[] first = padded[HISTORY - n];
            for (int i = 0; i < HISTORY - n; i++)
                padded[i] = first;
            for (int h = 0; h < HISTORY; h++)
                for (int sq = 0; sq < 64; sq++)
                    System.arraycopy(padded[h], 0, x[b][sq], h * 12, 12);
        }
        return x;
    }

    private float[] runPolicy(ArrayDeque<float[]> frames) throws Exception {
        float[][][] x = tokensTensor(frames, 0, null);
        long[] se = { effSelfElo() };
        long[] oe = { effOppoElo() };
        try (OnnxTensor tX = OnnxTensor.createTensor(env, x);
             OnnxTensor tS = OnnxTensor.createTensor(env, se);
             OnnxTensor tO = OnnxTensor.createTensor(env, oe)) {
            java.util.HashMap<String, OnnxTensor> in = new java.util.HashMap<>();
            in.put("tokens", tX);
            in.put("self_elos", tS);
            in.put("oppo_elos", tO);
            try (OrtSession.Result res = session.run(in)) {
                return ((float[][][]) res.get(0).getValue())[0];
            }
        }
    }

    /** WDL (win,draw,loss permille, mover perspective) for each candidate. */
    private int[] runValueBatch(Position pos, ArrayDeque<float[]> frames,
            ArrayList<Move> cands) throws Exception {
        int k = cands.size();
        int[] out = new int[k * 3];
        if (k == 0)
            return out;
        ArrayList<ArrayDeque<float[]>> batch = new ArrayList<>();
        for (Move m : cands) {
            Position p2 = new Position(pos);
            p2.makeMove(m, new org.petero.droidfish.gamelogic.UndoInfo());
            ArrayDeque<float[]> fr = new ArrayDeque<>(frames);
            while (fr.size() >= HISTORY)
                fr.pollFirst();
            fr.add(tokenize(p2));
            batch.add(fr);
        }
        float[][][] x = tokensTensor(frames, k, batch);
        long[] se = new long[k];
        long[] oe = new long[k];
        for (int i = 0; i < k; i++) {
            se[i] = effOppoElo();   // side to move after our move is opponent
            oe[i] = effSelfElo();
        }
        try (OnnxTensor tX = OnnxTensor.createTensor(env, x);
             OnnxTensor tS = OnnxTensor.createTensor(env, se);
             OnnxTensor tO = OnnxTensor.createTensor(env, oe)) {
            java.util.HashMap<String, OnnxTensor> in = new java.util.HashMap<>();
            in.put("tokens", tX);
            in.put("self_elos", tS);
            in.put("oppo_elos", tO);
            try (OrtSession.Result res = session.run(in)) {
                float[][][] v = (float[][][]) res.get(1).getValue();
                for (int i = 0; i < k; i++) {
                    float[] sm = softmax3(v[i]);
                    // sm = [loss, draw, win] of side to move (opponent).
                    out[i * 3] = Math.round(sm[0] * 1000);     // our win
                    out[i * 3 + 1] = Math.round(sm[1] * 1000); // draw
                    out[i * 3 + 2] = Math.round(sm[2] * 1000); // our loss
                }
            }
        }
        return out;
    }

    private static float[] softmax3(float[] logits) {
        float max = Math.max(logits[0], Math.max(logits[1], logits[2]));
        double e0 = Math.exp(logits[0] - max);
        double e1 = Math.exp(logits[1] - max);
        double e2 = Math.exp(logits[2] - max);
        double s = e0 + e1 + e2;
        return new float[] { (float)(e0 / s), (float)(e1 / s), (float)(e2 / s) };
    }

    private static int cpFromWdl(int win, int draw, int loss) {
        double p = (win + draw / 2.0) / 1000.0;
        p = Math.min(0.999, Math.max(0.001, p));
        return (int) Math.round(400 * Math.log10(p / (1 - p)));
    }

    private int sample(float[] logits, boolean[] ok) {
        float max = Float.NEGATIVE_INFINITY;
        for (int i = 0; i < VOCAB; i++)
            if (ok[i] && logits[i] > max)
                max = logits[i];
        double sum = 0;
        double[] pr = new double[VOCAB];
        for (int i = 0; i < VOCAB; i++)
            if (ok[i]) {
                pr[i] = Math.exp((logits[i] - max) / Math.max(1e-6, temperature));
                sum += pr[i];
            }
        for (int i = 0; i < VOCAB; i++)
            pr[i] /= sum;
        if (topP < 1.0) {
            Integer[] idx = new Integer[VOCAB];
            for (int i = 0; i < VOCAB; i++) idx[i] = i;
            Arrays.sort(idx, (a, b) -> Double.compare(pr[b], pr[a]));
            double cum = 0;
            double keep = 0;
            for (int i : idx) {
                if (!ok[i]) continue;
                cum += pr[i];
                keep += pr[i];
                if (cum >= topP) break;
            }
            for (int i = 0; i < VOCAB; i++)
                pr[i] = pr[i] / keep;
        }
        double r = rnd.nextDouble();
        double acc = 0;
        for (int i = 0; i < VOCAB; i++) {
            acc += pr[i];
            if (r <= acc)
                return i;
        }
        for (int i = VOCAB - 1; i >= 0; i--)
            if (ok[i])
                return i;
        return 0;
    }

    private ArrayList<Move> topCandidates(float[] logits, boolean[] ok,
            ArrayList<Move> legal, int k) {
        ArrayList<Move> ret = new ArrayList<>();
        boolean[] used = new boolean[legal.size()];
        for (int n = 0; n < k; n++) {
            int bestJ = -1;
            float bestV = Float.NEGATIVE_INFINITY;
            for (int j = 0; j < legal.size(); j++) {
                if (used[j])
                    continue;
                float v = logits[moveIndex2(legal.get(j))];
                if (v > bestV) {
                    bestV = v;
                    bestJ = j;
                }
            }
            if (bestJ < 0)
                break;
            used[bestJ] = true;
            ret.add(legal.get(bestJ));
        }
        return ret;
    }

    private int lastPosWhiteMove = -1;
    private int moveIndex2(Move m) {
        return m.from * 64 + m.to; // placeholder, replaced below
    }

    /** Index in Maia move vocabulary for a move in a position (perspective applied). */
    static int moveIndex(Position pos, Move m) {
        int from = m.from, to = m.to;
        if (!pos.whiteMove) {
            from ^= 56;
            to ^= 56;
        }
        if (m.promoteTo != Piece.EMPTY) {
            int pc;
            switch (Piece.makeWhite(m.promoteTo)) {
                case Piece.WQUEEN:  pc = 0; break;
                case Piece.WROOK:   pc = 1; break;
                case Piece.WBISHOP: pc = 2; break;
                default:            pc = 3; break;
            }
            return 4096 + ((from & 7) * 8 + (to & 7)) * 4 + pc;
        }
        return from * 64 + to;
    }

    private static Move moveFromIndex(Position pos, int idx, ArrayList<Move> legal) {
        int from, to, promo = Piece.EMPTY;
        if (idx < 4096) {
            from = idx / 64;
            to = idx % 64;
        } else {
            int pc = idx - 4096;
            int ff = (pc / 4) / 8;
            int tf = (pc / 4) % 8;
            int p = pc % 4;
            from = 48 + ff;
            to = 56 + tf;
            switch (p) {
                case 0: promo = Piece.WQUEEN; break;
                case 1: promo = Piece.WROOK; break;
                case 2: promo = Piece.WBISHOP; break;
                default: promo = Piece.WKNIGHT; break;
            }
        }
        if (!pos.whiteMove) {
            from ^= 56;
            to ^= 56;
            if (promo != Piece.EMPTY)
                promo = Piece.makeBlack(promo);
        }
        for (Move m : legal)
            if (m.from == from && m.to == to && m.promoteTo == promo)
                return m;
        return legal.get(0);
    }

    // ---------------- session management ----------------

    private void ensureSession() {
        long stamp = threads * 31L + weightsFile.hashCode();
        if (session != null && stamp == sessionStamp)
            return;
        closeSession();
        try {
            String path = weightsFile;
            if (path.isEmpty() || !new File(path).isFile())
                path = copyAssetModel();
            if (path == null) {
                engineToGui.printLine("info string Maia3: no model available");
                return;
            }
            env = OrtEnvironment.getEnvironment();
            OrtSession.SessionOptions so = new OrtSession.SessionOptions();
            so.setIntraOpNumThreads(threads);
            session = env.createSession(path, so);
            sessionStamp = stamp;
        } catch (Exception e) {
            engineToGui.printLine("info string Maia3 session error: " + e.getMessage());
            session = null;
        }
    }

    private String copyAssetModel() {
        File dst = new File(DroidFishApp.getContext().getFilesDir(), "maia3.onnx");
        try {
            android.content.res.AssetFileDescriptor afd =
                    DroidFishApp.getContext().getAssets().openFd("maia3.onnx");
            long len = afd.getLength();
            afd.close();
            if (!dst.isFile() || dst.length() != len) {
                try (InputStream is = DroidFishApp.getContext().getAssets().open("maia3.onnx");
                     OutputStream os = new FileOutputStream(dst)) {
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = is.read(buf)) > 0)
                        os.write(buf, 0, n);
                }
            }
            return dst.getAbsolutePath();
        } catch (IOException e) {
            return null;
        }
    }

    private synchronized void closeSession() {
        try {
            if (session != null)
                session.close();
            if (env != null)
                env.close();
        } catch (Exception ignore) {
        }
        session = null;
        env = null;
        sessionStamp = -1;
    }
}
'''
write("DroidFishApp/src/main/java/org/petero/droidfish/engine/Maia3Engine.java",
      JAVA, "Maia3Engine.java")

# ---------- 10. ONNX export script ----------
EXPORT = r'''import argparse
import torch
import torch.nn.functional as F
from maia3.models import MHA
from maia3.model_registry import (resolve_model_spec, apply_model_config,
                                  resolve_checkpoint_path)
from maia3.uci import load_model


def manual_mha(self, query, key=None, value=None, need_weights=False,
               attn_mask=None, **kw):
    """Export-friendly MHA; also fixes the B>1 GAB bias bug."""
    mha = self.mha
    B, T, D = query.shape
    H, hd = mha.num_heads, D // mha.num_heads
    q, k, v = F.linear(query, mha.in_proj_weight, mha.in_proj_bias).chunk(3, dim=-1)
    q, k, v = [t.view(B, T, H, hd).transpose(1, 2) for t in (q, k, v)]
    s = (q @ k.transpose(-2, -1)) / (hd ** 0.5)
    if self.use_gab:
        s = s + self._sq_bias(query)
    elif self.use_relative_bias:
        s = s + self.relative_bias().unsqueeze(0)
    if attn_mask is not None:
        s = s + attn_mask.view(B, H, T, T)
    out = (torch.softmax(s, -1) @ v).transpose(1, 2).reshape(B, T, D)
    return mha.out_proj(out), None


ap = argparse.ArgumentParser()
ap.add_argument("--model", default="maia3-5m")
ap.add_argument("--out", default="maia3.onnx")
a = ap.parse_args()

spec = resolve_model_spec(a.model)
cfg = argparse.Namespace(device="cpu", trust_checkpoint=False, use_amp=False)
apply_model_config(cfg, spec)
cfg.checkpoint_path = resolve_checkpoint_path(spec)
model = load_model(cfg).eval()

tok = torch.zeros(1, 64, 12 * cfg.history + 1)
elo = torch.full((1,), 1500, dtype=torch.long)
with torch.no_grad():
    ref = model(tok, elo, elo)
    MHA.forward = manual_mha
    got = model(tok, elo, elo)
for r, g in zip(ref, got):
    d = (r - g).abs().max().item()
    print("rewrite diff", d)
    assert d < 1e-4

names = ["tokens", "self_elos", "oppo_elos",
         "logits_move", "logits_value", "logits_ponder"]
torch.onnx.export(model, (tok, elo, elo), a.out,
                  input_names=names[:3], output_names=names[3:],
                  dynamic_axes={n: {0: "batch"} for n in names},
                  opset_version=17, do_constant_folding=True)

import numpy as np
import onnxruntime as ort
sess = ort.InferenceSession(a.out, providers=["CPUExecutionProvider"])
o = sess.run(None, {"tokens": tok.numpy(), "self_elos": elo.numpy(),
                    "oppo_elos": elo.numpy()})
print("ORT diff", max(float(np.abs(x - y.detach().numpy()).max())
                       for x, y in zip(o, got)))
'''
write("tools/export_onnx.py", EXPORT, "tools/export_onnx.py")

print("\n".join(log) if log else "nothing to do")
