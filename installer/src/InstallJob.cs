using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace Amped2Installer
{
    sealed class InstallOptions
    {
        public DiscInfo Disc;
        public string InstallDir;
        public bool DesktopShortcut;
        public bool MenuMod;
        public bool Look;            // the RE-Amped2 texture pack (branding\pack)
        public bool HdMovies;        // fetch the movie tools and convert the movies afterwards (MovieTools)
        public bool Android;         // also build the Android app (tools\android\build_android.ps1)
        public bool AndroidToPhone;  // ... and install it on a phone connected over USB
        public bool AndroidHdMovies; // ... with the HD movies (mods\movie_pack, about 4.3 GB on the phone)
        public bool GameFromFolder;  // Disc is the game\ folder already there (DiscImage.FromGameFolder): no extraction
        /// <summary>Build tools the player agreed to have installed (ConsentDialog); nothing else is.</summary>
        public HashSet<string> ApprovedTools = new HashSet<string>();
    }

    sealed class InstallResult
    {
        public bool Success, Cancelled, WasUpdate;
        public string FailedStage, Error, Advice;
        public TimeSpan Duration;
        public string InstallDir, ExePath, LogPath;
        public bool ShortcutCreated, MenuModInstalled, LookInstalled, DevChallengesInstalled;
        public string MenuModNote;                       // why the menu improvements were skipped
        public bool HdMoviesReady, HdMoviesStarted;      // tools in place; conversion running
        public string HdMoviesNote;                      // why the HD movies were skipped
        public string AndroidPack;      // the game for the Android app, one file (make_pack.py)
        public string AndroidApk, AndroidNote;           // the APK built; why it wasn't, or what is left to do
        public bool AndroidOnPhone;
        public List<string> Warnings = new List<string>();
    }

    /// <summary>
    /// The whole install, run on a worker thread: build tools, disc
    /// extraction, the recompiler (tools\regen.ps1), the CMake build, the
    /// menu mod (tools\mods\menus.py), and copying the game into place. The
    /// wizard polls Stage, Detail, Percent and LogLines.
    /// </summary>
    sealed class InstallJob
    {
        public const string ExeName = "RE-Amped2.exe";

        /// <summary>The game's files before the rename to RE-Amped2; an update removes them.</summary>
        public const string LegacyExeName = "Amped2.exe";
        static readonly string[] LegacyFiles = { LegacyExeName, "Amped2.ico", "amped2_recomp.pdb" };
        const string LegacyShortcut = "Amped 2.lnk";

        /// <summary>Whether <paramref name="dir"/> holds an install, under either name.</summary>
        public static bool IsInstalledIn(string dir) =>
            File.Exists(Path.Combine(dir, ExeName)) || File.Exists(Path.Combine(dir, LegacyExeName));

        public static readonly string[] StageTitles =
        {
            "Getting the build tools ready",
            "Copying the game from your disc image",
            "Preparing the recompiler",
            "Translating the game's code for Windows",
            "Compiling the game",
            "Adding the RE-Amped2 menus",
            "Getting the HD movie tools",
            "Finishing up",
            "Building the Android app",
        };

        // Where each stage starts on the overall bar; compiling is the long one.
        // The Android app, when chosen, gets the end of the bar.
        static readonly double[] StageStart = { 0, 3, 12, 17, 40, 94, 96, 97, 98, 100 };

        public volatile int Stage = -1;
        public volatile string Detail = "";
        public readonly ConcurrentQueue<string> LogLines = new ConcurrentQueue<string>();
        public InstallResult Result { get; private set; }

        readonly InstallOptions _o;
        readonly CancellationTokenSource _cts = new CancellationTokenSource();
        readonly object _lock = new object();
        double _stageFraction;
        StreamWriter _log;
        string _logPath;
        Toolchain _tools;
        bool _menuPackages;

        public InstallJob(InstallOptions o) { _o = o; }

        public double Percent
        {
            get
            {
                lock (_lock)
                {
                    int s = Stage;
                    if (s < 0) return 0;
                    return StageStart[s] + (StageStart[s + 1] - StageStart[s]) * _stageFraction;
                }
            }
        }

        public void Cancel() => _cts.Cancel();

        CancellationToken Ct => _cts.Token;
        string Dest => _o.InstallDir;
        string GameDir => Path.Combine(Dest, "game");
        string DiscStaging => Path.Combine(Dest, "_disc_new");
        string Work => Path.Combine(Dest, "_install_temp");
        string Src => Path.Combine(Work, "src");
        string Amped2 => Path.Combine(Src, "amped2");
        string GameLink => Path.Combine(Amped2, "game");
        string BuildDir => Path.Combine(Amped2, "build");
        /// <summary>Where the exe lands: Visual Studio's build\Release, or build\ itself with Ninja (one configuration).</summary>
        string OutDir => _tools != null && _tools.Portable ? BuildDir : Path.Combine(BuildDir, "Release");
        string VenvPython => Path.Combine(Work, @"venv\Scripts\python.exe");

        // ── Driver ───────────────────────────────────────────────────

        public void Run()
        {
            var clock = Stopwatch.StartNew();
            var r = new InstallResult { InstallDir = Dest };
            try
            {
                Directory.CreateDirectory(Dest);
                r.WasUpdate = IsInstalledIn(Dest);
                OpenLog();
                SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED);   // no sleep mid-build

                StageTools(r);
                StageExtract();
                StagePrepare();
                StageRecompile();
                StageBuild();
                StageMenuMod(r);
                StageMovieTools(r);
                StageFinish(r);
                InstallLook(r);
                StageAndroid(r);
                r.Success = true;
                Log("Installation finished.");
                StartMovies(r);
            }
            catch (OperationCanceledException)
            {
                r.Cancelled = true;
                Log("Installation cancelled.");
            }
            catch (UserFacingException e)
            {
                r.Error = e.Message;
                r.Advice = e.Advice;
                Log("ERROR: " + e.Message + (e.InnerException != null ? "\n" + e.InnerException : ""));
            }
            catch (Exception e)
            {
                Explain(e, r);
                Log("ERROR: " + e);
            }
            finally
            {
                if (!r.Success && !r.Cancelled && Stage >= 0)
                    r.FailedStage = StageTitles[Stage];
                CleanUp(r);
                SetThreadExecutionState(ES_CONTINUOUS);
                r.Duration = clock.Elapsed;
                r.LogPath = _logPath;
                Log($"Took {r.Duration:hh\\:mm\\:ss}.");
                lock (_lock) { _log?.Dispose(); _log = null; }
                Result = r;
            }
        }

        void Begin(int stage, string detail = "")
        {
            lock (_lock)
            {
                Stage = stage;
                _stageFraction = 0;
            }
            Detail = detail;
            Log("");
            Log("== " + StageTitles[stage] + " ==");
        }

        void SetFraction(double f)
        {
            lock (_lock) _stageFraction = Math.Max(_stageFraction, Math.Min(1, f));
        }

        // ── Stages ───────────────────────────────────────────────────

        void StageTools(InstallResult r)
        {
            Begin(0, "Looking for the tools on this PC");
            _tools = Toolchain.Detect(_o.MenuMod);
            Log("Approved for installation: " + (_o.ApprovedTools.Count > 0 ? string.Join(", ", _o.ApprovedTools) : "(none)"));
            _tools = Toolchain.InstallMissing(_tools, _o.MenuMod, _o.ApprovedTools, s => Detail = s, Log, Ct);
            Log($"Python:  {_tools.PythonExe} ({_tools.PythonVersion})");
            Log($"VS:      {_tools.VsName} at {_tools.VsPath}");
            Log($"CMake:   {_tools.CMakeExe} ({_tools.CMakeGenerator})");
            Log($"Java:    {_tools.JavaExe ?? "(none)"}");
            if (_o.MenuMod && _tools.JavaExe == null)
                r.MenuModNote = _o.ApprovedTools.Contains(Toolchain.JavaTool)
                    ? "Java couldn't be installed, so the RE-Amped2 menus were left out."
                    : "Java isn't on this PC, so the RE-Amped2 menus were left out.";
        }

        void StageExtract()
        {
            if (_o.GameFromFolder)
            {
                // A rebuild from the game files of an earlier install
                // (RecompLauncher's keeps_copy): nothing to copy.
                Begin(1, "Using the game files already in the folder");
                if (!File.Exists(Path.Combine(GameDir, "default.xbe")))
                    throw new UserFacingException("The game files in " + GameDir + " are missing.",
                                                  "Give the setup your disc image of Amped 2.");
                SetFraction(1);
                return;
            }
            Begin(1, "Checking free space");
            var disc = _o.Disc;

            // xdvdfs only unpacks into a new folder, so the disc goes to
            // _disc_new and is merged into game\ afterwards. That also keeps
            // what the game wrote there (saves in game\UDATA) on an update.
            if (Directory.Exists(DiscStaging))
                Directory.Delete(DiscStaging, true);
            long need = disc.GameBytes + 2L * 1024 * 1024 * 1024;   // plus the build's working files
            long free = new DriveInfo(Path.GetPathRoot(Path.GetFullPath(Dest))).AvailableFreeSpace;
            if (free < need)
                throw new UserFacingException(
                    $"There isn't enough free space on drive {Path.GetPathRoot(Dest)}",
                    $"The install needs about {Gb(need)} free. Free some space, or choose another drive, and run the installer again.");

            // xdvdfs prints "Extracting file <out>\<path>" as it starts each file.
            var prefix = Norm(DiscStaging) + "\\";
            long done = 0;
            int files = 0;
            int code = ProcessRunner.Run(Payload.Xdvdfs,
                $"unpack {ProcessRunner.Quote(disc.IsoPath)} {ProcessRunner.Quote(DiscStaging)}", null, line =>
                {
                    LogQuiet(line);
                    if (!line.StartsWith("Extracting "))
                        Log(line);   // errors, shown in the details too
                    if (!line.StartsWith("Extracting file ")) return;
                    var path = Norm(line.Substring("Extracting file ".Length).Trim());
                    var rel = path.StartsWith(prefix, StringComparison.OrdinalIgnoreCase) ? path.Substring(prefix.Length) : path;
                    files++;
                    if (disc.FileSizes.TryGetValue(rel, out long size)) done += size;
                    SetFraction(0.97 * (disc.GameBytes > 0 ? (double)done / disc.GameBytes : 0));
                    Detail = $"Copied {Math.Min(files, disc.FileCount)} of {disc.FileCount} files ({Gb(done)} of {Gb(disc.GameBytes)})";
                }, Ct);
            if (code != 0 || !File.Exists(Path.Combine(DiscStaging, "default.xbe")))
                throw new UserFacingException(
                    "The game files couldn't be copied from the disc image.",
                    "Check that the drive has enough free space and that the disc image isn't damaged, then try again.");
            Log($"Extracted {files} files, {Gb(done)}.");

            Ct.ThrowIfCancellationRequested();
            Detail = "Moving the game files into place";
            MergeMove(DiscStaging, GameDir);
            Directory.Delete(DiscStaging, true);
            SetFraction(1);
        }

        /// <summary>Moves every file under <paramref name="from"/> into <paramref name="to"/>, replacing same-named files and keeping the rest.</summary>
        static void MergeMove(string from, string to)
        {
            Directory.CreateDirectory(to);
            foreach (var f in Directory.GetFiles(from))
            {
                var target = Path.Combine(to, Path.GetFileName(f));
                if (File.Exists(target))
                {
                    File.SetAttributes(target, FileAttributes.Normal);
                    File.Delete(target);
                }
                File.Move(f, target);
            }
            foreach (var d in Directory.GetDirectories(from))
                MergeMove(d, Path.Combine(to, Path.GetFileName(d)));
        }

        void StagePrepare()
        {
            Begin(2, "Unpacking the recompiler");
            if (Directory.Exists(Work))
                RemoveWork();
            Payload.ExtractAll(Src, (d, t) => SetFraction(0.3 * d / t), Ct);
            Log("Sources: " + string.Join(", ", Payload.Manifest.Select(kv => kv.Key + "=" + kv.Value)));

            // The recompiler and the menu mod read game\ beside their sources;
            // a junction points that at the installed copy (removed in CleanUp).
            int code = ProcessRunner.Run(Path.Combine(Environment.SystemDirectory, "cmd.exe"),
                $"/c mklink /J {ProcessRunner.Quote(GameLink)} {ProcessRunner.Quote(GameDir)}", null, Log, Ct);
            if (code != 0 || !File.Exists(Path.Combine(GameLink, "default.xbe")))
                throw new UserFacingException("The installer couldn't set up its working folder.",
                    "Try a different install folder, for example one in your user folder.");
            SetFraction(0.35);

            Detail = "Setting up a private Python environment";
            code = ProcessRunner.Run(_tools.PythonExe, $"-m venv {ProcessRunner.Quote(Path.Combine(Work, "venv"))}",
                                     Work, Log, Ct, PythonEnv());
            if (code != 0 || !File.Exists(VenvPython))
                throw new UserFacingException("Python couldn't set up the recompiler's environment.",
                    "Reinstalling Python (64-bit, 3.10 or newer) from python.org usually fixes this.");
            SetFraction(0.5);

            Detail = "Downloading the recompiler's Python packages";
            code = Pip("\"capstone>=5.0,<6\"");
            if (code != 0)
                throw new UserFacingException("The recompiler's Python packages couldn't be downloaded.",
                    "Check your internet connection, then run the installer again.");
            SetFraction(0.8);

            // The menu mod and the look's sharp fonts (tools\mods\font_pack.py)
            // both need them.
            if ((_o.MenuMod && _tools.JavaExe != null) || _o.Look)
            {
                Detail = "Downloading the menu tools' Python packages";
                _menuPackages = Pip("numpy pillow") == 0;
            }
            SetFraction(1);
        }

        int Pip(string packages) =>
            ProcessRunner.Run(VenvPython, "-m pip install --disable-pip-version-check --no-input --progress-bar off " + packages,
                              Work, Log, Ct, PythonEnv());

        void StageRecompile()
        {
            Begin(3, "Reading the game's program file");
            // regen.ps1's step banners, where each starts within this stage,
            // and what the player is told meanwhile.
            var steps = new (string Banner, double At, string Text)[]
            {
                // Shares measured on a 16-core PC: disassembly ~30%, C output ~65%.
                ("=== Step 2:",   0.00, "Reading the game's program file"),
                ("=== Step 3:",   0.01, "Finding every function in the game's code"),
                ("=== Step 4:",   0.31, "Recognising Microsoft's library code"),
                ("=== Step 4.5:", 0.33, "Working out how the functions call each other"),
                ("=== Step 4.6:", 0.34, "Naming known functions"),
                ("=== Step 5:",   0.35, "Writing the game's code as C (about 15,000 functions)"),
            };
            int current = 0;
            double frac = 0;
            var regen = Path.Combine(Amped2, @"tools\regen.ps1");
            int code = ProcessRunner.Run(PowerShellExe,
                $"-NoProfile -ExecutionPolicy Bypass -File {ProcessRunner.Quote(regen)} -Python {ProcessRunner.Quote(VenvPython)}",
                Amped2, line =>
                {
                    Log(line);
                    for (int i = 0; i < steps.Length; i++)
                        if (line.StartsWith(steps[i].Banner))
                        {
                            current = i;
                            frac = steps[i].At;
                            Detail = steps[i].Text;
                        }
                    // Creep towards the next step so the bar keeps moving.
                    double next = current + 1 < steps.Length ? steps[current + 1].At : 1.0;
                    frac += (next - 0.005 - frac) * 0.003;
                    SetFraction(frac);
                }, Ct, PythonEnv());
            var gen = Path.Combine(Amped2, @"src\recomp\gen");
            if (code != 0 || !Directory.Exists(gen) || Directory.GetFiles(gen, "recomp_*.c").Length == 0)
                throw new UserFacingException("The game's code couldn't be translated.",
                    "This shouldn't happen with a good disc image. Please report it on GitHub with the install log so it can be looked at.");
        }

        void StageBuild()
        {
            Begin(4, "Setting up the build");
            var gen = Path.Combine(Amped2, @"src\recomp\gen");
            int total = Directory.GetFiles(gen, "*.c").Length
                        + Directory.GetFiles(Path.Combine(Src, @"xboxrecomp\src"), "*.c", SearchOption.AllDirectories).Length
                        + 3;
            var env = new Dictionary<string, string>
            {
                ["VSLANG"] = "1033",                    // English compiler messages in the log
                ["MSBUILDDISABLENODEREUSE"] = "1",      // no idle MSBuild nodes holding the work folder
            };

            // The portable compiler (RecompLauncher, Toolchain.InstallPortable)
            // has no Visual Studio around it: Ninja runs cl.exe with its
            // PATH, INCLUDE and LIB, one compiler per job.
            string configure = _tools.Portable
                ? $"-S {ProcessRunner.Quote(Amped2)} -B {ProcessRunner.Quote(BuildDir)} -G Ninja " +
                  // Its compiler checks link as Release too: only the release
                  // C runtime is fetched (no MSVCRTD.lib).
                  $"-DCMAKE_MAKE_PROGRAM={ProcessRunner.Quote(_tools.NinjaExe)} -DCMAKE_BUILD_TYPE=Release " +
                  "-DCMAKE_TRY_COMPILE_CONFIGURATION=Release " +
                  "-DCMAKE_C_COMPILER=cl.exe -DCMAKE_CXX_COMPILER=cl.exe -DAMPED2_MP_JOBS=1"
                : $"-S {ProcessRunner.Quote(Amped2)} -B {ProcessRunner.Quote(BuildDir)} -G {ProcessRunner.Quote(_tools.CMakeGenerator)} -A x64 " +
                  $"-DCMAKE_GENERATOR_INSTANCE={ProcessRunner.Quote(_tools.VsPath)} -DAMPED2_MP_JOBS={CompileJobs()}";
            if (_tools.Portable)
                foreach (var kv in _tools.BuildEnv)
                    env[kv.Key] = kv.Value;
            int code = ProcessRunner.Run(_tools.CMakeExe, configure, Amped2, Log, Ct, env);
            if (code != 0)
                throw new UserFacingException("The build couldn't be set up.",
                    "Microsoft's C++ build tools may be incomplete. Open the Visual Studio Installer, check that " +
                    "\"Desktop development with C++\" is installed, then run this installer again.");
            SetFraction(0.02);

            var compiled = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var errors = new List<string>();
            // MSBuild names each source file on its own line; Ninja says
            // "[n/N] Building C object .../recomp_0012.c.obj".
            var source = _tools.Portable
                ? new Regex(@"^\[\d+/\d+\] Building C object .*[\\/]([\w\-.]+\.c)\.obj")
                : new Regex(@"^\s{1,4}([\w\-.]+\.c)\s*$");
            var error = new Regex(@"\b(fatal error|error) [A-Z]+\d+");
            Detail = $"Compiled 0 of {total} code files";
            code = ProcessRunner.Run(_tools.CMakeExe,
                $"--build {ProcessRunner.Quote(BuildDir)} --config Release --parallel" +
                // Only the game: the toolkit's test programs compile sources
                // from other folders, which Ninja names after their full
                // path, past Windows' 260 characters in a deep game folder.
                (_tools.Portable ? $" {CompileJobs()} --target RE-Amped2" : ""), Amped2, line =>
                {
                    Log(line);
                    var m = source.Match(line);
                    if (m.Success && compiled.Add(m.Groups[1].Value))
                    {
                        int n = Math.Min(compiled.Count, total);
                        SetFraction(0.02 + 0.93 * n / total);
                        Detail = n >= total - 2
                            ? "Putting the pieces together"
                            : $"Compiled {n} of {total} code files";
                    }
                    if (error.IsMatch(line) && errors.Count < 10)
                        errors.Add(line.Trim());
                }, Ct, env);
            var exe = Path.Combine(OutDir, ExeName);
            if (code != 0 || !File.Exists(exe))
            {
                if (errors.Count > 0)
                    Log("First errors:\n  " + string.Join("\n  ", errors));
                throw new UserFacingException("The game couldn't be compiled.",
                    "The install log has the details. Please report it on GitHub with the log so it can be fixed.");
            }
            SetFraction(1);
        }

        void StageMenuMod(InstallResult r)
        {
            if (!_o.MenuMod)
                return;
            Begin(5, "Editing the menus");
            if (_tools.JavaExe == null)
                return;   // MenuModNote already says why
            if (!_menuPackages)
            {
                r.MenuModNote = "The menu tools couldn't be downloaded, so the RE-Amped2 menus were left out.";
                return;
            }

            var env = PythonEnv();
            env["PATH"] = Path.GetDirectoryName(_tools.JavaExe) + ";" + Environment.GetEnvironmentVariable("PATH");
            double frac = 0;
            int code = ProcessRunner.Run(VenvPython, ProcessRunner.Quote(Path.Combine(Amped2, @"tools\mods\menus.py")),
                Amped2, line =>
                {
                    Log(line);
                    frac += (0.9 - frac) * 0.05;
                    SetFraction(frac);
                }, Ct, env);
            var built = Path.Combine(Amped2, @"mods\build\game");
            if (code != 0 || !Directory.Exists(built))
            {
                r.MenuModNote = "The RE-Amped2 menus couldn't be added (the install log has the details).";
                return;
            }

            var target = Path.Combine(Dest, @"mods\build\game");
            if (Directory.Exists(target))
                Directory.Delete(target, true);
            CopyDirectory(built, target);
            r.MenuModInstalled = true;
            BuildDevChallenges(r);
            BuildMountains(r);
            SetFraction(1);
        }

        /// <summary>
        /// The developer challenges (Career › DEVELOPER CHALLENGES): the project's
        /// recorded runs in content\dev-challenges, built on the player's own game
        /// files by tools\mods\dev_challenge.py into the pack mods\packs\dev-challenges
        /// (listed in mods\mods.json by InstallLook). They need the menu mod.
        /// </summary>
        void BuildDevChallenges(InstallResult r)
        {
            var pack = Path.Combine(Dest, @"mods\packs\dev-challenges");
            if (Directory.Exists(pack))
                Directory.Delete(pack, true);
            Detail = "Adding the developer challenges";
            var env = PythonEnv();
            env["PATH"] = Path.GetDirectoryName(_tools.JavaExe) + ";" + Environment.GetEnvironmentVariable("PATH");
            int code = ProcessRunner.Run(VenvPython,
                ProcessRunner.Quote(Path.Combine(Amped2, @"tools\mods\dev_challenge.py")) +
                " --content " + ProcessRunner.Quote(Path.Combine(Amped2, @"content\dev-challenges")) + " build",
                Amped2, Log, Ct, env);
            var built = Path.Combine(Amped2, @"mods\packs\dev-challenges");
            if (code != 0 || !Directory.Exists(Path.Combine(built, "loose")))
            {
                r.Warnings.Add("The developer challenges couldn't be added (the install log has the details).");
                return;
            }
            CopyDirectory(Path.Combine(built, "loose"), Path.Combine(pack, "loose"));
            if (Directory.Exists(Path.Combine(built, "textures")))
                CopyDirectory(Path.Combine(built, "textures"), Path.Combine(pack, "textures"));
            r.DevChallengesInstalled = true;
        }

        /// <summary>
        /// The players' mountains that ship with the release (content\mountains,
        /// placements only), built on the player's own levels by
        /// tools\mods\mountain.py into mods\packs\mountain-&lt;id&gt;. After the
        /// developer challenges, whose menus and strings they keep. The player
        /// picks one in the game, under RIDE! and CUSTOM CREATED RUNS; that
        /// list is made last, from every mountain in the install folder, so
        /// the player's own stay in it.
        /// </summary>
        void BuildMountains(InstallResult r)
        {
            var source = Path.Combine(Amped2, @"content\mountains");
            var files = Directory.Exists(source) ? Directory.GetFiles(source, "*.json") : new string[0];
            if (files.Length == 0)
                return;
            Detail = "Adding the players' mountains";
            var env = PythonEnv();
            env["PATH"] = Path.GetDirectoryName(_tools.JavaExe) + ";" + Environment.GetEnvironmentVariable("PATH");
            int code = ProcessRunner.Run(VenvPython,
                ProcessRunner.Quote(Path.Combine(Amped2, @"tools\mods\mountain.py")) + " build " +
                string.Join(" ", files.Select(ProcessRunner.Quote)), Amped2, Log, Ct, env);
            if (code != 0)
                r.Warnings.Add("Some of the players' mountains couldn't be added (the install log has the details).");
            var packs = Path.Combine(Amped2, @"mods\packs");
            if (!Directory.Exists(packs))
                return;
            foreach (var built in Directory.GetDirectories(packs, "mountain-*"))
            {
                var pack = Path.Combine(Dest, @"mods\packs", Path.GetFileName(built));
                if (Directory.Exists(pack))
                    Directory.Delete(pack, true);
                CopyDirectory(built, pack);
            }
            code = ProcessRunner.Run(VenvPython,
                ProcessRunner.Quote(Path.Combine(Amped2, @"tools\mods\mountain.py")) + " menu --project " +
                ProcessRunner.Quote(Dest), Amped2, Log, Ct, env);
            if (code != 0)
                r.Warnings.Add("The players' mountains couldn't be put in the menus (the install log has the details).");
        }

        /// <summary>
        /// The mountain editor, for the player to use: the page itself in
        /// mountain-editor\, "Mountain editor.html" beside the game that opens
        /// it, and "Add my mountains.cmd", which makes what is in my-mountains\
        /// (or dropped on it) ready to ride. That runs tools\mods\mountain.py
        /// with its few helpers, standard library only, with this Python and
        /// Java. The player's own are made again after an update.
        /// </summary>
        void InstallMountainEditor(InstallResult r)
        {
            Detail = "Adding the mountain editor";
            try
            {
                var page = Path.Combine(Dest, "mountain-editor");
                Directory.CreateDirectory(page);
                foreach (var name in new[] { "index.html", "editor.js", "ground.js", "groups.js", "mountain.js", "survey.js", "trees.js", "norway.py" })
                    File.Copy(Path.Combine(Amped2, @"tools\mountain-editor", name), Path.Combine(page, name), true);
                File.WriteAllText(Path.Combine(Dest, "Mountain editor.html"),
                    "<!DOCTYPE html>\r\n<meta charset=\"utf-8\">\r\n<title>RE-Amped2 mountain editor</title>\r\n" +
                    "<meta http-equiv=\"refresh\" content=\"0; url=mountain-editor/index.html\">\r\n" +
                    "<p><a href=\"mountain-editor/index.html\">Open the mountain editor</a></p>\r\n", new UTF8Encoding(false));
                foreach (var name in new[] { @"mods\mountain.py", @"mods\blank.py", @"mods\ground.py", @"mods\lamps.py", @"mods\trees.py", @"mods\dev_challenge.py",
                                             @"assets\lua50beta.py", @"assets\rui_actions.py", @"assets\string_table.py", @"bin\unluac.jar" })
                {
                    var to = Path.Combine(Dest, "tools", name);
                    Directory.CreateDirectory(Path.GetDirectoryName(to));
                    File.Copy(Path.Combine(Amped2, "tools", name), to, true);
                }
                var java = _tools.JavaExe == null ? "" : Path.GetDirectoryName(_tools.JavaExe);
                var add = Path.Combine(Dest, "Add my mountains.cmd");
                var text = new StringBuilder()
                    .AppendLine("@echo off")
                    .AppendLine("chcp 65001 >nul")
                    .AppendLine("rem RE-Amped2: makes the mountains in my-mountains (and files dropped on this) ready to ride.")
                    .AppendLine("title RE-Amped2: adding your mountains")
                    .AppendLine("cd /d \"%~dp0\"")
                    .AppendLine("%SystemRoot%\\System32\\tasklist.exe /fi \"imagename eq " + ExeName + "\" 2>nul | %SystemRoot%\\System32\\find.exe /i \"" + ExeName + "\" >nul")
                    .AppendLine("if not errorlevel 1 (echo RE-Amped2 is running. Close it first, then run this again.& goto end)")
                    .AppendLine($"set \"PY={_tools.PythonExe}\"")
                    .AppendLine($"set \"JAVA={java}\"")
                    .AppendLine("if exist \"%JAVA%\\java.exe\" set \"PATH=%JAVA%;%PATH%\"")
                    .AppendLine("if exist \"%PY%\" goto own")
                    .AppendLine("py -3 -I tools\\mods\\mountain.py mine %*")
                    .AppendLine("goto end")
                    .AppendLine(":own")
                    .AppendLine("\"%PY%\" -I tools\\mods\\mountain.py mine %*")
                    .AppendLine(":end")
                    .AppendLine("echo.")
                    .AppendLine("if not defined RE_AMPED2_NO_PAUSE pause");
                File.WriteAllText(add, text.ToString(), new UTF8Encoding(false));

                var own = Path.Combine(Dest, "my-mountains");
                Directory.CreateDirectory(own);
                if (r.MenuModInstalled && Directory.GetFiles(own, "*.json").Length > 0)
                {
                    var env = PythonEnv();
                    env["PATH"] = java + ";" + Environment.GetEnvironmentVariable("PATH");
                    int code = ProcessRunner.Run(_tools.PythonExe,
                        "-I " + ProcessRunner.Quote(Path.Combine(Dest, @"tools\mods\mountain.py")) + " mine", Dest, Log, Ct, env);
                    if (code != 0)
                        r.Warnings.Add("Some of your own mountains couldn't be added. Run \"Add my mountains.cmd\" in the install folder to see why.");
                }
            }
            catch (IOException e)
            {
                Log("Mountain editor: " + e);
                r.Warnings.Add("The mountain editor couldn't be added (the install log has the details).");
            }
        }

        /// <summary>
        /// The HD movies' tools (MovieTools) and the launcher that converts
        /// the movies after the install. A failure only skips the HD movies.
        /// Existing copies in mods\movie_pack are the player's and stay, ticked
        /// or not. When every movie already has one (a reinstall or an update
        /// after a finished conversion), there is nothing to do: no download,
        /// no conversion window. A movie without a copy, such as one added to
        /// game\Movies later, starts the conversion, which then does only the
        /// movies still missing (movie_pack.py skips finished ones).
        /// </summary>
        void StageMovieTools(InstallResult r)
        {
            if (!_o.HdMovies)
                return;
            Begin(6, "Checking for the HD movie tools");
            var pending = MovieTools.Pending(Dest, out int total);
            if (total > 0 && pending.Count == 0)
            {
                Log($"HD movies: all {total} movies already have HD copies in mods\\movie_pack; nothing to convert.");
                r.HdMoviesNote = "The HD movies were already made, so there was nothing to convert.";
                return;
            }
            if (total > 0)
                Log($"HD movies: {pending.Count} of {total} movies have no HD copy yet: {string.Join(", ", pending)}");
            if (!MovieTools.Tools.All(t => _o.ApprovedTools.Contains(t.Name)))
            {
                r.HdMoviesNote = "The HD movie tools weren't approved, so the game keeps its original movies.";
                return;
            }
            try
            {
                MovieTools.Fetch(Dest, Path.Combine(Work, "downloads"), s => Detail = s, Log, SetFraction, Ct);
                MovieTools.WriteLauncher(Dest, Path.Combine(Amped2, @"tools\mods\movie_pack.py"), _tools.PythonExe);
                r.HdMoviesReady = true;
            }
            catch (OperationCanceledException) { throw; }
            catch (Exception e)
            {
                Log("HD movie tools failed: " + e);
                r.HdMoviesNote = "The HD movie tools couldn't be downloaded (the install log has the details), " +
                                 "so the game keeps its original movies.";
            }
        }

        /// <summary>
        /// The Android app, when chosen: tools\android\build_android.ps1 builds
        /// it from the code just generated (with its own Java, Android SDK and
        /// NDK, downloaded into the install folder's android\ folder and kept
        /// for a rebuild), leaves RE-Amped2.apk in the install folder, and with
        /// a phone connected installs it and copies the game over. A failure
        /// only skips the Android app; the PC game is installed already.
        /// </summary>
        void StageAndroid(InstallResult r)
        {
            if (!_o.Android)
                return;
            Begin(8, "Getting the Android tools (about 3 GB)");
            if (!_o.ApprovedTools.Contains(AndroidTools.Name))
            {
                r.AndroidNote = "The Android tools weren't approved, so no Android app was built.";
                return;
            }
            var script = Path.Combine(Amped2, @"tools\android\build_android.ps1");
            var work = Path.Combine(Dest, "android");
            var args = $"-NoProfile -ExecutionPolicy Bypass -File {ProcessRunner.Quote(script)}" +
                       $" -Amped2 {ProcessRunner.Quote(Amped2)} -Toolkit {ProcessRunner.Quote(Path.Combine(Src, "xboxrecomp"))}" +
                       $" -Work {ProcessRunner.Quote(work)} -Out {ProcessRunner.Quote(Dest)} -AcceptAndroidLicenses";
            string hdNote = null;
            if (_o.AndroidToPhone)
            {
                args += $" -InstallOnPhone -Game {ProcessRunner.Quote(GameDir)} -Mods {ProcessRunner.Quote(Path.Combine(Dest, "mods"))}";
                // The HD movies convert after the install, in the background,
                // so on a first install they aren't there yet to copy.
                if (_o.AndroidHdMovies && Directory.Exists(Path.Combine(Dest, @"mods\movie_pack")))
                    args += " -HdMovies";
                else if (_o.AndroidHdMovies)
                    hdNote = "The HD movies weren't ready to copy to the phone (they convert after the install). When " +
                             "they're done, copy the install folder's mods\\movie_pack folder to " +
                             "Android/data/org.reamped2.app/files/mods on the phone.";
            }
            else
            {
                // No phone connected: one file with everything, for the app
                // to take on the phone.
                args += $" -Pack -Game {ProcessRunner.Quote(GameDir)} -Mods {ProcessRunner.Quote(Path.Combine(Dest, "mods"))}";
            }
            args += $" -Python {ProcessRunner.Quote(VenvPython)}";
            double frac = 0;
            string last = "";
            int code = ProcessRunner.Run(PowerShellExe, args, Amped2, line =>
            {
                Log(line);
                if (line.StartsWith("== "))
                {
                    Detail = line.Trim('=', ' ');
                    frac = line.Contains("RE-Amped2 for Android") ? 0.3 : line.Contains("APK") ? 0.9
                         : line.Contains("Phone") ? 0.95 : frac + 0.05;
                }
                if (line.Trim().Length > 0)
                    last = line.Trim();
                frac += (0.99 - frac) * 0.0005;
                SetFraction(frac);
            }, Ct);
            var apk = Path.Combine(Dest, "RE-Amped2.apk");
            if (File.Exists(apk))
            {
                r.AndroidApk = apk;
                r.AndroidOnPhone = code == 0 && _o.AndroidToPhone;
            }
            var pack = Path.Combine(Dest, "RE-Amped2-android-pack.zip");
            if (code == 0 && !_o.AndroidToPhone && File.Exists(pack))
                r.AndroidPack = pack;
            if (code == 0 && hdNote != null)
                r.AndroidNote = hdNote;
            if (code != 0)
                r.AndroidNote = File.Exists(apk)
                    ? "The Android app was built (RE-Amped2.apk in the install folder), but it couldn't be put on the phone: " + last
                    : "The Android app couldn't be built (the install log has the details): " + last;
        }

        void StartMovies(InstallResult r)
        {
            if (!r.HdMoviesReady)
                return;
            try
            {
                MovieTools.Start(Dest);
                r.HdMoviesStarted = true;
                Log("Started " + MovieTools.Launcher(Dest));
            }
            catch (Exception e)
            {
                Log("Couldn't start the HD movies: " + e);
                r.HdMoviesNote = "The HD movie conversion couldn't be started. Run \"Convert HD movies.cmd\" in the install folder to start it.";
            }
        }

        void StageFinish(InstallResult r)
        {
            Begin(7, "Copying the game into place");
            var exe = Path.Combine(Dest, ExeName);
            try
            {
                File.Copy(Path.Combine(OutDir, ExeName), exe, true);
            }
            catch (IOException e) when (IsLocked(e))
            {
                throw new UserFacingException("RE-Amped2 is still running.", "Close the game, then run the installer again.", e);
            }
            // The crash handler names guest functions from the .pdb, found by
            // the name the linker recorded.
            var pdbName = Path.ChangeExtension(ExeName, ".pdb");
            var pdb = Path.Combine(OutDir, pdbName);
            if (File.Exists(pdb))
                File.Copy(pdb, Path.Combine(Dest, pdbName), true);
            foreach (var old in LegacyFiles)
                TryDelete(Path.Combine(Dest, old));
            r.ExePath = exe;

            var icon = Path.Combine(Dest, "RE-Amped2.ico");
            using (var s = typeof(InstallJob).Assembly.GetManifestResourceStream("RE-Amped2.ico"))
            using (var f = File.Create(icon))
                s.CopyTo(f);

            TryDelete(Path.Combine(GameDir, "default_analysis.json"));   // written by the recompiler
            var licenses = Path.Combine(Dest, "licenses");
            Log($"Licence texts: {Payload.ExtractLicenses(licenses)} written to {licenses}");
            InstallMountainEditor(r);
            WriteReadme();
            WriteInstallInfo();
            SetFraction(0.6);

            if (_o.DesktopShortcut)
            {
                Detail = "Creating the desktop shortcut";
                try
                {
                    var desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                    Shortcut.Create(Path.Combine(desktop, "RE-Amped2.lnk"), exe, Dest, icon, "RE-Amped2");
                    TryDelete(Path.Combine(desktop, LegacyShortcut));   // pointed at the old exe
                    r.ShortcutCreated = true;
                }
                catch (Exception e)
                {
                    Log("Shortcut failed: " + e);
                    r.Warnings.Add("The desktop shortcut couldn't be created. Start the game with " + ExeName + " in the install folder.");
                }
            }
            SetFraction(1);
        }

        /// <summary>
        /// The RE-Amped2 look: branding\pack\textures (replacements made from the
        /// RE-Amped2 art only, keyed by the originals' hashes) as the mod pack
        /// mods\packs\re-amped2, listed in mods\mods.json. The loading screen's
        /// controller pictures are blanked only together with their labels, which
        /// the menu mod blanks (menu-mod-only.txt). Its sharp fonts are made from
        /// the player's own font atlases (tools\mods\font_pack.py) into
        /// mods\packs\fonts, listed after it. Unticked, an update removes both.
        /// </summary>
        void InstallLook(InstallResult r)
        {
            const string name = "re-amped2", fonts = "fonts", devchal = "dev-challenges";
            var packDir = Path.Combine(Dest, @"mods\packs", name);
            var fontDir = Path.Combine(Dest, @"mods\packs", fonts);
            var json = Path.Combine(Dest, @"mods\mods.json");
            var packs = new List<string>();
            if (File.Exists(json))
                foreach (Match m in Regex.Matches(File.ReadAllText(json), "\"([^\"]+)\""))
                    if (m.Groups[1].Value != "packs" && m.Groups[1].Value != name && m.Groups[1].Value != fonts
                        && m.Groups[1].Value != devchal)
                        packs.Add(m.Groups[1].Value);
            if (Directory.Exists(packDir))
                Directory.Delete(packDir, true);
            if (Directory.Exists(fontDir))
                Directory.Delete(fontDir, true);
            try
            {
                if (_o.Look)
                {
                    var src = Path.Combine(Amped2, @"branding\pack");
                    CopyDirectory(Path.Combine(src, "textures"), Path.Combine(packDir, "textures"));
                    var only = Path.Combine(src, "menu-mod-only.txt");
                    if (!r.MenuModInstalled && File.Exists(only))
                        foreach (var key in File.ReadAllLines(only).Where(k => k.Trim().Length > 0))
                            TryDelete(Path.Combine(packDir, "textures", key.Trim() + ".dds"));
                    if (BuildFonts(fontDir))
                        packs.Insert(0, fonts);
                    else
                        r.Warnings.Add("The sharp fonts couldn't be made (the install log has the details); " +
                                       "the game uses its original fonts.");
                }
                // Before fonts: its font atlases carry the check mark of a won challenge.
                if (r.DevChallengesInstalled)
                    packs.Insert(0, devchal);
                if (_o.Look)
                {
                    packs.Insert(0, name);
                    r.LookInstalled = true;
                }
                Directory.CreateDirectory(Path.GetDirectoryName(json));
                File.WriteAllText(json, "{ \"packs\": [" + string.Join(", ", packs.Select(n => "\"" + n + "\"")) + "] }\r\n");
            }
            catch (Exception e)
            {
                Log("RE-Amped2 look failed: " + e);
                r.Warnings.Add("The RE-Amped2 look couldn't be added; the game shows its original logo and splash.");
            }
        }

        /// <summary>
        /// The game's font atlases scaled up 4x without AI, from the player's own
        /// game folder (a few seconds, about 80 MB). Needs the venv's NumPy and Pillow.
        /// </summary>
        bool BuildFonts(string fontDir)
        {
            if (!_menuPackages || !File.Exists(VenvPython))
            {
                Log("Sharp fonts skipped: NumPy and Pillow weren't downloaded.");
                return false;
            }
            Detail = "Making the sharp fonts";
            int code = ProcessRunner.Run(VenvPython,
                ProcessRunner.Quote(Path.Combine(Amped2, @"tools\mods\font_pack.py")) +
                " --game " + ProcessRunner.Quote(GameDir) + " --out " + ProcessRunner.Quote(fontDir),
                Amped2, Log, Ct, PythonEnv());
            if (code == 0 && Directory.Exists(Path.Combine(fontDir, "textures")))
                return true;
            if (Directory.Exists(fontDir))
                Directory.Delete(fontDir, true);
            return false;
        }

        // ── Files ────────────────────────────────────────────────────

        void WriteReadme()
        {
            var text = new StringBuilder()
                .AppendLine("RE-AMPED2: Amped 2 for Windows (early access)")
                .AppendLine("=============================================")
                .AppendLine()
                .AppendLine("Start the game with RE-Amped2.exe (or the desktop shortcut).")
                .AppendLine()
                .AppendLine("Early access")
                .AppendLine("  This is a test build of a work in progress: expect bugs and rough edges.")
                .AppendLine("  Report problems on GitHub (link below). Say what you were doing, and")
                .AppendLine("  attach amped2.log from this folder; it is rewritten on every start, so")
                .AppendLine("  copy it before starting the game again.")
                .AppendLine()
                .AppendLine("Controls")
                .AppendLine("  An Xbox-style controller works out of the box.")
                .AppendLine("  Keyboard: arrow keys = d-pad, Z X A S = A B X Y, Enter = Start,")
                .AppendLine("  Backspace = Back, Q/E = white/black, 1/3 = triggers,")
                .AppendLine("  number pad = left stick, I J K L = right stick.")
                .AppendLine("  F11 or Alt+Enter switches between window and full screen.")
                .AppendLine("  F3 shows the frame rate.")
                .AppendLine()
                .AppendLine("Settings")
                .AppendLine("  Options and Mods > Game Options has WINDOW and RESOLUTION (with the RE-Amped2")
                .AppendLine("  menus), and Options and Mods > Mods turns the mod packs and textures on or off.")
                .AppendLine("  The RE-Amped2 look (logo, splash, loading screen) is the mod pack in")
                .AppendLine("  mods\\packs\\re-amped2, listed in mods\\mods.json.")
                .AppendLine()
                .AppendLine("Developer challenges")
                .AppendLine("  Career > Developer Challenges (with the RE-Amped2 menus) has races and photo")
                .AppendLine("  shoots against the developer's own runs. Every 3 wins give a stat point; wins")
                .AppendLine("  are kept in devchallenges.json in this folder.")
                .AppendLine("  amped2.ini in this folder holds every setting; it is created the first time")
                .AppendLine("  the game starts. Remove the ; in front of a line to use it.")
                .AppendLine()
                .AppendLine("Make your own mountain")
                .AppendLine("  \"Mountain editor.html\" opens the editor in your browser. Its Guide button")
                .AppendLine("  explains everything. Drag a mountain you saved onto \"Add my mountains.cmd\",")
                .AppendLine("  then ride it: Ride! > Custom created runs.")
                .AppendLine()
                .AppendLine("Your saves")
                .AppendLine("  Career progress is saved in game\\UDATA in this folder. Back it up before")
                .AppendLine("  deleting the folder. Running the installer again keeps it.")
                .AppendLine()
                .AppendLine("Report a problem")
                .AppendLine("  " + Links.Issues)
                .AppendLine()
                .AppendLine("New versions")
                .AppendLine("  " + Links.Releases)
                .AppendLine()
                .AppendLine("About")
                .AppendLine("  RE-Amped2 is an unofficial, free fan project. It is not affiliated with or")
                .AppendLine("  endorsed by Microsoft. Amped, Amped 2 and Xbox are trademarks of Microsoft.")
                .AppendLine("  Amped 2 (c) Microsoft Corporation. This folder holds the game built on this")
                .AppendLine("  PC from your own disc; none of it was downloaded.")
                .AppendLine("  RE-Amped2's art was created under Microsoft's \"Game Content Usage Rules\"")
                .AppendLine("  using assets from Amped 2, and it is not endorsed by or affiliated with")
                .AppendLine("  Microsoft: https://www.xbox.com/en-US/developers/rules")
                .AppendLine("  The licences of RE-Amped2 (MIT) and the software it is built with are in")
                .AppendLine("  the licenses folder.");
            File.WriteAllText(Path.Combine(Dest, "README.txt"), text.ToString(), Encoding.UTF8);
        }

        void WriteInstallInfo()
        {
            var lines = new List<string>
            {
                "installed=" + DateTime.Now.ToString("yyyy-MM-dd HH:mm"),
                "disc=" + _o.Disc.RegionName,
                "image=" + _o.Disc.IsoPath,
                "installer=" + typeof(InstallJob).Assembly.GetName().Version,
            };
            lines.AddRange(Payload.Manifest.Select(kv => kv.Key + "=" + kv.Value));
            File.WriteAllLines(Path.Combine(Dest, "install-info.txt"), lines);
        }

        /// <summary>
        /// Removes the working folder. The game\ junction inside it is
        /// unlinked first, on its own, so the delete can never reach the
        /// installed game files (or the saves in game\UDATA) through it.
        /// </summary>
        void RemoveWork()
        {
            if (Directory.Exists(GameLink))
            {
                var attrs = File.GetAttributes(GameLink);
                if ((attrs & FileAttributes.ReparsePoint) == 0)
                    throw new IOException("Unexpected real folder at " + GameLink);
                Directory.Delete(GameLink, false);     // removes the link, not its target
            }
            if (Directory.Exists(GameLink))
                throw new IOException("Could not unlink " + GameLink);
            // A just-killed compiler can hold its files for a moment.
            for (int attempt = 1; ; attempt++)
            {
                try
                {
                    Directory.Delete(Work, true);
                    return;
                }
                catch (IOException) when (attempt < 5) { Thread.Sleep(1000); }
                catch (UnauthorizedAccessException) when (attempt < 5)
                {
                    // Read-only files (the junction is gone, so this stays inside Work).
                    foreach (var f in Directory.EnumerateFiles(Work, "*", SearchOption.AllDirectories))
                        try { File.SetAttributes(f, FileAttributes.Normal); } catch (Exception) { }
                    Thread.Sleep(1000);
                }
            }
        }

        void CleanUp(InstallResult r)
        {
            // cl.exe's PDB server outlives the build, running from the portable
            // compiler's folder: it would hold the work folder and keep the
            // launcher's Uninstall from removing the tools.
            if (_tools != null && _tools.Portable)
                Toolchain.StopPortableProcesses(Log);
            try
            {
                if (Directory.Exists(DiscStaging))
                    Directory.Delete(DiscStaging, true);
                if (Directory.Exists(Work))
                {
                    Detail = "Removing temporary files";
                    RemoveWork();
                }
            }
            catch (Exception e)
            {
                Log("Could not remove the working folder " + Work + ": " + e.Message);
                r.Warnings.Add($"Some temporary files couldn't be removed. You can delete the folder {Work} yourself.");
            }
        }

        static void CopyDirectory(string from, string to)
        {
            Directory.CreateDirectory(to);
            foreach (var f in Directory.GetFiles(from))
                File.Copy(f, Path.Combine(to, Path.GetFileName(f)), true);
            foreach (var d in Directory.GetDirectories(from))
                CopyDirectory(d, Path.Combine(to, Path.GetFileName(d)));
        }

        static void TryDelete(string path)
        {
            try { if (File.Exists(path)) File.Delete(path); } catch (Exception) { }
        }

        // ── Logging and helpers ──────────────────────────────────────

        void OpenLog()
        {
            _logPath = Path.Combine(Dest, "install.log");
            try
            {
                _log = new StreamWriter(_logPath, false, Encoding.UTF8) { AutoFlush = true };
            }
            catch (Exception)
            {
                _logPath = Path.Combine(Path.GetTempPath(), "RE-Amped2-install.log");
                _log = new StreamWriter(_logPath, false, Encoding.UTF8) { AutoFlush = true };
            }
            Log($"RE-Amped2 installer {typeof(InstallJob).Assembly.GetName().Version}, {DateTime.Now:yyyy-MM-dd HH:mm:ss}");
            Log($"Windows {Environment.OSVersion.Version}, {Environment.ProcessorCount} cores, {TotalRamGb():0.#} GB RAM");
            Log($"Disc image: {_o.Disc.IsoPath} ({_o.Disc.Title}, {_o.Disc.RegionName})");
            Log($"Install to: {Dest}  shortcut={_o.DesktopShortcut} menus={_o.MenuMod} look={_o.Look} hd-movies={_o.HdMovies}");
        }

        void Log(string line)
        {
            LogQuiet(line);
            LogLines.Enqueue(line);
        }

        /// <summary>To the log file only (xdvdfs's per-file lines).</summary>
        void LogQuiet(string line)
        {
            lock (_lock)
                _log?.WriteLine($"[{DateTime.Now:HH:mm:ss}] {line}");
        }

        Dictionary<string, string> PythonEnv() => new Dictionary<string, string>
        {
            ["PYTHONUNBUFFERED"] = "1",
            ["PYTHONUTF8"] = "1",
            ["PYTHONIOENCODING"] = "utf-8",
            ["PIP_DISABLE_PIP_VERSION_CHECK"] = "1",
        };

        static string PowerShellExe => Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe");

        /// <summary>Parallel compiler jobs for the generated chunks: one per core, about 3 GB of RAM each, 2 to 8.</summary>
        /// <summary>
        /// Rough install time in minutes for this PC, rounded up to 5. Measured
        /// 2026-10-08 on 16 cores / 32 GB with every tool present: 6 minutes
        /// (disc and setup 0.5, translating 2.5, compiling 3 with 8 jobs). An
        /// average tester's PC is taken as 1.5x slower per job; compiling scales
        /// with the jobs CompileJobs allows. Tools to download add their time
        /// (Visual Studio Build Tools is the big one).
        /// </summary>
        public static int EstimateMinutes(IEnumerable<ToolStatus> missing)
        {
            const double slower = 1.5;
            double m = 0.5 + 2.5 * slower + 3.0 * 8.0 / CompileJobs() * slower;
            foreach (var t in missing)
                m += t.Name.StartsWith("Visual Studio") ? 15 : 3;
            return Math.Max(10, (int)Math.Ceiling(m / 5) * 5);
        }

        static int CompileJobs()
        {
            int byRam = (int)(TotalRamGb() / 3);
            return Math.Max(2, Math.Min(8, Math.Min(Environment.ProcessorCount, byRam)));
        }

        static void Explain(Exception e, InstallResult r)
        {
            int hr = Marshal.GetHRForException(e);
            if (e is IOException && (hr == unchecked((int)0x80070070) || hr == unchecked((int)0x80070027)))
            {
                r.Error = "The drive ran out of space.";
                r.Advice = "Free some space (the game needs about 6 GB while installing), then run the installer again.";
            }
            else if (e is UnauthorizedAccessException)
            {
                r.Error = "The installer isn't allowed to write to the install folder.";
                r.Advice = "Choose a folder you own, such as C:\\Games\\RE-Amped2 or one in your user folder.";
            }
            else
            {
                r.Error = "Something unexpected went wrong: " + e.Message;
                r.Advice = "The install log has the details. Please report it on GitHub with the log.";
            }
        }

        static bool IsLocked(IOException e)
        {
            int hr = Marshal.GetHRForException(e);
            return hr == unchecked((int)0x80070020) || hr == unchecked((int)0x80070021);
        }

        static string Norm(string path) => path.Replace('/', '\\').TrimEnd('\\');

        public static string Gb(long bytes) => (bytes / 1073741824.0).ToString("0.0") + " GB";

        public static double TotalRamGb()
        {
            var m = new MEMORYSTATUSEX { dwLength = (uint)Marshal.SizeOf(typeof(MEMORYSTATUSEX)) };
            return GlobalMemoryStatusEx(ref m) ? m.ullTotalPhys / 1073741824.0 : 8;
        }

        const uint ES_CONTINUOUS = 0x80000000, ES_SYSTEM_REQUIRED = 0x00000001;

        [DllImport("kernel32.dll")]
        static extern uint SetThreadExecutionState(uint flags);

        [StructLayout(LayoutKind.Sequential)]
        struct MEMORYSTATUSEX
        {
            public uint dwLength, dwMemoryLoad;
            public ulong ullTotalPhys, ullAvailPhys, ullTotalPageFile, ullAvailPageFile,
                         ullTotalVirtual, ullAvailVirtual, ullAvailExtendedVirtual;
        }

        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool GlobalMemoryStatusEx(ref MEMORYSTATUSEX m);
    }
}
