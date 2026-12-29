using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;

namespace Amped2Installer
{
    /// <summary>
    /// The installer without its window, for launchers:
    ///
    ///   RE-Amped2-Prepare.exe --prepare [--game=&lt;disc image&gt;] --dir &lt;folder&gt;
    ///                       [--menus] [--look] [--accept-tools]
    ///
    /// It runs the same InstallJob the wizard runs, into the given folder
    /// (usually the folder this .exe was unpacked to). RecompLauncher runs it
    /// as the "prepare" step of installer\recomplauncher.json, on its setup
    /// screen. Its stdout carries only progress lines, as RecompLauncher reads
    /// them: "progress 0.42 Compiling the game". Messages go to stderr; the
    /// full log is install.log in the folder.
    ///
    /// Build tools (MSVC Build Tools, Python, Java for the menus) are
    /// installed only with --accept-tools, which the launcher passes when the
    /// player ticks the box naming them and their licences. Without it, a
    /// missing tool ends the step with ExitTools and says which.
    /// </summary>
    static class Headless
    {
        public const int ExitOk = 0;
        public const int ExitUsage = 1;       // bad arguments, or the wizard is open
        public const int ExitDisc = 2;        // not the retail Amped 2 (USA or Europe)
        public const int ExitTools = 3;       // build tools missing and not allowed, or not installable
        public const int ExitBuild = 4;       // the build failed (install.log has why)
        public const int ExitCancelled = 5;
        public const int ExitFolder = 6;      // a folder the game can't live in

        public static bool Wanted(string[] args) =>
            args.Any(a => string.Equals(a, "--prepare", StringComparison.OrdinalIgnoreCase));

        [DllImport("kernel32.dll")]
        static extern bool AttachConsole(int pid);

        static TextWriter _out = Console.Out, _err = Console.Error;

        static void Progress(double f, string text)
        {
            f = Math.Max(0, Math.Min(1, f));
            _out.WriteLine("progress " + f.ToString("0.000", CultureInfo.InvariantCulture) + " " + text);
            _out.Flush();
        }

        static void Say(string text)
        {
            _err.WriteLine(text);
            _err.Flush();
        }

        public static int Run(string[] args)
        {
            // A GUI .exe has no console. Started from a command prompt, print
            // there; started by a launcher, stdout is already its pipe.
            if (Console.IsOutputRedirected == false && AttachConsole(-1))
            {
                _out = new StreamWriter(Console.OpenStandardOutput()) { AutoFlush = true };
                _err = new StreamWriter(Console.OpenStandardError()) { AutoFlush = true };
            }

            string game = null, dir = null;
            bool menus = false, look = false, acceptTools = false;
            bool movies = false, android = false, acceptAndroid = false;
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i].ToLowerInvariant();
                if (a == "--prepare") continue;
                // --game=<copy> as one argument, as RecompLauncher passes it
                // (keeps_copy: without the copy it leaves the whole argument out).
                else if (a.StartsWith("--game=")) game = args[i].Substring("--game=".Length);
                else if (a == "--game" && i + 1 < args.Length) game = args[++i];
                else if (a == "--dir" && i + 1 < args.Length) dir = args[++i];
                else if (a.StartsWith("--dir=")) dir = args[i].Substring("--dir=".Length);
                else if (a == "--menus") menus = true;
                else if (a == "--look") look = true;
                else if (a == "--accept-tools") acceptTools = true;
                else if (a == "--hd-movies") movies = true;
                else if (a == "--android") android = true;
                else if (a == "--accept-android-licenses") acceptAndroid = true;
                else
                {
                    Say("Unknown argument: " + args[i]);
                    return Usage();
                }
            }
            if (dir == null)
                return Usage();

            string why = CheckFolder(ref dir);
            if (why != null)
            {
                Say(why);
                return ExitFolder;
            }
            if (!Payload.Available)
            {
                Say("This installer is incomplete: its built-in files are missing. Download it again.");
                return ExitUsage;
            }

            using (var single = new Mutex(true, @"Local\Amped2Installer", out bool first))
            {
                if (!first)
                {
                    Say("The RE-Amped2 installer is already running. Close it and try again.");
                    return ExitUsage;
                }
                try
                {
                    return Install(game, dir, menus, look, acceptTools, movies, android, acceptAndroid);
                }
                finally
                {
                    Payload.CleanScratch();
                }
            }
        }

        static int Usage()
        {
            Say("Usage: RE-Amped2-Prepare.exe --prepare [--game=<disc image>] --dir <folder> [--menus] [--look] [--accept-tools]" +
                " [--hd-movies] [--android --accept-android-licenses]");
            Say("Without --game, the game files already in <folder>\\game are used (a rebuild after an update).");
            return ExitUsage;
        }

        /// <summary>
        /// RecompLauncher's "wrong-input" line: the player's copy isn't the
        /// game, so the launcher asks for it again, with this reason.
        /// </summary>
        static void WrongInput(string reason)
        {
            _out.WriteLine("wrong-input game " + reason.Replace('\r', ' ').Replace('\n', ' '));
            _out.Flush();
        }

        /// <summary>
        /// The build marker in the launcher's data folder ({data}, recompdata
        /// in the game's folder, or RECOMPLAUNCHER_DATA). It names the sources
        /// and options of the finished build; a setup run that finds the same
        /// says "Already built" and stops, as RecompLauncher asks when a
        /// release is installed again. Removed before a build starts, written
        /// only once it has finished.
        /// </summary>
        static string MarkerPath(string dir)
        {
            var data = Environment.GetEnvironmentVariable("RECOMPLAUNCHER_DATA");
            if (string.IsNullOrEmpty(data))
                data = Path.Combine(dir, "recompdata");
            return Path.Combine(data, "re-amped2-build.txt");
        }

        static string BuildStamp(bool menus, bool look, bool movies, bool android)
        {
            var m = Payload.Manifest;
            m.TryGetValue("amped2", out string a);
            m.TryGetValue("xboxrecomp", out string x);
            m.TryGetValue("packed", out string when);
            return $"amped2={a}\nxboxrecomp={x}\npacked={when}\nmenus={(menus ? 1 : 0)}\nlook={(look ? 1 : 0)}\n" +
                   (movies ? "movies=1\n" : "") + (android ? "android=1\n" : "");
        }

        /// <summary>The wizard's folder rules: a full path, not a drive's top, not Program Files or Windows.</summary>
        static string CheckFolder(ref string dir)
        {
            try
            {
                if (!Path.IsPathRooted(dir)) throw new ArgumentException();
                dir = Path.GetFullPath(dir).TrimEnd('\\');
            }
            catch (Exception)
            {
                return "The folder must be a full path, such as C:\\Games\\RE-Amped2.";
            }
            if (dir.Length <= 3)
                return "Choose a folder, not the top of a drive.";
            foreach (var special in new[] { Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86,
                                            Environment.SpecialFolder.Windows })
            {
                var sp = Environment.GetFolderPath(special);
                if (sp.Length > 0 && dir.StartsWith(sp, StringComparison.OrdinalIgnoreCase))
                    return "The game keeps its saves and settings in its own folder, which Windows doesn't allow inside " + sp + ".";
            }
            return null;
        }

        static int Install(string game, string dir, bool menus, bool look, bool acceptTools,
                           bool movies, bool android, bool acceptAndroid)
        {
            // The Android SDK's licence is the player's to accept: the
            // launcher's licence tick passes --accept-android-licenses with
            // --android, never one without the other.
            if (android && !acceptAndroid)
            {
                Say("Building the Android app needs the Android SDK licence accepted (--accept-android-licenses).");
                return ExitUsage;
            }
            string marker = MarkerPath(dir), stamp = BuildStamp(menus, look, movies, android);
            try
            {
                if (File.Exists(Path.Combine(dir, "RE-Amped2.exe")) && File.Exists(marker) &&
                    File.ReadAllText(marker) == stamp)
                {
                    Progress(1, "Already built");
                    return ExitOk;
                }
            }
            catch (Exception) { }

            Progress(0, game != null ? "Checking the disc image" : "Checking the game files in the folder");
            DiscInfo disc;
            bool fromFolder = game == null;
            try
            {
                disc = fromFolder ? DiscImage.FromGameFolder(Path.Combine(dir, "game")) : DiscImage.Inspect(game);
            }
            catch (UserFacingException e)
            {
                string msg = e.Message + (string.IsNullOrEmpty(e.Advice) ? "" : " " + e.Advice);
                Say(msg);
                WrongInput(e.Message);
                return ExitDisc;
            }
            catch (Exception e)
            {
                Say("The disc image couldn't be read: " + e.Message);
                WrongInput("The disc image couldn't be read.");
                return ExitDisc;
            }
            try
            {
                if (File.Exists(marker))
                    File.Delete(marker);
            }
            catch (Exception) { }

            // The same consent as the wizard's dialog, given up front by the
            // launcher's licence tick.
            // From RecompLauncher, missing tools are fetched portable into its
            // data folder ({install}\recompdata\tools), never installed: no
            // administrator rights, nothing on drive C:, and the launcher's
            // Uninstall takes them with the game. A rebuild after an update
            // finds them there.
            if (Environment.GetEnvironmentVariable("RECOMPLAUNCHER") == "1")
                Toolchain.PortableRoot = Path.Combine(Path.GetDirectoryName(marker), "tools");
            Progress(0.005, "Looking for the build tools");
            var tools = Toolchain.Detect(menus);
            var missing = tools.Describe(menus).Where(t => !t.Found).ToList();
            var manual = missing.Where(t => !t.CanInstall && t.Name != Toolchain.JavaTool).ToList();
            if (manual.Count > 0)
            {
                foreach (var t in manual)
                    Say($"{t.Name} is missing and can't be installed automatically on this PC: install it from {t.ManualUrl}, then set up again.");
                return ExitTools;
            }
            var installable = missing.Where(t => t.CanInstall).ToList();
            if (installable.Count > 0 && !acceptTools)
            {
                Say("These build tools are missing: " + string.Join(", ", installable.Select(t => t.Name)) +
                    ". Allow installing them (the build tools tick, --accept-tools) and set up again.");
                return ExitTools;
            }

            var approved = new HashSet<string>(installable.Select(t => t.Name));
            // The ticks are the consent the wizard's dialog asks for: the HD
            // movies' FFmpeg and Real-ESRGAN, and the Android build's Java,
            // SDK and NDK, all downloaded into the game's folder.
            if (movies)
                approved.UnionWith(MovieTools.Tools.Select(t => t.Name));
            if (android)
                approved.Add(AndroidTools.Name);
            var o = new InstallOptions
            {
                Disc = disc,
                InstallDir = dir,
                DesktopShortcut = false,       // the launcher is where it's started from
                MenuMod = menus,
                Look = look,
                // The movies convert after the build, in their own minimised
                // window (a few hours), so the setup doesn't wait for them.
                HdMovies = movies,
                Android = android,
                AndroidToPhone = false,        // no phone on USB from a launcher
                ApprovedTools = approved,
                GameFromFolder = fromFolder,
            };
            var job = new InstallJob(o);
            Console.CancelKeyPress += (s, e) => { e.Cancel = true; job.Cancel(); };

            var worker = new Thread(job.Run) { IsBackground = true, Name = "install" };
            worker.Start();
            string last = null;
            double shown = 0.01;   // past the checks above: the bar never goes back
            while (!worker.Join(500))
            {
                int stage = job.Stage;
                string title = stage >= 0 && stage < InstallJob.StageTitles.Length ? InstallJob.StageTitles[stage] : "Starting";
                string detail = job.Detail;
                string text = string.IsNullOrEmpty(detail) || detail == title ? title : title + ": " + detail;
                shown = Math.Max(shown, job.Percent / 100.0);
                string line = ((int)(shown * 1000)).ToString(CultureInfo.InvariantCulture) + text;
                if (line != last)
                {
                    Progress(shown, text);
                    last = line;
                }
            }

            var r = job.Result;
            if (r == null)
            {
                Say("The install stopped without a result; see install.log.");
                return ExitBuild;
            }
            if (r.Cancelled)
                return ExitCancelled;
            if (!r.Success)
            {
                Say((r.FailedStage != null ? r.FailedStage + ": " : "") + r.Error +
                    (string.IsNullOrEmpty(r.Advice) ? "" : " " + r.Advice));
                return r.FailedStage == InstallJob.StageTitles[0] ? ExitTools : ExitBuild;
            }
            foreach (var note in new[] { r.MenuModNote, r.HdMoviesNote, r.AndroidNote }.Concat(r.Warnings)
                                     .Where(n => !string.IsNullOrEmpty(n)))
                Say(note);
            if (r.HdMoviesStarted)
                Say("The HD movies are being made in a minimised window (a few hours). Play meanwhile; they show once it's done. " +
                    "\"Convert HD movies.cmd\" in the game's folder starts it again if it's closed.");
            if (r.AndroidApk != null)
                Say("The Android app: " + r.AndroidApk + ". Copy it to your phone and open it there to install it" +
                    " (or install RE-Amped2 with RecompLauncher on the phone).");
            if (r.AndroidPack != null)
                Say("The game for it: " + r.AndroidPack + ". Copy it to the phone too; the app asks for it when it opens. " +
                    "It has your copy of the game in it, so keep it to yourself.");
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(marker));
                File.WriteAllText(marker, stamp);
            }
            catch (Exception e)
            {
                Say("The build marker couldn't be written (" + e.Message + "); the next setup builds again.");
            }
            Progress(1, "Ready to play");
            return ExitOk;
        }
    }
}
