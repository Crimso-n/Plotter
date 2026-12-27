package org.drawingrobot;

import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets.Type;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.widget.Toast;
import java.io.BufferedInputStream;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.qtproject.qt.android.bindings.QtActivity;

/** The app's only screen. Qt draws on it and runs the program; here is what Qt leaves out. */
public class Main extends QtActivity {
    public static Main here;                    // drawing_robot/link/phone.py asks for it
    private Integer ground;

    @Override
    public void onCreate(Bundle state) {
        here = this;
        super.onCreate(state);
        if (Build.VERSION.SDK_INT >= 35)        // the keyboard lies over the app there: make the app shorter instead, as Android did before
            findViewById(android.R.id.content).setOnApplyWindowInsetsListener((view, room) -> {
                view.setPadding(0, 0, 0, Math.max(0, room.getInsets(Type.ime()).bottom - room.getInsets(Type.systemBars()).bottom));
                return room;
            });
        if (Build.VERSION.SDK_INT < 30)         // Android 10 doesn't say when the keyboard has closed
            findViewById(android.R.id.content).addOnLayoutChangeListener((view, left, top, right, bottom, left0, top0, right0, bottom0) -> {
                if (bottom > bottom0)
                    view.post(this::lookForKeyboard);
            });
    }

    /** Qt looks whether the keyboard is still open each time that the typing of a word ends. That can be before it has closed, so it does it here once more. */
    private void lookForKeyboard() {
        View field = getCurrentFocus();
        InputConnection typing = field == null ? null : field.onCreateInputConnection(new EditorInfo());
        if (typing != null)
            typing.finishComposingText();
    }

    /** The phone's bars get the program's colour: it may be light while the phone is dark. From Android 15 on they show what is under them. */
    @SuppressWarnings("deprecation")
    public void bars(int colour) {
        ground = colour;
        runOnUiThread(() -> {
            Window w = getWindow();
            w.setStatusBarColor(colour);
            w.setNavigationBarColor(colour);
            w.setBackgroundDrawable(new ColorDrawable(colour));
        });
    }

    /** Qt gives the bars the phone's colours when that turns light or dark. */
    @Override
    public void onConfigurationChanged(Configuration now) {
        super.onConfigurationChanged(now);
        if (ground != null)
            bars(ground);
    }

    /** From Android 13 on Keeper's sign only shows if the person allows it. After one no they aren't asked again. */
    public void askForSign() {
        String sign = "android.permission.POST_NOTIFICATIONS";
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(sign) != PackageManager.PERMISSION_GRANTED && !shouldShowRequestPermissionRationale(sign))
            runOnUiThread(() -> requestPermissions(new String[] {sign}, 0));
    }

    /** The app is wiped away: first the pen goes up, then Qt ends the program. */
    @Override
    protected void onDestroy() {
        Keeper.leave();
        super.onDestroy();
    }

    /** The folder with everything Python reads. It comes packed in the app and is unpacked once after each install. main.c calls this. */
    static String files() {
        File folder = new File(here.getNoBackupFilesDir(), "python"), done = new File(folder, "unpacked");
        try {
            String install = "" + here.getPackageManager().getPackageInfo(here.getPackageName(), 0).lastUpdateTime;
            if (!done.exists() || !install.equals(new String(Files.readAllBytes(done.toPath())))) {
                delete(folder);
                try (ZipInputStream zip = new ZipInputStream(new BufferedInputStream(here.getAssets().open("python.zip")))) {
                    for (ZipEntry e; (e = zip.getNextEntry()) != null; ) {
                        File file = new File(folder, e.getName());
                        file.getParentFile().mkdirs();
                        Files.copy(zip, file.toPath());
                    }
                }
                Files.write(done.toPath(), install.getBytes());         // last: if the phone stops halfway, it starts over next time
            }
            return folder.getPath();
        } catch (IOException | PackageManager.NameNotFoundException e) {
            here.runOnUiThread(() -> Toast.makeText(here, "Drawing Robot can’t start: the phone’s memory is full.", Toast.LENGTH_LONG).show());
            return null;
        }
    }

    private static void delete(File file) {
        File[] inside = file.listFiles();
        if (inside != null)
            for (File f : inside)
                delete(f);
        file.delete();
    }
}
