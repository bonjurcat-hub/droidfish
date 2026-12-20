#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DroidFish patches:
- Removes built-in Stockfish (keeps GTB, RTB, nativeutil).
- Adds in-process Maia3 ONNX engine (fixes sq*12 copy bug, float[][], batch k,
  moveIndex, top-p, argmax, no env.close(), real time/nodes/nps, per-slot .ini).
- Full Lc0 pro/hidden support (auto --show-hidden, Extra UCI setoptions,
  blocks ConfigFile, preserves binary name, captures stderr, >32-bit spin).
- Proper dual-engine battles (2 persistent players, per-side picker dialog,
  per-side .white.ini/.black.ini, per-side EditOptions & Elo, swap sides).
- Analysis-only WDL & MovesLeft text line + removes blocking engine Toast.
"""
import re
import sys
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
    if old in t:
        return t.replace(old, new)
    if new in t:
        return t
    sys.exit(f"NOT FOUND: {old[:80]!r}")


def resub(t, pat, new, flags=0):
    if new in t:
        return t
    out, n = re.subn(pat, lambda m: new, t, flags=flags)
    if n == 0:
        sys.exit(f"NOT FOUND (re): {pat[:80]}")
    return out


def write(rel, content, tag):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    log.append(tag)


# ---------- 1. DroidFishApp/build.gradle ----------
p, t = load("DroidFishApp/build.gradle")
o = t
t = sub(t, "minSdkVersion 16", "minSdkVersion 21")
if "ndkVersion" not in t:
    t = sub(t, "compileSdkVersion 28",
            'compileSdkVersion 28\n    ndkVersion "23.1.7779620"')
if "abiFilters" not in t:
    t = resub(t,
              r'testInstrumentationRunner "androidx\.test\.runner\.AndroidJUnitRunner"',
              "ndk { abiFilters 'arm64-v8a' }\n"
              '        testInstrumentationRunner "androidx.test.runner.AndroidJUnitRunner"')
if "onnxruntime" not in t:
    t = sub(t, "implementation 'com.caverock:androidsvg-aar:1.4'",
            "implementation 'com.caverock:androidsvg-aar:1.4'\n"
            "    implementation 'com.microsoft.onnxruntime:onnxruntime-android:1.16.3'")
if "aaptOptions" not in t:
    t = sub(t, "lintOptions {", "aaptOptions { noCompress 'onnx' }\n    lintOptions {")
marker = "// Copy Stockfish executables to assets directory"
i = t.find(marker)
if i < 0:
    i = t.find("task copyToAssets")
if i >= 0:
    t = t[:i].rstrip() + "\n"
save(p, o, t, "build.gradle")

# ---------- 2. Android.mk / Application.mk ----------
mk_path = ROOT / "DroidFishApp/src/main/cpp/Android.mk"
if mk_path.is_file():
    old_mk = mk_path.read_text(encoding="utf-8")
    new_mk = re.sub(r'include\s+\S*stockfish/Android\.mk\s*\n?', '', old_mk)
    save(mk_path, old_mk, new_mk, "Android.mk")

app_mk_path = ROOT / "DroidFishApp/src/main/cpp/Application.mk"
if app_mk_path.is_file():
    old_amk = app_mk_path.read_text(encoding="utf-8")
    new_amk = old_amk.replace("APP_ABI := all", "APP_ABI := arm64-v8a")
    save(app_mk_path, old_amk, new_amk, "Application.mk")

# ---------- 3. UCIEngineBase.java ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/UCIEngineBase.java")
o = t

t = sub(
    t,
    '    protected boolean isUCI;',
    '    protected boolean isUCI;\n'
    '    protected String slot = "main";',
)

t = resub(
    t,
    r'public static UCIEngine getEngine\(String engine,\s*EngineOptions engineOptions, Report report\) \{.*?\n    \}',
    'public static UCIEngine getEngine(String engine,\n'
    '                                      EngineOptions engineOptions, Report report) {\n'
    '        return getEngine(engine, engineOptions, "main", report);\n'
    '    }\n'
    '\n'
    '    public static UCIEngine getEngine(String engine,\n'
    '                                      EngineOptions engineOptions,\n'
    '                                      String slot, Report report) {\n'
    '        if ("cuckoochess".equals(engine) || "stockfish".equals(engine))\n'
    '            return new CuckooChessEngine();\n'
    '        else if ("maia3".equals(engine))\n'
    '            return new Maia3Engine(slot);\n'
    '        else if (EngineUtil.isOpenExchangeEngine(engine))\n'
    '            return new OpenExchangeEngine(engine, engineOptions.workDir, slot, report);\n'
    '        else if (EngineUtil.isNetEngine(engine))\n'
    '            return new NetworkEngine(engine, engineOptions, report);\n'
    '        else\n'
    '            return new ExternalEngine(engine, engineOptions.workDir, slot, report);\n'
    '    }',
    flags=re.DOTALL,
)

t = sub(
    t,
    '    @Override\n'
    '    public final void applyIniFile() {\n'
    '        File optionsFile = getOptionsFile();',
    '    /** Default (shared) options file used as fallback when no per-slot .ini exists yet. */\n'
    '    protected File getDefaultOptionsFile() {\n'
    '        return getOptionsFile();\n'
    '    }\n'
    '\n'
    '    /** Resolve per-side options file (<name>.white.ini / <name>.black.ini). */\n'
    '    protected final File resolveSlotOptionsFile(File baseIni) {\n'
    '        if (!"white".equals(slot) && !"black".equals(slot))\n'
    '            return baseIni;\n'
    '        String path = baseIni.getAbsolutePath();\n'
    '        if (path.endsWith(".ini"))\n'
    '            return new File(path.substring(0, path.length() - 4) + "." + slot + ".ini");\n'
    '        return new File(path + "." + slot + ".ini");\n'
    '    }\n'
    '\n'
    '    @Override\n'
    '    public final void applyIniFile() {\n'
    '        File optionsFile = getOptionsFile();\n'
    '        if (!optionsFile.exists()) {\n'
    '            File fallback = getDefaultOptionsFile();\n'
    '            if (fallback != null && fallback.exists())\n'
    '                optionsFile = fallback;\n'
    '        }',
)

t = resub(
    t,
    r'protected boolean editableOption\(String name\) \{.*?\n    \}',
    '/** Pro mode: expose extra UCI options (incl. UCI_ShowWDL etc.) & auto --show-hidden for Lc0. */\n'
    '    public static boolean proMode = true;\n'
    '\n'
    '    private static final String[] MANAGED_OPTS = {\n'
    '        "hash", "ponder", "multipv", "gaviotatbpath", "syzygypath",\n'
    '        "configfile", "uci_limitstrength", "uci_elo", "uci_analysemode",\n'
    '        "uci_chess960", "uci_engineabout"\n'
    '    };\n'
    '\n'
    '    protected boolean editableOption(String name) {\n'
    '        name = name.toLowerCase(Locale.US);\n'
    '        if (Arrays.asList(MANAGED_OPTS).contains(name))\n'
    '            return false;\n'
    '        if (name.startsWith("uci_"))\n'
    '            return proMode;\n'
    '        return true;\n'
    '    }',
    flags=re.DOTALL,
)

t = sub(
    t,
    '                } catch (NumberFormatException ignore) {\n'
    '                }',
    '                } catch (NumberFormatException ignore) {\n'
    '                    // Hidden Lc0 spin options may exceed 32-bit int; keep as string.\n'
    '                    option = new UCIOptions.StringOption(name, defVal);\n'
    '                }',
)
save(p, o, t, "UCIEngineBase.java")

# ---------- 4. OpenExchangeEngine.java ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/OpenExchangeEngine.java")
o = t
t = sub(
    t,
    '    public OpenExchangeEngine(String engine, String workDir, Report report) {\n'
    '        super(engine, workDir, report);\n'
    '    }',
    '    public OpenExchangeEngine(String engine, String workDir, Report report) {\n'
    '        super(engine, workDir, "main", report);\n'
    '    }\n'
    '\n'
    '    public OpenExchangeEngine(String engine, String workDir, String slot, Report report) {\n'
    '        super(engine, workDir, slot, report);\n'
    '    }',
)
t = t.replace("        new File(internalSFPath()).delete();\n", "")
save(p, o, t, "OpenExchangeEngine.java")

# ---------- 5. ExternalEngine.java ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/ExternalEngine.java")
o = t

t = sub(
    t,
    '    private File engineFileName;',
    '    private File engineFileName;\n'
    '    private boolean startedProMode = false;\n'
    '    private final StringBuilder lastStderr = new StringBuilder();',
)

t = sub(
    t,
    '    public ExternalEngine(String engine, String workDir, Report report) {\n'
    '        context = DroidFishApp.getContext();',
    '    public ExternalEngine(String engine, String workDir, Report report) {\n'
    '        this(engine, workDir, "main", report);\n'
    '    }\n'
    '\n'
    '    public ExternalEngine(String engine, String workDir, String slot, Report report) {\n'
    '        context = DroidFishApp.getContext();\n'
    '        this.slot = (slot == null || slot.isEmpty()) ? "main" : slot;',
)

t = resub(
    t,
    r'    protected String internalSFPath\(\) \{.*?\n    \}\n\n',
    '',
    flags=re.DOTALL,
)

t = sub(
    t,
    '            File exeDir = new File(context.getFilesDir(), "engine");\n'
    '            exeDir.mkdir();\n'
    '            String exePath = copyFile(engineFileName, exeDir);\n'
    '            chmod(exePath);\n'
    '            cleanUpExeDir(exeDir, exePath);\n'
    '            ProcessBuilder pb = new ProcessBuilder(exePath);',
    '            File exeDir = new File(context.getFilesDir(), "engine/" + slot);\n'
    '            exeDir.mkdirs();\n'
    '            String exePath = copyFile(engineFileName, exeDir);\n'
    '            chmod(exePath);\n'
    '            cleanUpExeDir(exeDir, exePath);\n'
    '\n'
    '            synchronized (lastStderr) { lastStderr.setLength(0); }\n'
    '            java.util.List<String> cmd = new java.util.ArrayList<>();\n'
    '            cmd.add(exePath);\n'
    '            startedProMode = UCIEngineBase.proMode;\n'
    '            if (startedProMode && isLc0Name(engineFileName.getName()))\n'
    '                cmd.add("--show-hidden");\n'
    '            ProcessBuilder pb = new ProcessBuilder(cmd);',
)

t = sub(
    t,
    '                    if (!startedOk)\n'
    '                        report.reportError(context.getString(R.string.failed_to_start_engine));\n'
    '                    else {\n'
    '                        report.reportError(context.getString(R.string.engine_terminated));\n'
    '                    }',
    '                    String tail;\n'
    '                    synchronized (lastStderr) { tail = lastStderr.toString().trim(); }\n'
    '                    String msg = context.getString(!startedOk\n'
    '                            ? R.string.failed_to_start_engine\n'
    '                            : R.string.engine_terminated);\n'
    '                    if (!tail.isEmpty())\n'
    '                        msg = msg + "\\n" + tail;\n'
    '                    report.reportError(msg);',
)

t = resub(
    t,
    r'            // Start a thread to ignore stderr\s*\n\s*stdErrThread = new Thread\(.*?\n            \}\);\s*\n            stdErrThread\.start\(\);',
    '            // Capture tail of stderr so bad options/errors are visible\n'
    '            stdErrThread = new Thread(() -> {\n'
    '                Process ep = engineProc;\n'
    '                if (ep == null) return;\n'
    '                try (BufferedReader br = new BufferedReader(\n'
    '                        new InputStreamReader(ep.getErrorStream()))) {\n'
    '                    String line;\n'
    '                    while ((line = br.readLine()) != null) {\n'
    '                        if (Thread.currentThread().isInterrupted()) return;\n'
    '                        synchronized (lastStderr) {\n'
    '                            if (lastStderr.length() > 1024)\n'
    '                                lastStderr.delete(0, lastStderr.length() - 512);\n'
    '                            lastStderr.append(line).append("\\n");\n'
    '                        }\n'
    '                    }\n'
    '                } catch (IOException ignore) {\n'
    '                }\n'
    '            });\n'
    '            stdErrThread.start();',
    flags=re.DOTALL,
)

t = sub(
    t,
    '    private boolean keepExeDirFile(File f) {\n'
    '        return InternalStockFish.keepExeDirFile(f);\n'
    '    }',
    '    private boolean keepExeDirFile(File f) {\n'
    '        return false;\n'
    '    }\n'
    '\n'
    '    private static boolean isLc0Name(String name) {\n'
    '        String s = name.toLowerCase(java.util.Locale.US);\n'
    '        return s.contains("lc0") || s.contains("leela");\n'
    '    }',
)

t = sub(
    t,
    '    @Override\n'
    '    protected File getOptionsFile() {\n'
    '        return new File(engineFileName.getAbsolutePath() + ".ini");\n'
    '    }',
    '    @Override\n'
    '    protected File getDefaultOptionsFile() {\n'
    '        return new File(engineFileName.getAbsolutePath() + ".ini");\n'
    '    }\n'
    '\n'
    '    @Override\n'
    '    protected File getOptionsFile() {\n'
    '        return resolveSlotOptionsFile(getDefaultOptionsFile());\n'
    '    }',
)

t = sub(
    t,
    '        if (!optionsInitialized)\n'
    '            return true;\n'
    '        if (hashMB != getHashMB(engineOptions))',
    '        if (!optionsInitialized)\n'
    '            return true;\n'
    '        if (isLc0Name(engineFileName.getName()) && startedProMode != UCIEngineBase.proMode)\n'
    '            return false;\n'
    '        if (hashMB != getHashMB(engineOptions))',
)

t = resub(
    t,
    r'File to = new File\(exeDir, "engine\.exe"\);\s*\n\s*new File\(internalSFPath\(\)\)\.delete\(\);',
    '// Preserve real filename so Lc0 pro-mode (*pro* in argv[0]) works.\n'
    '        String safeName = from.getName().replaceAll("[^a-zA-Z0-9._-]", "_");\n'
    '        if (safeName.isEmpty()) safeName = "engine.exe";\n'
    '        File to = new File(exeDir, safeName);',
)
save(p, o, t, "ExternalEngine.java")

# ---------- 6. DroidComputerPlayer.java ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/DroidComputerPlayer.java")
o = t

t = sub(
    t,
    '    private EngineState engineState = new EngineState();',
    '    private final String slot;\n'
    '    private volatile String whiteSearchLimit = "";\n'
    '    private volatile String blackSearchLimit = "";\n'
    '    private volatile String extraSetOptions = "";\n'
    '    private String appliedExtraSetOptions = "";\n'
    '    private volatile boolean statHasWdl = false;\n'
    '    private volatile int statWdlW = 0;\n'
    '    private volatile int statWdlD = 0;\n'
    '    private volatile int statWdlL = 0;\n'
    '    private volatile int statMovesLeft = -1;\n'
    '\n'
    '    /** "nodes N", "depth N", "movetime N", or empty = clock. */\n'
    '    public final void setSearchLimits(String white, String black) {\n'
    '        whiteSearchLimit = white != null ? white.trim() : "";\n'
    '        blackSearchLimit = black != null ? black.trim() : "";\n'
    '    }\n'
    '\n'
    '    /** Extra UCI setoptions (Name=value or full "setoption ..."), separated by \\n or ; */\n'
    '    public final void setExtraSetOptions(String opts) {\n'
    '        extraSetOptions = opts != null ? opts : "";\n'
    '    }\n'
    '\n'
    '    /** Formatted WDL / MovesLeft string for analysis mode. */\n'
    '    public final String getExtraStatsStr(boolean swapWL) {\n'
    '        if (!statHasWdl && statMovesLeft < 0)\n'
    '            return "";\n'
    '        StringBuilder ex = new StringBuilder();\n'
    '        if (statHasWdl) {\n'
    '            int w = swapWL ? statWdlL : statWdlW;\n'
    '            int l = swapWL ? statWdlW : statWdlL;\n'
    '            ex.append(String.format(Locale.US, " W:%.1f%% D:%.1f%% L:%.1f%%",\n'
    '                    w / 10.0, statWdlD / 10.0, l / 10.0));\n'
    '        }\n'
    '        if (statMovesLeft >= 0)\n'
    '            ex.append(String.format(Locale.US, " ML:%d", statMovesLeft));\n'
    '        return ex.toString();\n'
    '    }\n'
    '\n'
    '    /** Send raw setoptions directly, bypassing options.contains() (Lc0 hidden options). */\n'
    '    private void sendExtraSetOptions(UCIEngine uci) {\n'
    '        if (uci == null) return;\n'
    '        String raw = extraSetOptions;\n'
    '        if (raw == null || raw.trim().isEmpty()) return;\n'
    '        String norm = raw.replace("\\uFEFF", "").replace("\\r\\n", "\\n").replace(\'\\r\', \'\\n\').replace(\';\', \'\\n\');\n'
    '        for (String line : norm.split("\\n")) {\n'
    '            line = line.trim();\n'
    '            if (line.isEmpty() || line.startsWith("#"))\n'
    '                continue;\n'
    '            if (line.toLowerCase(Locale.US).startsWith("setoption ")) {\n'
    '                uci.writeLineToEngine(line);\n'
    '            } else {\n'
    '                int eq = line.indexOf(\'=\');\n'
    '                if (eq > 0) {\n'
    '                    String k = line.substring(0, eq).trim();\n'
    '                    String v = line.substring(eq + 1).trim();\n'
    '                    if (k.isEmpty() || k.equalsIgnoreCase("configfile"))\n'
    '                        continue;\n'
    '                    if (v.equalsIgnoreCase("true")) v = "true";\n'
    '                    else if (v.equalsIgnoreCase("false")) v = "false";\n'
    '                    uci.writeLineToEngine("setoption name " + k + " value " + v);\n'
    '                }\n'
    '            }\n'
    '        }\n'
    '    }\n'
    '\n'
    '    private EngineState engineState = new EngineState();',
)

t = sub(
    t,
    '    public DroidComputerPlayer(SearchListener listener) {\n'
    '        this.listener = listener;\n'
    '        book = DroidBook.getInstance();\n'
    '    }',
    '    public DroidComputerPlayer(SearchListener listener) {\n'
    '        this(listener, "main");\n'
    '    }\n'
    '\n'
    '    public DroidComputerPlayer(SearchListener listener, String slot) {\n'
    '        this.listener = listener;\n'
    '        this.slot = (slot == null || slot.isEmpty()) ? "main" : slot;\n'
    '        book = DroidBook.getInstance();\n'
    '    }',
)

t = sub(
    t,
    '        // Apply pending UCI option changes\n'
    '        if (applyPendingOptions()) {\n'
    '            uciEngine.writeLineToEngine("isready");\n'
    '            engineState.setState(MainState.WAIT_READY);\n'
    '            return;\n'
    '        }',
    '        // Apply pending UCI option changes\n'
    '        boolean optsChanged = applyPendingOptions();\n'
    '        if (!extraSetOptions.equals(appliedExtraSetOptions)) {\n'
    '            appliedExtraSetOptions = extraSetOptions;\n'
    '            sendExtraSetOptions(uciEngine);\n'
    '            optsChanged = true;\n'
    '        }\n'
    '        if (optsChanged) {\n'
    '            uciEngine.writeLineToEngine("isready");\n'
    '            engineState.setState(MainState.WAIT_READY);\n'
    '            return;\n'
    '        }',
)

t = sub(
    t,
    '                uci.applyIniFile();\n'
    '                uci.writeLineToEngine("ucinewgame");',
    '                uci.applyIniFile();\n'
    '                appliedExtraSetOptions = extraSetOptions;\n'
    '                sendExtraSetOptions(uci);\n'
    '                uci.writeLineToEngine("ucinewgame");',
)

t = sub(
    t,
    '        uciEngine = UCIEngineBase.getEngine(searchRequest.engine,\n'
    '                                            engineOptions,\n'
    '                errMsg -> {',
    '        uciEngine = UCIEngineBase.getEngine(searchRequest.engine,\n'
    '                                            engineOptions,\n'
    '                                            slot,\n'
    '                errMsg -> {',
)

m = re.search(
    r'StringBuilder goStr = new StringBuilder\(96\);.*?'
    r'uciEngine\.writeLineToEngine\(goStr\.toString\(\)\);',
    t,
    re.DOTALL,
)
if not m:
    sys.exit("NOT FOUND: go-block in DroidComputerPlayer.java")
new_go = (
    'StringBuilder goStr = new StringBuilder(96);\n'
    '            boolean limitWtm = sr.currPos.whiteMove ^ (sr.ponderMove != null);\n'
    '            String searchLimit = limitWtm ? whiteSearchLimit : blackSearchLimit;\n'
    '            if (searchLimit.length() > 0) {\n'
    '                goStr.append("go ");\n'
    '                goStr.append(searchLimit);\n'
    '                if (sr.ponderMove != null)\n'
    '                    goStr.append(" ponder");\n'
    '            } else {\n'
    '                goStr.append(String.format(Locale.US, "go wtime %d btime %d", sr.wTime, sr.bTime));\n'
    '                if (sr.wInc > 0)\n'
    '                    goStr.append(String.format(Locale.US, " winc %d", sr.wInc));\n'
    '                if (sr.bInc > 0)\n'
    '                    goStr.append(String.format(Locale.US, " binc %d", sr.bInc));\n'
    '                if (sr.movesToGo > 0)\n'
    '                    goStr.append(String.format(Locale.US, " movestogo %d", sr.movesToGo));\n'
    '                if (sr.ponderMove != null)\n'
    '                    goStr.append(" ponder");\n'
    '            }\n'
    '            if (sr.searchMoves != null) {\n'
    '                goStr.append(" searchmoves");\n'
    '                for (Move m : sr.searchMoves) {\n'
    "                    goStr.append(' ');\n"
    '                    goStr.append(TextIO.moveToUCIString(m));\n'
    '                }\n'
    '            }\n'
    '            uciEngine.writeLineToEngine(goStr.toString());'
)
t = t[:m.start()] + new_go + t[m.end():]

t = sub(
    t,
    '        statCurrMove = "";\n'
    '        statCurrMoveNr = 0;',
    '        statCurrMove = "";\n'
    '        statCurrMoveNr = 0;\n'
    '        statHasWdl = false;\n'
    '        statWdlW = statWdlD = statWdlL = 0;\n'
    '        statMovesLeft = -1;',
)

t = sub(
    t,
    '            int pvNum = 0;\n'
    '            while (i < nTokens - 1) {',
    '            int pvNum = 0;\n'
    '            int lineWdlW = -1, lineWdlD = -1, lineWdlL = -1;\n'
    '            int lineMovesLeft = -1;\n'
    '            while (i < nTokens - 1) {',
)

t = sub(
    t,
    '                } else if (is.equals("multipv")) {',
    '                } else if (is.equals("wdl")) {\n'
    '                    if (i + 2 < nTokens) {\n'
    '                        lineWdlW = Integer.parseInt(tokens[i++]);\n'
    '                        lineWdlD = Integer.parseInt(tokens[i++]);\n'
    '                        lineWdlL = Integer.parseInt(tokens[i++]);\n'
    '                    } else {\n'
    '                        break;\n'
    '                    }\n'
    '                } else if (is.equals("movesleft")) {\n'
    '                    lineMovesLeft = Integer.parseInt(tokens[i++]);\n'
    '                } else if (is.equals("string")) {\n'
    '                    break;\n'
    '                } else if (is.equals("multipv")) {',
)

t = sub(
    t,
    '                    if (tokens[i].equals("upperbound")) {',
    '                    if (i < nTokens && tokens[i].equals("upperbound")) {',
)
t = sub(
    t,
    '                    } else if (tokens[i].equals("lowerbound")) {',
    '                    } else if (i < nTokens && tokens[i].equals("lowerbound")) {',
)

t = sub(
    t,
    '            if (havePvData) {',
    '            if (pvNum == 0) {\n'
    '                if (lineWdlW >= 0 && lineWdlD >= 0 && lineWdlL >= 0) {\n'
    '                    statWdlW = lineWdlW;\n'
    '                    statWdlD = lineWdlD;\n'
    '                    statWdlL = lineWdlL;\n'
    '                    statHasWdl = true;\n'
    '                    statsModified = true;\n'
    '                }\n'
    '                if (lineMovesLeft >= 0) {\n'
    '                    statMovesLeft = lineMovesLeft;\n'
    '                    statsModified = true;\n'
    '                }\n'
    '            }\n'
    '            if (havePvData) {',
)
t = sub(
    t,
    '        public static SearchRequest searchRequest(int id, long now,\n'
    '                                                  Position prevPos, ArrayList<Move> mList,\n'
    '                                                  Position currPos, boolean drawOffer,\n'
    '                                                  int wTime, int bTime, int wInc, int bInc, int movesToGo,\n'
    '                                                  boolean ponderEnabled, Move ponderMove,\n'
    '                                                  String engine, int elo) {\n'
    '            SearchRequest sr = new SearchRequest();',
    '        public static SearchRequest searchRequest(int id, long now,\n'
    '                                                  Position prevPos, ArrayList<Move> mList,\n'
    '                                                  Position currPos, boolean drawOffer,\n'
    '                                                  int wTime, int bTime, int wInc, int bInc, int movesToGo,\n'
    '                                                  boolean ponderEnabled, Move ponderMove,\n'
    '                                                  String engine, int elo) {\n'
    '            return searchRequest(id, now, prevPos, mList, currPos, drawOffer,\n'
    '                                 wTime, bTime, wInc, bInc, movesToGo,\n'
    '                                 ponderEnabled, ponderMove, engine, elo, 1);\n'
    '        }\n'
    '\n'
    '        public static SearchRequest searchRequest(int id, long now,\n'
    '                                                  Position prevPos, ArrayList<Move> mList,\n'
    '                                                  Position currPos, boolean drawOffer,\n'
    '                                                  int wTime, int bTime, int wInc, int bInc, int movesToGo,\n'
    '                                                  boolean ponderEnabled, Move ponderMove,\n'
    '                                                  String engine, int elo, int numPV) {\n'
    '            SearchRequest sr = new SearchRequest();',
)
t = sub(
    t,
    '            sr.elo = elo;\n'
    '            sr.numPV = 1;',
    '            sr.elo = elo;\n'
    '            sr.numPV = Math.max(1, numPV);',
)
save(p, o, t, "DroidComputerPlayer.java")

# ---------- 7. DroidChessController.java (dual persistent engines) ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/gamelogic/DroidChessController.java")
o = t

t = sub(
    t,
    '    private DroidComputerPlayer computerPlayer = null;',
    '    private DroidComputerPlayer computerPlayer = null;\n'
    '    private DroidComputerPlayer computerPlayerBlack = null;',
)

t = sub(
    t,
    '    private String engine = "";\n'
    '    private int numPV = 1;\n'
    '\n'
    '    private SearchListener listener;',
    '    private String engine = "";\n'
    '    private String engineBlack = "";\n'
    '    private String blackNetworkID = "";\n'
    '    private String whiteEngineName = "Computer";\n'
    '    private String blackEngineName = "Computer";\n'
    '    private String whiteSearchLimit = "";\n'
    '    private String blackSearchLimit = "";\n'
    '    private String extraSetOptions = "";\n'
    '    private int numPV = 1;\n'
    '\n'
    '    private SearchListener listener;\n'
    '    private SearchListener listenerBlack;',
)

t = sub(
    t,
    '        listener = new SearchListener();',
    '        listener = new SearchListener(false);\n'
    '        listenerBlack = new SearchListener(true);',
)

t = sub(
    t,
    '        if (computerPlayer == null) {\n'
    '            computerPlayer = new DroidComputerPlayer(listener);\n'
    '            computerPlayer.setBookOptions(bookOptions);\n'
    '            computerPlayer.setEngineOptions(engineOptions);\n'
    '        }\n'
    '        computerPlayer.queueStartEngine(searchId, engine);\n'
    '        searchId++;\n'
    '        Game oldGame = game;\n'
    '        game = new Game(gameTextListener, tcData);\n'
    '        computerPlayer.uciNewGame();',
    '        ensurePlayers();\n'
    '        computerPlayer.queueStartEngine(searchId, engine);\n'
    '        if (useDualEngines())\n'
    '            computerPlayerBlack.queueStartEngine(searchId, engineBlack);\n'
    '        else\n'
    '            computerPlayerBlack.shutdownEngine();\n'
    '        searchId++;\n'
    '        Game oldGame = game;\n'
    '        game = new Game(gameTextListener, tcData);\n'
    '        computerPlayer.uciNewGame();\n'
    '        computerPlayerBlack.uciNewGame();',
)

t = sub(
    t,
    '    private int getEloToUse() {\n'
    '        return eloData().getEloToUse();\n'
    '    }',
    '    private int getEloToUse() {\n'
    '        return eloData(false).getEloToUse();\n'
    '    }\n'
    '\n'
    '    private int getEloToUse(boolean forBlack) {\n'
    '        return eloData(forBlack).getEloToUse();\n'
    '    }',
)

t = sub(
    t,
    '    public final synchronized void setBookOptions(BookOptions options) {\n'
    '        if (!bookOptions.equals(options)) {\n'
    '            bookOptions = options;\n'
    '            if (computerPlayer != null) {\n'
    '                computerPlayer.setBookOptions(bookOptions);\n'
    '                updateBookHints();\n'
    '            }\n'
    '        }\n'
    '    }',
    '    private boolean isTwoComputers() {\n'
    '        return gameMode != null && gameMode.getModeNr() == GameMode.TWO_COMPUTERS;\n'
    '    }\n'
    '\n'
    '    private boolean useDualEngines() {\n'
    '        return isTwoComputers() && !engineBlack.isEmpty();\n'
    '    }\n'
    '\n'
    '    private EngineOptions copyOptsFor(boolean forBlack) {\n'
    '        EngineOptions eo = new EngineOptions(engineOptions);\n'
    '        if (forBlack)\n'
    '            eo.networkID = blackNetworkID;\n'
    '        return eo;\n'
    '    }\n'
    '\n'
    '    private void ensurePlayers() {\n'
    '        if (computerPlayer == null) {\n'
    '            computerPlayer = new DroidComputerPlayer(listener, "white");\n'
    '            computerPlayer.setBookOptions(bookOptions);\n'
    '            computerPlayer.setEngineOptions(copyOptsFor(false));\n'
    '            computerPlayer.setSearchLimits(whiteSearchLimit, blackSearchLimit);\n'
    '            computerPlayer.setExtraSetOptions(extraSetOptions);\n'
    '        }\n'
    '        if (computerPlayerBlack == null) {\n'
    '            computerPlayerBlack = new DroidComputerPlayer(listenerBlack, "black");\n'
    '            computerPlayerBlack.setBookOptions(bookOptions);\n'
    '            computerPlayerBlack.setEngineOptions(copyOptsFor(true));\n'
    '            computerPlayerBlack.setSearchLimits(whiteSearchLimit, blackSearchLimit);\n'
    '            computerPlayerBlack.setExtraSetOptions(extraSetOptions);\n'
    '        }\n'
    '    }\n'
    '\n'
    '    public final synchronized void setSearchLimits(String white, String black) {\n'
    '        whiteSearchLimit = white;\n'
    '        blackSearchLimit = black;\n'
    '        if (computerPlayer != null)\n'
    '            computerPlayer.setSearchLimits(white, black);\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.setSearchLimits(white, black);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setExtraSetOptions(String opts) {\n'
    '        extraSetOptions = opts != null ? opts : "";\n'
    '        if (computerPlayer != null)\n'
    '            computerPlayer.setExtraSetOptions(extraSetOptions);\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.setExtraSetOptions(extraSetOptions);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setBlackNetworkID(String id) {\n'
    '        blackNetworkID = id != null ? id : "";\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.setEngineOptions(copyOptsFor(true));\n'
    '    }\n'
    '\n'
    '    /** Engine for black moves; empty = same as white engine. */\n'
    '    public final synchronized void setEngineBlack(String engine) {\n'
    '        if (!engine.equals(this.engineBlack)) {\n'
    '            this.engineBlack = engine;\n'
    '            if (computerPlayerBlack != null)\n'
    '                computerPlayerBlack.shutdownEngine();\n'
    '            restartSearch();\n'
    '        }\n'
    '    }\n'
    '\n'
    '    public final synchronized String getEngineBlack() {\n'
    '        return engineBlack;\n'
    '    }\n'
    '\n'
    '    public final synchronized void swapEngines() {\n'
    '        if (engineBlack.isEmpty())\n'
    '            return;\n'
    '        String tmp = engine;\n'
    '        engine = engineBlack;\n'
    '        engineBlack = tmp;\n'
    '        String tmpName = whiteEngineName;\n'
    '        whiteEngineName = blackEngineName;\n'
    '        blackEngineName = tmpName;\n'
    '        if (computerPlayer != null)\n'
    '            computerPlayer.shutdownEngine();\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.shutdownEngine();\n'
    '        restartSearch();\n'
    '        gui.updateEngineTitle(getEloToUse());\n'
    '    }\n'
    '\n'
    '    private String engineForSide(boolean whiteToMove) {\n'
    '        if (engineBlack.isEmpty())\n'
    '            return engine;\n'
    '        if (gameMode != null && gameMode.analysisMode())\n'
    '            return engine;\n'
    '        return whiteToMove ? engine : engineBlack;\n'
    '    }\n'
    '\n'
    '    public final synchronized void setBookOptions(BookOptions options) {\n'
    '        if (!bookOptions.equals(options)) {\n'
    '            bookOptions = options;\n'
    '            if (computerPlayer != null) {\n'
    '                computerPlayer.setBookOptions(bookOptions);\n'
    '                if (computerPlayerBlack != null)\n'
    '                    computerPlayerBlack.setBookOptions(bookOptions);\n'
    '                updateBookHints();\n'
    '            }\n'
    '        }\n'
    '    }',
)

t = sub(
    t,
    '            if (computerPlayer != null)\n'
    '                computerPlayer.setEngineOptions(engineOptions);',
    '            if (computerPlayer != null)\n'
    '                computerPlayer.setEngineOptions(copyOptsFor(false));\n'
    '            if (computerPlayerBlack != null)\n'
    '                computerPlayerBlack.setEngineOptions(copyOptsFor(true));',
)

t = sub(
    t,
    '    public final synchronized void setEngine(String engine) {\n'
    '        if (!engine.equals(this.engine)) {\n'
    '            this.engine = engine;\n'
    '            restartSearch();\n'
    '        }\n'
    '    }',
    '    public final synchronized void setEngine(String engine) {\n'
    '        if (!engine.equals(this.engine)) {\n'
    '            this.engine = engine;\n'
    '            if (computerPlayer != null && useDualEngines())\n'
    '                computerPlayer.shutdownEngine();\n'
    '            restartSearch();\n'
    '        }\n'
    '    }',
)

t = sub(
    t,
    '    /** Set engine strength. Restart computer thinking if appropriate. */\n'
    '    public final synchronized void setStrength(boolean limitStrength, int elo) {\n'
    '        EloData d = eloData();\n'
    '        int oldElo = d.getEloToUse();\n'
    '        d.limitStrength = limitStrength;\n'
    '        d.elo = elo;\n'
    '        int newElo = d.getEloToUse();\n'
    '        if (oldElo != newElo) {\n'
    '            if (computerPlayer != null)\n'
    '                computerPlayer.setStrength(newElo);\n'
    '            restartSearch();\n'
    '            gui.updateEngineTitle(newElo);\n'
    '        }\n'
    '    }\n'
    '\n'
    '    /** Return engine Elo strength data. */\n'
    '    public final synchronized EloData eloData() {\n'
    '        if (computerPlayer == null)\n'
    '            return new EloData();\n'
    '        return computerPlayer.getEloData();\n'
    '    }\n'
    '\n'
    '    /** Set engine UCI options. */\n'
    '    public final synchronized void setEngineUCIOptions(Map<String,String> uciOptions) {\n'
    '        if (computerPlayer != null)\n'
    '            computerPlayer.setEngineUCIOptions(uciOptions);\n'
    '    }',
    '    /** Set engine strength. Restart computer thinking if appropriate. */\n'
    '    public final synchronized void setStrength(boolean limitStrength, int elo) {\n'
    '        setStrength(false, limitStrength, elo);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setStrength(boolean forBlack, boolean limitStrength, int elo) {\n'
    '        DroidComputerPlayer cp = forBlack ? computerPlayerBlack : computerPlayer;\n'
    '        EloData d = eloData(forBlack);\n'
    '        int oldElo = d.getEloToUse();\n'
    '        d.limitStrength = limitStrength;\n'
    '        d.elo = elo;\n'
    '        int newElo = d.getEloToUse();\n'
    '        if (oldElo != newElo) {\n'
    '            if (cp != null)\n'
    '                cp.setStrength(newElo);\n'
    '            restartSearch();\n'
    '            gui.updateEngineTitle(getEloToUse());\n'
    '        }\n'
    '    }\n'
    '\n'
    '    /** Return engine Elo strength data. */\n'
    '    public final synchronized EloData eloData() {\n'
    '        return eloData(false);\n'
    '    }\n'
    '\n'
    '    public final synchronized EloData eloData(boolean forBlack) {\n'
    '        DroidComputerPlayer cp = forBlack ? computerPlayerBlack : computerPlayer;\n'
    '        if (cp == null)\n'
    '            return new EloData();\n'
    '        return cp.getEloData();\n'
    '    }\n'
    '\n'
    '    /** Set engine UCI options. */\n'
    '    public final synchronized void setEngineUCIOptions(Map<String,String> uciOptions) {\n'
    '        setEngineUCIOptions(false, uciOptions);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setEngineUCIOptions(boolean forBlack, Map<String,String> uciOptions) {\n'
    '        DroidComputerPlayer cp = forBlack ? computerPlayerBlack : computerPlayer;\n'
    '        if (cp != null)\n'
    '            cp.setEngineUCIOptions(uciOptions);\n'
    '    }',
)

t = sub(
    t,
    '    public final synchronized UCIOptions getUCIOptions() {\n'
    '        if (computerPlayer == null || !computerPlayer.computerLoaded())\n'
    '            return null;\n'
    '        return computerPlayer.getUCIOptions();\n'
    '    }',
    '    public final synchronized UCIOptions getUCIOptions() {\n'
    '        return getUCIOptions(false);\n'
    '    }\n'
    '\n'
    '    public final synchronized UCIOptions getUCIOptions(boolean forBlack) {\n'
    '        DroidComputerPlayer cp = forBlack ? computerPlayerBlack : computerPlayer;\n'
    '        if (cp == null || !cp.computerLoaded())\n'
    '            return null;\n'
    '        return cp.getUCIOptions();\n'
    '    }',
)

t = sub(
    t,
    '        abortSearch();\n'
    '        computerPlayer.uciNewGame();\n'
    '        updateComputeThreads();',
    '        abortSearch();\n'
    '        computerPlayer.uciNewGame();\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.uciNewGame();\n'
    '        updateComputeThreads();',
)

t = sub(
    t,
    '    public final synchronized boolean computerBusy() {\n'
    '        return (computerPlayer != null) && computerPlayer.computerBusy();\n'
    '    }',
    '    public final synchronized boolean computerBusy() {\n'
    '        return ((computerPlayer != null) && computerPlayer.computerBusy()) ||\n'
    '               ((computerPlayerBlack != null) && computerPlayerBlack.computerBusy());\n'
    '    }',
)

t = sub(
    t,
    '    public final synchronized void stopSearch() {\n'
    '        if (!humansTurn() && (computerPlayer != null))\n'
    '            computerPlayer.moveNow();\n'
    '    }',
    '    public final synchronized void stopSearch() {\n'
    '        if (!humansTurn()) {\n'
    '            if (useDualEngines() && game != null && !game.currPos().whiteMove) {\n'
    '                if (computerPlayerBlack != null)\n'
    '                    computerPlayerBlack.moveNow();\n'
    '            } else if (computerPlayer != null) {\n'
    '                computerPlayer.moveNow();\n'
    '            }\n'
    '        }\n'
    '    }',
)

t = sub(
    t,
    '    public final synchronized void shutdownEngine() {\n'
    '        gameMode = new GameMode(GameMode.TWO_PLAYERS);\n'
    '        abortSearch();\n'
    '        computerPlayer.shutdownEngine();\n'
    '    }',
    '    public final synchronized void shutdownEngine() {\n'
    '        gameMode = new GameMode(GameMode.TWO_PLAYERS);\n'
    '        abortSearch();\n'
    '        if (computerPlayer != null)\n'
    '            computerPlayer.shutdownEngine();\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.shutdownEngine();\n'
    '    }',
)

t = sub(
    t,
    '    private final class SearchListener implements org.petero.droidfish.gamelogic.SearchListener {',
    '    private final class SearchListener implements org.petero.droidfish.gamelogic.SearchListener {\n'
    '        private final boolean forBlack;\n'
    '        SearchListener(boolean forBlack) { this.forBlack = forBlack; }',
)

t = sub(
    t,
    '                if (currHash > 0)\n'
    '                    statStrTmp.append(String.format(Locale.US, " h:%d", currHash / 10));\n'
    '            }',
    '                if (currHash > 0)\n'
    '                    statStrTmp.append(String.format(Locale.US, " h:%d", currHash / 10));\n'
    '                DroidComputerPlayer cp = forBlack ? computerPlayerBlack : computerPlayer;\n'
    '                if (cp != null) {\n'
    '                    boolean swapWL = !whiteMove && gui.whiteBasedScores();\n'
    '                    String extra = cp.getExtraStatsStr(swapWL);\n'
    '                    if (!extra.isEmpty())\n'
    '                        statStrTmp.append(extra);\n'
    '                }\n'
    '            }',
)

t = sub(
    t,
    '        @Override\n'
    '        public void notifyEngineName(String engineName) {\n'
    '            gui.runOnUIThread(() -> {\n'
    '                updatePlayerNames(engineName);\n'
    '                gui.reportEngineName(engineName);\n'
    '            });\n'
    '        }',
    '        @Override\n'
    '        public void notifyEngineName(String engineName) {\n'
    '            gui.runOnUIThread(() -> {\n'
    '                updatePlayerNames(forBlack, engineName);\n'
    '                gui.updateEngineTitle(getEloToUse());\n'
    '            });\n'
    '        }',
)

t = sub(
    t,
    '    private boolean abortSearch() {\n'
    '        ponderMove = null;\n'
    '        searchId++;\n'
    '        if (computerPlayer == null)\n'
    '            return false;\n'
    '        if (computerPlayer.stopSearch()) {\n'
    '            listener.clearSearchInfo(searchId);\n'
    '            return true;\n'
    '        }\n'
    '        return false;\n'
    '    }',
    '    private boolean abortSearch() {\n'
    '        ponderMove = null;\n'
    '        searchId++;\n'
    '        if (computerPlayer == null)\n'
    '            return false;\n'
    '        boolean stopped = computerPlayer.stopSearch();\n'
    '        if (computerPlayerBlack != null)\n'
    '            stopped |= computerPlayerBlack.stopSearch();\n'
    '        if (stopped) {\n'
    '            listener.clearSearchInfo(searchId);\n'
    '            if (listenerBlack != null)\n'
    '                listenerBlack.clearSearchInfo(searchId);\n'
    '            return true;\n'
    '        }\n'
    '        return false;\n'
    '    }',
)

t = resub(
    t,
    r'    private void updateComputeThreads\(\) \{.*?\n    \}\n\n    private synchronized void makeComputerMove',
    '    private void updateComputeThreads() {\n'
    '        ensurePlayers();\n'
    '        boolean alive = game.tree.getGameState() == GameState.ALIVE;\n'
    '        boolean analysis = gameMode.analysisMode() && alive;\n'
    '        boolean computersTurn = !humansTurn() && alive;\n'
    '        boolean dual = useDualEngines();\n'
    '        boolean ponder = !dual && gui.ponderMode() && !analysis && !computersTurn && (ponderMove != null) && alive;\n'
    '        if (!analysis && !(computersTurn || ponder)) {\n'
    '            computerPlayer.stopSearch();\n'
    '            computerPlayerBlack.stopSearch();\n'
    '        }\n'
    '        listener.clearSearchInfo(searchId);\n'
    '        listenerBlack.clearSearchInfo(searchId);\n'
    '        updateBookHints();\n'
    '        boolean wtm = game.currPos().whiteMove;\n'
    '        if (dual) {\n'
    '            if (computersTurn) {\n'
    '                DroidComputerPlayer mover = wtm ? computerPlayer : computerPlayerBlack;\n'
    '                DroidComputerPlayer waiter = wtm ? computerPlayerBlack : computerPlayer;\n'
    '                String moverEng = wtm ? engine : engineBlack;\n'
    '                String waiterEng = wtm ? engineBlack : engine;\n'
    '                if (!mover.sameSearchId(searchId)) {\n'
    '                    EcoDb.Result ecoData = EcoDb.getInstance().getEco(game.tree);\n'
    '                    (wtm ? listener : listenerBlack).notifyBookInfo(searchId, "", null, ecoData.getName(), ecoData.distToEcoTree);\n'
    '                    final Pair<Position, ArrayList<Move>> ph = game.getUCIHistory();\n'
    '                    Position currPos = new Position(game.currPos());\n'
    '                    long now = System.currentTimeMillis();\n'
    '                    int wTime = game.timeController.getRemainingTime(true, now);\n'
    '                    int bTime = game.timeController.getRemainingTime(false, now);\n'
    '                    int wInc = game.timeController.getIncrement(true);\n'
    '                    int bInc = game.timeController.getIncrement(false);\n'
    '                    int movesToGo = game.timeController.getMovesToTC(wtm);\n'
    '                    SearchRequest sr = SearchRequest.searchRequest(\n'
    '                            searchId, now, ph.first, ph.second, currPos,\n'
    '                            game.haveDrawOffer(),\n'
    '                            wTime, bTime, wInc, bInc, movesToGo,\n'
    '                            false, null, moverEng, getEloToUse(!wtm), numPV);\n'
    '                    mover.queueSearchRequest(sr);\n'
    '                }\n'
    '                if (!waiter.computerLoaded())\n'
    '                    waiter.queueStartEngine(searchId, waiterEng);\n'
    '            }\n'
    '            return;\n'
    '        }\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.shutdownEngine();\n'
    '        if (!computerPlayer.sameSearchId(searchId)) {\n'
    '            if (analysis) {\n'
    '                Pair<Position, ArrayList<Move>> ph = game.getUCIHistory();\n'
    '                SearchRequest sr = SearchRequest.analyzeRequest(\n'
    '                        searchId, ph.first, ph.second,\n'
    '                        new Position(game.currPos()),\n'
    '                        game.haveDrawOffer(), engine, numPV);\n'
    '                computerPlayer.queueAnalyzeRequest(sr);\n'
    '            } else if (computersTurn || ponder) {\n'
    '                listener.clearSearchInfo(searchId);\n'
    '                EcoDb.Result ecoData = EcoDb.getInstance().getEco(game.tree);\n'
    '                String eco = ecoData.getName();\n'
    '                listener.notifyBookInfo(searchId, "", null, eco, ecoData.distToEcoTree);\n'
    '                final Pair<Position, ArrayList<Move>> ph = game.getUCIHistory();\n'
    '                Position currPos = new Position(game.currPos());\n'
    '                long now = System.currentTimeMillis();\n'
    '                if (ponder)\n'
    '                    game.timeController.advanceMove(1);\n'
    '                int wTime = game.timeController.getRemainingTime(true, now);\n'
    '                int bTime = game.timeController.getRemainingTime(false, now);\n'
    '                int wInc = game.timeController.getIncrement(true);\n'
    '                int bInc = game.timeController.getIncrement(false);\n'
    '                int movesToGo = game.timeController.getMovesToTC(wtm ^ ponder);\n'
    '                if (ponder)\n'
    '                    game.timeController.advanceMove(-1);\n'
    '                final Move fPonderMove = ponder ? ponderMove : null;\n'
    '                SearchRequest sr = SearchRequest.searchRequest(\n'
    '                        searchId, now, ph.first, ph.second, currPos,\n'
    '                        game.haveDrawOffer(),\n'
    '                        wTime, bTime, wInc, bInc, movesToGo,\n'
    '                        gui.ponderMode(), fPonderMove,\n'
    '                        engineForSide(wtm ^ (fPonderMove != null)), getEloToUse(false), numPV);\n'
    '                computerPlayer.queueSearchRequest(sr);\n'
    '            } else {\n'
    '                computerPlayer.queueStartEngine(searchId, engine);\n'
    '            }\n'
    '        }\n'
    '    }\n\n    private synchronized void makeComputerMove',
    flags=re.DOTALL,
)

t = resub(
    t,
    r'    private void setPlayerNames\(Game game\) \{.*?\n    \}\n\n    private synchronized void updatePlayerNames\(String engineName\) \{.*?\n    \}',
    '    private void setPlayerNames(Game game) {\n'
    '        if (game != null) {\n'
    '            if (computerPlayer != null)\n'
    '                whiteEngineName = computerPlayer.getEngineName();\n'
    '            if (computerPlayerBlack != null && useDualEngines())\n'
    '                blackEngineName = computerPlayerBlack.getEngineName();\n'
    '            String wEng = whiteEngineName;\n'
    '            String bEng = useDualEngines() ? blackEngineName : whiteEngineName;\n'
    '            int wElo = getEloToUse(false);\n'
    '            int bElo = useDualEngines() ? getEloToUse(true) : wElo;\n'
    '            if (wElo != Integer.MAX_VALUE)\n'
    '                wEng += String.format(Locale.US, " (%d)", wElo);\n'
    '            if (bElo != Integer.MAX_VALUE)\n'
    '                bEng += String.format(Locale.US, " (%d)", bElo);\n'
    '            String player = gui.playerName();\n'
    '            String white = gameMode.playerWhite() ? player : wEng;\n'
    '            String black = gameMode.playerBlack() ? player : bEng;\n'
    '            game.tree.setPlayerNames(white, black);\n'
    '        }\n'
    '    }\n'
    '\n'
    '    private synchronized void updatePlayerNames(boolean forBlack, String engineName) {\n'
    '        if (forBlack) blackEngineName = engineName;\n'
    '        else whiteEngineName = engineName;\n'
    '        if (game != null) {\n'
    '            String wEng = whiteEngineName;\n'
    '            String bEng = useDualEngines() ? blackEngineName : whiteEngineName;\n'
    '            int wElo = getEloToUse(false);\n'
    '            int bElo = useDualEngines() ? getEloToUse(true) : wElo;\n'
    '            if (wElo != Integer.MAX_VALUE)\n'
    '                wEng += String.format(Locale.US, " (%d)", wElo);\n'
    '            if (bElo != Integer.MAX_VALUE)\n'
    '                bEng += String.format(Locale.US, " (%d)", bElo);\n'
    '            String white = gameMode.playerWhite() ? game.tree.white : wEng;\n'
    '            String black = gameMode.playerBlack() ? game.tree.black : bEng;\n'
    '            game.tree.setPlayerNames(white, black);\n'
    '            updateMoveList();\n'
    '        }\n'
    '    }',
    flags=re.DOTALL,
)

t = sub(
    t,
    '            SearchType st = SearchType.NONE;\n'
    '            if (computerPlayer != null)\n'
    '                st = computerPlayer.getSearchType();',
    '            SearchType st = SearchType.NONE;\n'
    '            if (useDualEngines()) {\n'
    '                if (computerPlayer != null)\n'
    '                    st = computerPlayer.getSearchType();\n'
    '                if (st == SearchType.NONE && computerPlayerBlack != null)\n'
    '                    st = computerPlayerBlack.getSearchType();\n'
    '            } else if (computerPlayer != null) {\n'
    '                st = computerPlayer.getSearchType();\n'
    '            }',
)
t = sub(
    t,
    '    public final synchronized int maxPV() {\n'
    '        if (computerPlayer == null)\n'
    '            return 1;\n'
    '        return computerPlayer.getMaxPV();\n'
    '    }',
    '    public final synchronized int maxPV() {\n'
    '        if (useDualEngines() && game != null && !game.currPos().whiteMove && computerPlayerBlack != null)\n'
    '            return computerPlayerBlack.getMaxPV();\n'
    '        if (computerPlayer == null)\n'
    '            return 1;\n'
    '        return computerPlayer.getMaxPV();\n'
    '    }',
)
save(p, o, t, "DroidChessController.java")

# ---------- 8. DroidFish.java ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/DroidFish.java")
o = t

t = t.replace('getString("engine", "stockfish")', 'getString("engine", "cuckoochess")')
t = t.replace('engine = "stockfish";', 'engine = "cuckoochess";')
t = resub(t, r'[ \t]*ids\.add\("stockfish"\);[^\n]*\n', "")
t = resub(t, r'"stockfish"\.equals\(name\)\s*\|\|\s*', "")
t = resub(
    t,
    r'if \(!"stockfish"\.equals\(engine\) && !"cuckoochess"\.equals\(engine\)\)\s*\n\s*engine = "(?:stockfish|cuckoochess)";',
    'if (!"maia3".equals(engine) && !"cuckoochess".equals(engine))\n'
    '                engine = "cuckoochess";',
)

t = sub(
    t,
    'ctrl.setMultiPVMode(numPV);',
    'ctrl.setMultiPVMode(numPV);\n'
    '        org.petero.droidfish.engine.UCIEngineBase.proMode =\n'
    '                settings.getBoolean("proEngineOptions", true);\n'
    '        ctrl.setSearchLimits(settings.getString("whiteSearchLimit", ""),\n'
    '                settings.getString("blackSearchLimit", ""));\n'
    '        ctrl.setExtraSetOptions(settings.getString("extraSetOptions", ""));\n'
    '        setEngineBlackFromPrefs();',
)

t = sub(
    t,
    '    private void setEngineTitle(String engine, int elo) {',
    '    private void setEngineBlackFromPrefs() {\n'
    '        String eb = settings.getString("engineBlack", "").trim();\n'
    '        if (!storageAvailable() && !"maia3".equals(eb) && !"cuckoochess".equals(eb))\n'
    '            eb = "";\n'
    '        else if (!eb.isEmpty() && !eb.startsWith("/")\n'
    '                && !"maia3".equals(eb) && !"cuckoochess".equals(eb))\n'
    '            eb = Environment.getExternalStorageDirectory() + File.separator + engineDir + File.separator + eb;\n'
    '        ctrl.setEngineBlack(eb);\n'
    '    }\n'
    '\n'
    '    private String shortEngineLabel(String engine) {\n'
    '        if ("maia3".equals(engine)) return "Maia3";\n'
    '        if ("cuckoochess".equals(engine)) return getString(R.string.cuckoochess_engine);\n'
    '        if (EngineUtil.isOpenExchangeEngine(engine)) {\n'
    '            String fn = new File(engine).getName();\n'
    '            for (ChessEngine ce : new ChessEngineResolver(this).resolveEngines())\n'
    '                if (EngineUtil.openExchangeFileName(ce).equals(fn))\n'
    '                    return ce.getName();\n'
    '        }\n'
    '        int idx = engine.lastIndexOf(\'/\');\n'
    '        return idx >= 0 ? engine.substring(idx + 1) : engine;\n'
    '    }\n'
    '\n'
    '    private void setEngineTitle(String engine, int elo) {',
)

t = resub(
    t,
    r'eName = getString\("cuckoochess"\.equals\(engine\) \?[\s\S]*?R\.string\.stockfish_engine\);',
    'eName = shortEngineLabel(engine);',
)

t = sub(
    t,
    '        if (ctrl != null && !ctrl.analysisMode())\n'
    '            if (elo != Integer.MAX_VALUE)\n'
    '                eName = String.format(Locale.US, "%s: %d", eName, elo);',
    '        if (ctrl != null && ctrl.getGameMode().getModeNr() == GameMode.TWO_COMPUTERS) {\n'
    '            String eb = settings.getString("engineBlack", "").trim();\n'
    '            if (!eb.isEmpty())\n'
    '                eName = eName + " vs " + shortEngineLabel(eb);\n'
    '        }\n'
    '        if (ctrl != null && !ctrl.analysisMode())\n'
    '            if (elo != Integer.MAX_VALUE)\n'
    '                eName = String.format(Locale.US, "%s: %d", eName, elo);',
)

t = resub(
    t,
    r'    private void computeNetEngineID\(\) \{.*?\n    \}',
    '    private String readNetEngineID(String engine) {\n'
    '        try {\n'
    '            if (engine != null && !engine.isEmpty() && EngineUtil.isNetEngine(engine)) {\n'
    '                String[] lines = FileUtil.readFile(engine);\n'
    '                if (lines.length >= 3)\n'
    '                    return lines[1] + ":" + lines[2];\n'
    '            }\n'
    '        } catch (IOException ignore) {\n'
    '        }\n'
    '        return "";\n'
    '    }\n'
    '\n'
    '    private void computeNetEngineID() {\n'
    '        String wEng = settings.getString("engine", "cuckoochess");\n'
    '        engineOptions.networkID = readNetEngineID(wEng);\n'
    '        if (ctrl != null)\n'
    '            ctrl.setBlackNetworkID(readNetEngineID(ctrl.getEngineBlack()));\n'
    '    }',
    flags=re.DOTALL,
)

t = sub(
    t,
    '        case SET_STRENGTH:\n'
    '            reShowDialog(SET_STRENGTH_DIALOG);\n'
    '            break;',
    '        case SET_STRENGTH:\n'
    '            if (ctrl.getGameMode().getModeNr() == GameMode.TWO_COMPUTERS\n'
    '                    && !settings.getString("engineBlack", "").trim().isEmpty())\n'
    '                reShowDialog(SET_STRENGTH_SIDE_DIALOG);\n'
    '            else\n'
    '                reShowDialog(SET_STRENGTH_DIALOG);\n'
    '            break;',
)

t = sub(
    t,
    '    static private final int RESULT_EDITOPTIONS = 10;',
    '    static private final int RESULT_EDITOPTIONS       = 10;\n'
    '    static private final int RESULT_EDITOPTIONS_BLACK = 11;',
)

t = sub(
    t,
    '        case RESULT_EDITOPTIONS:\n'
    '            if (resultCode == RESULT_OK) {\n'
    '                @SuppressWarnings("unchecked")\n'
    '                Map<String,String> uciOpts =\n'
    '                    (Map<String,String>)data.getSerializableExtra("org.petero.droidfish.ucioptions");\n'
    '                ctrl.setEngineUCIOptions(uciOpts);\n'
    '            }\n'
    '            break;',
    '        case RESULT_EDITOPTIONS:\n'
    '        case RESULT_EDITOPTIONS_BLACK:\n'
    '            if (resultCode == RESULT_OK) {\n'
    '                @SuppressWarnings("unchecked")\n'
    '                Map<String,String> uciOpts =\n'
    '                    (Map<String,String>)data.getSerializableExtra("org.petero.droidfish.ucioptions");\n'
    '                ctrl.setEngineUCIOptions(requestCode == RESULT_EDITOPTIONS_BLACK, uciOpts);\n'
    '            }\n'
    '            break;',
)

t = sub(
    t,
    '            } else { // two computers\n'
    '                flipped = !cb.pos.whiteMove;\n'
    '            }',
    '            } else { // two computers: keep board stable instead of flipping every ply\n'
    '                flipped = boardFlipped;\n'
    '            }',
)

t = sub(
    t,
    '    static private final int SET_STRENGTH_DIALOG = 28;',
    '    static private final int SET_STRENGTH_DIALOG = 28;\n'
    '    static private final int SELECT_ENGINE_DIALOG_BLACK = 29;\n'
    '    static private final int SET_STRENGTH_DIALOG_BLACK = 30;\n'
    '    static private final int SET_STRENGTH_SIDE_DIALOG = 31;',
)

t = sub(
    t,
    '        case SET_STRENGTH_DIALOG:            return setStrengthDialog();',
    '        case SET_STRENGTH_DIALOG:            return setStrengthDialog(false);\n'
    '        case SET_STRENGTH_DIALOG_BLACK:      return setStrengthDialog(true);\n'
    '        case SET_STRENGTH_SIDE_DIALOG:       return setStrengthSideDialog();',
)

t = sub(
    t,
    '        case SELECT_ENGINE_DIALOG_NOMANAGE:  return selectEngineDialog(true);',
    '        case SELECT_ENGINE_DIALOG_NOMANAGE:  return selectEngineDialog(true, false);\n'
    '        case SELECT_ENGINE_DIALOG_BLACK:     return selectEngineDialog(false, true);',
)

t = sub(
    t,
    '        case SELECT_ENGINE_DIALOG:           return selectEngineDialog(false);',
    '        case SELECT_ENGINE_DIALOG:           return selectEngineDialog(false, false);',
)

t = sub(
    t,
    '    private Dialog setStrengthDialog() {\n'
    '        EloStrengthSetter m = new EloStrengthSetter();\n'
    '        return m.getDialog();\n'
    '    }\n'
    '\n'
    '    /** Handle user interface to set engine strength. */\n'
    '    private class EloStrengthSetter {\n'
    '        private final EloData eloData = ctrl.eloData();',
    '    private Dialog setStrengthSideDialog() {\n'
    '        final String[] items = { "White engine", "Black engine" };\n'
    '        AlertDialog.Builder builder = new AlertDialog.Builder(this);\n'
    '        builder.setTitle(R.string.set_engine_strength);\n'
    '        builder.setItems(items, (dialog, item) ->\n'
    '            reShowDialog(item == 1 ? SET_STRENGTH_DIALOG_BLACK : SET_STRENGTH_DIALOG));\n'
    '        return builder.create();\n'
    '    }\n'
    '\n'
    '    private Dialog setStrengthDialog(boolean forBlack) {\n'
    '        EloStrengthSetter m = new EloStrengthSetter(forBlack);\n'
    '        return m.getDialog();\n'
    '    }\n'
    '\n'
    '    /** Handle user interface to set engine strength. */\n'
    '    private class EloStrengthSetter {\n'
    '        private final boolean forBlack;\n'
    '        private final EloData eloData;\n'
    '        EloStrengthSetter(boolean forBlack) {\n'
    '            this.forBlack = forBlack;\n'
    '            this.eloData = ctrl.eloData(forBlack);\n'
    '        }',
)

t = sub(
    t,
    '            builder.setTitle(R.string.set_engine_strength);',
    '            String sTitle = getString(R.string.set_engine_strength);\n'
    '            if (ctrl.getGameMode().getModeNr() == GameMode.TWO_COMPUTERS)\n'
    '                sTitle += forBlack ? " (Black)" : " (White)";\n'
    '            builder.setTitle(sTitle);',
)

t = sub(
    t,
    '                ctrl.setStrength(limitStrength, elo);',
    '                ctrl.setStrength(forBlack, limitStrength, elo);',
)

t = resub(
    t,
    r'    private Dialog selectEngineDialog\(final boolean abortOnCancel\) \{.*?\n    \}\n\n    private interface Loader',
    '    private Dialog selectEngineDialog(final boolean abortOnCancel, final boolean forBlack) {\n'
    '        final ArrayList<String> items = new ArrayList<>();\n'
    '        final ArrayList<String> ids = new ArrayList<>();\n'
    '        if (forBlack) {\n'
    '            ids.add(""); items.add("<Same as White>");\n'
    '        }\n'
    '        ids.add("cuckoochess"); items.add(getString(R.string.cuckoochess_engine));\n'
    '        ids.add("maia3"); items.add("Maia3 (NN)");\n'
    '\n'
    '        if (storageAvailable()) {\n'
    '            final String sep = File.separator;\n'
    '            final String base = Environment.getExternalStorageDirectory() + sep + engineDir + sep;\n'
    '            {\n'
    '                ChessEngineResolver resolver = new ChessEngineResolver(this);\n'
    '                List<ChessEngine> engines = resolver.resolveEngines();\n'
    '                ArrayList<Pair<String,String>> oexEngines = new ArrayList<>();\n'
    '                for (ChessEngine engine : engines) {\n'
    '                    if ((engine.getName() != null) && (engine.getFileName() != null) &&\n'
    '                            (engine.getPackageName() != null)) {\n'
    '                        oexEngines.add(new Pair<>(EngineUtil.openExchangeFileName(engine),\n'
    '                                engine.getName()));\n'
    '                    }\n'
    '                }\n'
    '                Collections.sort(oexEngines, (lhs, rhs) -> lhs.second.compareTo(rhs.second));\n'
    '                for (Pair<String,String> eng : oexEngines) {\n'
    '                    ids.add(base + EngineUtil.openExchangeDir + sep + eng.first);\n'
    '                    items.add(eng.second);\n'
    '                }\n'
    '            }\n'
    '\n'
    '            String[] fileNames = FileUtil.findFilesInDirectory(engineDir,\n'
    '                                                               fname -> !reservedEngineName(fname));\n'
    '            for (String file : fileNames) {\n'
    '                ids.add(base + file);\n'
    '                items.add(file);\n'
    '            }\n'
    '        }\n'
    '\n'
    '        String currEngine = forBlack ? settings.getString("engineBlack", "").trim() : ctrl.getEngine();\n'
    '        int defaultItem = 0;\n'
    '        final int nEngines = items.size();\n'
    '        for (int i = 0; i < nEngines; i++) {\n'
    '            if (ids.get(i).equals(currEngine)) {\n'
    '                defaultItem = i;\n'
    '                break;\n'
    '            }\n'
    '        }\n'
    '        AlertDialog.Builder builder = new AlertDialog.Builder(this);\n'
    '        builder.setTitle(forBlack ? "Select Black Engine" : getString(R.string.select_chess_engine));\n'
    '        builder.setSingleChoiceItems(items.toArray(new String[0]), defaultItem,\n'
    '                (dialog, item) -> {\n'
    '                    if ((item < 0) || (item >= nEngines))\n'
    '                        return;\n'
    '                    Editor editor = settings.edit();\n'
    '                    String engine = ids.get(item);\n'
    '                    if (forBlack) {\n'
    '                        editor.putString("engineBlack", engine);\n'
    '                        editor.apply();\n'
    '                        dialog.dismiss();\n'
    '                        setEngineBlackFromPrefs();\n'
    '                        setEngineOptions(false);\n'
    '                        setEngineTitle(ctrl.getEngine(), ctrl.eloData().getEloToUse());\n'
    '                    } else {\n'
    '                        editor.putString("engine", engine);\n'
    '                        editor.apply();\n'
    '                        dialog.dismiss();\n'
    '                        setEngineOptions(false);\n'
    '                        setEngine(engine);\n'
    '                    }\n'
    '                });\n'
    '        builder.setOnCancelListener(dialog -> {\n'
    '            if (!abortOnCancel)\n'
    '                reShowDialog(MANAGE_ENGINES_DIALOG);\n'
    '        });\n'
    '        return builder.create();\n'
    '    }\n\n    private interface Loader',
    flags=re.DOTALL,
)

t = resub(
    t,
    r'    private Dialog manageEnginesDialog\(\) \{.*?\n    \}\n\n    /\*\* Return true if engine UCI options can be set now\. \*/\n    private boolean canSetEngineOptions\(\) \{.*?\n    \}\n\n    /\*\* Start activity to set engine options\. \*/\n    private void setEngineOptions\(\) \{.*?\n    \}',
    '    private Dialog manageEnginesDialog() {\n'
    '        final int SELECT_ENGINE       = 0;\n'
    '        final int SELECT_ENGINE_BLACK = 1;\n'
    '        final int SET_OPTS_WHITE      = 2;\n'
    '        final int SET_OPTS_BLACK      = 3;\n'
    '        final int SWAP_ENGINES        = 4;\n'
    '        final int CONFIG_NET_ENGINE   = 5;\n'
    '        final int SET_MULTIPV         = 6;\n'
    '        boolean twoComp = ctrl.getGameMode().getModeNr() == GameMode.TWO_COMPUTERS;\n'
    '        List<String> lst = new ArrayList<>();\n'
    '        final List<Integer> actions = new ArrayList<>();\n'
    '        if (twoComp) {\n'
    '            lst.add("Select White Engine"); actions.add(SELECT_ENGINE);\n'
    '            lst.add("Select Black Engine"); actions.add(SELECT_ENGINE_BLACK);\n'
    '            if (canSetEngineOptions(false)) {\n'
    '                lst.add("White Engine Options"); actions.add(SET_OPTS_WHITE);\n'
    '            }\n'
    '            if (canSetEngineOptions(true)) {\n'
    '                lst.add("Black Engine Options"); actions.add(SET_OPTS_BLACK);\n'
    '            }\n'
    '            if (!settings.getString("engineBlack", "").trim().isEmpty()) {\n'
    '                lst.add("Swap White / Black"); actions.add(SWAP_ENGINES);\n'
    '            }\n'
    '        } else {\n'
    '            lst.add(getString(R.string.select_engine)); actions.add(SELECT_ENGINE);\n'
    '            if (canSetEngineOptions(false)) {\n'
    '                lst.add(getString(R.string.set_engine_options));\n'
    '                actions.add(SET_OPTS_WHITE);\n'
    '            }\n'
    '        }\n'
    '        if (ctrl.maxPV() > 1) {\n'
    '            lst.add(getString(R.string.num_variations)); actions.add(SET_MULTIPV);\n'
    '        }\n'
    '        lst.add(getString(R.string.configure_network_engine)); actions.add(CONFIG_NET_ENGINE);\n'
    '        AlertDialog.Builder builder = new AlertDialog.Builder(this);\n'
    '        builder.setTitle(R.string.option_manage_engines);\n'
    '        builder.setItems(lst.toArray(new String[0]), (dialog, item) -> {\n'
    '            switch (actions.get(item)) {\n'
    '            case SELECT_ENGINE:\n'
    '                reShowDialog(SELECT_ENGINE_DIALOG);\n'
    '                break;\n'
    '            case SELECT_ENGINE_BLACK:\n'
    '                reShowDialog(SELECT_ENGINE_DIALOG_BLACK);\n'
    '                break;\n'
    '            case SET_OPTS_WHITE:\n'
    '                editEngineOptions(false);\n'
    '                break;\n'
    '            case SET_OPTS_BLACK:\n'
    '                editEngineOptions(true);\n'
    '                break;\n'
    '            case SWAP_ENGINES: {\n'
    '                String w = settings.getString("engine", "cuckoochess");\n'
    '                String b = settings.getString("engineBlack", "").trim();\n'
    '                if (!b.isEmpty()) {\n'
    '                    Editor ed = settings.edit();\n'
    '                    ed.putString("engine", b);\n'
    '                    ed.putString("engineBlack", w);\n'
    '                    ed.apply();\n'
    '                    ctrl.swapEngines();\n'
    '                    setEngineOptions(false);\n'
    '                }\n'
    '                break;\n'
    '            }\n'
    '            case SET_MULTIPV:\n'
    '                new MultiPVSet().multiPVDialog(Math.min(Math.max(numPV, 1), ctrl.maxPV()), ctrl.maxPV());\n'
    '                break;\n'
    '            case CONFIG_NET_ENGINE:\n'
    '                reShowDialog(NETWORK_ENGINE_DIALOG);\n'
    '                break;\n'
    '            }\n'
    '        });\n'
    '        return builder.create();\n'
    '    }\n'
    '\n'
    '    /** Return true if engine UCI options can be set now. */\n'
    '    private boolean canSetEngineOptions() {\n'
    '        return canSetEngineOptions(false);\n'
    '    }\n'
    '\n'
    '    private boolean canSetEngineOptions(boolean forBlack) {\n'
    '        if (!storageAvailable())\n'
    '            return false;\n'
    '        UCIOptions uciOpts = ctrl.getUCIOptions(forBlack);\n'
    '        if (uciOpts == null)\n'
    '            return false;\n'
    '        for (String name : uciOpts.getOptionNames())\n'
    '            if (uciOpts.getOption(name).visible)\n'
    '                return true;\n'
    '        return false;\n'
    '    }\n'
    '\n'
    '    /** Start activity to set engine options. */\n'
    '    private void setEngineOptions() {\n'
    '        editEngineOptions(false);\n'
    '    }\n'
    '\n'
    '    private void editEngineOptions(boolean forBlack) {\n'
    '        Intent i = new Intent(DroidFish.this, EditOptions.class);\n'
    '        UCIOptions uciOpts = ctrl.getUCIOptions(forBlack);\n'
    '        if (uciOpts != null) {\n'
    '            String engId = forBlack ? ctrl.getEngineBlack() : ctrl.getEngine();\n'
    '            String label = shortEngineLabel(engId) + (forBlack ? " (Black)" : " (White)");\n'
    '            i.putExtra("org.petero.droidfish.ucioptions", uciOpts);\n'
    '            i.putExtra("org.petero.droidfish.enginename", label);\n'
    '            i.putExtra("org.petero.droidfish.workDir", engineOptions.workDir);\n'
    '            boolean localEngine = readNetEngineID(engId).isEmpty();\n'
    '            i.putExtra("org.petero.droidfish.localEngine", localEngine);\n'
    '            startActivityForResult(i, forBlack ? RESULT_EDITOPTIONS_BLACK : RESULT_EDITOPTIONS);\n'
    '        }\n'
    '    }',
    flags=re.DOTALL,
)

t = sub(
    t,
    '                setEngine(engine);\n'
    '            }\n'
    '            dialog.cancel();',
    '                setEngine(engine);\n'
    '            }\n'
    '            String eb = settings.getString("engineBlack", "");\n'
    '            if (eb.equals(networkEngineToConfig)) {\n'
    '                Editor editor = settings.edit();\n'
    '                editor.putString("engineBlack", "");\n'
    '                editor.apply();\n'
    '                setEngineBlackFromPrefs();\n'
    '            }\n'
    '            dialog.cancel();',
)

t = resub(
    t,
    r'    @Override\n    public void reportEngineName\(String engine\) \{.*?\n    \}',
    '    @Override\n'
    '    public void reportEngineName(String engine) {\n'
    '        setStatusString(getString(R.string.engine) + ": " + engine);\n'
    '    }',
    flags=re.DOTALL,
)
t = sub(
    t,
    '        if (gameMode.analysisMode()) {\n'
    '            numPV = Math.min(Math.max(numPV, 1), maxPV);\n'
    '            if (maxPV > 1) {\n'
    '                lst.add(getString(R.string.num_variations)); actions.add(MULTIPV_SET);\n'
    '            }\n'
    '        }',
    '        numPV = Math.min(Math.max(numPV, 1), maxPV);\n'
    '        if (maxPV > 1) {\n'
    '            lst.add(getString(R.string.num_variations)); actions.add(MULTIPV_SET);\n'
    '        }',
)
t = sub(
    t,
    '    private TextView status;',
    '    private TextView status;\n'
    '    private String lastComputerMoveNote = "";',
)
t = sub(
    t,
    '        case ALIVE:\n'
    '            str = Integer.valueOf(s.moveNr).toString();\n'
    '            if (s.white)\n'
    '                str += ". " + getString(R.string.whites_move);\n'
    '            else\n'
    '                str += "... " + getString(R.string.blacks_move);\n'
    '            if (s.ponder) str += " (" + getString(R.string.ponder) + ")";\n'
    '            if (s.thinking) str += " (" + getString(R.string.thinking) + ")";\n'
    '            if (s.analyzing) str += " (" + getString(R.string.analyzing) + ")";\n'
    '            break;',
    '        case ALIVE:\n'
    '            str = Integer.valueOf(s.moveNr).toString();\n'
    '            if (s.white)\n'
    '                str += ". " + getString(R.string.whites_move);\n'
    '            else\n'
    '                str += "... " + getString(R.string.blacks_move);\n'
    '            if (s.ponder) str += " (" + getString(R.string.ponder) + ")";\n'
    '            if (s.thinking) str += " (" + getString(R.string.thinking) + ")";\n'
    '            if (s.analyzing) str += " (" + getString(R.string.analyzing) + ")";\n'
    '            if (!lastComputerMoveNote.isEmpty() && !s.thinking)\n'
    '                str += " [" + lastComputerMoveNote + "]";\n'
    '            break;',
)
t = sub(
    t,
    '    @Override\n'
    '    public void movePlayed(Position pos, Move move, boolean computerMove) {',
    '    @Override\n'
    '    public void movePlayed(Position pos, Move move, boolean computerMove) {\n'
    '        if (computerMove && move != null) {\n'
    '            boolean local = !settings.getString("viewPieceType", "1").equals("0");\n'
    '            lastComputerMoveNote = TextIO.moveToString(pos, move, false, local);\n'
    '        } else if (!computerMove) {\n'
    '            lastComputerMoveNote = "";\n'
    '        }',
)
save(p, o, t, "DroidFish.java")

# ---------- 9. DroidFishApp/src/main/res/xml/preferences.xml ----------
p, t = load("DroidFishApp/src/main/res/xml/preferences.xml")
if 'android:key="proEngineOptions"' not in t:
    o = t
    frag = (
        '    <CheckBoxPreference android:key="proEngineOptions"\n'
        '        android:title="Pro engine options (Lc0 --show-hidden)"\n'
        '        android:summary="Show all UCI options (incl. UCI_ShowWDL) and pass --show-hidden to Lc0/Leela"\n'
        '        android:defaultValue="true" />\n'
        '    <EditTextPreference android:key="extraSetOptions"\n'
        '        android:title="Extra UCI setoptions"\n'
        '        android:summary="Name=value or full setoption line, separated by newline or ; (no ConfigFile)"\n'
        '        android:inputType="textMultiLine"\n'
        '        android:defaultValue="" />\n'
        '    <EditTextPreference android:key="whiteSearchLimit"\n'
        '        android:title="White search limit"\n'
        '        android:summary="nodes 1000000 / depth 20 / movetime 5000 / empty = clock"\n'
        '        android:defaultValue="" />\n'
        '    <EditTextPreference android:key="blackSearchLimit"\n'
        '        android:title="Black search limit"\n'
        '        android:summary="nodes 100000 / depth 18 / movetime 3000 / empty = clock"\n'
        '        android:defaultValue="" />\n'
    )
    i = t.rfind("</PreferenceScreen>")
    if i < 0:
        sys.exit("NOT FOUND: </PreferenceScreen>")
    t = t[:i] + frag + t[i:]
    save(p, o, t, "preferences.xml")

# ---------- 10. Maia3Engine.java (sq*12 fixed + per-slot .ini + nodes/time/nps) ----------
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
import java.util.HashMap;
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
import org.petero.droidfish.gamelogic.UndoInfo;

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
    private String sessionStamp = "";

    private int threads = 2;
    private float temperature = 1.0f;
    private float topP = 1.0f;
    private int selfElo = 1500;
    private int oppoElo = 1500;
    private boolean limitStrength = false;
    private int uciElo = 1500;
    private int multiPV = 3;
    private String weightsFile = "";
    private boolean useHistory = false;

    private String fenStr = TextIO.startPosFEN;
    private ArrayList<String> uciMoves = new ArrayList<>();
    private boolean pendingSearch = false;
    private String pendingBest = null;
    private boolean quit = false;

    public Maia3Engine() {
        this("main");
    }

    public Maia3Engine(String slot) {
        this.slot = (slot == null || slot.isEmpty()) ? "main" : slot;
    }

    @Override
    protected void startProcess() {
        engineThread = new Thread(this::mainLoop);
        engineThread.setPriority(Thread.NORM_PRIORITY - 1);
        engineThread.start();
    }

    @Override
    protected File getDefaultOptionsFile() {
        return new File(Environment.getExternalStorageDirectory(),
                "/DroidFish/uci/maia3.ini");
    }

    @Override
    protected File getOptionsFile() {
        return resolveSlotOptionsFile(getDefaultOptionsFile());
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
            engineToGui.printLine("option name UseHistory type check default false");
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
            if (n.equals("threads")) threads = Math.max(1, Math.min(8, Integer.parseInt(v)));
            else if (n.equals("temperature")) temperature = Float.parseFloat(v);
            else if (n.equals("topp")) topP = Float.parseFloat(v);
            else if (n.equals("selfelo")) selfElo = Integer.parseInt(v);
            else if (n.equals("oppoelo")) oppoElo = Integer.parseInt(v);
            else if (n.equals("uci_limitstrength")) limitStrength = v.equalsIgnoreCase("true");
            else if (n.equals("uci_elo")) uciElo = Integer.parseInt(v);
            else if (n.equals("multipv")) multiPV = Math.max(1, Math.min(20, Integer.parseInt(v)));
            else if (n.equals("usehistory")) useHistory = v.equalsIgnoreCase("true");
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
        for (int i = 0; i < tokens.length; i++) {
            if (tokens[i].equals("searchmoves")) {
                searchMoves = new ArrayList<>();
                for (int j = i + 1; j < tokens.length; j++) {
                    Move m = TextIO.UCIstringToMove(tokens[j]);
                    if (m != null)
                        searchMoves.add(m);
                }
                break;
            }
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
            pos.makeMove(m, new UndoInfo());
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
            long t0 = System.currentTimeMillis();
            float[] logits = runPolicy(frames);
            boolean[] ok = new boolean[VOCAB];
            for (Move m : legal)
                ok[moveIndex(pos, m)] = true;
            int chosen = sample(logits, ok);
            Move best = moveFromIndex(pos, chosen, legal);
            ArrayList<Move> cands = topCandidates(pos, logits, legal,
                    Math.min(multiPV, legal.size()));
            int[] wdls = runValueBatch(pos, frames, cands);
            int elapsed = (int) Math.max(1, System.currentTimeMillis() - t0);
            int nodes = 1 + cands.size();
            int nps = (int) ((nodes * 1000L) / elapsed);
            for (int r = 0; r < cands.size(); r++) {
                int win = wdls[r * 3], draw = wdls[r * 3 + 1], loss = wdls[r * 3 + 2];
                engineToGui.printLine(
                        "info depth 1 multipv %d score cp %d wdl %d %d %d nodes %d time %d nps %d pv %s",
                        r + 1, cpFromWdl(win, draw, loss), win, draw, loss,
                        nodes, elapsed, nps, TextIO.moveToUCIString(cands.get(r)));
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
        if (!useHistory) {
            frames.add(tokenize(finalPos));
            return frames;
        }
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
            p.makeMove(m, new UndoInfo());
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

    private static float[][][] tokensTensorBatch(ArrayList<ArrayDeque<float[]>> list) {
        int batch = list.size();
        float[][][] x = new float[batch][64][TDIM];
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
                    System.arraycopy(padded[h], sq * 12, x[b][sq], h * 12, 12);
        }
        return x;
    }

    private float[] runPolicy(ArrayDeque<float[]> frames) throws Exception {
        ArrayList<ArrayDeque<float[]>> one = new ArrayList<>(1);
        one.add(frames);
        float[][][] x = tokensTensorBatch(one);
        long[] se = { effSelfElo() };
        long[] oe = { effOppoElo() };
        try (OnnxTensor tX = OnnxTensor.createTensor(env, x);
             OnnxTensor tS = OnnxTensor.createTensor(env, se);
             OnnxTensor tO = OnnxTensor.createTensor(env, oe)) {
            HashMap<String, OnnxTensor> in = new HashMap<>();
            in.put("tokens", tX);
            in.put("self_elos", tS);
            in.put("oppo_elos", tO);
            try (OrtSession.Result res = session.run(in)) {
                return ((float[][]) res.get(0).getValue())[0];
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
        ArrayList<ArrayDeque<float[]>> batch = new ArrayList<>(k);
        for (Move m : cands) {
            Position p2 = new Position(pos);
            p2.makeMove(m, new UndoInfo());
            ArrayDeque<float[]> fr = useHistory ? new ArrayDeque<>(frames) : new ArrayDeque<>(1);
            while (fr.size() >= HISTORY)
                fr.pollFirst();
            fr.add(tokenize(p2));
            batch.add(fr);
        }
        float[][][] x = tokensTensorBatch(batch);
        long[] se = new long[k];
        long[] oe = new long[k];
        for (int i = 0; i < k; i++) {
            se[i] = effOppoElo();   // side to move after our move is opponent
            oe[i] = effSelfElo();
        }
        try (OnnxTensor tX = OnnxTensor.createTensor(env, x);
             OnnxTensor tS = OnnxTensor.createTensor(env, se);
             OnnxTensor tO = OnnxTensor.createTensor(env, oe)) {
            HashMap<String, OnnxTensor> in = new HashMap<>();
            in.put("tokens", tX);
            in.put("self_elos", tS);
            in.put("oppo_elos", tO);
            try (OrtSession.Result res = session.run(in)) {
                float[][] v = (float[][]) res.get(1).getValue();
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
        int bestIdx = -1;
        float max = Float.NEGATIVE_INFINITY;
        for (int i = 0; i < VOCAB; i++) {
            if (ok[i] && logits[i] > max) {
                max = logits[i];
                bestIdx = i;
            }
        }
        if (temperature <= 0f || bestIdx < 0)
            return Math.max(0, bestIdx);

        double sum = 0.0;
        double[] pr = new double[VOCAB];
        for (int i = 0; i < VOCAB; i++) {
            if (ok[i]) {
                pr[i] = Math.exp((logits[i] - max) / temperature);
                sum += pr[i];
            }
        }
        for (int i = 0; i < VOCAB; i++)
            pr[i] /= sum;

        if (topP < 1.0f) {
            Integer[] idx = new Integer[VOCAB];
            for (int i = 0; i < VOCAB; i++) idx[i] = i;
            Arrays.sort(idx, (a, b) -> Double.compare(pr[b], pr[a]));
            boolean[] inTopP = new boolean[VOCAB];
            double cum = 0.0;
            double keep = 0.0;
            for (int i : idx) {
                if (!ok[i]) continue;
                inTopP[i] = true;
                cum += pr[i];
                keep += pr[i];
                if (cum >= topP) break;
            }
            for (int i = 0; i < VOCAB; i++)
                pr[i] = (inTopP[i] && keep > 0.0) ? (pr[i] / keep) : 0.0;
        }

        double r = rnd.nextDouble();
        double acc = 0.0;
        for (int i = 0; i < VOCAB; i++) {
            if (pr[i] <= 0.0) continue;
            acc += pr[i];
            if (r <= acc)
                return i;
        }
        return bestIdx;
    }

    private ArrayList<Move> topCandidates(Position pos, float[] logits,
            ArrayList<Move> legal, int k) {
        ArrayList<Move> ret = new ArrayList<>(k);
        boolean[] used = new boolean[legal.size()];
        for (int n = 0; n < k; n++) {
            int bestJ = -1;
            float bestV = Float.NEGATIVE_INFINITY;
            for (int j = 0; j < legal.size(); j++) {
                if (used[j])
                    continue;
                float v = logits[moveIndex(pos, legal.get(j))];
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

    private String computeStamp(String path) {
        File f = new File(path);
        return threads + ":" + path + ":" + f.length() + ":" + f.lastModified();
    }

    private void ensureSession() {
        try {
            String path = weightsFile;
            if (path.isEmpty() || !new File(path).isFile())
                path = copyAssetModel();
            if (path == null) {
                engineToGui.printLine("info string Maia3: no model available");
                closeSession();
                return;
            }
            String stamp = computeStamp(path);
            if (session != null && stamp.equals(sessionStamp))
                return;
            closeSession();
            env = OrtEnvironment.getEnvironment(); // process-global singleton; never close() it
            OrtSession.SessionOptions so = new OrtSession.SessionOptions();
            so.setIntraOpNumThreads(threads);
            session = env.createSession(path, so);
            sessionStamp = stamp;
        } catch (Exception e) {
            engineToGui.printLine("info string Maia3 session error: " + e.getMessage());
            session = null;
            sessionStamp = "";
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
        } catch (Exception ignore) {
        }
        session = null;
        sessionStamp = "";
    }
}
'''
write("DroidFishApp/src/main/java/org/petero/droidfish/engine/Maia3Engine.java",
      JAVA, "Maia3Engine.java")

# ---------- 11. tools/export_onnx.py (tests B=1, B=3 & verifies checkpoint keys) ----------
EXPORT = r'''import argparse
import numpy as np
import onnxruntime as ort
import torch
import torch.nn.functional as F
from torch.nn import RMSNorm
from maia3.models import MHA, MAIA3Model
from maia3.model_registry import (resolve_model_spec, apply_model_config,
                                  resolve_checkpoint_path)


def manual_mha(self, query, key=None, value=None, need_weights=False,
               attn_mask=None, **kw):
    """Export-friendly MHA supporting dynamic batch sizes."""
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


def manual_rms_norm(self, x):
    eps = self.eps if self.eps is not None else float(torch.finfo(x.dtype).eps)
    y = x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + eps)
    return y * self.weight if self.weight is not None else y


ap = argparse.ArgumentParser()
ap.add_argument("--model", default="maia3-5m")
ap.add_argument("--out", default="maia3.onnx")
a = ap.parse_args()

spec = resolve_model_spec(a.model)
cfg = argparse.Namespace(device="cpu", trust_checkpoint=False, use_amp=False)
apply_model_config(cfg, spec)
cfg.checkpoint_path = resolve_checkpoint_path(spec)

model = MAIA3Model(cfg)
ckpt = torch.load(cfg.checkpoint_path, map_location="cpu", weights_only=True)
sd = ckpt["model_state_dict"] if isinstance(ckpt, dict) and "model_state_dict" in ckpt else ckpt
renamed = {k.replace("smolgen", "gab"): v for k, v in sd.items()}
missing, unexpected = model.load_state_dict(renamed, strict=False)
print("missing keys:", missing)
print("unexpected keys:", unexpected)
bad_missing = [k for k in missing if "rpe_factorizer" not in k]
assert not bad_missing, f"Missing model weights: {bad_missing}"
model.eval()

torch.manual_seed(0)
tok1 = torch.randn(1, 64, 12 * cfg.history + 1)
elo1 = torch.full((1,), 1500, dtype=torch.long)
tok3 = torch.randn(3, 64, 12 * cfg.history + 1)
elo3 = torch.tensor([1200, 1500, 1900], dtype=torch.long)

with torch.no_grad():
    ref1 = model(tok1, elo1, elo1)
    ref3 = model(tok3, elo3, elo3)
    MHA.forward = manual_mha
    RMSNorm.forward = manual_rms_norm
    got1 = model(tok1, elo1, elo1)
    got3 = model(tok3, elo3, elo3)

for label, ref, got in [("B=1", ref1, got1), ("B=3", ref3, got3)]:
    diffs = [(r - g).abs().max().item() for r, g in zip(ref, got)]
    print(f"rewrite diff ({label}):", diffs)
    assert max(diffs) < 1e-4

names = ["tokens", "self_elos", "oppo_elos",
         "logits_move", "logits_value", "logits_ponder"]
torch.onnx.export(model, (tok1, elo1, elo1), a.out,
                  input_names=names[:3], output_names=names[3:],
                  dynamic_axes={n: {0: "batch"} for n in names},
                  opset_version=17, do_constant_folding=True,
                  dynamo=False)

sess = ort.InferenceSession(a.out, providers=["CPUExecutionProvider"])
for label, tok, elo, got in [("B=1", tok1, elo1, got1), ("B=3", tok3, elo3, got3)]:
    B = tok.shape[0]
    o = sess.run(None, {"tokens": tok.numpy(), "self_elos": elo.numpy(),
                        "oppo_elos": elo.numpy()})
    assert o[0].shape == (B, 4352), o[0].shape
    assert o[1].shape == (B, 3), o[1].shape
    assert o[2].shape == (B,), o[2].shape
    diffs = [float(np.abs(x - y.detach().numpy()).max()) for x, y in zip(o, got)]
    print(f"ORT diff ({label}):", diffs)
    assert max(diffs) < 1e-3

import chess
from maia3.dataset import tokenize_board

b0 = chess.Board()
b1 = chess.Board()
b1.push_uci("e2e4")
f0 = tokenize_board(b0)
f1 = tokenize_board(b1)

for label, seq in [("startpos x8", [f0] * 8),
                   ("1.e4 x8", [f1] * 8),
                   ("startpos x7 + 1.e4", [f0] * 7 + [f1])]:
    tx = torch.cat([torch.cat(seq, dim=1).unsqueeze(0), torch.zeros(1, 64, 1)], dim=2)
    with torch.no_grad():
        _, lv, _ = model(tx, elo1, elo1)
    pt_p = [round(v, 4) for v in torch.softmax(lv[0].float(), dim=-1).tolist()]
    o = sess.run(None, {"tokens": tx.numpy(), "self_elos": elo1.numpy(), "oppo_elos": elo1.numpy()})
    ort_p = [round(float(v), 4) for v in torch.softmax(torch.tensor(o[1][0]), dim=-1).tolist()]
    print(f"{label} -> PT [L,D,W]: {pt_p} | ORT [L,D,W]: {ort_p}")
'''
write("tools/export_onnx.py", EXPORT, "tools/export_onnx.py")

print("\n".join(log) if log else "nothing to do")
