package org.drawingrobot;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;

/** Keeps the app going while the plotter draws over the cable: Android soon halts an app that isn't on the screen, unless it shows a sign like this one. */
public class Keeper extends Service {
    private static boolean wanted;              // from start() to stop()
    private static Runnable closing;
    private static Keeper running;
    private PowerManager.WakeLock awake;

    /** atEnd stops the drawing; it is called when the app is wiped away. Both of these are for drawing_robot/link/phone.py. */
    public static synchronized void start(Context app, Runnable atEnd) {
        wanted = true;
        closing = atEnd;
        app.startForegroundService(new Intent(app, Keeper.class));
    }

    public static synchronized void stop() {
        wanted = false;
        Keeper.class.notifyAll();
        if (running != null)
            running.stopSelf();
    }

    /** Stops the drawing and waits until the pen is up, but no longer than 4 s. */
    static void leave() {
        Runnable stop;
        synchronized (Keeper.class) {
            if (!wanted)
                return;
            stop = closing;
        }
        stop.run();
        long end = SystemClock.uptimeMillis() + 4000;
        synchronized (Keeper.class) {
            try {
                for (long left; wanted && (left = end - SystemClock.uptimeMillis()) > 0; )
                    Keeper.class.wait(left);
            } catch (InterruptedException e) {
                // then without waiting
            }
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        getSystemService(NotificationManager.class).createNotificationChannel(
                new NotificationChannel("drawing", "While the plotter draws", NotificationManager.IMPORTANCE_LOW));
        Notification sign = new Notification.Builder(this, "drawing").setSmallIcon(R.drawable.pen)
                .setContentTitle("The plotter is drawing").setContentText("Leave its cable in this phone.")
                .setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, Main.class), PendingIntent.FLAG_IMMUTABLE)).build();
        startForeground(1, sign, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE);
        synchronized (Keeper.class) {
            running = this;
            if (awake == null) {
                awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "DrawingRobot:drawing");
                awake.acquire();
            }
            if (!wanted)                        // over before it began; Android doesn't allow to stop before startForeground()
                stopSelf();
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        synchronized (Keeper.class) {
            running = null;
            if (awake != null)
                awake.release();
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
