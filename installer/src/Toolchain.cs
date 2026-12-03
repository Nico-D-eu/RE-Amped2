using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using Microsoft.Win32;

namespace Amped2Installer
{
    /// <summary>One build tool as the location page lists it.</summary>
    sealed class ToolStatus
    {
        public string Name;          // "Python", ... (one of the Toolchain.*Tool names)
        public string Purpose;       // what the player is told it is for
        public string Publisher;     // who it comes from
        public string LicenseUrl;    // the publisher's licence terms, shown before installing
        public bool Found;
        public string FoundAs;       // e.g. "Python 3.13"
        public bool CanInstall;      // winget can fetch it
        public string InstallNote;   // e.g. "about 3 GB download, asks for administrator rights"
        public string ManualUrl;     // where to get it by hand
        public bool Optional;        // the menu improvements' Java
    }

    /// <summary>
    /// Finds the tools the build needs (Python 3.10+, the Visual Studio C++
    /// build tools with a Windows SDK, CMake, and Java for the menu mod) and
    /// installs missing ones with winget.
    /// </summary>
    sealed class Toolchain
    {
        public const string VsTool = "Visual Studio C++ Build Tools";
        public const string PythonTool = "Python";
        public const string CMakeTool = "CMake";
        public const string JavaTool = "Java";

        public string PythonExe, PythonVersion;
        public string VsPath, VsName;
        public int VsMajor;
        public bool WindowsSdk;
        public string CMakeExe, CMakeGenerator;
        public string JavaExe;
        public string WingetExe;

        /// <summary>
        /// Set up from RecompLauncher (Headless, RECOMPLAUNCHER=1): the tools
        /// folder in the launcher's data folder ({install}\recompdata\tools).
        /// Missing tools are then fetched into it, portable, instead of
        /// installed with winget: a game set up from the launcher must never
        /// ask for administrator rights, and the launcher's Uninstall removes
        /// the folder with the game. Null for the wizard.
        /// </summary>
        public static string PortableRoot;

        /// <summary>The compiler is the portable one: CMake's Ninja generator with <see cref="BuildEnv"/>.</summary>
        public bool Portable;
        public string NinjaExe;
        public Dictionary<string, string> BuildEnv;

        public bool BuildReady => PythonExe != null && CMakeExe != null && ((VsPath != null && WindowsSdk) || Portable);

        // python.org's NuGet package: a whole Python (venv and pip too), as a
        // zip, so nothing is installed. Change the version and hash together.
        const string PythonNupkgUrl = "https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg";
        const string PythonNupkgSha256 = "dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5";

        // ── Detection ────────────────────────────────────────────────

        public static Toolchain Detect(bool wantJava)
        {
            RefreshPath();
            var t = new Toolchain();
            // Tests: as on a PC with none of the tools installed.
            bool onlyPortable = PortableRoot != null &&
                                Environment.GetEnvironmentVariable("AMPED2_PORTABLE_TOOLS_ONLY") == "1";
            if (!onlyPortable)
            {
                t.FindPython();
                t.FindVisualStudio();
                t.FindCMake();
                if (wantJava)
                    t.FindJava();
                t.FindWinget();
            }
            if (PortableRoot != null)
                t.FindPortable(wantJava);
            return t;
        }

        /// <summary>Fills what the PC lacks from <see cref="PortableRoot"/>, where a previous setup put it.</summary>
        void FindPortable(bool wantJava)
        {
            var root = PortableRoot;
            if (PythonExe == null)
            {
                var py = Path.Combine(root, @"python\tools\python.exe");
                var v = File.Exists(py) ? PythonVersionOf(py) : null;
                if (v != null)
                {
                    PythonExe = py;
                    PythonVersion = v.ToString(2);
                }
            }
            if (VsPath == null || !WindowsSdk)
            {
                var msvc = Path.Combine(root, "msvc");
                var cmake = Path.Combine(root, @"cmake\bin\cmake.exe");
                var ninja = Path.Combine(root, "ninja.exe");
                var env = ReadBuildEnv(msvc, out string name);
                if (env != null && File.Exists(cmake) && File.Exists(ninja) && File.Exists(Path.Combine(root, ".msvc.done")))
                {
                    Portable = true;
                    BuildEnv = env;
                    VsName = name;
                    CMakeExe = cmake;
                    CMakeGenerator = "Ninja";
                    NinjaExe = ninja;
                }
            }
            if (wantJava && JavaExe == null)
            {
                var java = Path.Combine(root, @"java\bin\java.exe");
                if (File.Exists(java))
                    JavaExe = java;
            }
        }

        /// <summary>
        /// The portable compiler's environment, from msvc\env.txt that
        /// tools\portable_tools.py writes: PATH (put first), INCLUDE and LIB,
        /// relative to msvc\ and joined with ';'.
        /// </summary>
        static Dictionary<string, string> ReadBuildEnv(string msvc, out string name)
        {
            name = null;
            var file = Path.Combine(msvc, "env.txt");
            if (!File.Exists(file))
                return null;
            var env = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            string tools = null, sdk = null;
            foreach (var line in File.ReadAllLines(file))
            {
                int eq = line.IndexOf('=');
                if (eq <= 0) continue;
                string key = line.Substring(0, eq), val = line.Substring(eq + 1);
                if (key == "msvc") { tools = val; continue; }
                if (key == "sdk") { sdk = val; continue; }
                env[key] = string.Join(";", val.Split(';').Where(p => p.Length > 0)
                                               .Select(p => Path.Combine(msvc, p.Replace('/', '\\'))));
            }
            if (!env.ContainsKey("PATH") || !env.ContainsKey("INCLUDE") || !env.ContainsKey("LIB"))
                return null;
            env["PATH"] = env["PATH"] + ";" + Environment.GetEnvironmentVariable("PATH");
            name = $"MSVC {tools} with Windows SDK {sdk} (portable)";
            return env;
        }

        public List<ToolStatus> Describe(bool wantJava)
        {
            bool winget = WingetExe != null;
            // Under RecompLauncher every tool can be fetched, portable, into
            // the game's folder (InstallPortable), with no installer.
            bool portable = PortableRoot != null;
            var list = new List<ToolStatus>
            {
                new ToolStatus
                {
                    Name = VsTool,
                    Purpose = "Microsoft's free compiler, turns the translated code into the game",
                    Publisher = "Microsoft",
                    LicenseUrl = "https://visualstudio.microsoft.com/license-terms/",
                    Found = VsPath != null && WindowsSdk,
                    FoundAs = VsName,
                    CanInstall = portable || winget,
                    InstallNote = portable
                        ? "about 400 MB download into the game's folder (about 1 GB there), with CMake and Ninja; no administrator rights"
                        : "about 3 GB download, needs about 7 GB on drive C: and asks for administrator rights",
                    ManualUrl = "https://visualstudio.microsoft.com/visual-cpp-build-tools/",
                },
                new ToolStatus
                {
                    Name = PythonTool,
                    Purpose = "runs the recompiler that translates the game's code",
                    Publisher = "Python Software Foundation",
                    LicenseUrl = "https://docs.python.org/3/license.html",
                    Found = PythonExe != null,
                    FoundAs = PythonVersion != null ? "version " + PythonVersion : null,
                    CanInstall = portable || winget,
                    InstallNote = portable ? "about 15 MB download into the game's folder" : "about 30 MB download",
                    ManualUrl = "https://www.python.org/downloads/windows/",
                },
            };
            // CMake comes with the build tools; list it only when they are
            // there without it.
            if (VsPath != null && CMakeExe == null)
                list.Add(new ToolStatus
                {
                    Name = CMakeTool,
                    Purpose = "organises the build",
                    Publisher = "Kitware",
                    LicenseUrl = "https://cmake.org/licensing/",
                    Found = false,
                    CanInstall = portable || winget,
                    InstallNote = portable ? "about 45 MB download into the game's folder" : "about 40 MB download",
                    ManualUrl = "https://cmake.org/download/",
                });
            if (wantJava)
                list.Add(new ToolStatus
                {
                    Name = JavaTool,
                    Purpose = "needed only for the RE-Amped2 menus",
                    Publisher = portable ? "Eclipse Adoptium (Temurin)" : "Microsoft (Microsoft Build of OpenJDK)",
                    LicenseUrl = "https://openjdk.org/legal/gplv2+ce.html",
                    Found = JavaExe != null,
                    FoundAs = JavaExe != null ? "Java" : null,
                    CanInstall = portable || winget,
                    InstallNote = portable ? "about 50 MB download into the game's folder" : "about 180 MB download",
                    ManualUrl = "https://learn.microsoft.com/java/openjdk/download",
                    Optional = true,
                });
            return list;
        }

        void FindPython()
        {
            var candidates = new List<string>();

            // Registered installs (PEP 514), which a fresh install has even
            // before this process sees the new PATH.
            foreach (var hive in new[] { RegistryHive.CurrentUser, RegistryHive.LocalMachine })
                foreach (var view in new[] { RegistryView.Registry64, RegistryView.Registry32 })
                {
                    try
                    {
                        using (var root = RegistryKey.OpenBaseKey(hive, view))
                        using (var core = root.OpenSubKey(@"SOFTWARE\Python\PythonCore"))
                        {
                            if (core == null) continue;
                            foreach (var tag in core.GetSubKeyNames())
                                using (var ip = core.OpenSubKey(tag + @"\InstallPath"))
                                {
                                    var exe = ip?.GetValue("ExecutablePath") as string;
                                    var dir = ip?.GetValue(null) as string;
                                    if (exe == null && dir != null) exe = Path.Combine(dir, "python.exe");
                                    if (exe != null) candidates.Add(exe);
                                }
                        }
                    }
                    catch (Exception) { }
                }

            // The py launcher's list ("-V:3.13 *  C:\...\python.exe" or " -3.14-64  C:\...").
            var py = Which("py.exe");
            if (py != null)
            {
                var list = ProcessRunner.Capture(py, "-0p", out _, 15000) ?? "";
                foreach (Match m in Regex.Matches(list, @"(?m)^\s*-\S+\s+(?:\*\s+)?(\S.*?\.exe)\s*$"))
                    candidates.Add(m.Groups[1].Value);
            }
            var onPath = Which("python.exe");
            if (onPath != null && onPath.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) < 0)
                candidates.Add(onPath);

            Version best = null;
            foreach (var exe in candidates.Distinct(StringComparer.OrdinalIgnoreCase))
            {
                if (!File.Exists(exe)) continue;
                var v = PythonVersionOf(exe);
                if (v == null) continue;
                if (best == null || v > best)
                {
                    best = v;
                    PythonExe = exe;
                    PythonVersion = v.ToString(2);
                }
            }
        }

        /// <summary>The version of a usable Python: 64-bit, 3.10 or newer, with venv (the embeddable zips have none). Null otherwise.</summary>
        static Version PythonVersionOf(string exe)
        {
            var output = ProcessRunner.Capture(exe,
                "-c \"import sys, struct, venv; print('%d.%d' % sys.version_info[:2], struct.calcsize('P') * 8)\"",
                out int code, 20000);
            if (output == null || code != 0) return null;
            var m = Regex.Match(output, @"(\d+)\.(\d+) 64");
            if (!m.Success) return null;
            var v = new Version(int.Parse(m.Groups[1].Value), int.Parse(m.Groups[2].Value));
            return v < new Version(3, 10) ? null : v;
        }

        void FindVisualStudio()
        {
            var vswhere = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                                       @"Microsoft Visual Studio\Installer\vswhere.exe");
            if (File.Exists(vswhere))
            {
                var text = ProcessRunner.Capture(vswhere,
                    "-products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -sort -utf8 -format text",
                    out int code, 30000);
                if (text != null && code == 0)
                {
                    // "-sort" puts the newest first; take the first complete one.
                    foreach (var block in Regex.Split(text, @"(?m)^(?=instanceId: )"))
                    {
                        string Prop(string name) =>
                            Regex.Match(block, "(?m)^" + name + @": (.*?)\s*$") is var m && m.Success ? m.Groups[1].Value : null;
                        var path = Prop("installationPath");
                        var ver = Prop("installationVersion");
                        if (path == null || ver == null || Prop("isComplete") == "0" || !Directory.Exists(path))
                            continue;
                        VsPath = path;
                        VsName = Prop("displayName") ?? "Visual Studio";
                        int.TryParse(ver.Split('.')[0], out VsMajor);
                        break;
                    }
                }
            }

            foreach (var view in new[] { RegistryView.Registry64, RegistryView.Registry32 })
            {
                try
                {
                    using (var root = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view))
                    using (var k = root.OpenSubKey(@"SOFTWARE\Microsoft\Windows Kits\Installed Roots"))
                    {
                        var kits = k?.GetValue("KitsRoot10") as string;
                        if (kits != null && Directory.Exists(Path.Combine(kits, "Include")) &&
                            Directory.GetDirectories(Path.Combine(kits, "Include"))
                                     .Any(d => File.Exists(Path.Combine(d, @"um\windows.h"))))
                            WindowsSdk = true;
                    }
                }
                catch (Exception) { }
            }
        }

        void FindCMake()
        {
            var candidates = new List<string>();
            if (VsPath != null)
                candidates.Add(Path.Combine(VsPath, @"Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"));
            var onPath = Which("cmake.exe");
            if (onPath != null) candidates.Add(onPath);
            candidates.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"CMake\bin\cmake.exe"));

            foreach (var exe in candidates.Distinct(StringComparer.OrdinalIgnoreCase))
            {
                if (!File.Exists(exe)) continue;
                var help = ProcessRunner.Capture(exe, "--help", out int code, 20000);
                if (help == null || code != 0) continue;
                // It has to know this Visual Studio ("Visual Studio 17 2022").
                if (VsPath != null)
                {
                    var m = Regex.Match(help, @"Visual Studio " + VsMajor + @" \d{4}");
                    if (!m.Success) continue;
                    CMakeGenerator = m.Value;
                }
                CMakeExe = exe;
                return;
            }
        }

        void FindJava()
        {
            var candidates = new List<string>();
            var onPath = Which("java.exe");
            if (onPath != null) candidates.Add(onPath);
            var home = Environment.GetEnvironmentVariable("JAVA_HOME");
            if (!string.IsNullOrEmpty(home)) candidates.Add(Path.Combine(home, @"bin\java.exe"));
            foreach (var pf in new[] { Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                                       Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86) })
                foreach (var vendor in new[] { "Microsoft", "Java", "Eclipse Adoptium", "Zulu", "Amazon Corretto", "BellSoft" })
                {
                    var dir = Path.Combine(pf, vendor);
                    if (!Directory.Exists(dir)) continue;
                    try
                    {
                        foreach (var jdk in Directory.GetDirectories(dir).OrderByDescending(d => d))
                            candidates.Add(Path.Combine(jdk, @"bin\java.exe"));
                    }
                    catch (Exception) { }
                }

            foreach (var exe in candidates.Distinct(StringComparer.OrdinalIgnoreCase))
            {
                if (!File.Exists(exe)) continue;
                ProcessRunner.Capture(exe, "-version", out int code, 20000);
                if (code == 0) { JavaExe = exe; return; }
            }
        }

        void FindWinget()
        {
            var exe = Which("winget.exe")
                      ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                      @"Microsoft\WindowsApps\winget.exe");
            if (!File.Exists(exe)) return;
            ProcessRunner.Capture(exe, "--version", out int code, 30000);
            if (code == 0) WingetExe = exe;
        }

        // ── Installation ─────────────────────────────────────────────

        /// <summary>
        /// Installs what is missing with winget and returns a fresh detection.
        /// Only tools named in <paramref name="approved"/> are installed: the
        /// player agreed to those, with their licence terms, before the
        /// install started (ConsentDialog). Throws when a required tool is
        /// still missing; a missing Java is left for the caller, which skips
        /// the menu improvements.
        /// </summary>
        public static Toolchain InstallMissing(Toolchain t, bool wantJava, ICollection<string> approved,
                                               Action<string> status, Action<string> log, CancellationToken ct)
        {
            if (t.BuildReady && (!wantJava || t.JavaExe != null))
                return t;
            if (PortableRoot != null)
                return InstallPortable(t, wantJava, approved, status, log, ct);

            // A required tool the player didn't agree to install: stop and ask
            // them to go back, rather than install it anyway.
            void Require(string name)
            {
                if (approved.Contains(name)) return;
                log(name + " is missing and wasn't approved for installation.");
                throw new UserFacingException(
                    name + " is needed to build the game, but it isn't on this PC.",
                    "Go back and click Install again: the installer will ask whether to install it. " +
                    "You can also install it yourself, then run the installer again.");
            }

            if (t.WingetExe == null)
                throw new UserFacingException(
                    "Some of the free tools needed to build the game aren't installed, and Windows can't install them automatically on this PC.",
                    "Install them by hand (links on the previous page), then run this installer again.");

            if (t.VsPath == null || !t.WindowsSdk)
            {
                Require(VsTool);
                status("Installing Microsoft's C++ build tools (this can take 10-20 minutes; a Visual Studio window shows the progress)");
                Winget(t, "Microsoft.VisualStudio.2022.BuildTools",
                       "--override \"--wait --passive --norestart" +
                       " --add Microsoft.VisualStudio.Workload.VCTools" +
                       " --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64" +
                       " --add Microsoft.VisualStudio.Component.VC.CMake.Project" +
                       " --includeRecommended\"", log, ct);
            }
            if (t.PythonExe == null)
            {
                Require(PythonTool);
                status("Installing Python");
                Winget(t, "Python.Python.3.13", "--scope user", log, ct);
            }

            var again = Detect(wantJava);
            if (again.VsPath != null && again.CMakeExe == null)
            {
                Require(CMakeTool);
                status("Installing CMake");
                Winget(again, "Kitware.CMake", "", log, ct);
                again = Detect(wantJava);
            }
            if (wantJava && again.JavaExe == null && !approved.Contains(JavaTool))
                log("Java is missing and wasn't approved for installation; the RE-Amped2 menus are skipped.");
            else if (wantJava && again.JavaExe == null)
            {
                status("Installing Java (for the RE-Amped2 menus)");
                try
                {
                    Winget(again, "Microsoft.OpenJDK.21", "", log, ct);
                }
                catch (OperationCanceledException) { throw; }
                catch (Exception e) { log("Java install failed: " + e.Message); }
                again = Detect(wantJava);
            }

            if (again.VsPath == null || !again.WindowsSdk)
                throw new UserFacingException(
                    "Microsoft's C++ build tools couldn't be installed.",
                    "If Windows asked for administrator rights, allow it next time. You can also install " +
                    "\"Build Tools for Visual Studio\" with the \"Desktop development with C++\" option by hand, then run this installer again.");
            if (again.PythonExe == null)
                throw new UserFacingException("Python couldn't be installed.",
                    "Install Python 3.10 or newer (64-bit) from python.org, then run this installer again.");
            if (again.CMakeExe == null)
                throw new UserFacingException("CMake couldn't be installed.",
                    "Install CMake from cmake.org, then run this installer again.");
            return again;
        }

        /// <summary>
        /// RecompLauncher's way: what is missing goes into
        /// <see cref="PortableRoot"/>, downloaded and unpacked, never
        /// installed, so nothing asks for administrator rights. Python first
        /// (python.org's NuGet package), then tools\portable_tools.py from the
        /// payload fetches the compiler and Windows SDK (from Microsoft's
        /// Visual Studio manifest), CMake, Ninja and Java. Only approved
        /// tools: the player ticked the launcher's build-tools option.
        /// </summary>
        static Toolchain InstallPortable(Toolchain t, bool wantJava, ICollection<string> approved,
                                         Action<string> status, Action<string> log, CancellationToken ct)
        {
            void Require(string name)
            {
                if (approved.Contains(name)) return;
                log(name + " is missing and wasn't approved for installation.");
                throw new UserFacingException(name + " is needed to build the game, but it isn't on this PC.",
                    "Allow the free build tools on the game's page in RecompLauncher, then set up again.");
            }

            Directory.CreateDirectory(PortableRoot);
            log("Portable build tools in " + PortableRoot);
            if (t.PythonExe == null)
            {
                Require(PythonTool);
                status("Downloading Python into the game's folder");
                var nupkg = Path.Combine(PortableRoot, "python.nupkg");
                MovieTools.Download(new MovieTools.Tool { Name = "Python", Url = PythonNupkgUrl, Sha256 = PythonNupkgSha256 },
                                    nupkg, status, _ => { }, log, ct);
                var dir = Path.Combine(PortableRoot, "python");
                if (Directory.Exists(dir))
                    Directory.Delete(dir, true);
                using (var zip = System.IO.Compression.ZipFile.OpenRead(nupkg))
                    foreach (var e in zip.Entries)
                    {
                        // tools\ is the Python; the rest is NuGet's packaging.
                        if (!e.FullName.StartsWith("tools/") || e.FullName.EndsWith("/")) continue;
                        var path = Path.GetFullPath(Path.Combine(dir, e.FullName.Replace('/', '\\')));
                        if (!path.StartsWith(dir + "\\", StringComparison.OrdinalIgnoreCase)) continue;
                        Directory.CreateDirectory(Path.GetDirectoryName(path));
                        System.IO.Compression.ZipFileExtensions.ExtractToFile(e, path, true);
                    }
                File.Delete(nupkg);
                t = Detect(wantJava);
                if (t.PythonExe == null)
                    throw new UserFacingException("Python couldn't be set up in the game's folder.",
                        "The install log says why. Check the internet connection, then set up again.");
            }

            var parts = new List<string>();
            if (!t.BuildReady)
            {
                Require(VsTool);
                parts.AddRange(new[] { "msvc", "cmake", "ninja" });
            }
            if (wantJava && t.JavaExe == null)
            {
                if (approved.Contains(JavaTool)) parts.Add("java");
                else log("Java is missing and wasn't approved for installation; the RE-Amped2 menus are skipped.");
            }
            if (parts.Count > 0)
            {
                status("Downloading the build tools into the game's folder (about 500 MB)");
                var script = Path.Combine(PortableRoot, "portable_tools.py");
                Payload.ExtractFile("amped2/tools/portable_tools.py", script);
                var env = new Dictionary<string, string> { ["PYTHONUNBUFFERED"] = "1", ["PYTHONUTF8"] = "1" };
                int code = ProcessRunner.Run(t.PythonExe,
                    $"-I {ProcessRunner.Quote(script)} {ProcessRunner.Quote(PortableRoot)} --only {string.Join(",", parts)}",
                    PortableRoot, line =>
                    {
                        log(line);
                        if (line.StartsWith("progress "))
                            status("Downloading the build tools: " + line.Substring(9));
                    }, ct, env);
                log($"portable_tools.py exited with {code}");
            }

            var again = Detect(wantJava);
            if (!again.BuildReady)
                throw new UserFacingException("The build tools couldn't be downloaded into the game's folder.",
                    "The install log says why. Check the internet connection and that the game's drive has about 2 GB " +
                    "free for the tools, then set up again.");
            if (wantJava && again.JavaExe == null && approved.Contains(JavaTool))
                log("Java couldn't be set up; the RE-Amped2 menus are skipped.");
            return again;
        }

        /// <summary>Stops programs still running from <see cref="PortableRoot"/> (mspdbsrv.exe, which cl.exe leaves behind).</summary>
        public static void StopPortableProcesses(Action<string> log)
        {
            if (PortableRoot == null) return;
            var root = Path.GetFullPath(PortableRoot).TrimEnd('\\') + "\\";
            foreach (var p in System.Diagnostics.Process.GetProcessesByName("mspdbsrv"))
            {
                try
                {
                    if (!p.MainModule.FileName.StartsWith(root, StringComparison.OrdinalIgnoreCase)) continue;
                    p.Kill();
                    p.WaitForExit(5000);
                    log($"Stopped {p.ProcessName} ({p.Id}), left running by the compiler");
                }
                catch (Exception) { }   // another user's, or already gone
                finally { p.Dispose(); }
            }
        }

        static void Winget(Toolchain t, string id, string extra, Action<string> log, CancellationToken ct)
        {
            var args = $"install --id {id} --exact --source winget --silent " +
                       "--accept-package-agreements --accept-source-agreements " + extra;
            log("> winget " + args);
            int code = ProcessRunner.Run(t.WingetExe, args, null, line =>
            {
                // winget draws progress bars with carriage returns and block characters.
                var clean = Regex.Replace(line, @"[\u2580-\u259F\-\\|/]{3,}|\s{2,}", " ").Trim();
                if (clean.Length > 0) log(clean);
            }, ct);
            log($"winget exited with {code}");
            RefreshPath();
        }

        // ── Helpers ──────────────────────────────────────────────────

        /// <summary>Picks up PATH changes installers made since this process started.</summary>
        public static void RefreshPath()
        {
            var parts = new List<string>();
            foreach (var target in new[] { EnvironmentVariableTarget.Machine, EnvironmentVariableTarget.User,
                                           EnvironmentVariableTarget.Process })
            {
                var p = Environment.GetEnvironmentVariable("PATH", target);
                if (p != null) parts.AddRange(p.Split(';'));
            }
            Environment.SetEnvironmentVariable("PATH",
                string.Join(";", parts.Select(p => Environment.ExpandEnvironmentVariables(p.Trim()))
                                      .Where(p => p.Length > 0).Distinct(StringComparer.OrdinalIgnoreCase)));
        }

        public static string Which(string exe)
        {
            foreach (var dir in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
            {
                try
                {
                    if (dir.Length == 0) continue;
                    var p = Path.Combine(dir.Trim('"'), exe);
                    if (File.Exists(p)) return p;
                }
                catch (ArgumentException) { }
            }
            return null;
        }
    }
}
