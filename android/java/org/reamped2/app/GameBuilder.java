package org.reamped2.app;

import android.content.Context;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.PrintWriter;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.zip.CRC32;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * The install from a disc image: copies the game's files off it, then builds
 * the game's library here with the compiler and the toolkit the app carries
 * (docs/android.md, "Building on the device").
 */
final class GameBuilder {
    interface Progress {
        void at(double part, String text);
        /** Something was left out; the game works without it. */
        void note(String text);
        boolean cancelled();
    }

    /** Room for the unpacked kit, the C code and the compiled files. */
    private static final long BUILD_ROOM = 1200L << 20;
    private static final String TAG = "RE-Amped2";

    private GameBuilder() { }

    private static void stopIf(Progress p) throws IOException {
        if (p.cancelled())
            throw new PackImporter.PackException("Stopped. What is done so far is kept.");
    }

    // ── The disc ──

    /** The disc's files -> Android/data/.../files/game. Files that are there
     *  from the same disc stay, so a copy that was cut off goes on. */
    static void copyDisc(Context c, FileChannel in, Progress progress) throws IOException {
        progress.at(0, "Reading the disc image");
        File game = new File(GameFiles.data(c), "game");
        try (DiscImage disc = new DiscImage(in)) {
            CRC32 crc = new CRC32();
            crc.update(disc.id);
            String id = Long.toHexString(crc.getValue()) + " " + disc.files.size() + " " + disc.bytes;
            File mark = GameFiles.discMark(c);
            boolean same = id.equals(text(mark));
            long need = 0;
            for (DiscImage.Entry e : disc.files)
                if (!same || new File(game, e.path).length() != e.size)
                    need += e.size;
            long free = GameFiles.data(c).getUsableSpace(), want = need + BUILD_ROOM;
            if (free < want)
                throw new PackImporter.PackException(String.format(java.util.Locale.ROOT,
                        "Not enough free space: the install needs %.1f GB, and there are %.1f GB.",
                        want / 1e9, free / 1e9));
            /* default.xbe goes last: with it in place the copy is whole. */
            File xbe = new File(game, "default.xbe");
            if (!same) {
                xbe.delete();
                write(mark, id);
            }
            long done = 0;
            ByteBuffer buf = ByteBuffer.allocateDirect(1 << 20);
            for (int pass = 0; pass < 2; pass++)
                for (DiscImage.Entry e : disc.files) {
                    if (e.path.equalsIgnoreCase("default.xbe") != (pass == 1) || isSave(e.path))
                        continue;
                    done = copy(disc, e, new File(game, e.path), same, buf, done, progress);
                }
        } catch (java.io.EOFException e) {
            throw new PackImporter.PackException("The disc image is not complete. Copy it to this device again.");
        }
    }

    private static boolean isSave(String path) {
        String p = path.toLowerCase(java.util.Locale.ROOT);
        return p.startsWith("udata/") || p.startsWith("tdata/") || p.startsWith("cache/");
    }

    private static long copy(DiscImage disc, DiscImage.Entry e, File out, boolean same, ByteBuffer buf,
                             long done, Progress progress) throws IOException {
        if (same && out.isFile() && out.length() == e.size)
            return done + e.size;
        File dir = out.getParentFile(), part = new File(out.getPath() + ".part");
        if (!dir.isDirectory() && !dir.mkdirs() && !dir.isDirectory())
            throw new IOException("cannot make the folder " + dir);
        try (FileOutputStream f = new FileOutputStream(part)) {
            FileChannel to = f.getChannel();
            for (long at = 0; at < e.size; ) {
                stopIf(progress);
                at += disc.read(e, at, buf);
                while (buf.hasRemaining())
                    to.write(buf);
                progress.at((double) (done + at) / disc.bytes, "Copying the game from the disc image");
            }
        } catch (IOException x) {
            part.delete();
            throw x;
        }
        if (!part.renameTo(out))
            throw new IOException("cannot write " + out);
        return done + e.size;
    }

    // ── The build ──

    private static File room(Context c) {
        return new File(c.getFilesDir(), "build");
    }

    /** The kit in the app -> the app's own storage. */
    private static File kit(Context c, String version, Progress progress) throws IOException {
        File kit = new File(room(c), "kit"), mark = new File(room(c), "kit.version");
        if (version.equals(text(mark)) && kit.isDirectory())
            return kit;
        progress.at(0, "Unpacking the build tools");
        delete(room(c));
        byte[] buf = new byte[256 * 1024];
        try (InputStream raw = c.getAssets().open(GameFiles.KIT);
             ZipInputStream zip = new ZipInputStream(new BufferedInputStream(raw, buf.length))) {
            ZipEntry e;
            String root = kit.getCanonicalPath() + File.separator;
            while ((e = zip.getNextEntry()) != null) {
                stopIf(progress);
                File out = new File(kit, e.getName());
                if (e.isDirectory() || !out.getCanonicalPath().startsWith(root))
                    continue;
                out.getParentFile().mkdirs();
                try (FileOutputStream f = new FileOutputStream(out)) {
                    int n;
                    while ((n = zip.read(buf)) > 0)
                        f.write(buf, 0, n);
                }
            }
        }
        write(mark, version);
        return kit;
    }

    static void build(Context c, final Progress progress) throws IOException {
        String version = GameFiles.kitVersion(c);
        if (version == null)
            throw new PackImporter.PackException("This app can't build the game itself. Choose a pack made on a PC.");
        if (c.getFilesDir().getUsableSpace() < BUILD_ROOM && !room(c).isDirectory())
            throw new PackImporter.PackException("Not enough free space: building the game needs "
                    + (BUILD_ROOM >> 20) + " MB.");
        File kit = kit(c, version, progress), work = new File(room(c), "work");
        File made = new File(work, "libmain.so");
        String libs = c.getApplicationInfo().nativeLibraryDir;
        work.mkdirs();
        ProcessBuilder b = new ProcessBuilder(libs + "/libpyrun.so", "-u", kit + "/build_game.py",
                "--kit", kit.getPath(), "--xbe", new File(GameFiles.data(c), "game/default.xbe").getPath(),
                "--work", work.getPath(), "--out", made.getPath(), "--llvm", libs + "/libllvm.so",
                "--mods", new File(GameFiles.data(c), "mods").getPath());
        Map<String, String> env = b.environment();
        env.put("PYTHONHOME", kit + "/python");
        env.put("PYTHONUTF8", "1");
        env.remove("LD_LIBRARY_PATH");          // each finds its own beside itself
        env.put("HOME", work.getPath());
        b.redirectErrorStream(true);

        final Process p = b.start();
        /* Reading blocks, so a stop is seen from the side. */
        Thread watch = new Thread(() -> {
            try {
                while (!p.waitFor(300, TimeUnit.MILLISECONDS))
                    if (progress.cancelled())
                        p.destroy();
            } catch (InterruptedException x) {
                p.destroy();
            }
        }, "build-watch");
        watch.start();
        int code;
        try (BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8));
             PrintWriter log = new PrintWriter(GameFiles.buildLog(c), "UTF-8")) {
            log.println(version);
            String line;
            while ((line = r.readLine()) != null) {
                if (line.startsWith("progress ")) {
                    String[] w = line.split(" ", 3);
                    progress.at(Double.parseDouble(w[1]), w[2]);
                    continue;
                }
                if (line.startsWith("note "))
                    progress.note(line.substring(5));
                log.println(line);
                log.flush();
                Log.i(TAG, line);
            }
            code = p.waitFor();
            log.println("exit " + code);
        } catch (InterruptedException x) {
            p.destroy();
            throw new IOException(x);
        } catch (IOException x) {
            stopIf(progress);           // stopping it cuts the reading off
            throw x;
        }
        stopIf(progress);
        if (code == 5)
            throw new PackImporter.PackException("The device ran out of memory while it built the game. Close other "
                    + "apps and try again: it goes on where it was.");
        if (code != 0 || !made.isFile())
            throw new PackImporter.PackException("The game could not be built (" + code + "). Please report it with "
                    + "the file " + GameFiles.buildLog(c) + ".");

        File lib = GameFiles.packLibrary(c), part = new File(lib.getPath() + ".part");
        lib.getParentFile().mkdirs();
        part.delete();
        if (!made.renameTo(part) || !part.setReadOnly() || !part.renameTo(lib))
            throw new IOException("cannot put the game's library in place");
        write(GameFiles.builtMark(c), version);
        delete(room(c));
    }

    // ── Small files ──

    static String text(File f) {
        try {
            return f.isFile() ? new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8).trim() : null;
        } catch (IOException x) {
            return null;
        }
    }

    private static void write(File f, String s) throws IOException {
        f.getParentFile().mkdirs();
        Files.write(f.toPath(), s.getBytes(StandardCharsets.UTF_8));
    }

    /** Only ever the app's own build folder. */
    private static void delete(File f) {
        File[] in = Files.isSymbolicLink(f.toPath()) ? null : f.listFiles();
        if (in != null)
            for (File x : in)
                delete(x);
        f.delete();
    }
}
