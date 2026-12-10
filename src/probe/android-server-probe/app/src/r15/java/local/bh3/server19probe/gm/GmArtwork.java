package local.bh3.server19probe.gm;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.util.Log;
import android.widget.ImageView;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.zip.*;

final class GmArtwork {
    private final Context context;
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final Handler main=new Handler(Looper.getMainLooper());
    private final Map<String,List<ImageView>> waiting=new HashMap<>();
    private final LruCache<String,Bitmap> cache=new LruCache<String,Bitmap>(8*1024*1024) {
        @Override protected int sizeOf(String key,Bitmap value) { return value.getByteCount(); }
    };
    private ZipFile zip;
    private File file;
    private boolean closed;
    GmArtwork(Context context) { this.context=context.getApplicationContext(); }
    void bindSupply(ImageView view,String theme,int maxSize) {
        String path=theme.matches("E(0[7-9]|1[01])|P(09|1[0-4])")
                ? "prototype-assets/sea24-supply-"+theme+".png"
                : "prototype-assets/"+theme+".jpg";
        bind(view,path,maxSize);
    }
    void bind(ImageView v,String path,int maxSize) {
        String key=path+"@"+maxSize;
        if(key.equals(v.getTag())) return;
        v.setTag(key);
        Bitmap cached=cache.get(key);
        v.setImageBitmap(cached);
        if(closed||cached!=null||path.isEmpty()) return;
        List<ImageView> pending=waiting.get(key);
        if(pending!=null) { pending.add(v); return; }
        pending=new ArrayList<>(); pending.add(v); waiting.put(key,pending);
        worker.execute(()->{
            Bitmap result=null;
            try {
                File poster=path.matches("prototype-assets/[EP][0-9]{2}\\.jpg")
                        ? new File(context.getFilesDir(),"runtime/supply-posters/"+new File(path).getName().replace(".jpg",".png"))
                        : null;
                if(poster!=null && poster.isFile()) {
                    BitmapFactory.Options options=new BitmapFactory.Options();
                    options.inJustDecodeBounds=true;
                    BitmapFactory.decodeFile(poster.getAbsolutePath(),options);
                    options.inSampleSize=1;
                    while(Math.max(options.outWidth,options.outHeight)/options.inSampleSize>maxSize*2) options.inSampleSize*=2;
                    options.inJustDecodeBounds=false;
                    result=BitmapFactory.decodeFile(poster.getAbsolutePath(),options);
                }
                if(result==null) {
                if(zip==null) openZip();
                ZipEntry entry=zip.getEntry(path);
                if(entry!=null) {
                    BitmapFactory.Options o=new BitmapFactory.Options();
                    o.inJustDecodeBounds=true;
                    try(InputStream in=zip.getInputStream(entry)) { BitmapFactory.decodeStream(in,null,o); }
                    o.inSampleSize=1;
                    while(Math.max(o.outWidth,o.outHeight)/o.inSampleSize>maxSize*2) o.inSampleSize*=2;
                    o.inJustDecodeBounds=false;
                    try(InputStream in=zip.getInputStream(entry)) { result=BitmapFactory.decodeStream(in,null,o); }
                } else Log.w("GmArtwork","Missing artwork: "+path);
                }
            } catch(IOException ex) { Log.e("GmArtwork","Cannot read artwork",ex); }
            final Bitmap decoded=result;
            main.post(()->{
                List<ImageView> targets=waiting.remove(key);
                if(closed||targets==null||decoded==null) return;
                cache.put(key,decoded);
                for(ImageView target:targets) if(key.equals(target.getTag())) target.setImageBitmap(decoded);
            });
        });
    }
    private void openZip() throws IOException {
        if(file!=null) file.delete();
        file=File.createTempFile("gm-art-",".zip",context.getCacheDir());
        try(InputStream in=context.getAssets().open("artwork.zip");
            OutputStream out=new FileOutputStream(file)) {
            byte[] bytes=new byte[32768];
            for(int n;(n=in.read(bytes))!=-1;) out.write(bytes,0,n);
        }
        zip=new ZipFile(file);
    }
    void close() {
        closed=true; waiting.clear(); cache.evictAll();
        worker.execute(()->{
            try { if(zip!=null) zip.close(); }
            catch(IOException ex) { Log.w("GmArtwork","Cannot close artwork",ex); }
            if(file!=null) file.delete();
        });
        worker.shutdown();
    }
}

