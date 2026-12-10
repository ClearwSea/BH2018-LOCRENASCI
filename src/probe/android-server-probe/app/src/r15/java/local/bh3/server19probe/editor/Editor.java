package local.bh3.server19probe.editor;

import android.view.*;
import android.widget.*;
import org.json.JSONObject;
import java.util.*;
import java.util.function.*;
import static local.bh3.server19probe.editor.SaveModel.*;
import static local.bh3.server19probe.editor.Ui.*;

final class Editor {
    final android.app.Activity activity;
    final EditorSession session;
    final Ui ui;
    final ArtCache art;
    final SaveModel model;
    final LinearLayout root;
    private final FrameLayout body;
    private final View[] pages=new View[6];
    private final Runnable[] updates=new Runnable[6];
    private final TextView[] tabs=new TextView[6];
    private final TextView subtitle,status,diff,undo,save;
    private int active=-1;
    private Valkyries valks;

    Editor(android.app.Activity activity, ArtCache art, EditorSession session, SaveModel model) {
        this.session=session;
        this.activity=activity;
        this.art=art;
        ui=new Ui(activity);
        this.model=model;
        root=ui.column();
        root.setFocusableInTouchMode(true);
        root.setBackgroundColor(BG);
        LinearLayout head=ui.row();
        head.setBackgroundColor(BAR);
        ui.padding(head,13,8);
        LinearLayout labels=ui.column();
        labels.addView(ui.title("存档编辑器"));
        ui.space(labels,3);
        subtitle=ui.text("",12,MUTED);
        labels.addView(subtitle);
        ui.weight(head,labels);
        head.addView(ui.button("存档来源",false,session::sources));
        head.addView(ui.button("返回",false,session::close));
        root.addView(head,ui.size(-1,ui.compact?51:61));
        line(root);
        LinearLayout nav=ui.row();
        nav.setBackgroundColor(BAR);
        ui.padding(nav,4,4);
        String[] titles={"舰长","女武神","装备","材料","关卡与深渊","家园"};
        for(int i=0;i<titles.length;i++) {
            final int tab=i;
            tabs[i]=ui.button(titles[i],false,()->select(tab));
            tabs[i].setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX,ui.px(13));
            nav.addView(tabs[i],new LinearLayout.LayoutParams(0,ui.px(32),titles[i].length()+2));
        }
        root.addView(nav,ui.size(-1,ui.compact?39:44));
        line(root);
        body=new FrameLayout(activity);
        root.addView(body,new LinearLayout.LayoutParams(-1,0,1));
        line(root);
        LinearLayout footer=ui.row();
        footer.setBackgroundColor(BAR);
        ui.padding(footer,13,6);
        status=ui.text("",12,0xff24d7a0);
        ui.weight(footer,status);
        diff=ui.button("查看修改",false,this::diff);
        undo=ui.button("撤回",false,()-> {if(session.undo()) syncAll();});
        save=ui.button("保存存档",true,this::diff);
        footer.addView(diff);ui.space(footer,8);
        footer.addView(undo);ui.space(footer,8);
        footer.addView(save);
        root.addView(footer,ui.size(-1,ui.compact?42:46));
        select(0);
    }

    private void line(LinearLayout box) {
        View rule=new View(activity);
        rule.setBackgroundColor(LINE);
        box.addView(rule,ui.size(-1,1));
    }

    LinearLayout content() {
        LinearLayout panel=ui.column();
        ui.padding(panel,ui.compact?10:13,ui.compact?7:11);
        return panel;
    }

    private void select(int index) {
        if(active==index) return;
        if(active>=0) pages[active].setVisibility(View.GONE);
        active=index;
        if(pages[index]==null) {
            switch(index) {
                case 0: pages[index]=captain(); break;
                case 1:
                    valks=new Valkyries(this);
                    pages[index]=valks.root;
                    updates[index]=valks::refresh;
                    break;
                case 2:
                    Inventory gear=new Inventory(this);
                    pages[index]=gear.equipment();
                    updates[index]=gear::refreshEquipment;
                    break;
                case 3:
                    Inventory materials=new Inventory(this);
                    pages[index]=materials.materials();
                    updates[index]=materials::refreshMaterials;
                    break;
                case 4:
                    Progress progress=new Progress(this);
                    pages[index]=ui.scroll(progress.root);
                    updates[index]=progress::refresh;
                    break;
                case 5:
                    Cabins cabins=new Cabins(this);
                    pages[index]=cabins.root;
                    updates[index]=cabins::refresh;
                    break;
                default: throw new AssertionError(index);
            }
            body.addView(pages[index],new FrameLayout.LayoutParams(-1,-1));
        }
        pages[index].setVisibility(View.VISIBLE);
        for(int i=0;i<tabs.length;i++) {
            tabs[i].setBackground(ui.shape(i==active?ACTIVE:BAR,0,8));
            tabs[i].setTextColor(i==active?0xff7cd8ff:MUTED);
            if(i==active) ui.bold(tabs[i]); else tabs[i].setTypeface(android.graphics.Typeface.DEFAULT);
            tabs[i].setSelected(i==active);
        }
        if(updates[index]!=null) updates[index].run();
        status();
    }

    boolean back() { return active==1 && valks.back(); }

    void edit(String label,Runnable commit) {
        session.edit(label,commit);
    }

    void apply(String label, List<JSONObject> operations) {
        session.apply(label,operations);
    }

    void syncAll() {
        for(Runnable update:updates) if(update!=null) update.run();
        status();
    }

    private void status() {
        int count=model.changes().size();
        showText(subtitle,model.current.optString("name"));
        showText(status,count==0?(session.dirty()?"新建存档尚未保存":"已读取"):"未保存 · "+count+" 项修改");
        status.setTextColor(count==0?0xff24d7a0:0xffff9c29);
        ui.enabled(diff,canSave());
        int steps=model.undoCount();
        showText(undo,steps==0?"撤回":"撤回 ("+steps+")");
        ui.enabled(undo,steps>0);
        ui.enabled(save,canSave());
    }

    private boolean canSave() { return session.dirty(); }

    private void diff() {
        if(!canSave()) return;
        Ui.Sheet sheet=ui.sheet("确认保存修改");
        if(model.changes().isEmpty()) sheet.content.addView(ui.text("保存新建存档",14,TEXT));
        int index=1;
        for(String change:model.changes()) {
            LinearLayout card=ui.card(sheet.content,"");
            card.addView(ui.text(index++ + ". "+change,14,TEXT));
        }
        LinearLayout actions=ui.row();
        actions.addView(ui.button("放弃修改",false,()->{
            session.discard();
            syncAll();
            sheet.close();
        }));
        ui.weight(actions,new View(activity));
        TextView saveButton=ui.button("保存存档",true,()->{sheet.close(); session.save();});
        ui.enabled(saveButton,canSave());
        actions.addView(saveButton);
        sheet.content.addView(actions);
        sheet.show();
    }

    private View captain() {
        LinearLayout container=content();
        LinearLayout card=ui.card(container,"舰长资料与资源");
        List<Runnable> bind=new ArrayList<>();
        captainNumber(card,"舰长编号","uid",()->1,()->UINT,bind);
        captainText(card,"昵称","nickname",bind);
        captainText(card,"签名","signature",bind);
        captainNumber(card,"舰长等级","lv",this::minimumLevel,()->80,bind);
        captainNumber(card,"水晶","hcoin",()->0,()->UINT,bind);
        captainNumber(card,"金币","scoin",()->0,()->100000000,bind);
        captainNumber(card,"体力","stamina",()->0,()->999,bind);
        captainNumber(card,"友情点","friends",()->0,()->100000,bind);
        captainNumber(card,"技能点","skill",()->0,()->model.captain().optLong("skillLimit"),bind);
        captainNumber(card,"技能点上限","skillLimit",()->Math.max(50+Cabins.bonus(model),model.captain().optLong("skill")),()->UINT,bind);
        captainNumber(card,"装备容量","capacity",()->model.capacityFloor(model.capLevel()),()->UINT,bind);
        updates[0]=()->bind.forEach(Runnable::run);
        updates[0].run();
        return ui.scroll(container);
    }

    private int minimumLevel() {
        int max=1,min=1;
        for(JSONObject valk:model.avatars)
            if(model.avatar(id(valk)).optBoolean("unlocked")) max=Math.max(max,model.avatar(id(valk)).optInt("lv"));
        for(int i=1;i<=80;i++) {
            if(obj(model.data,"captainCaps").optInt(key(i))>=max) { min=i;break; }
        }
        for(int i=3;i<=5;i++) {
            int level=model.cabin(i).optInt("lv");
            if(level>1) min=Math.max(min,obj(obj(obj(model.data,"cabins"),key(i)),"levels").optInt(key(level)));
        }
        return min;
    }

    private void captainText(LinearLayout card,String label,String key,List<Runnable> bind) {
        LinearLayout row=ui.row();
        ui.weight(row,ui.text(label,15,TEXT));
        TextView value=ui.text("",15,TEXT);
        row.addView(value);
        ui.padding(row,0,6);
        card.addView(row);
        bind.add(()->showText(value,model.captain().optString(key).isEmpty()?"未设置":model.captain().optString(key)));
    }

    private void captainNumber(LinearLayout card,String label,String key,LongSupplier min,LongSupplier max,List<Runnable> bind) {
        Ui.Numeric n=ui.new Numeric(model.captain().optLong(key),min,max);
        LinearLayout row=ui.row();
        ui.weight(row,ui.text(label,15,TEXT));
        row.addView(n.box,ui.size(120,-2));
        ui.space(row,8);
        TextView apply=n.apply("应用",false,value->{
            long old=model.captain().optLong(key);
            if(old==value) return;
            edit(label+"："+old+" → "+value,()->{
                put(model.captain(),key,value);
                if(key.equals("lv")) put(model.captain(),"capacity",Math.max(model.captain().optLong("capacity"),model.capacityFloor((int)value)));
            });
        });
        row.addView(apply);
        ui.space(card,6);
        card.addView(row);
        bind.add(()->{ n.set(model.captain().optLong(key));ui.enabled(apply,n.valid()); });
    }

    ImageView icon(int size) {
        ImageView v=new ImageView(activity);
        v.setScaleType(ImageView.ScaleType.FIT_CENTER);
        v.setLayoutParams(ui.size(size,size));
        return v;
    }

    String itemPath(JSONObject item) {
        return item.optString("icon",obj(model.data,"images").optString(name(item)));
    }

    void confirm(String question,String action,Runnable onConfirm) {
        new android.app.AlertDialog.Builder(activity).setTitle(question)
            .setNegativeButton("取消",null).setPositiveButton(action,(d,w)->onConfirm.run()).show();
    }
}

