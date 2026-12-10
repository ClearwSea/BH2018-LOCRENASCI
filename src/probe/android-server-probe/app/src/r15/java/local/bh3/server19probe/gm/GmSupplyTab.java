package local.bh3.server19probe.gm;

import android.app.AlertDialog;
import android.graphics.Matrix;
import android.graphics.drawable.Drawable;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import java.util.*;
import org.json.*;

final class GmSupplyTab {
    final LinearLayout view;
    private final GmUi ui;
    private final GmData data;
    private final GmArtwork art;
    private final Channel expansion, precision;

    private static final String[][] ROTATIONS={
        {"E01","1.4","御神装·勿忘＋逆神巫女"},{"E02","1.5","处刑装·紫苑＋女武神·誓约"},
        {"E03","1.6","处刑装·紫苑＋樱火轮舞"},{"E04","1.7","异度黑核侵蚀＋银狼的黎明"},
        {"E05","1.8","神恩颂歌＋真炎幸魂"},{"E06","1.9","御神装·勿忘＋圣仪装·今样"},
        {"E07","2.0","处刑装·紫苑＋女武神·迅羽"},
        {"E08","2.1","影骑士·月轮＋女武神·迅羽"},{"E09","2.2","炽翎＋真炎幸魂"},
        {"E10","2.3","第六夜想曲＋白夜执事"},{"E11","2.4","处刑装·紫苑＋月下初拥"},
        {"P01","1.1","尼德霍格翼爪＋叶卡捷琳娜"},{"P02","1.4","仿灵刀·冰昙天＋塞西莉亚·沙尼亚特"},
        {"P03","1.5","犹大的誓约＋卡莲·誓约"},{"P04","1.5","仿犹大·血之拥抱＋克列欧博克拉"},
        {"P05","1.8","11th圣遗物＋卡莲·颂歌"},{"P06","1.8","雨后誓言＋叶卡捷琳娜"},
        {"P07","1.9","异型·赫尔之弓＋莎士比亚"},{"P08","1.9","仿灵刀·冰昙天＋莎士比亚"},
        {"P09","2.0","百鸟问天＋特斯拉·乐队"},{"P10","2.1","断光之努亚达＋莫奈"},
        {"P11","2.2","残火之鸢＋绯玉丸"},{"P12","2.3","幽色咏叹调＋浓姬"},
        {"P13","2.3","永暮双狼＋薛定谔·乐队"},{"P14","2.4","仿犹大·血之拥抱＋德古拉"}
    };

    GmSupplyTab(GmUi ui,GmData data,GmArtwork art) {
        this.ui=ui; this.data=data; this.art=art;
        view=ui.row(); ui.pad(view,10);
        expansion=new Channel(true); precision=new Channel(false);
        ui.weight(view,expansion.card,1); ui.gap(view,8); ui.weight(view,precision.card,1);
    }

    void refresh() {
        data.commands.send(GmCommands.command("supply_state"),this::accept);
    }

    private void accept(JSONObject reply) {
        JSONObject supply=reply.optJSONObject("result");
        if(supply==null) return;
        expansion.accept(supply);
        precision.accept(supply);
    }

    private final class Channel {
        final LinearLayout card, pending;
        final TextView current, pendingName, apply, choice, pity;
        final ImageView poster;
        final String title;
        final int channel;
        String key="";
        final String[][] rotations;
        final Set<String> available=new HashSet<>();
        int active, preview;

        Channel(boolean expansion) {
            title=expansion?"扩充补给":"精准补给";
            channel=expansion?5:3;
            rotations=Arrays.stream(ROTATIONS).filter(r->r[0].startsWith(expansion?"E":"P")).toArray(String[][]::new);
            active=-1;
            card=ui.card(8);
            LinearLayout header=ui.row(); ui.add(card,header,-1,27);
            ui.add(header,ui.title(title),-2,-1); ui.spring(header);
            ui.add(header,ui.button("抽取记录",this::history),-2,26);
            current=ui.label("",11,GmUi.DIM); ui.single(current); ui.add(card,current,-1,21);
            pending=ui.row(); pendingName=ui.label("",10,0xffffc780); ui.single(pendingName);
            ui.add(pending,pendingName,-1,-1); ui.add(card,pending,-1,17);
            poster=new CroppedPoster();
            poster.setBackground(ui.shape(GmUi.FIELD,0,8)); poster.setClipToOutline(true);
            ui.add(card,poster,-1,66); ui.gap(card,4);
            String[] options=Arrays.stream(rotations).map(r->r[1]+" · "+r[2]).toArray(String[]::new);
            choice=ui.choice(title+"轮换",options,preview,index->{preview=index; update();});
            ui.add(card,choice,-1,30);
            pity=ui.label("",11,GmUi.DIM); ui.add(card,pity,-1,23);
            ui.spring(card);
            apply=ui.button("切换补给",()->{
                String target=rotations[preview][0];
                new AlertDialog.Builder(ui.activity).setTitle("切换到"+rotations[preview][2]+"？")
                    .setMessage("保底次数和抽取记录继续累计。")
                    .setNegativeButton("取消",null)
                    .setPositiveButton("切换补给",(dialog,button)->data.commands.send(
                        GmCommands.command("supply_switch","channel",channel,"target",target,"expected",key),
                        GmSupplyTab.this::accept)).show();
            });
            ui.style(apply,true); ui.add(card,apply,-1,28); update();
        }

        void accept(JSONObject status) {
            if(status==null) return;
            JSONObject rotation=status.optJSONObject("rotation");
            if(rotation==null) return;
            key=rotation.optString(Integer.toString(channel));
            available.clear();
            for(JSONObject theme:GmData.objects(status.optJSONArray("themes")))
                if(theme.optInt("channel")==channel && theme.optBoolean("available")) available.add(theme.optString("key"));
            active=-1;
            for(int i=0;i<rotations.length;i++) if(rotations[i][0].equals(key)) active=i;
            if(active>=0) preview=active;
            JSONObject counts=status.optJSONObject("pity"), up=status.optJSONObject("up_pity");
            if(counts!=null && up!=null) pity.setText("保底 "+counts.optInt(Integer.toString(channel))+"/10 · "
                    +up.optInt(Integer.toString(channel))+"/"+(channel==3?50:100));
            update();
        }

        void update() {
            current.setText(active<0?"":("当前生效 · "+rotations[active][2]));
            ui.setChoice(choice,title+"轮换",rotations[preview][1]+" · "+rotations[preview][2]);
            pending.setVisibility(active==preview?View.GONE:View.VISIBLE);
            pendingName.setText("待切换 · "+rotations[preview][2]);
            art.bindSupply(poster,rotations[preview][0],ui.px(360));
            ui.enabled(apply,!key.isEmpty()&&active!=preview&&available.contains(rotations[preview][0]));
        }

        void history() { history(0); }

        void history(int page) {
            data.commands.send(GmCommands.command("supply_history","page",page),reply->{
                JSONObject history=reply.optJSONObject("result");
                if(history==null) return;
                LinearLayout contents=ui.col();
                ui.pad(contents,10);
                for(JSONObject row:GmData.objects(history.optJSONArray("rows"))) {
                    int itemId=row.optInt("item_id");
                    JSONObject item=data.byId.get(itemId);
                    StringBuilder line=new StringBuilder(row.optString("theme", "补给"));
                    line.append("\n").append(item==null ? Integer.toString(itemId) : item.optString("name"));
                    ui.add(contents,ui.label(line.toString(),12,GmUi.TEXT),-1,-2);
                }
                if(contents.getChildCount()==0) ui.add(contents,ui.label("暂无抽取记录",12,GmUi.DIM),-1,-2);
                ScrollView scroll=new ScrollView(ui.activity); scroll.setBackgroundColor(GmUi.BG); scroll.addView(contents);
                AlertDialog dialog=new AlertDialog.Builder(ui.activity).setTitle("抽取记录 · 第 "+(page+1)+" 页")
                    .setView(scroll).setNeutralButton("返回补给",null)
                    .setNegativeButton("上一页",(view,button)->history(page-1))
                    .setPositiveButton("下一页",(view,button)->history(page+1)).show();
                dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setEnabled(page>0);
                dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(page<19&&history.optBoolean("more"));
            });
        }
    }

    private final class CroppedPoster extends ImageView {
        CroppedPoster() { super(ui.activity); setScaleType(ScaleType.MATRIX); }
        @Override protected void onLayout(boolean changed,int l,int t,int r,int b) {
            super.onLayout(changed,l,t,r,b); crop();
        }
        @Override public void setImageDrawable(Drawable drawable) { super.setImageDrawable(drawable); crop(); }
        @Override public void setImageBitmap(android.graphics.Bitmap bitmap) { super.setImageBitmap(bitmap); crop(); }
        private void crop() {
            Drawable d=getDrawable();
            if(d==null||getWidth()==0||getHeight()==0) return;
            float cut=d.getIntrinsicWidth()*.25f;
            float scale=Math.max(getWidth()/(d.getIntrinsicWidth()-cut),getHeight()/(float)d.getIntrinsicHeight());
            Matrix m=new Matrix(); m.setScale(scale,scale);
            m.postTranslate(-cut*scale,(getHeight()-d.getIntrinsicHeight()*scale)/2);
            setImageMatrix(m);
        }
    }
}

