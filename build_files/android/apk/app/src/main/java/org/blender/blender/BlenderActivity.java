package org.blender.blender;

import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.res.AssetManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.system.Os;
import android.util.Log;
import android.view.View;

import org.libsdl.app.SDLActivity;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Forge 3D activity. The native entry point exported by libblender.so is
 * SDL_main, so this must be an SDLActivity (the previous NativeActivity
 * version crashed with "undefined symbol: ANativeActivity_onCreate").
 */
public class BlenderActivity extends SDLActivity {
  private static final String VERSION = "5.3";
  private static final String RUNTIME_ZIP = "blender_runtime.zip";
  private static final String TAG = "Forge3D";

  @Override
  protected String[] getLibraries() {
    return new String[] {"SDL3", "blender"};
  }

  @Override
  protected String getMainSharedObject() {
    return "libblender.so";
  }

  @Override
  protected String getMainFunction() {
    return "SDL_main";
  }

  private native void nativeSetEnv(String name, String value);

  @Override
  protected void onCreate(Bundle state) {
    extractRuntimeIfNeeded();
    try {
      File root = new File(getFilesDir(), "blender");
      Os.setenv("BLENDER_ANDROID_EXTRACT_DIR", root.getAbsolutePath(), true);
      File out = new File(Environment.getExternalStoragePublicDirectory(
          Environment.DIRECTORY_DOWNLOADS), "Blender");
      out.mkdirs();
      Os.setenv("BLENDER_ANDROID_OUTPUT_DIR", out.getAbsolutePath(), true);
      Os.setenv("BLENDER_ANDROID_RENDER_DIVISOR", "2", true);
      Os.setenv("HOME", getFilesDir().getAbsolutePath(), true);
      Os.setenv("TMPDIR", getCacheDir().getAbsolutePath(), true);
      Os.setenv("PYTHONHOME", new File(root, VERSION + "/python").getAbsolutePath(), true);
      Os.setenv("LD_LIBRARY_PATH", getApplicationInfo().nativeLibraryDir, true);
      /* Under ARM binary translation the Java environ is separate from the
       * translated native environ, so also set it through JNI. */
      try {
        System.loadLibrary("forgeenv");
        nativeSetEnv("BLENDER_ANDROID_EXTRACT_DIR", root.getAbsolutePath());
        nativeSetEnv("BLENDER_ANDROID_OUTPUT_DIR", out.getAbsolutePath());
        nativeSetEnv("BLENDER_ANDROID_RENDER_DIVISOR", "2");
        nativeSetEnv("HOME", getFilesDir().getAbsolutePath());
        nativeSetEnv("TMPDIR", getCacheDir().getAbsolutePath());
        nativeSetEnv("PYTHONHOME",
            new File(root, VERSION + "/python").getAbsolutePath());
        nativeSetEnv("LD_LIBRARY_PATH", getApplicationInfo().nativeLibraryDir);
      } catch (Throwable ignored) {
      }
    } catch (Exception ex) {
      Log.w(TAG, "env setup failed", ex);
    }
    super.onCreate(state);
    setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
    enterImmersive();
    /* All-files access is not requested automatically: opening Settings
     * pauses/destroys the SDL surface and crashes native startup. */
  }

  @Override
  public void onWindowFocusChanged(boolean hasFocus) {
    super.onWindowFocusChanged(hasFocus);
    if (hasFocus) {
      enterImmersive();
    }
  }

  private void enterImmersive() {
    View d = getWindow().getDecorView();
    d.setSystemUiVisibility(
        View.SYSTEM_UI_FLAG_LAYOUT_STABLE
        | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
        | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
        | View.SYSTEM_UI_FLAG_FULLSCREEN
        | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
  }

  private void requestAllFilesAccess() {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R || Environment.isExternalStorageManager()) {
      return;
    }
    try {
      Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                                 Uri.parse("package:" + getPackageName()));
      startActivity(intent);
    } catch (Exception ex) {
      try {
        startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
      } catch (Exception ignored) {
      }
    }
  }

  private void extractRuntimeIfNeeded() {
    File root = new File(getFilesDir(), "blender");
    File marker = new File(root, ".installed-" + VERSION);
    long stamp;
    try {
      stamp = getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime;
    } catch (Exception ex) {
      stamp = 0;
    }
    String want = Long.toString(stamp);
    if (marker.isFile() && want.equals(readText(marker))) {
      return;
    }
    deleteTree(root);
    File versionDir = new File(root, VERSION);
    versionDir.mkdirs();
    try (InputStream is = getAssets().open(RUNTIME_ZIP, AssetManager.ACCESS_STREAMING);
         ZipInputStream zis = new ZipInputStream(is)) {
      ZipEntry e;
      byte[] buf = new byte[65536];
      while ((e = zis.getNextEntry()) != null) {
        File out = new File(versionDir, e.getName());
        if (e.isDirectory()) {
          out.mkdirs();
          continue;
        }
        File parent = out.getParentFile();
        if (parent != null) {
          parent.mkdirs();
        }
        try (OutputStream os = new FileOutputStream(out)) {
          int n;
          while ((n = zis.read(buf)) > 0) {
            os.write(buf, 0, n);
          }
        }
      }
      writeText(marker, want);
      Log.i(TAG, "runtime extracted");
    } catch (Exception ex) {
      throw new RuntimeException("Failed to extract Forge 3D runtime", ex);
    }
  }

  private static String readText(File f) {
    try (InputStream in = new FileInputStream(f)) {
      byte[] buffer = new byte[64];
      int n = in.read(buffer);
      return n > 0 ? new String(buffer, 0, n, "UTF-8").trim() : "";
    } catch (Exception ex) {
      return "";
    }
  }

  private static void deleteTree(File f) {
    File[] children = f.listFiles();
    if (children != null) {
      for (File child : children) {
        deleteTree(child);
      }
    }
    f.delete();
  }

  private static void writeText(File f, String text) {
    try (OutputStream out = new FileOutputStream(f)) {
      out.write(text.getBytes("UTF-8"));
    } catch (Exception ignored) {
    }
  }
}
