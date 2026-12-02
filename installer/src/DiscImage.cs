using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

namespace Amped2Installer
{
    sealed class DiscInfo
    {
        public string IsoPath;
        public uint TitleId;
        public string Title;
        public uint Region;
        public uint EntryPoint;     // decoded with the retail key
        public long GameBytes;      // sum of the files on the disc
        public int FileCount;
        public Dictionary<string, long> FileSizes = new Dictionary<string, long>(StringComparer.OrdinalIgnoreCase);

        public bool IsAmped2 => TitleId == DiscImage.Amped2TitleId;
        public bool IsRetailBuild => EntryPoint == DiscImage.Amped2EntryPoint;

        public string RegionName
        {
            get
            {
                if (Region == 1) return "USA";
                if (Region == 4) return "Europe";
                if (Region == 2) return "Japan";
                if ((Region & 0x7) == 0x7) return "region free";
                return "region 0x" + Region.ToString("X");
            }
        }
    }

    /// <summary>Reads a disc image with xdvdfs and checks it is Amped 2.</summary>
    static class DiscImage
    {
        public const uint Amped2TitleId = 0x4D530041;   // "MS-065", both releases
        // The recompiled code is tied to the retail build, which the USA and
        // European/Australian discs share. Pre-release and dev-kit builds have
        // the same title ID but other code; their entry point tells them apart.
        public const uint Amped2EntryPoint = 0x00254899;
        const uint RetailEntryKey = 0xA8FC57AB;

        /// <summary>Throws with a player-facing message when the image is unusable.</summary>
        public static DiscInfo Inspect(string isoPath)
        {
            var info = new DiscInfo { IsoPath = isoPath };
            var xdvdfs = Payload.Xdvdfs;

            // Listing first: it fails fast on anything that is not an Xbox image.
            var tree = ProcessRunner.Capture(xdvdfs, "tree " + ProcessRunner.Quote(isoPath), out int code, 120000);
            if (tree == null || code != 0)
                throw new UserFacingException(
                    "This file can't be read as an Xbox disc image.",
                    "Make sure it is a full .iso or .xiso image of the game disc, not a zip or a single file from it.");

            var line = new Regex(@"^(/.+?) \((\d+) bytes\)\s*$");
            foreach (var raw in tree.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
            {
                var m = line.Match(raw);
                if (!m.Success || m.Groups[1].Value.EndsWith("/"))
                    continue;
                long size = long.Parse(m.Groups[2].Value);
                info.FileSizes[m.Groups[1].Value.TrimStart('/').Replace('/', '\\')] = size;
                info.GameBytes += size;
                info.FileCount++;
            }
            if (!info.FileSizes.ContainsKey("default.xbe"))
                throw new UserFacingException(
                    "This disc image has no game program (default.xbe) on it.",
                    "It may be a DVD video or a damaged image. Make a fresh image of your Amped 2 disc.");

            var xbe = Path.Combine(Payload.Scratch, "default.xbe");
            if (File.Exists(xbe))
                File.Delete(xbe);
            ProcessRunner.Capture(xdvdfs, $"copy-out {ProcessRunner.Quote(isoPath)} default.xbe {ProcessRunner.Quote(xbe)}", out code, 120000);
            if (code != 0 || !File.Exists(xbe))
                throw new UserFacingException("The game program on this disc image couldn't be read.",
                                              "The image may be damaged. Make a fresh image of your disc.");
            ParseXbe(File.ReadAllBytes(xbe), info);

            if (!info.IsAmped2)
                throw new UserFacingException(
                    string.IsNullOrWhiteSpace(info.Title)
                        ? "This is a disc image of a different game, not Amped 2."
                        : $"This is a disc image of “{info.Title}”, not Amped 2.",
                    "Choose an image of Amped 2 (USA or Europe).");
            if (!info.IsRetailBuild)
                throw new UserFacingException(
                    "This is a different build of Amped 2, such as a pre-release or dev-kit disc.",
                    "RE-Amped2 works only with the retail game. Choose an image of the USA or European disc.");
            return info;
        }

        /// <summary>Title ID, name and region from the XBE certificate.</summary>
        /// <summary>
        /// The game files already extracted into a folder (an earlier install's
        /// game\), checked as Inspect checks a disc image. RecompLauncher's
        /// keeps_copy runs the build again after an update without the
        /// player's copy; the game files in the folder stand in for it.
        /// </summary>
        public static DiscInfo FromGameFolder(string gameDir)
        {
            var xbe = Path.Combine(gameDir, "default.xbe");
            if (!File.Exists(xbe))
                throw new UserFacingException("There are no game files in " + gameDir + ".",
                                              "Give the setup your disc image of Amped 2.");
            var info = new DiscInfo { IsoPath = gameDir };
            var root = Path.GetFullPath(gameDir).TrimEnd('\\') + "\\";
            foreach (var f in Directory.EnumerateFiles(gameDir, "*", SearchOption.AllDirectories))
            {
                var rel = f.Substring(root.Length).Replace('\\', '/');
                // What the game wrote itself is not part of the disc.
                if (rel.StartsWith("UDATA/", StringComparison.OrdinalIgnoreCase) ||
                    rel.StartsWith("TDATA/", StringComparison.OrdinalIgnoreCase) ||
                    rel.StartsWith("CACHE/", StringComparison.OrdinalIgnoreCase))
                    continue;
                long size = new FileInfo(f).Length;
                info.FileSizes[rel] = size;
                info.GameBytes += size;
                info.FileCount++;
            }
            ParseXbe(File.ReadAllBytes(xbe), info);
            if (!info.IsAmped2 || !info.IsRetailBuild)
                throw new UserFacingException("The game files in " + gameDir + " aren't the retail Amped 2.",
                                              "Give the setup your disc image of Amped 2 (USA or Europe).");
            return info;
        }

        static void ParseXbe(byte[] x, DiscInfo info)
        {
            if (x.Length < 0x200 || Encoding.ASCII.GetString(x, 0, 4) != "XBEH")
                throw new UserFacingException("The game program on this disc image isn't valid.",
                                              "The image may be damaged. Make a fresh image of your disc.");
            info.EntryPoint = BitConverter.ToUInt32(x, 0x128) ^ RetailEntryKey;
            uint baseAddr = BitConverter.ToUInt32(x, 0x104);
            uint certAddr = BitConverter.ToUInt32(x, 0x118);
            long cert = (long)certAddr - baseAddr;
            if (cert < 0 || cert + 0xA4 > x.Length)
                throw new UserFacingException("The game program on this disc image isn't valid.",
                                              "The image may be damaged. Make a fresh image of your disc.");
            info.TitleId = BitConverter.ToUInt32(x, (int)cert + 0x08);
            info.Title = Encoding.Unicode.GetString(x, (int)cert + 0x0C, 80).TrimEnd('\0').Trim();
            info.Region = BitConverter.ToUInt32(x, (int)cert + 0xA0);
        }
    }

    /// <summary>An error with a short headline and advice a player can act on.</summary>
    sealed class UserFacingException : Exception
    {
        public string Advice { get; }

        public UserFacingException(string message, string advice, Exception inner = null)
            : base(message, inner)
        {
            Advice = advice;
        }
    }
}
