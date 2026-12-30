package org.reamped2.app;

import android.content.Context;
import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Unpacks the pack the player built on their PC from their own disc
 * (tools/android/make_pack.py): pack.json first, then game/, mods/ and the
 * game's library. Read as a stream, so it works straight from Android's file
 * picker without a second copy of a large file.
 *
 * Nothing here ever writes a save: game/UDATA, TDATA and CACHE are refused.
 * The library is put in place last, after every file arrived whole, so a
 * pack that breaks off leaves the version that was there.
 */
final class PackImporter {
    interface Progress {
        void at(long done, long total, String name);
        boolean cancelled();
    }

    /** A problem to show the player as it is. */
    static final class PackException extends IOException {
        PackException(String message) { super(message); }
    }

    static final int FORMAT = 1;
    private static final String LIB_ENTRY = "lib/arm64-v8a/" + GameFiles.LIBRARY;

    private PackImporter() { }

    /** @return the RE-Amped2 version the pack was built from */
    static String run(Context c, InputStream raw, Progress progress) throws IOException {
        File data = GameFiles.data(c);
        File lib = GameFiles.packLibrary(c);
        File libPart = new File(lib.getPath() + ".part");
        byte[] buf = new byte[256 * 1024];
        GameFiles.discMark(c).delete();             // its files may be another disc's
        long done = 0, total, files = 0, wantFiles;
        boolean gotLib = false;
        String version;

        try (ZipInputStream zip = new ZipInputStream(new BufferedInputStream(raw, buf.length))) {
            ZipEntry e = zip.getNextEntry();
            if (e == null || !e.getName().equals("pack.json"))
                throw new PackException("This .zip is not a RE-Amped2 pack. If your disc image is in it, "
                        + "unzip it first and choose the .iso.");
            try {
                JSONObject j = new JSONObject(text(zip));
                if (!"re-amped2-android-pack".equals(j.optString("kind")))
                    throw new PackException("This is not a RE-Amped2 pack.");
                if (j.getInt("format") > FORMAT)
                    throw new PackException("This pack was made by a newer RE-Amped2. Update this app first.");
                version = j.optString("version", "?");
                wantFiles = j.getLong("files");
                total = j.getLong("bytes");
            } catch (JSONException x) {
                throw new PackException("The pack's description (pack.json) is damaged.");
            }
            if (!GameFiles.hasGame(c) && data.getUsableSpace() < total + (64L << 20))
                throw new PackException("Not enough free space: the pack needs " + (total >> 20)
                        + " MB, and there are " + (data.getUsableSpace() >> 20) + " MB.");

            while ((e = zip.getNextEntry()) != null) {
                String name = e.getName();
                if (e.isDirectory())
                    continue;
                boolean isLib = name.equals(LIB_ENTRY);
                File out = isLib ? libPart : target(data, name);
                File part = isLib ? libPart : new File(out.getPath() + ".part");
                File dir = part.getParentFile();
                if (!dir.isDirectory() && !dir.mkdirs() && !dir.isDirectory())
                    throw new IOException("cannot make the folder " + dir);
                try (FileOutputStream f = new FileOutputStream(part)) {
                    int n;
                    while ((n = zip.read(buf)) > 0) {
                        f.write(buf, 0, n);
                        done += n;
                        progress.at(done, total, name);
                        if (progress.cancelled())
                            throw new PackException("Stopped.");
                    }
                    if (isLib)
                        f.getFD().sync();
                } catch (IOException x) {
                    part.delete();
                    throw x;
                }
                if (isLib)
                    gotLib = true;
                else if (!part.renameTo(out))
                    throw new IOException("cannot write " + out);
                files++;
            }
        }
        if (files != wantFiles || done != total) {
            libPart.delete();
            throw new PackException("The pack is not complete (" + files + " of " + wantFiles
                    + " files). Copy it to this device again.");
        }
        if (gotLib) {
            libPart.setReadOnly();
            if (!libPart.renameTo(lib))
                throw new IOException("cannot put the game's library in place");
            GameFiles.builtMark(c).delete();        // a pack updates this one from now on
        }
        return version;
    }

    /** Where an entry goes, or an error for one that has no place there. */
    private static File target(File data, String name) throws IOException {
        String lower = name.toLowerCase(java.util.Locale.ROOT);
        boolean ok = (lower.startsWith("game/") || lower.startsWith("mods/")) && name.indexOf('\\') < 0
                && name.indexOf('\0') < 0 && !lower.startsWith("game/udata/")
                && !lower.startsWith("game/tdata/") && !lower.startsWith("game/cache/");
        for (String part : name.split("/", -1))
            ok &= !part.isEmpty() && !part.equals(".") && !part.equals("..");
        if (!ok)
            throw new PackException("The pack has a file that does not belong in one: " + name);
        return new File(data, name);
    }

    private static String text(InputStream in) throws IOException {
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        byte[] b = new byte[4096];
        int n;
        while ((n = in.read(b)) > 0 && o.size() < (1 << 20))
            o.write(b, 0, n);
        return o.toString("UTF-8");
    }
}
