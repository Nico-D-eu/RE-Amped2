package org.reamped2.app;

import android.content.Context;
import java.io.File;

/** Where the game's parts are on the device. */
final class GameFiles {
    static final String LIBRARY = "libmain.so";
    static final String PACK_NAME = "RE-Amped2-android-pack.zip";

    private GameFiles() { }

    /** Android/data/org.reamped2.app/files: game/, mods/, amped2.ini, the saves. */
    static File data(Context c) {
        File dir = c.getExternalFilesDir(null);
        return dir != null ? dir : c.getFilesDir();
    }

    /** The library a pack brought. In the app's own storage: no other app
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

    static boolean hasGame(Context c) {
        return new File(data(c), "game/default.xbe").isFile();
    }

    static boolean ready(Context c) {
        return library(c) != null && hasGame(c);
    }
}
