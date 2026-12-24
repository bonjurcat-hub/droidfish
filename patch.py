#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DroidFish full patch:
1. Removes internal Stockfish (keeps GTB, RTB, nativeutil).
2. Defaults: 3m+0s, full game (0 moves), No book (nobook:).
3. Readable arrows: outline halo, opacity floor, numbered PV pills, end ring,
   and 1.0x/0.78x/0.62x/0.50x MultiPV candidate widths.
4. Separate Analysis engine + shows current White/Black/Analysis labels in menu.
5. Lc0 pro/hidden support (auto --show-hidden, Extra UCI setoptions, blocks
   ConfigFile, keeps real binary name, captures stderr, >32-bit spin).
6. NPS limiting in search limits (native NodesPerSecondLimit for Lc0,
   software nodes conversion for other engines).
7. Dual persistent engines for TWO_COMPUTERS + per-slot .ini + MultiPV in play
   + non-blocking status move notifications (no Touch-blocking Toast) + WDL/ML.
8. Toggleable bot-game PGN annotation logging (N lines, depth, nodes, WDL, Q, cp, PV).
9. Built-in Round-Robin TournamentManager with per-player custom options/limits,
   live standings, resume support, and incremental PGN saving.
10. In-process Maia3 ONNX engine with PUCT-MCTS, Contempt, and logits_ponder delay.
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
    sys.exit(f"NOT FOUND: {old[:90]!r}")


def resub(t, pat, new, flags=0):
    if new in t:
        return t
    out, n = re.subn(pat, lambda m: new, t, flags=flags)
    if n == 0:
        sys.exit(f"NOT FOUND (re): {pat[:90]}")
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

# ---------- 3. Defaults: 3 min, +0 sec, full game (0 moves) in all strings.xml ----------
for sp in sorted((ROOT / "DroidFishApp/src/main/res").glob("values*/strings.xml")):
    old_s = sp.read_text(encoding="utf-8")
    new_s = re.sub(r'(<string name="moves_per_session_default">)[^<]*(</string>)', r'\g<1>0\g<2>', old_s)
    new_s = re.sub(r'(<string name="time_control_default">)[^<]*(</string>)', r'\g<1>180000\g<2>', new_s)
    new_s = re.sub(r'(<string name="time_increment_default">)[^<]*(</string>)', r'\g<1>0\g<2>', new_s)
    save(sp, old_s, new_s, f"defaults:{sp.parent.name}")

# ---------- 4. ChessBoard.java (readable PV & scaled MultiPV arrows) ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/view/ChessBoard.java")
o = t

t = sub(
    t,
    '    private List<Move> moveHints;',
    '    private List<Move> moveHints;\n'
    '    private boolean moveHintsAreCandidates = false;',
)

t = resub(
    t,
    r'    private void drawMoveHints\(Canvas canvas\) \{.*?\n    \}\n\n    abstract protected void drawExtraSquares',
    '    private void drawMoveHints(Canvas canvas) {\n'
    '        if ((moveHints == null) || moveHints.isEmpty() || blindMode)\n'
    '            return;\n'
    '        final int n = Math.min(12, moveHints.size());\n'
    '        final float half = sqSize * 0.5f;\n'
    '        final float baseD = sqSize / 8.0f;\n'
    '        final double v = 35.0 * Math.PI / 180.0;\n'
    '        final double cosv = Math.cos(v);\n'
    '        final double sinv = Math.sin(v);\n'
    '        final double tanv = Math.tan(v);\n'
    '\n'
    '        Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);\n'
    '        fillPaint.setStyle(Paint.Style.FILL);\n'
    '\n'
    '        Paint outlinePaint = new Paint(Paint.ANTI_ALIAS_FLAG);\n'
    '        outlinePaint.setStyle(Paint.Style.STROKE);\n'
    '        outlinePaint.setStrokeJoin(Paint.Join.ROUND);\n'
    '        outlinePaint.setStrokeCap(Paint.Cap.ROUND);\n'
    '        outlinePaint.setStrokeWidth(Math.max(1.5f, sqSize * 0.032f));\n'
    '\n'
    '        Paint badgePaint = new Paint(Paint.ANTI_ALIAS_FLAG);\n'
    '        badgePaint.setStyle(Paint.Style.FILL);\n'
    '\n'
    '        Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);\n'
    '        textPaint.setColor(0xFFFFFFFF);\n'
    '        textPaint.setTextAlign(Paint.Align.CENTER);\n'
    '        textPaint.setFakeBoldText(true);\n'
    '\n'
    '        // Draw back-to-front so rank-1 / ply-1 arrows stay crisp on top.\n'
    '        for (int i = n - 1; i >= 0; i--) {\n'
    '            Move m = moveHints.get(i);\n'
    '            if ((m == null) || (m.from == m.to))\n'
    '                continue;\n'
    '            XYCoord crd0 = sqToPix(Position.getX(m.from), Position.getY(m.from));\n'
    '            XYCoord crd1 = sqToPix(Position.getX(m.to), Position.getY(m.to));\n'
    '            float x0 = crd0.x + half;\n'
    '            float y0 = crd0.y + half;\n'
    '            float x1 = crd1.x + half;\n'
    '            float y1 = crd1.y + half;\n'
    '            float dist = (float) Math.hypot(x1 - x0, y1 - y0);\n'
    '            if (dist < 1f)\n'
    '                continue;\n'
    '\n'
    '            float widthScale;\n'
    '            int rgb;\n'
    '            int alpha;\n'
    '            if (moveHintsAreCandidates) {\n'
    '                // MultiPV candidates from the same position: best = 1.0x.\n'
    '                if (i == 0)      { widthScale = 1.00f; rgb = 0x00BFA5; alpha = 235; }\n'
    '                else if (i == 1) { widthScale = 0.78f; rgb = 0x2979FF; alpha = 215; }\n'
    '                else if (i == 2) { widthScale = 0.62f; rgb = 0xFFB300; alpha = 200; }\n'
    '                else             { widthScale = 0.50f; rgb = 0x90A4AE; alpha = 185; }\n'
    '            } else {\n'
    '                // Single PV sequence: color by side parity, hard alpha floor, slight taper.\n'
    '                widthScale = Math.max(0.70f, 1.00f - i * 0.045f);\n'
    '                rgb = (i % 2 == 0) ? 0x2979FF : 0xFF5722;\n'
    '                alpha = Math.max(158, 238 - i * 9);\n'
    '            }\n'
    '\n'
    '            float h = half * widthScale;\n'
    '            float d = baseD * widthScale;\n'
    '            float x2 = dist + d * 0.5f;\n'
    '            float x3 = (float)(x2 - h * cosv);\n'
    '            float y3 = (float)(-h * sinv);\n'
    '            float x4 = (float)(x3 - d * sinv);\n'
    '            float y4 = (float)(y3 + d * cosv);\n'
    '            float x5 = (float)(x4 + (-d / 2.0f - y4) / tanv);\n'
    '            float y5 = -d / 2.0f;\n'
    '            float y6 = y5 * 0.55f;\n'
    '\n'
    '            Path path = new Path();\n'
    '            path.moveTo(x2, 0);\n'
    '            path.lineTo(x3, y3);\n'
    '            path.lineTo(x5, y5);\n'
    '            path.lineTo(0, y6);\n'
    '            path.lineTo(0, -y6);\n'
    '            path.lineTo(x5, -y5);\n'
    '            path.lineTo(x3, -y3);\n'
    '            path.close();\n'
    '\n'
    '            Matrix mtx = new Matrix();\n'
    '            mtx.postRotate((float)(Math.atan2(y1 - y0, x1 - x0) * 180.0 / Math.PI));\n'
    '            mtx.postTranslate(x0, y0);\n'
    '            path.transform(mtx);\n'
    '\n'
    '            fillPaint.setColor((alpha << 24) | rgb);\n'
    '            outlinePaint.setColor((Math.min(220, alpha) << 24) | 0x101010);\n'
    '            canvas.drawPath(path, fillPaint);\n'
    '            canvas.drawPath(path, outlinePaint);\n'
    '\n'
    '            // Highlight final destination of a PV line so the resulting position pops.\n'
    '            if (!moveHintsAreCandidates && i == n - 1 && n >= 2) {\n'
    '                Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG);\n'
    '                ring.setStyle(Paint.Style.STROKE);\n'
    '                ring.setStrokeWidth(Math.max(2f, sqSize * 0.06f));\n'
    '                ring.setColor(0xE6FFFFFF);\n'
    '                canvas.drawCircle(x1, y1, sqSize * 0.40f, ring);\n'
    '                ring.setStrokeWidth(Math.max(1.5f, sqSize * 0.03f));\n'
    '                ring.setColor(0xFF000000 | rgb);\n'
    '                canvas.drawCircle(x1, y1, sqSize * 0.40f, ring);\n'
    '            }\n'
    '\n'
    '            // Draw crisp numbered badge (step # for PV, rank # for MultiPV candidates).\n'
    '            float frac = moveHintsAreCandidates ? 0.56f : 0.62f;\n'
    '            float bx = x0 + (x1 - x0) * frac;\n'
    '            float by = y0 + (y1 - y0) * frac;\n'
    '            float r = sqSize * (moveHintsAreCandidates ? (i == 0 ? 0.165f : 0.14f) : 0.155f);\n'
    '            badgePaint.setColor(0xE6111111);\n'
    '            canvas.drawCircle(bx, by, r, badgePaint);\n'
    '            outlinePaint.setStrokeWidth(Math.max(1f, sqSize * 0.02f));\n'
    '            outlinePaint.setColor(0xFF000000 | rgb);\n'
    '            canvas.drawCircle(bx, by, r, outlinePaint);\n'
    '            outlinePaint.setStrokeWidth(Math.max(1.5f, sqSize * 0.032f));\n'
    '            textPaint.setTextSize(r * 1.45f);\n'
    '            Paint.FontMetrics fm = textPaint.getFontMetrics();\n'
    '            float ty = by - (fm.ascent + fm.descent) * 0.5f;\n'
    '            canvas.drawText(String.valueOf(i + 1), bx, ty, textPaint);\n'
    '        }\n'
    '    }\n\n    abstract protected void drawExtraSquares',
    flags=re.DOTALL,
)

t = sub(
    t,
    '    public final void setMoveHints(List<Move> moveHints) {',
    '    public final void setMoveHintsMode(boolean areCandidates) {\n'
    '        if (this.moveHintsAreCandidates != areCandidates) {\n'
    '            this.moveHintsAreCandidates = areCandidates;\n'
    '            invalidate();\n'
    '        }\n'
    '    }\n'
    '\n'
    '    public final void setMoveHints(List<Move> moveHints) {',
)
save(p, o, t, "ChessBoard.java")

# ---------- 5. UCIEngineBase.java ----------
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
    '    protected File getDefaultOptionsFile() {\n'
    '        return getOptionsFile();\n'
    '    }\n'
    '\n'
    '    protected final File resolveSlotOptionsFile(File baseIni) {\n'
    '        if (!"white".equals(slot) && !"black".equals(slot) && !"analysis".equals(slot))\n'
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
    'public static boolean proMode = true;\n'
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
    '                    option = new UCIOptions.StringOption(name, defVal);\n'
    '                }',
)
save(p, o, t, "UCIEngineBase.java")

# ---------- 6. OpenExchangeEngine.java ----------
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

# ---------- 7. ExternalEngine.java ----------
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

t = resub(t, r'    protected String internalSFPath\(\) \{.*?\n    \}\n\n', '', flags=re.DOTALL)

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
    'String safeName = from.getName().replaceAll("[^a-zA-Z0-9._-]", "_");\n'
    '        if (safeName.isEmpty()) safeName = "engine.exe";\n'
    '        File to = new File(exeDir, safeName);',
)
save(p, o, t, "ExternalEngine.java")

# ---------- 8. DroidComputerPlayer.java ----------
p, t = load("DroidFishApp/src/main/java/org/petero/droidfish/engine/DroidComputerPlayer.java")
o = t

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

t = sub(
    t,
    '    private EngineState engineState = new EngineState();',
    '    private final String slot;\n'
    '    private volatile String whiteSearchLimit = "";\n'
    '    private volatile String blackSearchLimit = "";\n'
    '    private volatile String extraSetOptions = "";\n'
    '    private volatile String overrideSetOptions = "";\n'
    '    private String appliedExtraSetOptions = "";\n'
    '    private String appliedOverrideSetOptions = "";\n'
    '    private volatile boolean statHasWdl = false;\n'
    '    private volatile int statWdlW = 0;\n'
    '    private volatile int statWdlD = 0;\n'
    '    private volatile int statWdlL = 0;\n'
    '    private volatile int statMovesLeft = -1;\n'
    '    private volatile String lastMoveAnnotation = "";\n'
    '    private volatile boolean pgnLogEnabled = false;\n'
    '    private volatile int pgnLogMultiPV = 3;\n'
    '    private volatile boolean pgnLogDepth = true;\n'
    '    private volatile boolean pgnLogNodes = true;\n'
    '    private volatile boolean pgnLogWDL = true;\n'
    '    private volatile boolean pgnLogQ = true;\n'
    '    private volatile boolean pgnLogCP = true;\n'
    '    private volatile boolean pgnLogPV = true;\n'
    '    private static final class PgnLine {\n'
    '        final int depth, selDepth, score, nps;\n'
    '        final long nodes;\n'
    '        final boolean isMate;\n'
    '        final ArrayList<Move> pv;\n'
    '        PgnLine(int d, int sd, int sc, long n, int nps, boolean im, ArrayList<Move> pv) {\n'
    '            depth = d; selDepth = sd; score = sc; nodes = n; this.nps = nps; isMate = im; this.pv = pv;\n'
    '        }\n'
    '    }\n'
    '    private final ArrayList<PgnLine> localPgnLines = new ArrayList<>();\n'
    '    private double appliedNpsLimit = -1;\n'
    '\n'
    '    public final void setSearchLimits(String white, String black) {\n'
    '        whiteSearchLimit = white != null ? white.trim() : "";\n'
    '        blackSearchLimit = black != null ? black.trim() : "";\n'
    '    }\n'
    '\n'
    '    public final void setExtraSetOptions(String opts) {\n'
    '        extraSetOptions = opts != null ? opts : "";\n'
    '    }\n'
    '\n'
    '    public final void setOverrideSetOptions(String opts) {\n'
    '        overrideSetOptions = opts != null ? opts : "";\n'
    '    }\n'
    '\n'
    '    public final void setPgnLogConfig(boolean enabled, int multiPV, boolean depth,\n'
    '            boolean nodes, boolean wdl, boolean q, boolean cp, boolean pv) {\n'
    '        pgnLogEnabled = enabled;\n'
    '        pgnLogMultiPV = Math.max(1, multiPV);\n'
    '        pgnLogDepth = depth;\n'
    '        pgnLogNodes = nodes;\n'
    '        pgnLogWDL = wdl;\n'
    '        pgnLogQ = q;\n'
    '        pgnLogCP = cp;\n'
    '        pgnLogPV = pv;\n'
    '    }\n'
    '\n'
    '    public final synchronized String consumeLastMoveAnnotation() {\n'
    '        String s = lastMoveAnnotation;\n'
    '        lastMoveAnnotation = "";\n'
    '        return s;\n'
    '    }\n'
    '\n'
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
    '    private void sendRawOptions(UCIEngine uci, String raw) {\n'
    '        if (uci == null || raw == null || raw.trim().isEmpty()) return;\n'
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
    '    private String buildPgnAnnotation(SearchRequest sr) {\n'
    '        if (!pgnLogEnabled || sr == null || localPgnLines.isEmpty())\n'
    '            return "";\n'
    '        StringBuilder sb = new StringBuilder();\n'
    '        int lines = Math.min(pgnLogMultiPV, localPgnLines.size());\n'
    '        for (int i = 0; i < lines; i++) {\n'
    '            PgnLine pvi = localPgnLines.get(i);\n'
    '            if (pvi == null) continue;\n'
    '            if (sb.length() > 0) sb.append(" | ");\n'
    '            if (lines > 1) sb.append(i + 1).append(": ");\n'
    '            boolean sep = false;\n'
    '            if (pgnLogDepth && pvi.depth > 0) {\n'
    '                sb.append("d:").append(pvi.depth);\n'
    '                if (pvi.selDepth > 0) sb.append("/").append(pvi.selDepth);\n'
    '                sep = true;\n'
    '            }\n'
    '            if (pgnLogNodes && pvi.nodes > 0) {\n'
    '                if (sep) sb.append(\' \');\n'
    '                sb.append("n:").append(pvi.nodes);\n'
    '                if (pvi.nps > 0) sb.append(" nps:").append(pvi.nps);\n'
    '                sep = true;\n'
    '            }\n'
    '            if (pgnLogCP) {\n'
    '                if (sep) sb.append(\' \');\n'
    '                if (pvi.isMate) sb.append("m").append(pvi.score);\n'
    '                else sb.append(String.format(Locale.US, "cp:%+.2f", pvi.score / 100.0));\n'
    '                sep = true;\n'
    '            }\n'
    '            if (i == 0 && statHasWdl && (pgnLogWDL || pgnLogQ)) {\n'
    '                if (pgnLogWDL) {\n'
    '                    if (sep) sb.append(\' \');\n'
    '                    sb.append(String.format(Locale.US, "wdl:%.1f/%.1f/%.1f",\n'
    '                            statWdlW / 10.0, statWdlD / 10.0, statWdlL / 10.0));\n'
    '                    sep = true;\n'
    '                }\n'
    '                if (pgnLogQ) {\n'
    '                    if (sep) sb.append(\' \');\n'
    '                    double qVal = (statWdlW - statWdlL) / 1000.0;\n'
    '                    sb.append(String.format(Locale.US, "Q:%+.3f", qVal));\n'
    '                    sep = true;\n'
    '                }\n'
    '            }\n'
    '            if (pgnLogPV && pvi.pv != null && !pvi.pv.isEmpty()) {\n'
    '                if (sep) sb.append(\' \');\n'
    '                sb.append("pv:");\n'
    '                Position tmp = new Position(sr.currPos);\n'
    '                UndoInfo ui = new UndoInfo();\n'
    '                int maxM = Math.min(6, pvi.pv.size());\n'
    '                for (int j = 0; j < maxM; j++) {\n'
    '                    Move mv = pvi.pv.get(j);\n'
    '                    if (!TextIO.isValid(tmp, mv)) break;\n'
    '                    if (j > 0) sb.append(\' \');\n'
    '                    sb.append(TextIO.moveToString(tmp, mv, false, false));\n'
    '                    tmp.makeMove(mv, ui);\n'
    '                }\n'
    '            }\n'
    '        }\n'
    '        return sb.toString();\n'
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
    '        boolean optsChanged = applyPendingOptions();\n'
    '        if (!extraSetOptions.equals(appliedExtraSetOptions)\n'
    '                || !overrideSetOptions.equals(appliedOverrideSetOptions)) {\n'
    '            appliedExtraSetOptions = extraSetOptions;\n'
    '            appliedOverrideSetOptions = overrideSetOptions;\n'
    '            sendRawOptions(uciEngine, extraSetOptions);\n'
    '            sendRawOptions(uciEngine, overrideSetOptions);\n'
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
    '                appliedOverrideSetOptions = overrideSetOptions;\n'
    '                appliedNpsLimit = -1;\n'
    '                sendRawOptions(uci, extraSetOptions);\n'
    '                sendRawOptions(uci, overrideSetOptions);\n'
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

# Parse optional "nps X" in whiteSearchLimit/blackSearchLimit (Lc0 native + universal nodes fallback)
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
    '            double npsLimit = 0;\n'
    '            int mtOverride = -1;\n'
    '            boolean hasExplicitNodes = false;\n'
    '            boolean hasExplicitDepth = false;\n'
    '            StringBuilder cleanLimit = new StringBuilder();\n'
    '            if (!searchLimit.isEmpty()) {\n'
    '                String[] ltoks = searchLimit.split("\\\\s+");\n'
    '                for (int li = 0; li < ltoks.length; li++) {\n'
    '                    String lt = ltoks[li];\n'
    '                    if (lt.equalsIgnoreCase("nps") && li + 1 < ltoks.length) {\n'
    '                        try { npsLimit = Double.parseDouble(ltoks[++li]); } catch (NumberFormatException ignore) {}\n'
    '                    } else if (lt.equalsIgnoreCase("movetime") && li + 1 < ltoks.length) {\n'
    '                        try { mtOverride = Integer.parseInt(ltoks[++li]); } catch (NumberFormatException ignore) {}\n'
    '                        cleanLimit.append(" movetime ").append(mtOverride);\n'
    '                    } else {\n'
    '                        if (lt.equalsIgnoreCase("nodes")) hasExplicitNodes = true;\n'
    '                        if (lt.equalsIgnoreCase("depth")) hasExplicitDepth = true;\n'
    '                        cleanLimit.append(\' \').append(lt);\n'
    '                    }\n'
    '                }\n'
    '            }\n'
    '            UCIOptions uOpts = uciEngine.getUCIOptions();\n'
    '            boolean hasNativeNps = uOpts != null && uOpts.contains("NodesPerSecondLimit");\n'
    '            if (hasNativeNps && Math.abs(npsLimit - appliedNpsLimit) > 1e-6) {\n'
    '                uciEngine.writeLineToEngine(String.format(Locale.US, "setoption name NodesPerSecondLimit value %.2f", npsLimit));\n'
    '                appliedNpsLimit = npsLimit;\n'
    '            }\n'
    '            String cLim = cleanLimit.toString().trim();\n'
    '            if (npsLimit > 0 && !hasNativeNps && !hasExplicitNodes && !hasExplicitDepth) {\n'
    '                int remMs = limitWtm ? sr.wTime : sr.bTime;\n'
    '                int incMs = limitWtm ? sr.wInc : sr.bInc;\n'
    '                int budgetMs = (mtOverride > 0) ? mtOverride : Math.max(100, remMs / 30 + incMs);\n'
    '                long maxNodes = Math.max(1L, Math.round(npsLimit * budgetMs / 1000.0));\n'
    '                goStr.append("go nodes ").append(maxNodes);\n'
    '                if (sr.ponderMove != null) goStr.append(" ponder");\n'
    '            } else if (cLim.length() > 0) {\n'
    '                goStr.append("go ").append(cLim);\n'
    '                if (sr.ponderMove != null) goStr.append(" ponder");\n'
    '            } else {\n'
    '                goStr.append(String.format(Locale.US, "go wtime %d btime %d", sr.wTime, sr.bTime));\n'
    '                if (sr.wInc > 0) goStr.append(String.format(Locale.US, " winc %d", sr.wInc));\n'
    '                if (sr.bInc > 0) goStr.append(String.format(Locale.US, " binc %d", sr.bInc));\n'
    '                if (sr.movesToGo > 0) goStr.append(String.format(Locale.US, " movestogo %d", sr.movesToGo));\n'
    '                if (sr.ponderMove != null) goStr.append(" ponder");\n'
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

# Safe exit on EOF so dead engine never hangs forever on "Thinking..."
t = sub(
    t,
    '            if ((s == null) || Thread.currentThread().isInterrupted())\n'
    '                return;',
    '            if (Thread.currentThread().isInterrupted())\n'
    '                return;\n'
    '            if (s == null) {\n'
    '                synchronized (this) {\n'
    '                    searchRequest = null;\n'
    '                    engineState.setState(MainState.DEAD);\n'
    '                }\n'
    '                return;\n'
    '            }',
)

# Capture PGN annotation snapshot right before reporting move
t = sub(
    t,
    '        if (!canPonder)\n'
    '            nextPonderMove = null;\n'
    '        listener.notifySearchResult(sr.searchId, bestMove, nextPonderMove);',
    '        if (!canPonder)\n'
    '            nextPonderMove = null;\n'
    '        lastMoveAnnotation = buildPgnAnnotation(sr);\n'
    '        listener.notifySearchResult(sr.searchId, bestMove, nextPonderMove);',
)

t = sub(
    t,
    '        statCurrMove = "";\n'
    '        statCurrMoveNr = 0;',
    '        statCurrMove = "";\n'
    '        statCurrMoveNr = 0;\n'
    '        statHasWdl = false;\n'
    '        statWdlW = statWdlD = statWdlL = 0;\n'
    '        statMovesLeft = -1;\n'
    '        localPgnLines.clear();',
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
    '            if (havePvData) {\n'
    '                while (localPgnLines.size() <= pvNum) localPgnLines.add(null);\n'
    '                ArrayList<Move> pmv = new ArrayList<>();\n'
    '                for (int pi = 0; pi < statPV.size(); pi++) {\n'
    '                    Move mv = TextIO.UCIstringToMove(statPV.get(pi));\n'
    '                    if (mv == null) break;\n'
    '                    pmv.add(mv);\n'
    '                }\n'
    '                localPgnLines.set(pvNum, new PgnLine(statPVDepth, statSelDepth, statScore, statNodes, statNps, statIsMate, pmv));',
)
save(p, o, t, "DroidComputerPlayer.java")

# ---------- 9. DroidChessController.java ----------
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
    '    private String engineAnalysis = "";\n'
    '    private String blackNetworkID = "";\n'
    '    private String analysisNetworkID = "";\n'
    '    private String whiteEngineName = "Computer";\n'
    '    private String blackEngineName = "Computer";\n'
    '    private String whiteSearchLimit = "";\n'
    '    private String blackSearchLimit = "";\n'
    '    private String extraSetOptions = "";\n'
    '    private String whiteOverrideOpts = "";\n'
    '    private String blackOverrideOpts = "";\n'
    '    private int whiteEloOverride = Integer.MAX_VALUE;\n'
    '    private int blackEloOverride = Integer.MAX_VALUE;\n'
    '    private boolean pgnLogEnabled = false;\n'
    '    private int pgnLogMultiPV = 3;\n'
    '    private boolean pgnLogDepth = true;\n'
    '    private boolean pgnLogNodes = true;\n'
    '    private boolean pgnLogWDL = true;\n'
    '    private boolean pgnLogQ = true;\n'
    '    private boolean pgnLogCP = true;\n'
    '    private boolean pgnLogPV = true;\n'
    '    private Runnable onGameFinishedHook = null;\n'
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
    '        String startWhite = gameMode.analysisMode() ? getActiveAnalysisEngine() : engine;\n'
    '        computerPlayer.queueStartEngine(searchId, startWhite);\n'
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
    '        return getEloToUse(false);\n'
    '    }\n'
    '\n'
    '    private int getEloToUse(boolean forBlack) {\n'
    '        int ov = forBlack ? blackEloOverride : whiteEloOverride;\n'
    '        if (ov != Integer.MAX_VALUE) return ov;\n'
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
    '    public final synchronized String getActiveAnalysisEngine() {\n'
    '        return engineAnalysis.isEmpty() ? engine : engineAnalysis;\n'
    '    }\n'
    '\n'
    '    private EngineOptions copyOptsFor(boolean forBlack) {\n'
    '        EngineOptions eo = new EngineOptions(engineOptions);\n'
    '        if (forBlack) eo.networkID = blackNetworkID;\n'
    '        else if (gameMode != null && gameMode.analysisMode() && !engineAnalysis.isEmpty())\n'
    '            eo.networkID = analysisNetworkID;\n'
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
    '            computerPlayer.setOverrideSetOptions(whiteOverrideOpts);\n'
    '            computerPlayer.setPgnLogConfig(pgnLogEnabled, pgnLogMultiPV, pgnLogDepth,\n'
    '                    pgnLogNodes, pgnLogWDL, pgnLogQ, pgnLogCP, pgnLogPV);\n'
    '        }\n'
    '        if (computerPlayerBlack == null) {\n'
    '            computerPlayerBlack = new DroidComputerPlayer(listenerBlack, "black");\n'
    '            computerPlayerBlack.setBookOptions(bookOptions);\n'
    '            computerPlayerBlack.setEngineOptions(copyOptsFor(true));\n'
    '            computerPlayerBlack.setSearchLimits(whiteSearchLimit, blackSearchLimit);\n'
    '            computerPlayerBlack.setExtraSetOptions(extraSetOptions);\n'
    '            computerPlayerBlack.setOverrideSetOptions(blackOverrideOpts);\n'
    '            computerPlayerBlack.setPgnLogConfig(pgnLogEnabled, pgnLogMultiPV, pgnLogDepth,\n'
    '                    pgnLogNodes, pgnLogWDL, pgnLogQ, pgnLogCP, pgnLogPV);\n'
    '        }\n'
    '    }\n'
    '\n'
    '    public final synchronized void setSearchLimits(String white, String black) {\n'
    '        whiteSearchLimit = white;\n'
    '        blackSearchLimit = black;\n'
    '        if (computerPlayer != null) computerPlayer.setSearchLimits(white, black);\n'
    '        if (computerPlayerBlack != null) computerPlayerBlack.setSearchLimits(white, black);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setExtraSetOptions(String opts) {\n'
    '        extraSetOptions = opts != null ? opts : "";\n'
    '        if (computerPlayer != null) computerPlayer.setExtraSetOptions(extraSetOptions);\n'
    '        if (computerPlayerBlack != null) computerPlayerBlack.setExtraSetOptions(extraSetOptions);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setTournamentOverrides(\n'
    '            String wOpts, String bOpts, int wElo, int bElo) {\n'
    '        whiteOverrideOpts = wOpts != null ? wOpts : "";\n'
    '        blackOverrideOpts = bOpts != null ? bOpts : "";\n'
    '        whiteEloOverride = wElo;\n'
    '        blackEloOverride = bElo;\n'
    '        if (computerPlayer != null) computerPlayer.setOverrideSetOptions(whiteOverrideOpts);\n'
    '        if (computerPlayerBlack != null) computerPlayerBlack.setOverrideSetOptions(blackOverrideOpts);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setPgnLogConfig(boolean enabled, int multiPV, boolean depth,\n'
    '            boolean nodes, boolean wdl, boolean q, boolean cp, boolean pv) {\n'
    '        pgnLogEnabled = enabled;\n'
    '        pgnLogMultiPV = Math.max(1, multiPV);\n'
    '        pgnLogDepth = depth;\n'
    '        pgnLogNodes = nodes;\n'
    '        pgnLogWDL = wdl;\n'
    '        pgnLogQ = q;\n'
    '        pgnLogCP = cp;\n'
    '        pgnLogPV = pv;\n'
    '        if (computerPlayer != null)\n'
    '            computerPlayer.setPgnLogConfig(enabled, multiPV, depth, nodes, wdl, q, cp, pv);\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.setPgnLogConfig(enabled, multiPV, depth, nodes, wdl, q, cp, pv);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setOnGameFinishedHook(Runnable hook) {\n'
    '        onGameFinishedHook = hook;\n'
    '    }\n'
    '\n'
    '    public final synchronized GameState getGameState() {\n'
    '        return game != null ? game.getGameState() : GameState.ALIVE;\n'
    '    }\n'
    '\n'
    '    public final synchronized void setBlackNetworkID(String id) {\n'
    '        blackNetworkID = id != null ? id : "";\n'
    '        if (computerPlayerBlack != null)\n'
    '            computerPlayerBlack.setEngineOptions(copyOptsFor(true));\n'
    '    }\n'
    '\n'
    '    public final synchronized void setAnalysisNetworkID(String id) {\n'
    '        analysisNetworkID = id != null ? id : "";\n'
    '    }\n'
    '\n'
    '    public final synchronized void setEngineBlack(String engine) {\n'
    '        if (!engine.equals(this.engineBlack)) {\n'
    '            this.engineBlack = engine;\n'
    '            if (computerPlayerBlack != null)\n'
    '                computerPlayerBlack.shutdownEngine();\n'
    '            restartSearch();\n'
    '        }\n'
    '    }\n'
    '\n'
    '    public final synchronized String getEngineBlack() { return engineBlack; }\n'
    '\n'
    '    public final synchronized void setEngineAnalysis(String engine) {\n'
    '        if (!engine.equals(this.engineAnalysis)) {\n'
    '            this.engineAnalysis = engine;\n'
    '            if (gameMode != null && gameMode.analysisMode())\n'
    '                restartSearch();\n'
    '        }\n'
    '    }\n'
    '\n'
    '    public final synchronized String getEngineAnalysis() { return engineAnalysis; }\n'
    '\n'
    '    public final synchronized void swapEngines() {\n'
    '        if (engineBlack.isEmpty()) return;\n'
    '        String tmp = engine; engine = engineBlack; engineBlack = tmp;\n'
    '        String tmpName = whiteEngineName; whiteEngineName = blackEngineName; blackEngineName = tmpName;\n'
    '        if (computerPlayer != null) computerPlayer.shutdownEngine();\n'
    '        if (computerPlayerBlack != null) computerPlayerBlack.shutdownEngine();\n'
    '        restartSearch();\n'
    '        gui.updateEngineTitle(getEloToUse());\n'
    '    }\n'
    '\n'
    '    private String engineForSide(boolean whiteToMove) {\n'
    '        if (engineBlack.isEmpty()) return engine;\n'
    '        if (gameMode != null && gameMode.analysisMode()) return getActiveAnalysisEngine();\n'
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
    '            if (cp != null) cp.setStrength(newElo);\n'
    '            restartSearch();\n'
    '            gui.updateEngineTitle(getEloToUse());\n'
    '        }\n'
    '    }\n'
    '\n'
    '    public final synchronized EloData eloData() { return eloData(false); }\n'
    '\n'
    '    public final synchronized EloData eloData(boolean forBlack) {\n'
    '        DroidComputerPlayer cp = forBlack ? computerPlayerBlack : computerPlayer;\n'
    '        return cp == null ? new EloData() : cp.getEloData();\n'
    '    }\n'
    '\n'
    '    public final synchronized void setEngineUCIOptions(Map<String,String> uciOptions) {\n'
    '        setEngineUCIOptions(false, uciOptions);\n'
    '    }\n'
    '\n'
    '    public final synchronized void setEngineUCIOptions(boolean forBlack, Map<String,String> uciOptions) {\n'
    '        DroidComputerPlayer cp = forBlack ? computerPlayerBlack : computerPlayer;\n'
    '        if (cp != null) cp.setEngineUCIOptions(uciOptions);\n'
    '    }',
)

t = sub(
    t,
    '    public final synchronized UCIOptions getUCIOptions() {\n'
    '        if (computerPlayer == null || !computerPlayer.computerLoaded())\n'
    '            return null;\n'
    '        return computerPlayer.getUCIOptions();\n'
    '    }',
    '    public final synchronized UCIOptions getUCIOptions() { return getUCIOptions(false); }\n'
    '\n'
    '    public final synchronized UCIOptions getUCIOptions(boolean forBlack) {\n'
    '        DroidComputerPlayer cp = forBlack ? computerPlayerBlack : computerPlayer;\n'
    '        if (cp == null || !cp.computerLoaded()) return null;\n'
    '        return cp.getUCIOptions();\n'
    '    }',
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
    '        return computerPlayer == null ? 1 : computerPlayer.getMaxPV();\n'
    '    }',
)

t = sub(
    t,
    '        abortSearch();\n'
    '        computerPlayer.uciNewGame();\n'
    '        updateComputeThreads();',
    '        abortSearch();\n'
    '        computerPlayer.uciNewGame();\n'
    '        if (computerPlayerBlack != null) computerPlayerBlack.uciNewGame();\n'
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
    '                if (computerPlayerBlack != null) computerPlayerBlack.moveNow();\n'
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
    '        if (computerPlayer != null) computerPlayer.shutdownEngine();\n'
    '        if (computerPlayerBlack != null) computerPlayerBlack.shutdownEngine();\n'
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
    '                    if (!extra.isEmpty()) statStrTmp.append(extra);\n'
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
    '        if (computerPlayer == null) return false;\n'
    '        boolean stopped = computerPlayer.stopSearch();\n'
    '        if (computerPlayerBlack != null) stopped |= computerPlayerBlack.stopSearch();\n'
    '        if (stopped) {\n'
    '            listener.clearSearchInfo(searchId);\n'
    '            if (listenerBlack != null) listenerBlack.clearSearchInfo(searchId);\n'
    '            return true;\n'
    '        }\n'
    '        return false;\n'
    '    }',
)

t = resub(
    t,
    r'    private void updateComputeThreads\(\) \{.*?\n    \}\n\n    private synchronized void makeComputerMove\(int id, final String cmd, final Move ponder\) \{.*?\n    \}',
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
    '                        game.haveDrawOffer(), getActiveAnalysisEngine(), numPV);\n'
    '                computerPlayer.queueAnalyzeRequest(sr);\n'
    '            } else if (computersTurn || ponder) {\n'
    '                listener.clearSearchInfo(searchId);\n'
    '                EcoDb.Result ecoData = EcoDb.getInstance().getEco(game.tree);\n'
    '                listener.notifyBookInfo(searchId, "", null, ecoData.getName(), ecoData.distToEcoTree);\n'
    '                final Pair<Position, ArrayList<Move>> ph = game.getUCIHistory();\n'
    '                Position currPos = new Position(game.currPos());\n'
    '                long now = System.currentTimeMillis();\n'
    '                if (ponder) game.timeController.advanceMove(1);\n'
    '                int wTime = game.timeController.getRemainingTime(true, now);\n'
    '                int bTime = game.timeController.getRemainingTime(false, now);\n'
    '                int wInc = game.timeController.getIncrement(true);\n'
    '                int bInc = game.timeController.getIncrement(false);\n'
    '                int movesToGo = game.timeController.getMovesToTC(wtm ^ ponder);\n'
    '                if (ponder) game.timeController.advanceMove(-1);\n'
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
    '    }\n'
    '\n'
    '    private synchronized void makeComputerMove(int id, final String cmd, final Move ponder) {\n'
    '        if (searchId != id)\n'
    '            return;\n'
    '        boolean wasWtm = game.currPos().whiteMove;\n'
    '        searchId++;\n'
    '        Position oldPos = new Position(game.currPos());\n'
    '        String ann = "";\n'
    '        if (pgnLogEnabled && isTwoComputers()) {\n'
    '            DroidComputerPlayer cp = (useDualEngines() && !wasWtm) ? computerPlayerBlack : computerPlayer;\n'
    '            if (cp != null) ann = cp.consumeLastMoveAnnotation();\n'
    '        }\n'
    '        Pair<Boolean,Move> res = game.processString(cmd);\n'
    '        if (!ann.isEmpty() && res.first) {\n'
    '            Pair<CommentInfo,Boolean> cpInfo = game.getComments();\n'
    '            if (cpInfo != null && cpInfo.first != null) {\n'
    '                CommentInfo ci = cpInfo.first;\n'
    '                ci.postComment = ci.postComment.isEmpty() ? ann : (ci.postComment + " | " + ann);\n'
    '                game.setComments(ci);\n'
    '                gameTextListener.clear();\n'
    '            }\n'
    '        }\n'
    '        ponderMove = ponder;\n'
    '        updateGameMode();\n'
    '        gui.movePlayed(game.prevPos(), res.second, true);\n'
    '        listener.clearSearchInfo(searchId);\n'
    '        listenerBlack.clearSearchInfo(searchId);\n'
    '        if (res.first) {\n'
    '            if (game.getGameState() != GameState.ALIVE && onGameFinishedHook != null) {\n'
    '                final Runnable hook = onGameFinishedHook;\n'
    '                gui.runOnUIThread(hook);\n'
    '            } else {\n'
    '                updateComputeThreads();\n'
    '            }\n'
    '            setSelection();\n'
    '            setAnimMove(oldPos, game.getLastMove(), true);\n'
    '            updateGUI();\n'
    '        }\n'
    '    }',
    flags=re.DOTALL,
)

t = resub(
    t,
    r'    private void setPlayerNames\(Game game\) \{.*?\n    \}\n\n    private synchronized void updatePlayerNames\(String engineName\) \{.*?\n    \}',
    '    private void setPlayerNames(Game game) {\n'
    '        if (game != null) {\n'
    '            if (computerPlayer != null) whiteEngineName = computerPlayer.getEngineName();\n'
    '            if (computerPlayerBlack != null && useDualEngines()) blackEngineName = computerPlayerBlack.getEngineName();\n'
    '            String wEng = whiteEngineName;\n'
    '            String bEng = useDualEngines() ? blackEngineName : whiteEngineName;\n'
    '            int wElo = getEloToUse(false);\n'
    '            int bElo = useDualEngines() ? getEloToUse(true) : wElo;\n'
    '            if (wElo != Integer.MAX_VALUE) wEng += String.format(Locale.US, " (%d)", wElo);\n'
    '            if (bElo != Integer.MAX_VALUE) bEng += String.format(Locale.US, " (%d)", bElo);\n'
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
    '            if (wElo != Integer.MAX_VALUE) wEng += String.format(Locale.US, " (%d)", wElo);\n'
    '            if (bElo != Integer.MAX_VALUE) bEng += String.format(Locale.US, " (%d)", bElo);\n'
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
    '                if (computerPlayer != null) st = computerPlayer.getSearchType();\n'
    '                if (st == SearchType.NONE && computerPlayerBlack != null)\n'
    '                    st = computerPlayerBlack.getSearchType();\n'
    '            } else if (computerPlayer != null) {\n'
    '                st = computerPlayer.getSearchType();\n'
    '            }',
)
save(p, o, t, "DroidChessController.java")

# ---------- 10. TournamentManager.java ----------
TOURNAMENT = r'''package org.petero.droidfish;

import android.os.Environment;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/** Round-robin engine tournament manager with persistent state & incremental PGN output. */
public class TournamentManager {
    public static final class Player {
        public String id;
        public String label;
        public String searchLimit;
        public String customOptions;
        public int elo; // Integer.MAX_VALUE = unlimited
        public int wins, draws, losses;

        public Player(String id, String label, String searchLimit, String customOptions, int elo) {
            this.id = id != null ? id : "";
            this.label = label != null ? label : "";
            this.searchLimit = searchLimit != null ? searchLimit : "";
            this.customOptions = customOptions != null ? customOptions : "";
            this.elo = elo;
        }

        public double score() { return wins + 0.5 * draws; }
        public int games() { return wins + draws + losses; }
    }

    public static final class Pairing {
        public final int whiteIdx;
        public final int blackIdx;
        public final int round;
        public Pairing(int w, int b, int r) { whiteIdx = w; blackIdx = b; round = r; }
    }

    public final List<Player> players = new ArrayList<>();
    public final List<Pairing> schedule = new ArrayList<>();
    public int nextGameIdx = 0;
    public int rounds = 2; // each pair plays both colors per cycle
    public boolean active = false;

    private static File baseDir() {
        File d = new File(Environment.getExternalStorageDirectory(), "DroidFish/pgn");
        d.mkdirs();
        return d;
    }

    public static File stateFile() { return new File(baseDir(), "tournament_state.txt"); }
    public static File pgnFile() { return new File(baseDir(), "tournament.pgn"); }

    private static String esc(String s) {
        return s == null ? "" : s.replace("\\", "\\\\").replace("|", "\\p").replace("\n", "\\n");
    }

    private static String unesc(String s) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char n = s.charAt(++i);
                if (n == 'p') sb.append('|');
                else if (n == 'n') sb.append('\n');
                else sb.append(n);
            } else {
                sb.append(c);
            }
        }
        return sb.toString();
    }

    public void addPlayer(Player p) {
        players.add(p);
        rebuildScheduleIfIdle();
        save();
    }

    public void clearAll() {
        active = false;
        players.clear();
        schedule.clear();
        nextGameIdx = 0;
        save();
    }

    public void resetProgress() {
        active = false;
        nextGameIdx = 0;
        for (Player p : players) p.wins = p.draws = p.losses = 0;
        buildSchedule();
        save();
    }

    public void setRounds(int r) {
        rounds = Math.max(1, r);
        rebuildScheduleIfIdle();
        save();
    }

    private void rebuildScheduleIfIdle() {
        if (nextGameIdx == 0) buildSchedule();
    }

    public void buildSchedule() {
        schedule.clear();
        int n = players.size();
        if (n < 2) return;
        int rNum = 1;
        for (int cycle = 0; cycle < rounds; cycle++) {
            for (int i = 0; i < n; i++) {
                for (int j = i + 1; j < n; j++) {
                    if ((cycle % 2) == 0)
                        schedule.add(new Pairing(i, j, rNum));
                    else
                        schedule.add(new Pairing(j, i, rNum));
                }
            }
            rNum++;
        }
    }

    public Pairing currentPairing() {
        if (schedule.isEmpty() && players.size() >= 2) buildSchedule();
        if (nextGameIdx >= 0 && nextGameIdx < schedule.size())
            return schedule.get(nextGameIdx);
        return null;
    }

    /** Record finished game result, append full PGN to tournament.pgn, and persist state. */
    public void recordResult(String pgn, String resultStr) {
        Pairing pr = currentPairing();
        if (pr == null) return;
        Player w = players.get(pr.whiteIdx);
        Player b = players.get(pr.blackIdx);
        if ("1-0".equals(resultStr)) { w.wins++; b.losses++; }
        else if ("0-1".equals(resultStr)) { b.wins++; w.losses++; }
        else { w.draws++; b.draws++; }

        if (pgn != null && !pgn.trim().isEmpty()) {
            try (FileOutputStream fos = new FileOutputStream(pgnFile(), true);
                 OutputStreamWriter ow = new OutputStreamWriter(fos, "UTF-8")) {
                ow.write(pgn.trim());
                ow.write("\n\n");
                ow.flush();
            } catch (IOException ignore) {
            }
        }
        nextGameIdx++;
        if (nextGameIdx >= schedule.size()) active = false;
        save();
    }

    public String formatStandings() {
        if (players.isEmpty()) return "No players added yet.";
        List<Player> sorted = new ArrayList<>(players);
        Collections.sort(sorted, (a, b) -> {
            int c = Double.compare(b.score(), a.score());
            if (c != 0) return c;
            return Integer.compare(b.wins, a.wins);
        });
        StringBuilder sb = new StringBuilder();
        sb.append(String.format(Locale.US, "Games: %d/%d  Rounds: %d\n",
                nextGameIdx, schedule.size(), rounds));
        sb.append("PGN: DroidFish/pgn/tournament.pgn\n\n");
        for (int i = 0; i < sorted.size(); i++) {
            Player p = sorted.get(i);
            sb.append(String.format(Locale.US, "%d. %s  %.1f/%d  (+%d =%d -%d)\n",
                    i + 1, p.label, p.score(), p.games(), p.wins, p.draws, p.losses));
            if (!p.searchLimit.isEmpty() || !p.customOptions.isEmpty()) {
                sb.append("   ");
                if (!p.searchLimit.isEmpty()) sb.append("[").append(p.searchLimit).append("] ");
                if (!p.customOptions.isEmpty()) sb.append(p.customOptions);
                sb.append('\n');
            }
        }
        return sb.toString();
    }

    public void save() {
        try (FileOutputStream fos = new FileOutputStream(stateFile());
             OutputStreamWriter ow = new OutputStreamWriter(fos, "UTF-8")) {
            ow.write("ROUNDS=" + rounds + "\n");
            ow.write("NEXT=" + nextGameIdx + "\n");
            for (Player p : players) {
                ow.write("P|" + esc(p.id) + "|" + esc(p.label) + "|" + esc(p.searchLimit)
                        + "|" + esc(p.customOptions) + "|" + p.elo
                        + "|" + p.wins + "|" + p.draws + "|" + p.losses + "\n");
            }
            for (Pairing pr : schedule) {
                ow.write("S|" + pr.whiteIdx + "|" + pr.blackIdx + "|" + pr.round + "\n");
            }
            ow.flush();
        } catch (IOException ignore) {
        }
    }

    public void load() {
        players.clear();
        schedule.clear();
        nextGameIdx = 0;
        rounds = 2;
        active = false;
        File f = stateFile();
        if (!f.isFile()) return;
        try (BufferedReader br = new BufferedReader(
                new InputStreamReader(new FileInputStream(f), "UTF-8"))) {
            String line;
            while ((line = br.readLine()) != null) {
                if (line.startsWith("ROUNDS=")) rounds = Math.max(1, Integer.parseInt(line.substring(7).trim()));
                else if (line.startsWith("NEXT=")) nextGameIdx = Math.max(0, Integer.parseInt(line.substring(5).trim()));
                else if (line.startsWith("P|")) {
                    String[] sp = line.split("\\|", -1);
                    if (sp.length >= 9) {
                        Player pl = new Player(unesc(sp[1]), unesc(sp[2]), unesc(sp[3]),
                                unesc(sp[4]), Integer.parseInt(sp[5]));
                        pl.wins = Integer.parseInt(sp[6]);
                        pl.draws = Integer.parseInt(sp[7]);
                        pl.losses = Integer.parseInt(sp[8]);
                        players.add(pl);
                    }
                } else if (line.startsWith("S|")) {
                    String[] sp = line.split("\\|", -1);
                    if (sp.length >= 4) {
                        schedule.add(new Pairing(Integer.parseInt(sp[1]),
                                Integer.parseInt(sp[2]), Integer.parseInt(sp[3])));
                    }
                }
            }
        } catch (Exception ignore) {
        }
        if (schedule.isEmpty() && players.size() >= 2) buildSchedule();
    }
}
'''
write("DroidFishApp/src/main/java/org/petero/droidfish/TournamentManager.java",
      TOURNAMENT, "TournamentManager.java")

# ---------- 11. DroidFish.java ----------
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
    '    private TextView status;',
    '    private TextView status;\n'
    '    private String lastComputerMoveNote = "";\n'
    '    private final TournamentManager tournament = new TournamentManager();\n'
    '    private boolean tournamentHookSet = false;',
)

t = sub(
    t,
    '        timeControl = getIntSetting("timeControl", 120000);\n'
    '        movesPerSession = getIntSetting("movesPerSession", 60);\n'
    '        timeIncrement = getIntSetting("timeIncrement", 0);',
    '        timeControl = getIntSetting("timeControl", 180000);\n'
    '        movesPerSession = getIntSetting("movesPerSession", 0);\n'
    '        timeIncrement = getIntSetting("timeIncrement", 0);',
)

t = sub(
    t,
    '        bookOptions.filename = settings.getString("bookFile", "");',
    '        bookOptions.filename = settings.getString("bookFile", "nobook:");',
)

t = sub(
    t,
    '        if (options.filename.isEmpty())\n'
    '            options.filename = "internal:";',
    '        if (options.filename.isEmpty())\n'
    '            options.filename = "nobook:";',
)

t = sub(
    t,
    '        numPV = settings.getInt("numPV", 1);\n'
    '        ctrl.setMultiPVMode(numPV);',
    '        numPV = settings.getInt("numPV", 1);\n'
    '        ctrl.setMultiPVMode(numPV);\n'
    '        org.petero.droidfish.engine.UCIEngineBase.proMode =\n'
    '                settings.getBoolean("proEngineOptions", true);\n'
    '        ctrl.setSearchLimits(settings.getString("whiteSearchLimit", ""),\n'
    '                settings.getString("blackSearchLimit", ""));\n'
    '        ctrl.setExtraSetOptions(settings.getString("extraSetOptions", ""));\n'
    '        ctrl.setPgnLogConfig(\n'
    '                settings.getBoolean("pgnLogEngineLines", false),\n'
    '                getIntSetting("pgnLogMultiPV", 3),\n'
    '                settings.getBoolean("pgnLogDepth", true),\n'
    '                settings.getBoolean("pgnLogNodes", true),\n'
    '                settings.getBoolean("pgnLogWDL", true),\n'
    '                settings.getBoolean("pgnLogQ", true),\n'
    '                settings.getBoolean("pgnLogCP", true),\n'
    '                settings.getBoolean("pgnLogPV", true));\n'
    '        if (!tournamentHookSet) {\n'
    '            tournamentHookSet = true;\n'
    '            tournament.load();\n'
    '            ctrl.setOnGameFinishedHook(this::onTournamentGameFinished);\n'
    '        }\n'
    '        setEngineBlackFromPrefs();\n'
    '        setEngineAnalysisFromPrefs();',
)

t = sub(
    t,
    '    private void setEngineTitle(String engine, int elo) {',
    '    private String normalizeEnginePref(String e) {\n'
    '        e = (e == null) ? "" : e.trim();\n'
    '        if (!storageAvailable() && !"maia3".equals(e) && !"cuckoochess".equals(e))\n'
    '            return "";\n'
    '        if (!e.isEmpty() && !e.startsWith("/") && !"maia3".equals(e) && !"cuckoochess".equals(e))\n'
    '            return Environment.getExternalStorageDirectory() + File.separator + engineDir + File.separator + e;\n'
    '        return e;\n'
    '    }\n'
    '\n'
    '    private void setEngineBlackFromPrefs() {\n'
    '        ctrl.setEngineBlack(normalizeEnginePref(settings.getString("engineBlack", "")));\n'
    '    }\n'
    '\n'
    '    private void setEngineAnalysisFromPrefs() {\n'
    '        ctrl.setEngineAnalysis(normalizeEnginePref(settings.getString("engineAnalysis", "")));\n'
    '    }\n'
    '\n'
    '    private String shortEngineLabel(String engine) {\n'
    '        if (engine == null || engine.isEmpty()) return "<Default>";\n'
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
    'eName = shortEngineLabel((ctrl != null && ctrl.analysisMode()) ? ctrl.getActiveAnalysisEngine() : engine);',
)

t = sub(
    t,
    '        if (ctrl != null && !ctrl.analysisMode())\n'
    '            if (elo != Integer.MAX_VALUE)\n'
    '                eName = String.format(Locale.US, "%s: %d", eName, elo);',
    '        if (ctrl != null && ctrl.getGameMode().getModeNr() == GameMode.TWO_COMPUTERS) {\n'
    '            String eb = settings.getString("engineBlack", "").trim();\n'
    '            if (!eb.isEmpty()) eName = eName + " vs " + shortEngineLabel(eb);\n'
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
    '        if (ctrl != null) {\n'
    '            ctrl.setBlackNetworkID(readNetEngineID(ctrl.getEngineBlack()));\n'
    '            ctrl.setAnalysisNetworkID(readNetEngineID(ctrl.getEngineAnalysis()));\n'
    '        }\n'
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
    '            } else { // two computers: keep board stable\n'
    '                flipped = boardFlipped;\n'
    '            }',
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
    '            if (s.white) str += ". " + getString(R.string.whites_move);\n'
    '            else str += "... " + getString(R.string.blacks_move);\n'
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

t = sub(
    t,
    '        List<Move> hints = null;\n'
    '        if (mShowThinking || gameMode.analysisMode()) {\n'
    '            ArrayList<ArrayList<Move>> pvMovesTmp = pvMoves;\n'
    '            if (pvMovesTmp.size() == 1) {\n'
    '                hints = pvMovesTmp.get(0);\n'
    '            } else if (pvMovesTmp.size() > 1) {\n'
    '                hints = new ArrayList<>();\n'
    '                for (ArrayList<Move> pv : pvMovesTmp)\n'
    '                    if (!pv.isEmpty())\n'
    '                        hints.add(pv.get(0));\n'
    '            }\n'
    '        }',
    '        List<Move> hints = null;\n'
    '        boolean hintsAreCandidates = false;\n'
    '        if (mShowThinking || gameMode.analysisMode()) {\n'
    '            ArrayList<ArrayList<Move>> pvMovesTmp = pvMoves;\n'
    '            if (pvMovesTmp.size() == 1) {\n'
    '                hints = pvMovesTmp.get(0);\n'
    '            } else if (pvMovesTmp.size() > 1) {\n'
    '                hintsAreCandidates = true;\n'
    '                hints = new ArrayList<>();\n'
    '                for (ArrayList<Move> pv : pvMovesTmp)\n'
    '                    if (!pv.isEmpty()) hints.add(pv.get(0));\n'
    '            }\n'
    '        }',
)
t = sub(
    t,
    '        cb.setMoveHints(hints);',
    '        cb.setMoveHintsMode(hintsAreCandidates);\n'
    '        cb.setMoveHints(hints);',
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
    '    static private final int SET_STRENGTH_DIALOG = 28;',
    '    static private final int SET_STRENGTH_DIALOG = 28;\n'
    '    static private final int SELECT_ENGINE_DIALOG_BLACK = 29;\n'
    '    static private final int SET_STRENGTH_DIALOG_BLACK = 30;\n'
    '    static private final int SET_STRENGTH_SIDE_DIALOG = 31;\n'
    '    static private final int SELECT_ENGINE_DIALOG_ANALYSIS = 32;\n'
    '    static private final int TOURNAMENT_DIALOG = 33;',
)

t = sub(
    t,
    '        case SET_STRENGTH_DIALOG:            return setStrengthDialog();',
    '        case SET_STRENGTH_DIALOG:            return setStrengthDialog(false);\n'
    '        case SET_STRENGTH_DIALOG_BLACK:      return setStrengthDialog(true);\n'
    '        case SET_STRENGTH_SIDE_DIALOG:       return setStrengthSideDialog();\n'
    '        case TOURNAMENT_DIALOG:              return tournamentDialog();',
)

t = sub(
    t,
    '        case SELECT_ENGINE_DIALOG_NOMANAGE:  return selectEngineDialog(true);',
    '        case SELECT_ENGINE_DIALOG_NOMANAGE:  return selectEngineDialog(true, 0);\n'
    '        case SELECT_ENGINE_DIALOG_BLACK:     return selectEngineDialog(false, 1);\n'
    '        case SELECT_ENGINE_DIALOG_ANALYSIS:  return selectEngineDialog(false, 2);',
)
t = sub(
    t,
    '        case SELECT_ENGINE_DIALOG:           return selectEngineDialog(false);',
    '        case SELECT_ENGINE_DIALOG:           return selectEngineDialog(false, 0);',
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
    '    private Pair<ArrayList<String>, ArrayList<String>> collectAllEngines(boolean includeDefaultOption) {\n'
    '        final ArrayList<String> items = new ArrayList<>();\n'
    '        final ArrayList<String> ids = new ArrayList<>();\n'
    '        if (includeDefaultOption) {\n'
    '            ids.add(""); items.add("<Same as White>");\n'
    '        }\n'
    '        ids.add("cuckoochess"); items.add(getString(R.string.cuckoochess_engine));\n'
    '        ids.add("maia3"); items.add("Maia3 (NN)");\n'
    '        if (storageAvailable()) {\n'
    '            final String sep = File.separator;\n'
    '            final String base = Environment.getExternalStorageDirectory() + sep + engineDir + sep;\n'
    '            ChessEngineResolver resolver = new ChessEngineResolver(this);\n'
    '            List<ChessEngine> engines = resolver.resolveEngines();\n'
    '            ArrayList<Pair<String,String>> oexEngines = new ArrayList<>();\n'
    '            for (ChessEngine engine : engines) {\n'
    '                if (engine.getName() != null && engine.getFileName() != null && engine.getPackageName() != null)\n'
    '                    oexEngines.add(new Pair<>(EngineUtil.openExchangeFileName(engine), engine.getName()));\n'
    '            }\n'
    '            Collections.sort(oexEngines, (lhs, rhs) -> lhs.second.compareTo(rhs.second));\n'
    '            for (Pair<String,String> eng : oexEngines) {\n'
    '                ids.add(base + EngineUtil.openExchangeDir + sep + eng.first);\n'
    '                items.add(eng.second);\n'
    '            }\n'
    '            String[] fileNames = FileUtil.findFilesInDirectory(engineDir, fname -> !reservedEngineName(fname));\n'
    '            for (String file : fileNames) {\n'
    '                ids.add(base + file);\n'
    '                items.add(file);\n'
    '            }\n'
    '        }\n'
    '        return new Pair<>(ids, items);\n'
    '    }\n'
    '\n'
    '    /** target: 0=white/primary, 1=black, 2=analysis */\n'
    '    private Dialog selectEngineDialog(final boolean abortOnCancel, final int target) {\n'
    '        Pair<ArrayList<String>, ArrayList<String>> list = collectAllEngines(target != 0);\n'
    '        final ArrayList<String> ids = list.first;\n'
    '        final ArrayList<String> items = list.second;\n'
    '        String currEngine = target == 1 ? settings.getString("engineBlack", "").trim()\n'
    '                          : target == 2 ? settings.getString("engineAnalysis", "").trim()\n'
    '                          : ctrl.getEngine();\n'
    '        int defaultItem = 0;\n'
    '        for (int i = 0; i < items.size(); i++) {\n'
    '            if (ids.get(i).equals(currEngine)) { defaultItem = i; break; }\n'
    '        }\n'
    '        AlertDialog.Builder builder = new AlertDialog.Builder(this);\n'
    '        String title = target == 1 ? "Select Black Engine"\n'
    '                     : target == 2 ? "Select Analysis Engine"\n'
    '                     : getString(R.string.select_chess_engine);\n'
    '        builder.setTitle(title);\n'
    '        builder.setSingleChoiceItems(items.toArray(new String[0]), defaultItem, (dialog, item) -> {\n'
    '            if (item < 0 || item >= ids.size()) return;\n'
    '            String eng = ids.get(item);\n'
    '            Editor editor = settings.edit();\n'
    '            if (target == 1) {\n'
    '                editor.putString("engineBlack", eng);\n'
    '                editor.apply();\n'
    '                dialog.dismiss();\n'
    '                setEngineBlackFromPrefs();\n'
    '                setEngineOptions(false);\n'
    '                setEngineTitle(ctrl.getEngine(), ctrl.eloData().getEloToUse());\n'
    '            } else if (target == 2) {\n'
    '                editor.putString("engineAnalysis", eng);\n'
    '                editor.apply();\n'
    '                dialog.dismiss();\n'
    '                setEngineAnalysisFromPrefs();\n'
    '                setEngineOptions(false);\n'
    '                setEngineTitle(ctrl.getEngine(), ctrl.eloData().getEloToUse());\n'
    '            } else {\n'
    '                editor.putString("engine", eng);\n'
    '                editor.apply();\n'
    '                dialog.dismiss();\n'
    '                setEngineOptions(false);\n'
    '                setEngine(eng);\n'
    '            }\n'
    '        });\n'
    '        builder.setOnCancelListener(dialog -> {\n'
    '            if (!abortOnCancel) reShowDialog(MANAGE_ENGINES_DIALOG);\n'
    '        });\n'
    '        return builder.create();\n'
    '    }\n'
    '\n'
    '    private void startNextTournamentGame() {\n'
    '        TournamentManager.Pairing pr = tournament.currentPairing();\n'
    '        if (pr == null) {\n'
    '            tournament.active = false;\n'
    '            tournament.save();\n'
    '            setStatusString("Tournament finished!");\n'
    '            return;\n'
    '        }\n'
    '        TournamentManager.Player wp = tournament.players.get(pr.whiteIdx);\n'
    '        TournamentManager.Player bp = tournament.players.get(pr.blackIdx);\n'
    '        Editor ed = settings.edit();\n'
    '        ed.putString("engine", wp.id);\n'
    '        ed.putString("engineBlack", bp.id);\n'
    '        ed.putString("whiteSearchLimit", wp.searchLimit);\n'
    '        ed.putString("blackSearchLimit", bp.searchLimit);\n'
    '        ed.putString("gameMode", String.valueOf(GameMode.TWO_COMPUTERS));\n'
    '        ed.apply();\n'
    '        gameMode = new GameMode(GameMode.TWO_COMPUTERS);\n'
    '        ctrl.setSearchLimits(wp.searchLimit, bp.searchLimit);\n'
    '        ctrl.setTournamentOverrides(wp.customOptions, bp.customOptions, wp.elo, bp.elo);\n'
    '        ctrl.setEngine(wp.id);\n'
    '        ctrl.setEngineBlack(bp.id);\n'
    '        TimeControlData tcData = new TimeControlData();\n'
    '        tcData.setTimeControl(timeControl, movesPerSession, timeIncrement);\n'
    '        ctrl.newGame(gameMode, tcData);\n'
    '        TreeMap<String,String> h = new TreeMap<>();\n'
    '        ctrl.getHeaders(h);\n'
    '        h.put("Event", "DroidFish Tournament");\n'
    '        h.put("Round", String.valueOf(pr.round));\n'
    '        h.put("White", wp.label);\n'
    '        h.put("Black", bp.label);\n'
    '        ctrl.setHeaders(h);\n'
    '        ctrl.startGame();\n'
    '        setBoardFlip(false);\n'
    '        engineTitleText.setText(wp.label + " vs " + bp.label);\n'
    '    }\n'
    '\n'
    '    private void onTournamentGameFinished() {\n'
    '        if (!tournament.active) return;\n'
    '        TreeMap<String,String> h = new TreeMap<>();\n'
    '        ctrl.getHeaders(h);\n'
    '        String res = h.get("Result");\n'
    '        if (res == null || "*".equals(res)) {\n'
    '            switch (ctrl.getGameState()) {\n'
    '            case WHITE_MATE: case RESIGN_BLACK: res = "1-0"; break;\n'
    '            case BLACK_MATE: case RESIGN_WHITE: res = "0-1"; break;\n'
    '            default: res = "1/2-1/2"; break;\n'
    '            }\n'
    '        }\n'
    '        tournament.recordResult(ctrl.getPGN(), res);\n'
    '        if (tournament.active && tournament.currentPairing() != null) {\n'
    '            handlerTimer.postDelayed(this::startNextTournamentGame, 1500);\n'
    '        } else {\n'
    '            ctrl.setTournamentOverrides("", "", Integer.MAX_VALUE, Integer.MAX_VALUE);\n'
    '            setStatusString("Tournament finished! Saved to tournament.pgn");\n'
    '        }\n'
    '    }\n'
    '\n'
    '    private void showTournamentAddPlayerDialog() {\n'
    '        Pair<ArrayList<String>, ArrayList<String>> list = collectAllEngines(false);\n'
    '        final ArrayList<String> ids = list.first;\n'
    '        final ArrayList<String> names = list.second;\n'
    '        android.widget.LinearLayout lay = new android.widget.LinearLayout(this);\n'
    '        lay.setOrientation(android.widget.LinearLayout.VERTICAL);\n'
    '        int pad = (int)(16 * getResources().getDisplayMetrics().density);\n'
    '        lay.setPadding(pad, pad / 2, pad, pad / 2);\n'
    '        final Spinner sp = new Spinner(this);\n'
    '        ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, names);\n'
    '        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);\n'
    '        sp.setAdapter(ad);\n'
    '        final EditText edLabel = new EditText(this); edLabel.setHint("Player label (e.g. Lc0-T0.3)");\n'
    '        final EditText edLimit = new EditText(this); edLimit.setHint("Limit: nodes 100 / movetime 1000 / nps 5000 movetime 2000");\n'
    '        final EditText edElo = new EditText(this); edElo.setHint("Elo override (empty = unlimited)");\n'
    '        final EditText edOpts = new EditText(this); edOpts.setHint("Options: Temperature=0.3; CPuct=1.5; Contempt=0.1");\n'
    '        lay.addView(sp); lay.addView(edLabel); lay.addView(edLimit); lay.addView(edElo); lay.addView(edOpts);\n'
    '        AlertDialog.Builder b = new AlertDialog.Builder(this);\n'
    '        b.setTitle("Add Tournament Player").setView(lay);\n'
    '        b.setNegativeButton(R.string.cancel, (d, w) -> reShowDialog(TOURNAMENT_DIALOG));\n'
    '        b.setPositiveButton(android.R.string.ok, (d, w) -> {\n'
    '            int idx = sp.getSelectedItemPosition();\n'
    '            if (idx >= 0 && idx < ids.size()) {\n'
    '                String lbl = edLabel.getText().toString().trim();\n'
    '                if (lbl.isEmpty()) lbl = names.get(idx);\n'
    '                int elo = Integer.MAX_VALUE;\n'
    '                String es = edElo.getText().toString().trim();\n'
    '                if (!es.isEmpty()) { try { elo = Integer.parseInt(es); } catch (NumberFormatException ignore) {} }\n'
    '                tournament.addPlayer(new TournamentManager.Player(\n'
    '                        ids.get(idx), lbl, edLimit.getText().toString().trim(),\n'
    '                        edOpts.getText().toString().trim(), elo));\n'
    '            }\n'
    '            reShowDialog(TOURNAMENT_DIALOG);\n'
    '        });\n'
    '        b.show();\n'
    '    }\n'
    '\n'
    '    private Dialog tournamentDialog() {\n'
    '        tournament.load();\n'
    '        List<String> items = new ArrayList<>();\n'
    '        items.add("Start / Resume Tournament");\n'
    '        items.add("Stop Tournament");\n'
    '        items.add("Add Player");\n'
    '        items.add("Rounds per pair (" + tournament.rounds + ")");\n'
    '        items.add("Reset Progress");\n'
    '        items.add("Clear All Players");\n'
    '        AlertDialog.Builder b = new AlertDialog.Builder(this);\n'
    '        b.setTitle("Tournament (" + tournament.players.size() + " players)");\n'
    '        b.setItems(items.toArray(new String[0]), (d, which) -> {\n'
    '            if (which == 0) {\n'
    '                if (tournament.players.size() < 2) { setStatusString("Add at least 2 players."); return; }\n'
    '                tournament.active = true;\n'
    '                startNextTournamentGame();\n'
    '            } else if (which == 1) {\n'
    '                tournament.active = false;\n'
    '                ctrl.setTournamentOverrides("", "", Integer.MAX_VALUE, Integer.MAX_VALUE);\n'
    '                setStatusString("Tournament paused.");\n'
    '            } else if (which == 2) {\n'
    '                showTournamentAddPlayerDialog();\n'
    '            } else if (which == 3) {\n'
    '                final String[] rs = { "1", "2", "4", "6" };\n'
    '                new AlertDialog.Builder(this).setTitle("Rounds per pair")\n'
    '                    .setItems(rs, (d2, i2) -> { tournament.setRounds(Integer.parseInt(rs[i2])); reShowDialog(TOURNAMENT_DIALOG); }).show();\n'
    '            } else if (which == 4) {\n'
    '                tournament.resetProgress(); reShowDialog(TOURNAMENT_DIALOG);\n'
    '            } else if (which == 5) {\n'
    '                tournament.clearAll(); reShowDialog(TOURNAMENT_DIALOG);\n'
    '            }\n'
    '        });\n'
    '        b.setNeutralButton("Standings", (d, w) ->\n'
    '            new AlertDialog.Builder(this).setTitle("Tournament Standings")\n'
    '                .setMessage(tournament.formatStandings())\n'
    '                .setPositiveButton(android.R.string.ok, (d2, w2) -> reShowDialog(TOURNAMENT_DIALOG)).show());\n'
    '        b.setNegativeButton(R.string.cancel, null);\n'
    '        return b.create();\n'
    '    }\n\n    private interface Loader',
    flags=re.DOTALL,
)

t = resub(
    t,
    r'    private Dialog manageEnginesDialog\(\) \{.*?\n    \}\n\n    /\*\* Return true if engine UCI options can be set now\. \*/\n    private boolean canSetEngineOptions\(\) \{.*?\n    \}\n\n    /\*\* Start activity to set engine options\. \*/\n    private void setEngineOptions\(\) \{.*?\n    \}',
    '    private Dialog manageEnginesDialog() {\n'
    '        final int SELECT_ENGINE          = 0;\n'
    '        final int SELECT_ENGINE_BLACK    = 1;\n'
    '        final int SELECT_ENGINE_ANALYSIS = 2;\n'
    '        final int SET_OPTS_WHITE         = 3;\n'
    '        final int SET_OPTS_BLACK         = 4;\n'
    '        final int SWAP_ENGINES           = 5;\n'
    '        final int SET_MULTIPV            = 6;\n'
    '        final int OPEN_TOURNAMENT        = 7;\n'
    '        final int CONFIG_NET_ENGINE      = 8;\n'
    '        boolean twoComp = ctrl.getGameMode().getModeNr() == GameMode.TWO_COMPUTERS;\n'
    '        String wLbl = shortEngineLabel(ctrl.getEngine());\n'
    '        String bRaw = settings.getString("engineBlack", "").trim();\n'
    '        String bLbl = bRaw.isEmpty() ? "<Same as White>" : shortEngineLabel(bRaw);\n'
    '        String aRaw = settings.getString("engineAnalysis", "").trim();\n'
    '        String aLbl = aRaw.isEmpty() ? "<Same as White>" : shortEngineLabel(aRaw);\n'
    '        List<String> lst = new ArrayList<>();\n'
    '        final List<Integer> actions = new ArrayList<>();\n'
    '        if (twoComp) {\n'
    '            lst.add("White: " + wLbl); actions.add(SELECT_ENGINE);\n'
    '            lst.add("Black: " + bLbl); actions.add(SELECT_ENGINE_BLACK);\n'
    '            lst.add("Analysis: " + aLbl); actions.add(SELECT_ENGINE_ANALYSIS);\n'
    '            if (canSetEngineOptions(false)) { lst.add("White Options (" + wLbl + ")"); actions.add(SET_OPTS_WHITE); }\n'
    '            if (canSetEngineOptions(true))  { lst.add("Black Options (" + bLbl + ")"); actions.add(SET_OPTS_BLACK); }\n'
    '            if (!bRaw.isEmpty())            { lst.add("Swap White / Black"); actions.add(SWAP_ENGINES); }\n'
    '        } else {\n'
    '            lst.add("Engine: " + wLbl); actions.add(SELECT_ENGINE);\n'
    '            lst.add("Analysis: " + aLbl); actions.add(SELECT_ENGINE_ANALYSIS);\n'
    '            if (canSetEngineOptions(false)) { lst.add(getString(R.string.set_engine_options)); actions.add(SET_OPTS_WHITE); }\n'
    '        }\n'
    '        if (ctrl.maxPV() > 1) { lst.add(getString(R.string.num_variations)); actions.add(SET_MULTIPV); }\n'
    '        lst.add("Tournament"); actions.add(OPEN_TOURNAMENT);\n'
    '        lst.add(getString(R.string.configure_network_engine)); actions.add(CONFIG_NET_ENGINE);\n'
    '        AlertDialog.Builder builder = new AlertDialog.Builder(this);\n'
    '        builder.setTitle(R.string.option_manage_engines);\n'
    '        builder.setItems(lst.toArray(new String[0]), (dialog, item) -> {\n'
    '            switch (actions.get(item)) {\n'
    '            case SELECT_ENGINE:          reShowDialog(SELECT_ENGINE_DIALOG); break;\n'
    '            case SELECT_ENGINE_BLACK:    reShowDialog(SELECT_ENGINE_DIALOG_BLACK); break;\n'
    '            case SELECT_ENGINE_ANALYSIS: reShowDialog(SELECT_ENGINE_DIALOG_ANALYSIS); break;\n'
    '            case SET_OPTS_WHITE:         editEngineOptions(false); break;\n'
    '            case SET_OPTS_BLACK:         editEngineOptions(true); break;\n'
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
    '            case OPEN_TOURNAMENT:\n'
    '                reShowDialog(TOURNAMENT_DIALOG);\n'
    '                break;\n'
    '            case CONFIG_NET_ENGINE:\n'
    '                reShowDialog(NETWORK_ENGINE_DIALOG);\n'
    '                break;\n'
    '            }\n'
    '        });\n'
    '        return builder.create();\n'
    '    }\n'
    '\n'
    '    private boolean canSetEngineOptions() { return canSetEngineOptions(false); }\n'
    '\n'
    '    private boolean canSetEngineOptions(boolean forBlack) {\n'
    '        if (!storageAvailable()) return false;\n'
    '        UCIOptions uciOpts = ctrl.getUCIOptions(forBlack);\n'
    '        if (uciOpts == null) return false;\n'
    '        for (String name : uciOpts.getOptionNames())\n'
    '            if (uciOpts.getOption(name).visible) return true;\n'
    '        return false;\n'
    '    }\n'
    '\n'
    '    private void setEngineOptions() { editEngineOptions(false); }\n'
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
    '            if (settings.getString("engineBlack", "").equals(networkEngineToConfig)) {\n'
    '                settings.edit().putString("engineBlack", "").apply();\n'
    '                setEngineBlackFromPrefs();\n'
    '            }\n'
    '            if (settings.getString("engineAnalysis", "").equals(networkEngineToConfig)) {\n'
    '                settings.edit().putString("engineAnalysis", "").apply();\n'
    '                setEngineAnalysisFromPrefs();\n'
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
save(p, o, t, "DroidFish.java")

# ---------- 12. DroidFishApp/src/main/res/xml/preferences.xml ----------
p, t = load("DroidFishApp/src/main/res/xml/preferences.xml")
o = t
t, _n = re.subn(
    r'(android:key="bookFile"[\s\S]*?android:defaultValue=")[^"]*(")',
    r'\g<1>nobook:\g<2>',
    t,
)
assert _n > 0, 'NOT FOUND: bookFile defaultValue'
if 'android:key="proEngineOptions"' not in t:
    frag = (
        '    <PreferenceCategory android:title="Pro / Battles / Maia3">\n'
        '        <CheckBoxPreference android:key="proEngineOptions"\n'
        '            android:title="Pro engine options (Lc0 --show-hidden)"\n'
        '            android:summary="Show all UCI options (incl. UCI_ShowWDL) and pass --show-hidden to Lc0/Leela"\n'
        '            android:defaultValue="true" />\n'
        '        <EditTextPreference android:key="extraSetOptions"\n'
        '            android:title="Extra UCI setoptions"\n'
        '            android:summary="Name=value or full setoption line, separated by newline or ; (no ConfigFile)"\n'
        '            android:inputType="textMultiLine"\n'
        '            android:defaultValue="" />\n'
        '        <EditTextPreference android:key="whiteSearchLimit"\n'
        '            android:title="White search limit"\n'
        '            android:summary="nodes N / depth N / movetime MS / nps X [movetime MS] / empty = clock"\n'
        '            android:defaultValue="" />\n'
        '        <EditTextPreference android:key="blackSearchLimit"\n'
        '            android:title="Black search limit"\n'
        '            android:summary="nodes N / depth N / movetime MS / nps X [movetime MS] / empty = clock"\n'
        '            android:defaultValue="" />\n'
        '        <PreferenceScreen android:key="pgnLogSettings"\n'
        '            android:title="Bot Match PGN Logging"\n'
        '            android:summary="Record engine lines, depth, nodes, WDL, Q, cp into PGN comments">\n'
        '            <CheckBoxPreference android:key="pgnLogEngineLines"\n'
        '                android:title="Record engine info in bot games"\n'
        '                android:defaultValue="false" />\n'
        '            <EditTextPreference android:key="pgnLogMultiPV"\n'
        '                android:title="Lines to record (N)"\n'
        '                android:defaultValue="3" />\n'
        '            <CheckBoxPreference android:key="pgnLogDepth"\n'
        '                android:title="Include depth"\n'
        '                android:defaultValue="true" />\n'
        '            <CheckBoxPreference android:key="pgnLogNodes"\n'
        '                android:title="Include nodes / nps"\n'
        '                android:defaultValue="true" />\n'
        '            <CheckBoxPreference android:key="pgnLogWDL"\n'
        '                android:title="Include WDL"\n'
        '                android:defaultValue="true" />\n'
        '            <CheckBoxPreference android:key="pgnLogQ"\n'
        '                android:title="Include Q (W-L)"\n'
        '                android:defaultValue="true" />\n'
        '            <CheckBoxPreference android:key="pgnLogCP"\n'
        '                android:title="Include cp / mate"\n'
        '                android:defaultValue="true" />\n'
        '            <CheckBoxPreference android:key="pgnLogPV"\n'
        '                android:title="Include PV moves"\n'
        '                android:defaultValue="true" />\n'
        '        </PreferenceScreen>\n'
        '    </PreferenceCategory>\n'
    )
    i = t.rfind("</PreferenceScreen>")
    if i < 0:
        sys.exit("NOT FOUND: </PreferenceScreen>")
    t = t[:i] + frag + t[i:]
save(p, o, t, "preferences.xml")

# ---------- 13. Maia3Engine.java (PUCT-MCTS + Contempt + HumanThinkDelay) ----------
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

/** Maia-3 ONNX engine with optional PUCT-MCTS, Contempt, and logits_ponder delay. */
public class Maia3Engine extends UCIEngineBase {
    private static final int HISTORY = 8;
    private static final int VOCAB = 4352;
    private static final int TDIM = 12 * HISTORY + 1;

    private final LocalPipe guiToEngine = new LocalPipe();
    private final LocalPipe engineToGui = new LocalPipe();
    private Thread engineThread;
    private Thread searchThread;
    private volatile boolean stopRequested = false;
    private volatile boolean quit = false;
    private final Random rnd = new Random();

    private OrtEnvironment env;
    private OrtSession session;
    private String sessionStamp = "";

    private int threads = 2;
    private float temperature = 0.0f;
    private float topP = 1.0f;
    private int selfElo = 1500;
    private int oppoElo = 1500;
    private boolean limitStrength = false;
    private int uciElo = 1500;
    private int multiPV = 3;
    private String weightsFile = "";
    private boolean useHistory = false;

    // MCTS / Contempt / Delay options
    private boolean useMcts = true;
    private int mctsMaxNodes = 0;       // 0 = driven by go nodes/movetime/clock; 1 = pure 1-ply
    private double cPuct = 1.5;
    private double fpuReduction = 0.25;
    private double contempt = 0.0;      // -0.5 .. +0.5 (positive avoids draws for root side)
    private boolean humanThinkDelay = false;
    private double thinkDelayScale = 0.0;

    private String fenStr = TextIO.startPosFEN;
    private ArrayList<String> uciMoves = new ArrayList<>();

    public Maia3Engine() { this("main"); }
    public Maia3Engine(String slot) { this.slot = (slot == null || slot.isEmpty()) ? "main" : slot; }

    @Override
    protected void startProcess() {
        engineThread = new Thread(this::mainLoop);
        engineThread.setPriority(Thread.NORM_PRIORITY - 1);
        engineThread.start();
    }

    @Override
    protected File getDefaultOptionsFile() {
        return new File(Environment.getExternalStorageDirectory(), "/DroidFish/uci/maia3.ini");
    }

    @Override
    protected File getOptionsFile() {
        return resolveSlotOptionsFile(getDefaultOptionsFile());
    }

    @Override
    public boolean optionsOk(EngineOptions engineOptions) { return true; }

    @Override
    public String readLineFromEngine(int timeoutMillis) {
        if ((engineThread != null) && !engineThread.isAlive()) return null;
        return engineToGui.readLine(timeoutMillis);
    }

    @Override
    public void writeLineToEngine(String data) { guiToEngine.addLine(data); }

    @Override
    public void shutDown() {
        stopSearchThread();
        super.shutDown();
        guiToEngine.close();
    }

    private void stopSearchThread() {
        stopRequested = true;
        Thread st = searchThread;
        if (st != null && st != Thread.currentThread()) {
            try { st.join(3000); } catch (InterruptedException ignore) {}
        }
        searchThread = null;
    }

    private void mainLoop() {
        String line;
        while ((line = guiToEngine.readLine()) != null) {
            handleCommand(line);
            if (quit) break;
        }
        stopSearchThread();
        closeSession();
    }

    private void handleCommand(String cmdLine) {
        String[] tokens = cmdLine.trim().split("\\s+");
        if (tokens.length == 0) return;
        String cmd = tokens[0];
        if (cmd.equals("uci")) {
            engineToGui.printLine("id name Maia3 (ONNX/MCTS)");
            engineToGui.printLine("id author CSSLab, DroidFish port");
            engineToGui.printLine("option name WeightsFile type string default ");
            engineToGui.printLine("option name Threads type spin default 2 min 1 max 8");
            engineToGui.printLine("option name Temperature type string default 0.0");
            engineToGui.printLine("option name TopP type string default 1.0");
            engineToGui.printLine("option name SelfElo type spin default 1500 min 0 max 5000");
            engineToGui.printLine("option name OppoElo type spin default 1500 min 0 max 5000");
            engineToGui.printLine("option name UseHistory type check default false");
            engineToGui.printLine("option name UseMCTS type check default true");
            engineToGui.printLine("option name MctsMaxNodes type spin default 0 min 0 max 100000");
            engineToGui.printLine("option name CPuct type string default 1.5");
            engineToGui.printLine("option name FpuReduction type string default 0.25");
            engineToGui.printLine("option name Contempt type string default 0.0");
            engineToGui.printLine("option name HumanThinkDelay type check default false");
            engineToGui.printLine("option name ThinkDelayScale type string default 0.0");
            engineToGui.printLine("option name UCI_LimitStrength type check default false");
            engineToGui.printLine("option name UCI_Elo type spin default 1500 min 0 max 5000");
            engineToGui.printLine("option name MultiPV type spin default 3 min 1 max 20");
            engineToGui.printLine("option name Ponder type check default false");
            engineToGui.printLine("uciok");
        } else if (cmd.equals("isready")) {
            stopSearchThread();
            ensureSession();
            engineToGui.printLine("readyok");
        } else if (cmd.equals("setoption")) {
            cmdSetoption(cmdLine);
        } else if (cmd.equals("ucinewgame")) {
            stopSearchThread();
            fenStr = TextIO.startPosFEN;
            uciMoves.clear();
        } else if (cmd.equals("position")) {
            stopSearchThread();
            cmdPosition(tokens);
        } else if (cmd.equals("go")) {
            stopSearchThread();
            stopRequested = false;
            final String[] goCopy = tokens.clone();
            final String fenCopy = fenStr;
            final ArrayList<String> movesCopy = new ArrayList<>(uciMoves);
            searchThread = new Thread(() -> runGo(goCopy, fenCopy, movesCopy));
            searchThread.setPriority(Thread.NORM_PRIORITY - 1);
            searchThread.start();
        } else if (cmd.equals("stop")) {
            stopSearchThread();
        } else if (cmd.equals("ponderhit")) {
            // ignored
        } else if (cmd.equals("quit")) {
            quit = true;
            stopSearchThread();
        }
    }

    private void cmdSetoption(String line) {
        String[] tokens = line.trim().split("\\s+");
        StringBuilder name = new StringBuilder();
        StringBuilder value = new StringBuilder();
        int i = 1;
        while (i < tokens.length && !tokens[i].equals("name")) i++;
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
        if (v.equals("<empty>")) v = "";
        try {
            if (n.equals("threads")) threads = Math.max(1, Math.min(8, Integer.parseInt(v)));
            else if (n.equals("temperature")) temperature = Float.parseFloat(v);
            else if (n.equals("topp")) topP = Float.parseFloat(v);
            else if (n.equals("selfelo")) selfElo = Integer.parseInt(v);
            else if (n.equals("oppoelo")) oppoElo = Integer.parseInt(v);
            else if (n.equals("usehistory")) useHistory = v.equalsIgnoreCase("true");
            else if (n.equals("usemcts")) useMcts = v.equalsIgnoreCase("true");
            else if (n.equals("mctsmaxnodes")) mctsMaxNodes = Math.max(0, Integer.parseInt(v));
            else if (n.equals("cpuct")) cPuct = Math.max(0.1, Double.parseDouble(v));
            else if (n.equals("fpureduction")) fpuReduction = Math.max(0.0, Double.parseDouble(v));
            else if (n.equals("contempt")) contempt = Math.max(-0.5, Math.min(0.5, Double.parseDouble(v)));
            else if (n.equals("humanthinkdelay")) humanThinkDelay = v.equalsIgnoreCase("true");
            else if (n.equals("thinkdelayscale")) thinkDelayScale = Math.max(0.0, Double.parseDouble(v));
            else if (n.equals("uci_limitstrength")) limitStrength = v.equalsIgnoreCase("true");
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
            while (i < tokens.length) uciMoves.add(tokens[i++]);
        }
    }

    private static final class EvalResult {
        final float[] policy; // (4352,)
        final float[] wdl;    // [loss, draw, win] of side to move
        final float ponder;
        EvalResult(float[] p, float[] w, float pd) { policy = p; wdl = w; ponder = pd; }
    }

    private static final class MctsNode {
        final Position pos;
        final ArrayDeque<float[]> frames;
        final MctsNode parent;
        final Move moveFromParent;
        final float prior;
        int visits = 0;
        double valueSum = 0.0; // strictly from parent's side-to-move perspective
        boolean expanded = false;
        boolean terminal = false;
        double terminalValue = 0.0; // from THIS node's side-to-move perspective
        float winP, drawP, lossP;   // from THIS node's side-to-move perspective
        MctsNode[] children = null;

        MctsNode(Position pos, ArrayDeque<float[]> frames, MctsNode parent, Move m, float prior) {
            this.pos = pos;
            this.frames = frames;
            this.parent = parent;
            this.moveFromParent = m;
            this.prior = prior;
        }

        double qForParent() { return visits > 0 ? valueSum / visits : 0.0; }
        double ownQ() { return visits > 0 ? -(valueSum / visits) : 0.0; }
    }

    private void runGo(String[] tokens, String fen, ArrayList<String> moves) {
        boolean infinite = false;
        int goNodes = -1, goMovetime = -1;
        int wTime = -1, bTime = -1, wInc = 0, bInc = 0;
        ArrayList<Move> searchMoves = null;
        for (int i = 1; i < tokens.length; i++) {
            String tk = tokens[i];
            try {
                if (tk.equals("infinite")) infinite = true;
                else if (tk.equals("nodes") && i + 1 < tokens.length) goNodes = Integer.parseInt(tokens[++i]);
                else if (tk.equals("movetime") && i + 1 < tokens.length) goMovetime = Integer.parseInt(tokens[++i]);
                else if (tk.equals("wtime") && i + 1 < tokens.length) wTime = Integer.parseInt(tokens[++i]);
                else if (tk.equals("btime") && i + 1 < tokens.length) bTime = Integer.parseInt(tokens[++i]);
                else if (tk.equals("winc") && i + 1 < tokens.length) wInc = Integer.parseInt(tokens[++i]);
                else if (tk.equals("binc") && i + 1 < tokens.length) bInc = Integer.parseInt(tokens[++i]);
                else if (tk.equals("searchmoves")) {
                    searchMoves = new ArrayList<>();
                    for (int j = i + 1; j < tokens.length; j++) {
                        Move m = TextIO.UCIstringToMove(tokens[j]);
                        if (m != null) searchMoves.add(m);
                    }
                    break;
                }
            } catch (NumberFormatException ignore) {}
        }

        ensureSession();
        if (session == null) { engineToGui.printLine("bestmove 0000"); return; }

        Position pos;
        try {
            pos = TextIO.readFEN(fen);
        } catch (ChessParseError e) {
            engineToGui.printLine("bestmove 0000");
            return;
        }
        ArrayList<Long> historyHashes = new ArrayList<>();
        ArrayDeque<float[]> frames = new ArrayDeque<>();
        historyHashes.add(pos.zobristHash());
        if (useHistory) frames.add(tokenize(pos));
        for (String ms : moves) {
            Move m = TextIO.UCIstringToMove(ms);
            if (m == null || !TextIO.isValid(pos, m)) break;
            pos.makeMove(m, new UndoInfo());
            historyHashes.add(pos.zobristHash());
            if (useHistory) {
                frames.add(tokenize(pos));
                while (frames.size() > HISTORY) frames.pollFirst();
            }
        }
        if (!useHistory) frames.add(tokenize(pos));

        ArrayList<Move> legal = new MoveGen().legalMoves(pos);
        if (searchMoves != null) {
            ArrayList<Move> f = new ArrayList<>();
            for (Move m : legal) if (searchMoves.contains(m)) f.add(m);
            legal = f;
        }
        if (legal.isEmpty()) { engineToGui.printLine("bestmove 0000"); return; }

        // Determine stopping budget
        int nodeLimit = (goNodes > 0) ? goNodes : mctsMaxNodes;
        long timeLimitMs = -1;
        if (!infinite) {
            if (goMovetime > 0) {
                timeLimitMs = goMovetime;
            } else if (goNodes <= 0 && (wTime > 0 || bTime > 0)) {
                int rem = pos.whiteMove ? wTime : bTime;
                int inc = pos.whiteMove ? wInc : bInc;
                if (rem > 0) timeLimitMs = Math.max(150L, Math.min(8000L, rem / 35L + inc / 2L));
            }
        }

        try {
            boolean doMcts = useMcts && (nodeLimit != 1);
            if (!doMcts) {
                runOnePly(pos, frames, legal, infinite);
            } else {
                runMcts(pos, frames, legal, historyHashes, nodeLimit, timeLimitMs, infinite);
            }
        } catch (Exception e) {
            engineToGui.printLine("info string Maia3 error: " + e.getMessage());
            engineToGui.printLine("bestmove " + TextIO.moveToUCIString(legal.get(0)));
        }
    }

    private void maybeHumanDelay(float rawPonder, long alreadySpentMs) {
        engineToGui.printLine(String.format(Locale.US, "info string ponder=%.4f", rawPonder));
        if (!humanThinkDelay || thinkDelayScale <= 0.0 || stopRequested) return;
        double estSec = Math.max(0.0, rawPonder) * thinkDelayScale;
        long targetMs = Math.min(15000L, Math.round(estSec * 1000.0));
        long remain = targetMs - alreadySpentMs;
        while (remain > 0 && !stopRequested && !quit) {
            long step = Math.min(50L, remain);
            try { Thread.sleep(step); } catch (InterruptedException e) { return; }
            remain -= step;
        }
    }

    private void runOnePly(Position pos, ArrayDeque<float[]> frames,
            ArrayList<Move> legal, boolean infinite) throws Exception {
        long t0 = System.currentTimeMillis();
        EvalResult ev = evalNode(pos, frames, pos.whiteMove);
        boolean[] ok = new boolean[VOCAB];
        for (Move m : legal) ok[moveIndex(pos, m)] = true;
        int chosen = sample(ev.policy, ok);
        Move best = moveFromIndex(pos, chosen, legal);
        ArrayList<Move> cands = topCandidates(pos, ev.policy, legal, Math.min(multiPV, legal.size()));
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
        if (infinite) {
            while (!stopRequested && !quit) {
                try { Thread.sleep(50); } catch (InterruptedException e) { break; }
            }
        } else {
            maybeHumanDelay(ev.ponder, System.currentTimeMillis() - t0);
        }
        engineToGui.printLine("bestmove " + TextIO.moveToUCIString(best));
    }

    private void runMcts(Position rootPos, ArrayDeque<float[]> rootFrames,
            ArrayList<Move> rootLegal, ArrayList<Long> historyHashes,
            int nodeLimit, long timeLimitMs, boolean infinite) throws Exception {
        final long t0 = System.currentTimeMillis();
        final boolean rootWhite = rootPos.whiteMove;
        MctsNode root = new MctsNode(new Position(rootPos),
                useHistory ? new ArrayDeque<>(rootFrames) : null, null, null, 1.0f);

        EvalResult rootEval = evalNode(rootPos, rootFrames, rootWhite);
        expandWithEval(root, rootLegal, rootEval, rootWhite);
        int simCount = 1;
        int maxDepth = 1;
        long lastInfoMs = 0;

        while (!stopRequested && !quit) {
            if (nodeLimit > 0 && simCount >= nodeLimit) break;
            if (timeLimitMs > 0 && (System.currentTimeMillis() - t0) >= timeLimitMs) break;

            // Selection
            MctsNode cur = root;
            int depth = 0;
            while (cur.expanded && !cur.terminal && cur.children != null && cur.children.length > 0) {
                cur = selectChild(cur);
                depth++;
            }
            if (depth > maxDepth) maxDepth = depth;

            double leafV;
            if (cur.terminal) {
                leafV = cur.terminalValue;
            } else {
                // Check terminal conditions
                ArrayList<Move> leg = new MoveGen().legalMoves(cur.pos);
                double drawVal = (cur.pos.whiteMove == rootWhite) ? -contempt : contempt;
                if (leg.isEmpty()) {
                    cur.terminal = true;
                    cur.terminalValue = MoveGen.inCheck(cur.pos) ? -1.0 : drawVal;
                    cur.winP = 0f; cur.drawP = MoveGen.inCheck(cur.pos) ? 0f : 1f;
                    cur.lossP = MoveGen.inCheck(cur.pos) ? 1f : 0f;
                    leafV = cur.terminalValue;
                } else if (cur.pos.halfMoveClock >= 100 || isRepetition(cur, historyHashes)) {
                    cur.terminal = true;
                    cur.terminalValue = drawVal;
                    cur.winP = 0f; cur.drawP = 1f; cur.lossP = 0f;
                    leafV = cur.terminalValue;
                } else {
                    ArrayDeque<float[]> leafFrames;
                    if (useHistory && cur.frames != null) {
                        leafFrames = cur.frames;
                    } else {
                        leafFrames = new ArrayDeque<>(1);
                        leafFrames.add(tokenize(cur.pos));
                    }
                    EvalResult ev = evalNode(cur.pos, leafFrames, rootWhite);
                    expandWithEval(cur, leg, ev, rootWhite);
                    leafV = (ev.wdl[2] - ev.wdl[0]) + drawVal * ev.wdl[1];
                    if (leafV > 1.0) leafV = 1.0;
                    else if (leafV < -1.0) leafV = -1.0;
                }
            }

            // Backup (valueSum stored from parent's perspective)
            double valForParent = -leafV;
            MctsNode b = cur;
            while (b != null) {
                b.visits++;
                b.valueSum += valForParent;
                valForParent = -valForParent;
                b = b.parent;
            }
            simCount++;

            long now = System.currentTimeMillis();
            if (now - lastInfoMs >= 250 || simCount <= 5) {
                emitMctsInfo(root, simCount, maxDepth, now - t0);
                lastInfoMs = now;
            }
        }

        long elapsed = Math.max(1, System.currentTimeMillis() - t0);
        emitMctsInfo(root, simCount, maxDepth, elapsed);

        Move best = pickRootMove(root);
        if (!infinite) maybeHumanDelay(rootEval.ponder, elapsed);
        engineToGui.printLine("bestmove " + TextIO.moveToUCIString(best));
    }

    private boolean isRepetition(MctsNode node, ArrayList<Long> gameHashes) {
        long h = node.pos.zobristHash();
        MctsNode a = node.parent;
        int steps = 1;
        while (a != null && steps <= node.pos.halfMoveClock) {
            if (steps % 2 == 0 && a.pos.zobristHash() == h) return true;
            a = a.parent;
            steps++;
        }
        int gSize = gameHashes.size();
        for (int i = gSize - 2 - (steps % 2); i >= 0 && (gSize - 1 - i) <= node.pos.halfMoveClock; i -= 2) {
            if (gameHashes.get(i) == h) return true;
        }
        return false;
    }

    private void expandWithEval(MctsNode node, ArrayList<Move> legal, EvalResult ev, boolean rootWhite) {
        node.lossP = ev.wdl[0];
        node.drawP = ev.wdl[1];
        node.winP = ev.wdl[2];
        float maxL = Float.NEGATIVE_INFINITY;
        float[] raw = new float[legal.size()];
        for (int i = 0; i < legal.size(); i++) {
            float l = ev.policy[moveIndex(node.pos, legal.get(i))];
            raw[i] = l;
            if (l > maxL) maxL = l;
        }
        double sum = 0.0;
        double[] probs = new double[legal.size()];
        for (int i = 0; i < legal.size(); i++) {
            probs[i] = Math.exp(raw[i] - maxL);
            sum += probs[i];
        }
        MctsNode[] ch = new MctsNode[legal.size()];
        for (int i = 0; i < legal.size(); i++) {
            Move m = legal.get(i);
            Position p2 = new Position(node.pos);
            p2.makeMove(m, new UndoInfo());
            ArrayDeque<float[]> f2 = null;
            if (useHistory && node.frames != null) {
                f2 = new ArrayDeque<>(node.frames);
                while (f2.size() >= HISTORY) f2.pollFirst();
                f2.add(tokenize(p2));
            }
            ch[i] = new MctsNode(p2, f2, node, m, (float)(probs[i] / sum));
        }
        node.children = ch;
        node.expanded = true;
    }

    private MctsNode selectChild(MctsNode parent) {
        double parentOwnQ = parent.parent == null
                ? ((parent.winP - parent.lossP) - contempt * parent.drawP)
                : parent.ownQ();
        double fpu = parentOwnQ - fpuReduction;
        double sqrtN = Math.sqrt(Math.max(1, parent.visits));
        MctsNode best = parent.children[0];
        double bestScore = Double.NEGATIVE_INFINITY;
        for (MctsNode c : parent.children) {
            double q = (c.visits > 0) ? c.qForParent() : fpu;
            double u = cPuct * c.prior * sqrtN / (1.0 + c.visits);
            double sc = q + u;
            if (sc > bestScore) { bestScore = sc; best = c; }
        }
        return best;
    }

    private MctsNode[] sortedRootChildren(MctsNode root) {
        if (root.children == null) return new MctsNode[0];
        MctsNode[] arr = root.children.clone();
        Arrays.sort(arr, (a, b) -> {
            int c = Integer.compare(b.visits, a.visits);
            if (c != 0) return c;
            c = Double.compare(b.visits > 0 ? b.qForParent() : -9, a.visits > 0 ? a.qForParent() : -9);
            if (c != 0) return c;
            return Float.compare(b.prior, a.prior);
        });
        return arr;
    }

    private Move pickRootMove(MctsNode root) {
        MctsNode[] arr = sortedRootChildren(root);
        if (arr.length == 0) return null;
        if (temperature <= 0f || arr[0].visits == 0) return arr[0].moveFromParent;
        double[] w = new double[arr.length];
        double sum = 0.0;
        double invT = 1.0 / Math.max(0.05, temperature);
        for (int i = 0; i < arr.length; i++) {
            w[i] = arr[i].visits > 0 ? Math.pow(arr[i].visits, invT) : 0.0;
            sum += w[i];
        }
        if (sum <= 0.0) return arr[0].moveFromParent;
        for (int i = 0; i < arr.length; i++) w[i] /= sum;
        if (topP < 1.0f) {
            double cum = 0.0, keep = 0.0;
            for (int i = 0; i < arr.length; i++) {
                if (cum >= topP && i > 0) { w[i] = 0.0; continue; }
                cum += w[i]; keep += w[i];
            }
            if (keep > 0.0) for (int i = 0; i < arr.length; i++) w[i] /= keep;
        }
        double r = rnd.nextDouble(), acc = 0.0;
        for (int i = 0; i < arr.length; i++) {
            if (w[i] <= 0.0) continue;
            acc += w[i];
            if (r <= acc) return arr[i].moveFromParent;
        }
        return arr[0].moveFromParent;
    }

    private void emitMctsInfo(MctsNode root, int nodes, int selDepth, long elapsedMs) {
        MctsNode[] arr = sortedRootChildren(root);
        int show = Math.min(multiPV, arr.length);
        int time = (int) Math.max(1L, elapsedMs);
        int nps = (int) ((nodes * 1000L) / time);
        for (int r = 0; r < show; r++) {
            MctsNode ch = arr[r];
            double q = ch.visits > 0 ? ch.qForParent() : (root.winP - root.lossP);
            int w, d, l;
            if (ch.visits > 0 && (ch.winP + ch.drawP + ch.lossP) > 0.1f) {
                w = Math.round(ch.lossP * 1000);
                d = Math.round(ch.drawP * 1000);
                l = Math.round(ch.winP * 1000);
            } else {
                double p = Math.max(0.001, Math.min(0.999, 0.5 + 0.5 * q));
                w = (int) Math.round(p * 1000); d = 0; l = 1000 - w;
            }
            int cp = cpFromWdl(w, d, l);
            StringBuilder pv = new StringBuilder();
            MctsNode cur = ch;
            int depth = 0;
            while (cur != null && depth < 16) {
                if (pv.length() > 0) pv.append(' ');
                pv.append(TextIO.moveToUCIString(cur.moveFromParent));
                depth++;
                if (cur.children == null || cur.children.length == 0) break;
                MctsNode nxt = null;
                int bestN = 0;
                for (MctsNode gc : cur.children) {
                    if (gc.visits > bestN) { bestN = gc.visits; nxt = gc; }
                }
                cur = nxt;
            }
            engineToGui.printLine(
                    "info depth %d seldepth %d multipv %d score cp %d wdl %d %d %d nodes %d time %d nps %d pv %s",
                    Math.max(1, depth), Math.max(depth, selDepth), r + 1, cp, w, d, l,
                    nodes, time, nps, pv.toString());
        }
    }

    // ---------------- neural core ----------------

    private int effSelfElo() { return limitStrength ? uciElo : selfElo; }
    private int effOppoElo() { return limitStrength ? uciElo : oppoElo; }

    private static final int[] MAIA_TYPE = new int[Piece.nPieceTypes];
    static {
        MAIA_TYPE[Piece.WPAWN] = MAIA_TYPE[Piece.BPAWN] = 1;
        MAIA_TYPE[Piece.WKNIGHT] = MAIA_TYPE[Piece.BKNIGHT] = 2;
        MAIA_TYPE[Piece.WBISHOP] = MAIA_TYPE[Piece.BBISHOP] = 3;
        MAIA_TYPE[Piece.WROOK] = MAIA_TYPE[Piece.BROOK] = 4;
        MAIA_TYPE[Piece.WQUEEN] = MAIA_TYPE[Piece.BQUEEN] = 5;
        MAIA_TYPE[Piece.WKING] = MAIA_TYPE[Piece.BKING] = 6;
    }

    private static float[] tokenize(Position pos) {
        float[] t = new float[64 * 12];
        boolean blackFrame = !pos.whiteMove;
        for (int sq = 0; sq < 64; sq++) {
            int p = pos.getPiece(sq);
            if (p == Piece.EMPTY) continue;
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
            for (float[] f : fr) padded[HISTORY - n + k++] = f;
            float[] first = padded[HISTORY - n];
            for (int i = 0; i < HISTORY - n; i++) padded[i] = first;
            for (int h = 0; h < HISTORY; h++)
                for (int sq = 0; sq < 64; sq++)
                    System.arraycopy(padded[h], sq * 12, x[b][sq], h * 12, 12);
        }
        return x;
    }

    private EvalResult evalNode(Position p, ArrayDeque<float[]> frames, boolean rootWhite) throws Exception {
        ArrayList<ArrayDeque<float[]>> one = new ArrayList<>(1);
        one.add(frames);
        float[][][] x = tokensTensorBatch(one);
        boolean sameAsRoot = (p.whiteMove == rootWhite);
        long[] se = { sameAsRoot ? effSelfElo() : effOppoElo() };
        long[] oe = { sameAsRoot ? effOppoElo() : effSelfElo() };
        try (OnnxTensor tX = OnnxTensor.createTensor(env, x);
             OnnxTensor tS = OnnxTensor.createTensor(env, se);
             OnnxTensor tO = OnnxTensor.createTensor(env, oe)) {
            HashMap<String, OnnxTensor> in = new HashMap<>();
            in.put("tokens", tX);
            in.put("self_elos", tS);
            in.put("oppo_elos", tO);
            try (OrtSession.Result res = session.run(in)) {
                float[] pol = ((float[][]) res.get(0).getValue())[0];
                float[] val = softmax3(((float[][]) res.get(1).getValue())[0]);
                float pd = ((float[]) res.get(2).getValue())[0];
                return new EvalResult(pol, val, pd);
            }
        }
    }

    private int[] runValueBatch(Position pos, ArrayDeque<float[]> frames,
            ArrayList<Move> cands) throws Exception {
        int k = cands.size();
        int[] out = new int[k * 3];
        if (k == 0) return out;
        ArrayList<ArrayDeque<float[]>> batch = new ArrayList<>(k);
        for (Move m : cands) {
            Position p2 = new Position(pos);
            p2.makeMove(m, new UndoInfo());
            ArrayDeque<float[]> fr = useHistory ? new ArrayDeque<>(frames) : new ArrayDeque<>(1);
            while (fr.size() >= HISTORY) fr.pollFirst();
            fr.add(tokenize(p2));
            batch.add(fr);
        }
        float[][][] x = tokensTensorBatch(batch);
        long[] se = new long[k];
        long[] oe = new long[k];
        for (int i = 0; i < k; i++) { se[i] = effOppoElo(); oe[i] = effSelfElo(); }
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
                    out[i * 3] = Math.round(sm[0] * 1000);
                    out[i * 3 + 1] = Math.round(sm[1] * 1000);
                    out[i * 3 + 2] = Math.round(sm[2] * 1000);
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
        double p = Math.min(0.999, Math.max(0.001, (win + draw / 2.0) / 1000.0));
        return (int) Math.round(400 * Math.log10(p / (1 - p)));
    }

    private int sample(float[] logits, boolean[] ok) {
        int bestIdx = -1;
        float max = Float.NEGATIVE_INFINITY;
        for (int i = 0; i < VOCAB; i++) {
            if (ok[i] && logits[i] > max) { max = logits[i]; bestIdx = i; }
        }
        if (temperature <= 0f || bestIdx < 0) return Math.max(0, bestIdx);
        double sum = 0.0;
        double[] pr = new double[VOCAB];
        for (int i = 0; i < VOCAB; i++) {
            if (ok[i]) { pr[i] = Math.exp((logits[i] - max) / temperature); sum += pr[i]; }
        }
        for (int i = 0; i < VOCAB; i++) pr[i] /= sum;
        if (topP < 1.0f) {
            Integer[] idx = new Integer[VOCAB];
            for (int i = 0; i < VOCAB; i++) idx[i] = i;
            Arrays.sort(idx, (a, b) -> Double.compare(pr[b], pr[a]));
            boolean[] inTopP = new boolean[VOCAB];
            double cum = 0.0, keep = 0.0;
            for (int i : idx) {
                if (!ok[i]) continue;
                inTopP[i] = true; cum += pr[i]; keep += pr[i];
                if (cum >= topP) break;
            }
            for (int i = 0; i < VOCAB; i++)
                pr[i] = (inTopP[i] && keep > 0.0) ? (pr[i] / keep) : 0.0;
        }
        double r = rnd.nextDouble(), acc = 0.0;
        for (int i = 0; i < VOCAB; i++) {
            if (pr[i] <= 0.0) continue;
            acc += pr[i];
            if (r <= acc) return i;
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
                if (used[j]) continue;
                float v = logits[moveIndex(pos, legal.get(j))];
                if (v > bestV) { bestV = v; bestJ = j; }
            }
            if (bestJ < 0) break;
            used[bestJ] = true;
            ret.add(legal.get(bestJ));
        }
        return ret;
    }

    static int moveIndex(Position pos, Move m) {
        int from = m.from, to = m.to;
        if (!pos.whiteMove) { from ^= 56; to ^= 56; }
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
            from = idx / 64; to = idx % 64;
        } else {
            int pc = idx - 4096;
            from = 48 + (pc / 4) / 8;
            to = 56 + (pc / 4) % 8;
            switch (pc % 4) {
                case 0: promo = Piece.WQUEEN; break;
                case 1: promo = Piece.WROOK; break;
                case 2: promo = Piece.WBISHOP; break;
                default: promo = Piece.WKNIGHT; break;
            }
        }
        if (!pos.whiteMove) {
            from ^= 56; to ^= 56;
            if (promo != Piece.EMPTY) promo = Piece.makeBlack(promo);
        }
        for (Move m : legal)
            if (m.from == from && m.to == to && m.promoteTo == promo) return m;
        return legal.get(0);
    }

    private String computeStamp(String path) {
        File f = new File(path);
        return threads + ":" + path + ":" + f.length() + ":" + f.lastModified();
    }

    private void ensureSession() {
        try {
            String path = weightsFile;
            if (path.isEmpty() || !new File(path).isFile()) {
                File ext = Environment.getExternalStorageDirectory();
                String[] cands = {
                    ext + "/DroidFish/models/maia3.onnx",
                    ext + "/DroidFish/uci/maia3.onnx",
                    ext + "/DroidFish/uci/oex/maia3.onnx"
                };
                for (String c : cands) {
                    if (new File(c).isFile()) { path = c; break; }
                }
            }
            if (path.isEmpty() || !new File(path).isFile())
                path = copyAssetModel();
            if (path == null) {
                engineToGui.printLine("info string Maia3: no model available");
                closeSession();
                return;
            }
            String stamp = computeStamp(path);
            if (session != null && stamp.equals(sessionStamp)) return;
            closeSession();
            env = OrtEnvironment.getEnvironment();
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
                    while ((n = is.read(buf)) > 0) os.write(buf, 0, n);
                }
            }
            return dst.getAbsolutePath();
        } catch (IOException e) {
            return null;
        }
    }

    private synchronized void closeSession() {
        try { if (session != null) session.close(); } catch (Exception ignore) {}
        session = null;
        sessionStamp = "";
    }
}
'''
write("DroidFishApp/src/main/java/org/petero/droidfish/engine/Maia3Engine.java",
      JAVA, "Maia3Engine.java")

# ---------- 14. tools/export_onnx.py (fixed unsqueeze + WDL & ponder diagnostics) ----------
EXPORT = r'''import argparse
import chess
import numpy as np
import onnxruntime as ort
import torch
import torch.nn.functional as F
from torch.nn import RMSNorm
from maia3.dataset import tokenize_board
from maia3.models import MHA, MAIA3Model
from maia3.model_registry import (resolve_model_spec, apply_model_config,
                                  resolve_checkpoint_path)


def manual_mha(self, query, key=None, value=None, need_weights=False,
               attn_mask=None, **kw):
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
        _, lv, lp = model(tx, elo1, elo1)
    pt_p = [round(v, 4) for v in torch.softmax(lv[0].float(), dim=-1).tolist()]
    o = sess.run(None, {"tokens": tx.numpy(), "self_elos": elo1.numpy(), "oppo_elos": elo1.numpy()})
    ort_p = [round(float(v), 4) for v in torch.softmax(torch.tensor(o[1][0]), dim=-1).tolist()]
    print(f"{label} -> PT [L,D,W]: {pt_p} ponder={lp[0].item():.4f} | ORT [L,D,W]: {ort_p} ponder={float(o[2][0]):.4f}")
'''
write("tools/export_onnx.py", EXPORT, "tools/export_onnx.py")

print("\n".join(log) if log else "nothing to do")
