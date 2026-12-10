package local.bh3.server19probe;

import android.app.Activity;
import org.json.JSONArray;
import org.json.JSONObject;
import local.bh3.server19probe.editor.EditorSession;

final class SaveEditorScreen {
    interface Backend extends EditorSession.Backend {
        JSONArray sources() throws Exception;
        JSONObject load(String sourceId) throws Exception;
        JSONObject create(long uid, String templateKind) throws Exception;
        JSONObject apply(JSONObject account, JSONObject operation) throws Exception;
        void save(JSONObject account) throws Exception;
        void close() throws Exception;
    }

    private final Activity activity;
    private final int previousOrientation;
    private final EditorSession session;

    SaveEditorScreen(Activity activity, Backend backend, Runnable exit) {
        this.activity = activity;
        previousOrientation = activity.getRequestedOrientation();
        session = new EditorSession(activity, backend, () -> {
            activity.setRequestedOrientation(previousOrientation);
            exit.run();
        });
    }

    void show() {
        activity.setRequestedOrientation(android.content.pm.ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
        session.show();
    }
    void close() { session.close(); }
    void destroy() { session.destroy(); }
    void render() { session.render(); }
}
