package local.bh3.server19probe.gm;

import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Consumer;
import java.util.function.Function;
import org.json.JSONException;
import org.json.JSONObject;

final class GmCommands {
    private static final ExecutorService WORKER = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final GmUi ui;
    private final Function<String, String> mailbox;
    private boolean closed;

    GmCommands(GmUi ui, Function<String, String> mailbox) {
        this.ui = ui;
        this.mailbox = mailbox;
    }

    static JSONObject command(String action, Object... fields) {
        JSONObject request = new JSONObject();
        try {
            request.put("action", action);
            for (int i = 0; i < fields.length; i += 2) request.put((String) fields[i], fields[i + 1]);
            return request;
        } catch (JSONException error) {
            throw new IllegalArgumentException(error);
        }
    }

    void send(JSONObject request, Consumer<JSONObject> success) {
        send(request,success,ui::toast);
    }

    void send(JSONObject request, Consumer<JSONObject> success, Consumer<String> failure) {
        if (closed) return;
        WORKER.execute(() -> {
            try {
                JSONObject reply = new JSONObject(mailbox.apply(request.toString()));
                main.post(() -> {
                    if (closed) return;
                    if (reply.optBoolean("ok")) success.accept(reply);
                    else failure.accept(reply.optString("message", "操作未完成"));
                });
            } catch (Exception error) {
                Log.e("GmCommands", request.optString("action"), error);
                main.post(() -> {
                    if (!closed) failure.accept("游戏未返回结果");
                });
            }
        });
    }

    void close() { closed = true; }
}
