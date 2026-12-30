package org.reamped2.app;

import android.content.Context;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;

/** Where the game's parts are on the device. */
final class GameFiles {
    static final String LIBRARY = "libmain.so";
    static final String PACK_NAME = "RE-Amped2-android-pack.zip";

    /** What the app builds the game with (tools/android/make_kit.sh), among its
     *  assets, and the name of its version. */
    static final String KIT = "kit.zip";
    private static final String KIT_VERSION = "kit.txt";

    private GameFiles() { }

    /** Android/data/org.reamped2.app/files: game/, mods/, amped2.ini, the saves. */
    static File data(Context c) {
        File dir = c.getExternalFilesDir(null);
        return dir != null ? dir : c.getFilesDir();
    }

    /** The library built here, or brought by a pack. In the app's own storage: no other app
     *  can write there, and Android lets an app load code from there. */
    static File packLibrary(Context c) {
        return new File(new File(c.getFilesDir(), "pack"), LIBRARY);
    }

    /** The game's code: a pack's, else the one inside an app built on the
     *  player's PC; null when there is neither. */
    static File library(Context c) {
        File own = packLibrary(c);
        if (own.isFile())
            return own;
        File inside = new File(c.getApplicationInfo().nativeLibraryDir, LIBRARY);
        return inside.isFile() ? inside : null;
    }

    /** Which kit built the library; not there when a pack brought it. */
    static File builtMark(Context c) {
        return new File(new File(c.getFilesDir(), "pack"), "built");
    }

    /** Which disc game/ was copied from. */
    static File discMark(Context c) {
        return new File(new File(c.getFilesDir(), "pack"), "disc");
    }

    /** The last build's log, for a report. */
    static File buildLog(Context c) {
        return new File(data(c), "build.log");
    }

    /** The version of the kit in this app; null for an app without one. */
    static String kitVersion(Context c) {
        try (InputStream in = c.getAssets().open(KIT_VERSION)) {
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            byte[] b = new byte[256];
            for (int n; (n = in.read(b)) > 0; )
                o.write(b, 0, n);
            return o.toString("UTF-8").trim();
        } catch (IOException x) {
            return null;
        }
    }

    /** The app was updated since it built the game here. */
    static boolean outdated(Context c) {
        String built = GameBuilder.text(builtMark(c)), kit = kitVersion(c);
        return built != null && kit != null && !built.equals(kit);
    }

    static boolean hasGame(Context c) {
        return new File(data(c), "game/default.xbe").isFile();
    }

    static boolean ready(Context c) {
        return library(c) != null && hasGame(c);
    }
}
