package org.reamped2.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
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
import java.io.FileNotFoundException;

/**
 * What the app's icon opens. With the game in place it goes straight to it;
 * without it, it asks for the disc image and has InstallService build the
 * game from it. ACTION_SETUP (the icon's long-press menu) opens it on
 * purpose, to update or repair the game. RecompLauncher's "Easy Setup" works
 * through the same file picker, and what it passes to the app goes on to the
 * game.
 */
public class SetupActivity extends Activity {
    static final String ACTION_SETUP = "org.reamped2.app.SETUP";
    private static final int PICK = 1;
    private static final String TAG = "RE-Amped2";

    private TextView mTitle, mText;
    private Button mPick, mFound, mPlay, mBuild, mStop;
    private ProgressBar mBar;
    private boolean mWasBusy;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (!ACTION_SETUP.equals(getIntent().getAction()) && !InstallService.busy
                && GameFiles.ready(this) && !GameFiles.outdated(this)) {
            play();
            return;
        }
        build();
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (mTitle == null)
            return;                     // on its way to the game
        InstallService.listener = this::show;
        show();
    }

    @Override
    protected void onStop() {
        InstallService.listener = null;
        super.onStop();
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
        mBuild = button(box, "Build the game", v -> begin(null));
        mFound = button(box, "", v -> {
            try {
                begin(ParcelFileDescriptor.open(found(), ParcelFileDescriptor.MODE_READ_ONLY));
            } catch (FileNotFoundException x) {
                idle("The file is gone from the app's folder.");
            }
        });
        mPick = button(box, "", v -> pick());
        mStop = button(box, "Stop", v -> askStop());

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(0xFF10151D);
        scroll.addView(box);
        setContentView(scroll);
    }

    /** A disc image or a pack someone put in the app's folder (over USB, or on
     *  a TV box without a file picker). */
    private File found() {
        File dir = GameFiles.data(this);
        File[] images = GameFiles.kitVersion(this) == null ? null : dir.listFiles(
                f -> f.isFile() && f.getName().toLowerCase(java.util.Locale.ROOT).endsWith(".iso"));
        return images != null && images.length > 0 ? images[0] : new File(dir, GameFiles.PACK_NAME);
    }

    private static void visible(View v, boolean yes) {
        v.setVisibility(yes ? View.VISIBLE : View.GONE);
    }

    private void show() {
        if (InstallService.busy) {
            if (!mWasBusy) {
                getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                visible(mBar, true);
                for (Button b : new Button[] { mPlay, mBuild, mFound, mPick })
                    visible(b, false);
                visible(mStop, true);
                mStop.requestFocus();
            }
            mWasBusy = true;
            mTitle.setText("Installing RE-Amped2: " + InstallService.percent + " %");
            mText.setText(InstallService.text + (InstallService.fromPack ? ""
                    : "\n\nThe game is built here, from your own disc. That takes a few minutes on a fast phone "
                    + "and much longer on an old device, and the device gets warm. You can leave the app: "
                    + "it goes on, but Android then gives it less speed."));
            mBar.setProgress(InstallService.percent);
            return;
        }
        boolean ended = mWasBusy;
        mWasBusy = false;
        idle(InstallService.problem);
        if (ended && InstallService.problem == null && found().isFile())
            offerDelete();
    }

    /** The screen while nothing is being installed. */
    private void idle(String problem) {
        boolean ready = GameFiles.ready(this), game = GameFiles.hasGame(this);
        boolean kit = GameFiles.kitVersion(this) != null, old = ready && GameFiles.outdated(this);
        boolean found = found().isFile();
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        mTitle.setText(old ? "RE-Amped2 has an update" : ready ? "RE-Amped2 is ready" : "One more step");
        String text;
        if (problem != null)
            text = problem;
        else if (old)
            text = "The game is built again from the files that are already here. That takes a few minutes on a fast "
                    + "phone. Your saves are kept.";
        else if (ready)
            text = kit ? "To install the game again, choose your disc image. Your saves are kept."
                    : "To update the game's files, choose a new pack. Your saves are kept.";
        else if (kit && game)
            text = "The game's files are here. What is left is to build the game from them.";
        else if (kit)
            text = "This app has none of Amped 2 in it. The game comes from your own disc.\n\n"
                    + "Choose the disc image (.iso) of your Amped 2, USA or Europe. The game is then built here, on "
                    + "this device. You need about 5.5 GB of free space, and can delete the .iso afterwards.";
        else
            text = "This app has none of Amped 2 in it. The game comes from your own disc:\n\n"
                    + "1. On a Windows PC, run the RE-Amped2 installer with your disc image and tick "
                    + "\u201CAlso build for Android\u201D.\n"
                    + "2. Copy " + GameFiles.PACK_NAME + " from the install folder to this device.\n"
                    + "3. Choose it here.\n\n"
                    + "A pack has the game's program in it. Only open one you built yourself.";
        mText.setText(text + (ready && problem == null ? InstallService.notes : ""));
        mBuild.setText(old ? "Build the update" : "Build the game");
        mPlay.setText(old ? "Play the version you have" : "Play");
        mPick.setText(kit ? "Choose the disc image (.iso)\u2026" : "Choose the pack\u2026");
        mFound.setText("Use " + found().getName() + " from this app's folder");
        visible(mBar, false);
        visible(mStop, false);
        visible(mPlay, ready);
        visible(mBuild, kit && game && (old || !ready));
        visible(mFound, found);
        visible(mPick, true);
        (mBuild.getVisibility() == View.VISIBLE ? mBuild : ready ? mPlay : found ? mFound : mPick).requestFocus();
    }

    private void pick() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        try {
            startActivityForResult(i, PICK);
        } catch (ActivityNotFoundException x) {
            /* Some TV boxes have no file picker. */
            idle("This device has no file picker. Copy the file to the folder\n" + GameFiles.data(this)
                    + "\nand open RE-Amped2 again.");
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        Uri uri = data != null ? data.getData() : null;
        if (request != PICK || result != RESULT_OK || uri == null || InstallService.busy)
            return;
        try {
            ParcelFileDescriptor f = getContentResolver().openFileDescriptor(uri, "r");
            if (f == null)
                throw new FileNotFoundException("no file");
            begin(f);
        } catch (FileNotFoundException | SecurityException x) {
            Log.w(TAG, "cannot open the file", x);
            idle("The file can't be opened: " + x.getMessage());
        }
    }

    private void begin(ParcelFileDescriptor from) {
        InstallService.begin(this, from);
        show();
    }

    /** The file in the app's folder has done its job and is as big as the game. */
    private void offerDelete() {
        final File f = found();
        new AlertDialog.Builder(this)
                .setMessage("The game is in place. Delete " + f.getName() + " from the app's folder? "
                        + "It takes " + (f.length() >> 20) + " MB.")
                .setPositiveButton("Delete", (d, w) -> {
                    f.delete();
                    idle(null);
                })
                .setNegativeButton("Keep", null)
                .show();
    }

    private void askStop() {
        new AlertDialog.Builder(this)
                .setMessage("Stop the install? What is done so far is kept.")
                .setPositiveButton("Stop", (d, w) -> InstallService.cancel())
                .setNegativeButton("Go on", null)
                .show();
    }
}
