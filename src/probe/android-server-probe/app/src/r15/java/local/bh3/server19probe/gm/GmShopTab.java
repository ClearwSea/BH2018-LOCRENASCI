package local.bh3.server19probe.gm;

import android.app.AlertDialog;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.*;

final class GmShopTab {
    final LinearLayout view;
    private final GmUi ui;
    private final GmData data;
    private final GmArtwork art;
    private final TextView[] areas=new TextView[3];
    private final List<TextView> groupButtons=new ArrayList<>();
    private final List<ShelfRow> rows=new ArrayList<>();
    private final String[][] groups={{"双枪","太刀","重炮","大剑","十字架"},{"圣痕套装","散件圣痕"},{"置换空间"}};
    private final int[] selected=new int[3];
    private final ScrollView scroll;
    private int area;

    GmShopTab(GmUi ui,GmData data,GmArtwork art) {
        this.ui=ui; this.data=data; this.art=art;
        view=ui.col(); ui.pad(view,10);
        LinearLayout options=ui.row();
        HorizontalScrollView navigation=new HorizontalScrollView(ui.activity);
        navigation.setHorizontalScrollBarEnabled(false);
        navigation.setFillViewport(true);
        navigation.addView(options,new FrameLayout.LayoutParams(-2,-1));
        ui.add(view,navigation,-1,32);
        LinearLayout top=ui.row(); ui.add(options,top,-2,-1);
        String[] names={"武器货架","圣痕货架","置换空间货架"};
        for(int i=0;i<names.length;i++) {
            final int a=i;
            areas[i]=ui.button(names[i],()->{area=a; refresh();});
            ui.add(top,areas[i],-2,-1); ui.gap(top,6);
        }
        ui.gap(options,6);
        LinearLayout sub=ui.row(); ui.add(options,sub,-2,-1);
        for(int a=0;a<groups.length;a++) for(int g=0;g<groups[a].length;g++) {
            final int shelf=a, group=g;
            TextView button=ui.button(groups[a][g],()->{selected[shelf]=group; refresh();});
            button.setTag(a); button.setPadding(ui.px(6),0,ui.px(6),0);
            LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-2,ui.px(26)); p.rightMargin=ui.px(5);
            sub.addView(button,p); groupButtons.add(button);
        }
        ui.gap(view,7); ui.line(view);
        LinearLayout content=ui.col(); scroll=ui.scroll(view,content);
        for(JSONObject slot:data.slots) {
            ShelfRow row=new ShelfRow(slot); rows.add(row);
            LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,ui.px(60)); p.topMargin=ui.px(8);
            content.addView(row.view,p);
        }
        data.observers.add(this::refresh);
        refresh();
    }

    private void refresh() {
        String group=groups[area][selected[area]];
        for(int i=0;i<areas.length;i++) ui.style(areas[i],i==area);
        for(TextView b:groupButtons) {
            b.setVisibility((int)b.getTag()==area?View.VISIBLE:View.GONE);
            ui.chip(b,group.contentEquals(b.getText()));
        }
        for(ShelfRow row:rows) {
            boolean visible=group.equals(row.slot.optString("group"));
            row.view.setVisibility(visible?View.VISIBLE:View.GONE);
            if(visible) row.refresh();
        }
        scroll.scrollTo(0,0);
    }

    private List<JSONObject> pieces(JSONObject choice) {
        List<JSONObject> out=new ArrayList<>();
        if(choice==null) return out;
        JSONArray items=choice.optJSONArray("items");
        for(int i=0;items!=null&&i<items.length();i++) {
            int id=items.optInt(i);
            JSONObject row=data.byId.get(data.roots.optInt(Integer.toString(id),id));
            if(row!=null) out.add(row);
        }
        out.sort(Comparator.comparingInt(row->row.optInt("baseType")));
        return out;
    }

    private String name(JSONObject slot,JSONObject choice,List<JSONObject> pieces) {
        if(choice==null) return "空货架";
        String title=choice.optString("title");
        if("圣痕套装".equals(slot.optString("group"))) return title.replaceFirst("\\s*[(（][上中下][)）]\\s*$","");
        return pieces.isEmpty()?title:pieces.get(0).optString("name",title);
    }

    private final class ShelfRow {
        final JSONObject slot;
        final LinearLayout view;
        final ImageView[] icons=new ImageView[3];
        final TextView title, change;
        ShelfRow(JSONObject slot) {
            this.slot=slot;
            view=ui.row(); ui.pad(view,12); view.setBackground(ui.shape(GmUi.CARD,GmUi.EDGE,10));
            LinearLayout artRow=ui.row(); ui.add(view,artRow,124,-1);
            for(int i=0;i<icons.length;i++) {
                icons[i]=new ImageView(ui.activity);
                icons[i].setScaleType(ImageView.ScaleType.FIT_CENTER);
                ui.add(artRow,icons[i],27,27); ui.gap(artRow,2);
            }
            title=ui.title(""); title.setGravity(Gravity.CENTER);
            ui.weight(view,title,1);
            change=ui.button("更换",this::pick); ui.add(view,change,48,31);
        }
        void refresh() {
            boolean available=data.section("slots").has(slot.optString("key"));
            JSONObject choice=available ? data.choice(slot).optJSONObject(data.target(slot)) : null;
            List<JSONObject> pieces=pieces(choice);
            title.setText(slot.optString("title")+"\n"+(available ? name(slot,choice,pieces) : "暂未开放"));
            ui.enabled(change,available);
            for(int i=0;i<icons.length;i++) {
                icons[i].setVisibility(i<pieces.size()?View.VISIBLE:View.GONE);
                if(i<pieces.size()) art.bind(icons[i],data.icon(pieces.get(i),false),ui.px(30));
            }
        }
        void pick() {
            Set<String> occupied=new HashSet<>();
            for(JSONObject other:data.slots)
                if(other!=slot&&other.optString("group").equals(slot.optString("group"))) occupied.add(data.target(other));
            JSONObject group=data.choice(slot);
            List<String> keys=new ArrayList<>();
            group.keys().forEachRemaining(key->{if(!occupied.contains(key)) keys.add(key);});
            LinearLayout picker=ui.col(); ui.pad(picker,10);
            EditText search=ui.input("","搜索商品",false); ui.add(picker,search,-1,34);
            ListView list=new ListView(ui.activity); ui.add(picker,list,-1,150);
            List<String> matches=new ArrayList<>();
            BaseAdapter adapter=new BaseAdapter() {
                public int getCount() { return matches.size(); }
                public String getItem(int index) { return matches.get(index); }
                public long getItemId(int index) { return index; }
                public View getView(int index,View recycled,ViewGroup parent) {
                    TextView t=recycled==null?ui.label("",13,GmUi.TEXT):(TextView)recycled;
                    ui.pad(t,9);
                    JSONObject option=group.optJSONObject(getItem(index));
                    t.setText(name(slot,option,pieces(option))); return t;
                }
            };
            list.setAdapter(adapter);
            Runnable filter=()->{
                String query=search.getText().toString().trim().toLowerCase(Locale.ROOT);
                matches.clear();
                for(String key:keys) {
                    JSONObject option=group.optJSONObject(key);
                    if(name(slot,option,pieces(option)).toLowerCase(Locale.ROOT).contains(query)) matches.add(key);
                }
                adapter.notifyDataSetChanged();
            };
            ui.watch(search,filter); filter.run();
            picker.setBackgroundColor(GmUi.FIELD);
            AlertDialog dialog=new AlertDialog.Builder(ui.activity).setTitle("更换"+slot.optString("title"))
                .setView(picker).setNegativeButton("取消",null).create();
            list.setOnItemClickListener((parent,v,index,id)->{
                String key=slot.optString("key");
                JSONObject active=data.section("slots");
                if(!active.has(key)) { data.refresh(); return; }
                data.commands.send(GmCommands.command("replace","slot",key,"target",matches.get(index),
                        "expected",active.optString(key)),data::accept);
                refresh(); dialog.dismiss();
            });
            dialog.show();
        }
    }
}

