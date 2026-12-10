package local.bh3.server19probe.editor;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.ColorMatrix;
import android.graphics.ColorMatrixColorFilter;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.widget.ImageView;
import java.io.*;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

final class ArtCache {
    private final Context context;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final LruCache<String, Bitmap> cache = new LruCache<String, Bitmap>(20 * 1024 * 1024) {
        @Override protected int sizeOf(String key, Bitmap value) { return value.getAllocationByteCount(); }
    };
    private ZipFile archive;
    private File archiveFile;
    private boolean closed;

    ArtCache(Context context) { this.context = context.getApplicationContext(); }

    void bind(ImageView view, String path, boolean locked, int pixels) {
        String key = path + "|" + pixels;
        if (!key.equals(view.getTag())) {
            view.setTag(key);
            Bitmap cached = cache.get(key);
            if (cached != null) {
                view.setImageBitmap(cached);
            } else {
                view.setImageDrawable(null);
            }
            if (!path.isEmpty() && cached == null && !closed) worker.execute(() -> {
                try {
                    Bitmap bitmap = cache.get(key);
                    if (bitmap == null) {
                        bitmap = decode(path, pixels);
                        if (bitmap != null) cache.put(key, bitmap);
                    }
                    Bitmap result = bitmap;
                    main.post(() -> {
                        if (!closed && key.equals(view.getTag()) && result != null) view.setImageBitmap(result);
                    });
                } catch (Throwable error) {
                    android.util.Log.e("BH2018", "Could not load " + path, error);
                }
            });
        }
        if(locked && view.getColorFilter()==null) {
            ColorMatrix grayscale = new ColorMatrix();
            grayscale.setSaturation(0);
            view.setColorFilter(new ColorMatrixColorFilter(grayscale));
        } else if(!locked && view.getColorFilter()!=null) view.clearColorFilter();
        float alpha=locked?.43f:1f;
        if(view.getAlpha()!=alpha) view.setAlpha(alpha);
    }

    private Bitmap decode(String path, int size) throws IOException {
        if (archive == null) {
            if (archiveFile != null) archiveFile.delete();
            archiveFile = File.createTempFile("editor-art-", ".zip", context.getCacheDir());
            try (InputStream in = context.getAssets().open("artwork.zip");
                 OutputStream out = new FileOutputStream(archiveFile)) {
                byte[] buffer = new byte[65536];
                int read;
                while ((read = in.read(buffer)) != -1) out.write(buffer, 0, read);
            }
            archive = new ZipFile(archiveFile);
        }
        ZipEntry entry = archive.getEntry(path);
        if (entry == null) return null;
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        try (InputStream in = archive.getInputStream(entry)) {
            BitmapFactory.decodeStream(in, null, options);
        }
        options.inJustDecodeBounds = false;
        options.inSampleSize = 1;
        while (Math.max(options.outWidth, options.outHeight) / (options.inSampleSize * 2) >= size) {
            options.inSampleSize *= 2;
        }
        try (InputStream in = archive.getInputStream(entry)) {
            return BitmapFactory.decodeStream(in, null, options);
        }
    }

    void close() {
        closed = true;
        worker.execute(() -> {
            if (archive != null) try { archive.close(); } catch (IOException ignored) {}
            if (archiveFile != null) archiveFile.delete();
            cache.evictAll();
        });
        worker.shutdown();
    }
}

