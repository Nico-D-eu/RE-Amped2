package org.reamped2.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.PowerManager;
import android.util.Log;
import java.io.FileInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;

/**
 * Does the install while the setup screen shows how far it is. A foreground
 * service, so that it goes on when the player looks at something else: Android
 * freezes an app in the background, and the compiler with it.
 */
public class InstallService extends Service {
    private static final String TAG = "RE-Amped2", CHANNEL = "install";
    private static final int NOTE = 1;

    /* All read and set on the main thread, but for the two volatile ones. */
    static boolean busy;
    static String text = "", problem, notes = "";
    static int percent;
    static boolean fromPack;
    /** Called on the main thread when something above changed. */
    static Runnable listener;
    private static volatile boolean stop;
    private static ParcelFileDescriptor source;

    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile int shownPercent = -1;
    private volatile String shownText = "";
    private PowerManager.WakeLock wake;

    /** Installs from a disc image or a pack; from null, builds the game from
     *  the files that are already there. */
    static void begin(Context c, ParcelFileDescriptor from) {
        if (busy)
            return;
        busy = true;
        stop = false;
        problem = null;
        notes = "";
        text = "Starting";
        percent = 0;
        fromPack = false;
        source = from;
        c.startForegroundService(new Intent(c, InstallService.class));
    }

    static void cancel() {
        stop = true;
    }

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }

    @Override
    public int onStartCommand(Intent i, int flags, int id) {
        NotificationManager m = getSystemService(NotificationManager.class);
        m.createNotificationChannel(new NotificationChannel(CHANNEL, "Installing the game",
                NotificationManager.IMPORTANCE_LOW));
        startForeground(NOTE, note(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        if (!busy) {                    // Android started it again after a crash
            stopSelf();
            return START_NOT_STICKY;
        }
        wake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "reamped2:install");
        wake.acquire(3 * 60 * 60 * 1000L);
        final ParcelFileDescriptor from = source;
        source = null;
        new Thread(() -> {
            String p = null;
            try {
                work(from);
            } catch (PackImporter.PackException x) {
                p = x.getMessage();
            } catch (IOException | RuntimeException x) {
                Log.w(TAG, "install", x);
                p = "The install didn't finish: " + x.getMessage();
            }
            final String result = p;
            main.post(() -> {
                busy = false;
                problem = result;
                wake.release();
                stopForeground(STOP_FOREGROUND_REMOVE);
                stopSelf();
                tell();
            });
        }, "install").start();
        return START_NOT_STICKY;
    }

    private static void tell() {
        if (listener != null)
            listener.run();
    }

    private Notification note() {
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("Installing RE-Amped2")
                .setContentText(text)
                .setProgress(100, percent, false)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setContentIntent(PendingIntent.getActivity(this, 0,
                        new Intent(this, SetupActivity.class).setAction(SetupActivity.ACTION_SETUP),
                        PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT))
                .build();
    }

    private void show(double part, String what) {
        final int p = (int) (Math.max(0, Math.min(1, part)) * 100);
        if (p == shownPercent && what.equals(shownText))
            return;
        final boolean step = p != shownPercent;
        shownPercent = p;
        shownText = what;
        main.post(() -> {
            if (!busy)
                return;
            percent = p;
            text = what;
            if (step)
                getSystemService(NotificationManager.class).notify(NOTE, note());
            tell();
        });
    }

    private void work(ParcelFileDescriptor from) throws IOException {
        double start = 0;
        if (from != null) {
            try (ParcelFileDescriptor own = from; FileInputStream in = new FileInputStream(own.getFileDescriptor())) {
                FileChannel ch = in.getChannel();
                ByteBuffer head = ByteBuffer.allocate(4);
                try {
                    ch.read(head, 0);
                } catch (IOException x) {       // a pipe: online storage
                    throw new PackImporter.PackException("The file has to be on this device. Copy it to the "
                            + "device's own storage first, then choose it there.");
                }
                if (head.get(0) == 'P' && head.get(1) == 'K') {
                    main.post(() -> fromPack = true);
                    String v = PackImporter.run(this, in, new PackImporter.Progress() {
                        @Override public void at(long done, long total, String name) {
                            show(total > 0 ? (double) done / total : 0, "Copying the game from the pack");
                        }
                        @Override public boolean cancelled() { return stop; }
                    });
                    Log.i(TAG, "pack " + v + " unpacked");
                    return;
                }
                if (GameFiles.kitVersion(this) == null)
                    throw new PackImporter.PackException("This app can't use a disc image. Choose the pack "
                            + GameFiles.PACK_NAME + " made on your PC.");
                start = 0.2;
                GameBuilder.copyDisc(this, ch, part(0, start));
            }
        }
        GameBuilder.build(this, part(start, 1));
    }

    /** One step's 0..1 as its share of the whole. */
    private GameBuilder.Progress part(final double from, final double to) {
        return new GameBuilder.Progress() {
            @Override public void at(double p, String what) { show(from + (to - from) * p, what); }
            @Override public void note(String what) { main.post(() -> notes += "\n\n" + what); }
            @Override public boolean cancelled() { return stop; }
        };
    }
}
