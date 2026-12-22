package org.reamped2.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;

/**
 * What the app's icon opens. With the game's files in place it goes straight
 * to the game; without them it takes the pack the player built on their PC.
 * ACTION_SETUP (the icon's long-press menu) opens it on purpose, to update
 * the files. RecompLauncher's "Easy Setup" works through the same file
 * picker, and what it passes to the app goes on to the game.
 */
public class SetupActivity extends Activity implements PackImporter.Progress {
    static final String ACTION_SETUP = "org.reamped2.app.SETUP";
    private static final int PICK = 1;
    private static final String TAG = "RE-Amped2";

    private TextView mTitle, mText;
    private Button mPick, mFound, mPlay;
    private ProgressBar mBar;
    private volatile boolean mStop;
    private boolean mBusy;
    private int mLastPercent = -1;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (!ACTION_SETUP.equals(getIntent().getAction()) && GameFiles.ready(this)) {
            play();
            return;
        }
        build();
        idle(null);
    }

    private void play() {
        Intent game = new Intent(this, GameActivity.class);
        Bundle extras = getIntent().getExtras();
        if (extras != null)
            game.putExtras(extras);
        startActivity(game);
        overridePendingTransition(0, 0);
        finish();
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private Button button(LinearLayout to, String text, View.OnClickListener what) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setOnClickListener(what);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(dp(420),
                LinearLayout.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(10);
        to.addView(b, p);
        return b;
    }

    private void build() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        box.setPadding(dp(48), dp(28), dp(48), dp(28));

        mTitle = new TextView(this);
        mTitle.setTextSize(26);
        mTitle.setTextColor(Color.WHITE);
        box.addView(mTitle, new LinearLayout.LayoutParams(dp(560), LinearLayout.LayoutParams.WRAP_CONTENT));

        mText = new TextView(this);
        mText.setTextSize(16);
        mText.setTextColor(0xFFD5DCE6);
        mText.setLineSpacing(0, 1.15f);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(dp(560),
                LinearLayout.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(12);
        box.addView(mText, p);

        mBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        mBar.setMax(100);
        p = new LinearLayout.LayoutParams(dp(560), LinearLayout.LayoutParams.WRAP_CONTENT);
        p.topMargin = dp(16);
        box.addView(mBar, p);

        mPlay = button(box, "Play", v -> play());
        mFound = button(box, "Use the pack found in this app's folder", v -> {
            try {
                take(new FileInputStream(found()));
            } catch (FileNotFoundException x) {
                idle("The pack is gone from the app's folder.");
            }
        });
        mPick = button(box, "Choose the pack\u2026", v -> pick());

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(0xFF10151D);
        scroll.addView(box);
        setContentView(scroll);
    }

    private File found() {
        return new File(GameFiles.data(this), GameFiles.PACK_NAME);
    }

    /** The screen while nothing is being unpacked. */
    private void idle(String problem) {
        boolean ready = GameFiles.ready(this);
        mBusy = false;
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        mTitle.setText(ready ? "RE-Amped2 is ready" : "One more step");
        mText.setText(problem != null ? problem : ready
                ? "To update the game's files, choose a new pack. Your saves are kept."
                : "This app has none of Amped 2 in it. The game comes from your own disc:\n\n"
                + "1. On a Windows PC, run the RE-Amped2 installer with your disc image and tick "
                + "\u201CAlso build for Android\u201D.\n"
                + "2. Copy " + GameFiles.PACK_NAME + " from the install folder to this device.\n"
                + "3. Choose it here.\n\n"
                + "A pack has the game's program in it. Only open one you built yourself.");
        mBar.setVisibility(View.GONE);
        mPlay.setVisibility(ready ? View.VISIBLE : View.GONE);
        mFound.setVisibility(found().isFile() ? View.VISIBLE : View.GONE);
        mPick.setVisibility(View.VISIBLE);
        (ready ? mPlay : found().isFile() ? mFound : mPick).requestFocus();
    }

    private void pick() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        try {
            startActivityForResult(i, PICK);
        } catch (ActivityNotFoundException x) {
            /* Some TV boxes have no file picker. */
            idle("This device has no file picker. Copy the pack to\n" + found()
                    + "\nand open RE-Amped2 again.");
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        Uri uri = data != null ? data.getData() : null;
        if (request != PICK || result != RESULT_OK || uri == null || mBusy)
            return;
        try {
            InputStream in = getContentResolver().openInputStream(uri);
            if (in == null)
                throw new FileNotFoundException("no stream");
            take(in);
        } catch (IOException | SecurityException x) {
            Log.w(TAG, "cannot open the pack", x);
            idle("The file can't be opened: " + x.getMessage());
        }
    }

    private void take(final InputStream in) {
        mBusy = true;
        mStop = false;
        mLastPercent = -1;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        mTitle.setText("Copying the game");
        mText.setText("This takes a few minutes. Keep the app open.");
        mBar.setProgress(0);
        mBar.setVisibility(View.VISIBLE);
        mPlay.setVisibility(View.GONE);
        mFound.setVisibility(View.GONE);
        mPick.setVisibility(View.GONE);
        new Thread(() -> {
            String problem = null, version = null;
            try {
                version = PackImporter.run(this, in, this);
                Log.i(TAG, "pack " + version + " unpacked");
            } catch (PackImporter.PackException x) {
                problem = x.getMessage();
            } catch (IOException x) {
                problem = "The pack can't be unpacked: " + x.getMessage();
            }
            if (problem != null)
                Log.w(TAG, "pack: " + problem);
            final String p = problem;
            runOnUiThread(() -> {
                if (isDestroyed())
                    return;
                idle(p);
                if (p == null && found().isFile())
                    offerDelete();
            });
        }, "pack").start();
    }

    /** The copy in the app's folder has done its job and is as big as the game. */
    private void offerDelete() {
        final File f = found();
        new AlertDialog.Builder(this)
                .setMessage("The game is in place. Delete the pack file from the app's folder? "
                        + "It takes " + (f.length() >> 20) + " MB.")
                .setPositiveButton("Delete", (d, w) -> {
                    f.delete();
                    idle(null);
                })
                .setNegativeButton("Keep", null)
                .show();
    }

    @Override
    public void at(long done, long total, String name) {
        final int percent = total > 0 ? (int) (done * 100 / total) : 0;
        if (percent == mLastPercent)
            return;
        mLastPercent = percent;
        runOnUiThread(() -> mBar.setProgress(percent));
    }

    @Override
    public boolean cancelled() {
        return mStop;
    }

    @Override
    public void onBackPressed() {
        if (!mBusy) {
            super.onBackPressed();
            return;
        }
        new AlertDialog.Builder(this)
                .setMessage("Stop copying the game?")
                .setPositiveButton("Stop", (d, w) -> mStop = true)
                .setNegativeButton("Go on", null)
                .show();
    }

    @Override
    protected void onDestroy() {
        mStop = true;
        super.onDestroy();
    }
}
