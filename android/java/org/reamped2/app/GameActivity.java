package org.reamped2.app;

import java.io.File;
import org.libsdl.app.SDL;
import org.libsdl.app.SDLActivity;

/** The game: SDL's activity, with the game's library taken from wherever the
 *  player's pack put it instead of from the app itself. */
public class GameActivity extends SDLActivity {
    private String path() {
        File lib = GameFiles.library(this);
        if (lib == null)
            throw new UnsatisfiedLinkError("the game's own files are not installed");
        return lib.getAbsolutePath();
    }

    @Override
    protected String[] getLibraries() {
        return new String[] { "SDL2" };
    }

    @Override
    public void loadLibraries() {
        SDL.loadLibrary("SDL2", this);
        System.load(path());
    }

    @Override
    protected String getMainSharedObject() {
        return path();
    }
}
