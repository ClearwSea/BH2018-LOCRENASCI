package local.bh3.server19probe;

import android.content.Context;
import android.os.Bundle;
import android.util.Log;
import android.widget.Switch;

public final class GmProbeLauncher extends IntegratedActivity {
    static final String GM_DESCRIPTION = "进游戏内发物品、调资源、改商店与开训练场";
    private static boolean registered;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (!registered) {
            getApplication().registerActivityLifecycleCallbacks(new GmProbeProvider());
            registered = true;
        }
    }

    Switch createGmSwitch() {
        Switch toggle = new Switch(this);
        toggle.setContentDescription("游戏内 GM 浮窗");
        toggle.setChecked(GmProbeProvider.enabled(this));
        toggle.setOnCheckedChangeListener((button, checked) -> {
            getSharedPreferences(GmProbeProvider.PREFS, Context.MODE_PRIVATE)
                    .edit().putBoolean(GmProbeProvider.ENABLED, checked).apply();
            Log.i("BH3GmViewProbe", "SETTING " + checked);
        });
        return toggle;
    }
}
