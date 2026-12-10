package local.bh3.server19probe.gm;

import android.app.Activity;
import android.graphics.Color;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.content.Context;
import android.widget.*;
import org.json.JSONObject;

public final class GmOverlayController {
    private final Activity activity;
    private final Runnable exit, trainingOpened;
    private final GmUi ui;
    private final GmCommands commands;
    private LinearLayout window;
    private FrameLayout body;
    private GmArtwork artwork;
    private GmData data;
    private GmSupplyTab supply;
    private GmLabTab lab;
    private final View[] pages=new View[6];
    private final TextView[] tabs=new TextView[6];
    private int active=-1;
    private static final String[] NAMES={"发物品","调资源","改商店","深渊与战场","补给","虚拟训练场"};

    public GmOverlayController(Activity activity,java.util.function.Function<String,String> mailbox,Runnable onExitToLaunch,Runnable onTrainingOpened) {
        this.activity=activity;
        this.exit=onExitToLaunch;
        this.trainingOpened=onTrainingOpened;
        ui=new GmUi(activity);
        commands=new GmCommands(ui,mailbox);
    }

    public View createPanel() {
        if (window != null) return window;
        window=ui.col();
        window.setBackground(ui.shape(GmUi.BG,GmUi.BORDER,12));
        window.setClipToOutline(true);
        window.setFocusableInTouchMode(true);
        window.setOnKeyListener((view,key,event) -> {
            if (key != KeyEvent.KEYCODE_BACK || event.getAction() != KeyEvent.ACTION_UP) return false;
            exit.run();
            return true;
        });
        LinearLayout header=ui.row();
        ui.gap(header,12); ui.add(header,ui.title("内建 GM"),-2,-1); ui.spring(header);
        ui.add(header,ui.button("收起",exit),-2,26); ui.gap(header,12);
        ui.add(window,header,-1,40); ui.line(window);
        LinearLayout nav=ui.row(); ui.gap(nav,9);
        for(int i=0;i<tabs.length;i++) {
            final int index=i;
            tabs[i]=ui.button(NAMES[i],()->showTab(index));
            ui.enabled(tabs[i],false);
            ui.add(nav,tabs[i],-2,28); ui.gap(nav,3);
        }
        ui.add(window,nav,-1,37); ui.line(window);
        body=new FrameLayout(activity); ui.weight(window,body,1);
        try {
            data=new GmData(activity,commands); artwork=new GmArtwork(activity);
        } catch(java.io.IOException|org.json.JSONException ex) {
            android.util.Log.e("GmOverlay","Cannot load GM catalog",ex);
            TextView message=ui.label("物品资料读取失败",13,GmUi.RED);
            message.setGravity(Gravity.CENTER); body.addView(message,new FrameLayout.LayoutParams(-1,-1));
        }
        return window;
    }

    public void open() {
        if(data==null) return;
        commands.send(GmCommands.command("battle_state"),
            reply->showInitialTab(reply.optJSONObject("battle")),message->showInitialTab(null));
    }

    private void showInitialTab(JSONObject battle) {
        for(TextView tab:tabs) ui.enabled(tab,true);
        showTab(battle!=null&&battle.optBoolean("active")?5:0,battle);
    }

    private void showTab(int index) { showTab(index,null); }

    private void showTab(int index,JSONObject battle) {
        if(data==null||active==index) return;
        hideKeyboard();
        if(active>=0) pages[active].setVisibility(View.GONE);
        if(active==5) lab.stopPolling();
        if(pages[index]==null) {
            switch(index) {
                case 0: pages[index]=new GmGrantTab(ui,data,artwork).view; break;
                case 1: pages[index]=new GmResourceTab(ui,data).view; break;
                case 2: pages[index]=new GmShopTab(ui,data,artwork).view; break;
                case 3: pages[index]=new GmBattleTab(ui,data,artwork).view; break;
                case 4: supply=new GmSupplyTab(ui,data,artwork); pages[index]=supply.view; break;
                default: lab=new GmLabTab(ui,commands,trainingOpened); pages[index]=lab.view;
            }
            body.addView(pages[index],new FrameLayout.LayoutParams(-1,-1));
        }
        pages[index].setVisibility(View.VISIBLE);
        if(index==0 || index==1 || index==2 || index==3) data.refresh();
        if(index==4) supply.refresh();
        if(index==5) {
            if(battle==null) lab.refresh();
            else lab.bindState(battle);
        }
        active=index;
        for(int i=0;i<tabs.length;i++) {
            ui.style(tabs[i],i==index);
            if(i!=index) { tabs[i].setBackgroundColor(Color.TRANSPARENT); tabs[i].setTextColor(GmUi.DIM); }
        }
    }

    private void hideKeyboard() {
        if(window==null) return;
        View focused=window.findFocus();
        if(focused instanceof EditText) {
            InputMethodManager ime=(InputMethodManager)activity.getSystemService(Context.INPUT_METHOD_SERVICE);
            if(ime!=null) ime.hideSoftInputFromWindow(focused.getWindowToken(),0);
            window.requestFocus();
        }
    }

    public void destroy() {
        hideKeyboard();
        if(lab!=null) lab.stopPolling();
        commands.close();
        if(artwork!=null) artwork.close();
    }
}
