package local.bh3.server19probe.editor;

import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.*;
import static local.bh3.server19probe.editor.Ui.*;
import static local.bh3.server19probe.editor.SaveModel.*;

final class Inventory {
    private final Editor editor;
    private final Ui ui;
    private final SaveModel m;
    private final List<Runnable> packUpdates=new ArrayList<>();
    private final Map<Integer,Integer> packLimits=new HashMap<>();
    private ArtRows<Integer> gearRows;
    private EditText gearSearch,materialSearch;
    private final ArtRows.Row[] materialRows=new ArtRows.Row[5];
    private List<JSONObject> filtered=new ArrayList<>();
    private List<String> categories;
    private String category="全部";
    private int page,selected;
    private TextView prev,next,pageLabel,materialName,apply,plus10,plus100;
    private Ui.Numeric quantity;
    private LinearLayout materialEdit;

    Inventory(Editor editor) {
        this.editor=editor;ui=editor.ui;m=editor.model;
        for(JSONObject meta:list(m.serverCatalog.optJSONArray("materialdata")))
            packLimits.put(meta.optInt("ID"),meta.optInt("quantityLimit"));
    }

    View equipment() {
        LinearLayout panel=editor.content();
        LinearLayout toolbar=ui.row();
        gearSearch=ui.input("","搜索装备",false);
        ui.weight(toolbar,gearSearch);
        ui.space(toolbar,8);
        toolbar.addView(ui.button("添加装备",true,this::addGear));
        panel.addView(toolbar);
        ui.space(panel,11);
        gearRows=new ArtRows<>(editor,78,(row,instance)->{
            JSONObject gear=m.gear(instance);
            JSONObject meta=m.gearMeta(gear);
            JSONObject owner=m.owner(instance);
            int stars=meta.optInt(gear.optBoolean("max")?"maxStars":"stars");
            String detail=stars+"★ · Lv."+gear.optInt("lv")+(gear.optBoolean("locked")?" · 已保护":"");
            if(owner!=null) detail+="\n持有："+name(owner);
            row.labels(name(meta),detail,"",TEXT,false);
            editor.art.bind(row.icon,editor.itemPath(meta),false,ui.px(48));
            row.action("编辑",()->gearFields(meta,instance,null));
        });
        panel.addView(gearRows.list,new LinearLayout.LayoutParams(-1,0,1));
        ui.watch(gearSearch,this::refreshEquipment);
        refreshEquipment();
        return panel;
    }

    void refreshEquipment() {
        List<Integer> instances=new ArrayList<>();
        m.bag().keys().forEachRemaining(key->{
            int id=Integer.parseInt(key);
            if(matches(name(m.gearMeta(m.gear(id))),gearSearch.getText().toString())) instances.add(id);
        });
        Collections.sort(instances);
        gearRows.set(instances);
    }

    private void addGear() {
        Ui.Sheet sheet=ui.sheet("添加装备");
        List<String> options=Arrays.asList("全部","武器","圣痕");
        ArtRows.Picker<JSONObject> picker=new ArtRows.Picker<>(editor,"搜索装备",options,(query,filter)->{
            List<JSONObject> rows=new ArrayList<>();
            for(JSONObject item:m.catalog) if(item.optBoolean("gear")
                    && matches(name(item),query) && (filter==0||options.get(filter).equals(item.optString("cat")))) rows.add(item);
            return rows;
        },(row,item)->{
            row.labels(name(item),item.optInt("stars")+"★","",TEXT,false);
            editor.art.bind(row.icon,editor.itemPath(item),false,ui.px(48));
            row.action("选择",()->gearFields(item,0,sheet));
        });
        sheet.content.addView(picker.root);
        sheet.show();
    }

    private void gearFields(JSONObject meta,int instance,Ui.Sheet parent) {
        JSONObject existing=instance==0?null:m.gear(instance);
        List<JSONObject> forms=m.gearForms(meta);
        if(forms.isEmpty()) {
            Toast.makeText(editor.activity,"缺少这件装备的资料",Toast.LENGTH_SHORT).show();
            return;
        }
        int[] formIndex={0};
        List<String> stars=new ArrayList<>();
        for(int i=0;i<forms.size();i++) {
            JSONObject form=forms.get(i);
            if(form.optInt("ID")==id(meta)) formIndex[0]=i;
            stars.add(form.optInt("rarity")+"★ · 最高 Lv."+form.optInt("maxLv"));
        }
        Ui.Sheet sheet=ui.sheet(existing==null?"添加装备":"编辑装备");
        LinearLayout card=ui.card(sheet.content,name(meta));
        java.util.function.IntSupplier cap=()->forms.get(formIndex[0]).optInt("maxLv",1);
        int defaultLevel=existing==null?1:existing.optInt("lv");
        Ui.Numeric level=ui.new Numeric(defaultLevel,()->1,cap::getAsInt);
        LinearLayout starRow=ui.row();
        ui.weight(starRow,ui.text("星级",14,TEXT));
        TextView starChoice=ui.choice(stars.get(formIndex[0]));
        starRow.addView(starChoice);
        card.addView(starRow);
        ui.space(card,5);
        ui.enabled(starChoice,forms.size()>1);
        field(card,"等级",level);
        boolean room=existing!=null||m.bag().length()<m.captain().optLong("capacity");
        TextView action=ui.button(existing==null?"添加装备":"保存装备",true,()->{
            if(!room||!level.valid()) return;
            JSONObject form=forms.get(formIndex[0]);
            int target=form.optInt("ID");
            AccountView.ensureGearMetadata(m,"武器".equals(meta.optString("cat"))?"weapon":"stigmata",target);
            editor.edit((existing==null?"添加装备 ":"编辑装备 ")+name(meta),()->{
                JSONObject gear=m.gear(instance);
                if(gear==null) gear=m.gear(m.addGear(m.current,m.item(target),false));
                if(target!=id(gear)||level.value()!=gear.optInt("lv")) put(gear,"exp",0);
                put(gear,"id",target);
                put(gear,"lv",level.value());
            });
            sheet.close();
            if(parent!=null) parent.close();
        });
        Runnable validate=()->{
            level.validate();
            ui.enabled(action,room&&level.valid());
        };
        ui.watch(level.input,validate);
        starChoice.setOnClickListener(v->ui.choose(starChoice,stars,index->{
            formIndex[0]=index;
            showText(starChoice,stars.get(index)+"  ⌄");
            level.set(Math.max(1,Math.min(level.value(),cap.getAsInt())));
            validate.run();
        }));
        validate.run();
        if(!room) card.addView(ui.text("装备仓库已满",12,ERROR));
        card.addView(action);
        if(existing!=null) {
            ui.space(card,8);
            int slot=m.ownerSlot(instance);
            boolean locked=existing.optBoolean("locked");
            String protection=locked?"解除保护锁":"设置保护锁";
            card.addView(ui.button(protection,false,()->{
                editor.edit(protection+" "+name(meta),()->put(m.gear(instance),"locked",!locked));
                sheet.close();
            }));
            ui.space(card,5);
            if(slot==0||locked)
                card.addView(ui.text(slot==0?"这件武器正在穿戴":"先解除保护锁再删除",12,ERROR));
            TextView delete=ui.button("删除装备",false,()->editor.confirm("删除 "+name(meta)+"？","删除装备",()->{
                editor.edit("删除装备 "+name(meta),()->{
                    JSONObject owner=m.owner(instance);
                    if(owner!=null) put(m.avatar(id(owner)),"slot"+slot,0);
                    m.bag().remove(key(instance));
                });
                sheet.close();
            }));
            ui.enabled(delete,slot!=0&&!locked);
            card.addView(delete);
        }
        sheet.show();
    }

    private void field(LinearLayout box,String label,Ui.Numeric field) {
        LinearLayout row=ui.row();
        ui.weight(row,ui.text(label,14,TEXT));
        row.addView(field.box,ui.size(120,-2));
        box.addView(row);
        ui.space(box,5);
    }

    View materials() {
        LinearLayout panel=editor.content();
        LinearLayout packs=ui.card(panel,"常用材料包");
        for(JSONObject pack:list(m.data.optJSONArray("gmMaterialPacks"))) {
            List<JSONObject> items=list(pack.optJSONArray("items"));
            String label="添加 "+name(pack)+" ×1";
            LinearLayout row=ui.row();
            LinearLayout labels=ui.column();
            labels.addView(ui.text(name(pack),13,TEXT));
            TextView amount=ui.text("",12,MUTED);
            labels.addView(amount);
            ui.weight(row,labels);
            ui.space(row,5);
            TextView add=ui.button("添加",false,()->{
                JSONObject values=packValues(items);
                if(values.length()>0) editor.apply(label,Collections.singletonList(AccountView.operation("materials","values",values)));
            });
            row.addView(add);
            packs.addView(row);
            ui.space(packs,5);
            packUpdates.add(()->{
                boolean full=packValues(items).length()==0;
                int added=Collections.frequency(m.changes(),label);
                showText(amount,"已添加 "+added+" 份"+(full?" · 已达上限":""));
                ui.enabled(add,!full);
            });
        }
        LinearLayout card=ui.card(panel,"材料");
        materialSearch=ui.input("","搜索材料",false);
        card.addView(materialSearch);
        ui.space(card,8);
        Set<String> cats=new LinkedHashSet<>();
        cats.add("全部");
        for(JSONObject item:m.catalog) if(isMaterial(item)) cats.add(item.optString("cat"));
        categories=new ArrayList<>(cats);
        TextView menu=ui.choice(category);
        menu.setOnClickListener(v->ui.choose(menu,categories,i->{
            category=categories.get(i);showText(menu,category+"  ⌄");
            page=0;selected=0;refreshMaterials();
        }));
        boolean compact=ui.compact;
        card.addView(menu,ui.size(-2,compact?27:32));
        ui.space(card,compact?5:8);
        for(int i=0;i<5;i++) {
            ArtRows.Row row=new ArtRows.Row(editor,compact?34:44);
            if(compact) ui.padding(row.card,12,4);
            row.icon.setLayoutParams(ui.size(compact?28:34,compact?28:34));
            row.action.setVisibility(View.GONE);
            card.addView(row.root);
            materialRows[i]=row;
        }
        LinearLayout nav=ui.row();
        prev=ui.button("上一页",false,()->{page--;selected=0;bindMaterials();});
        next=ui.button("下一页",false,()->{page++;selected=0;bindMaterials();});
        pageLabel=ui.text("",14,TEXT);
        pageLabel.setGravity(Gravity.CENTER);
        nav.addView(prev);ui.weight(nav,pageLabel);nav.addView(next);card.addView(nav);
        ui.space(card,compact?5:12);
        materialEdit=ui.column();
        card.addView(materialEdit);
        materialName=ui.title("");
        materialEdit.addView(materialName);
        quantity=ui.new Numeric(0,()->0,()->selected==0?0:materialLimit(m.item(selected)));
        field(materialEdit,"数量",quantity);
        LinearLayout actions=ui.row();
        plus10=ui.button("+10",false,()->increment(10));
        plus100=ui.button("+100",false,()->increment(100));
        actions.addView(plus10);ui.space(actions,8);actions.addView(plus100);ui.space(actions,8);
        apply=quantity.apply("设置数量",true,value->setMaterial(selected,(int)value));
        actions.addView(apply);
        ui.watch(quantity.input,this::bindMaterialShortcuts);
        materialEdit.addView(actions);
        ui.watch(materialSearch,()->{page=0;selected=0;refreshMaterials();});
        refreshMaterials();
        ScrollView scroll=ui.scroll(panel);
        return scroll;
    }

    private JSONObject packValues(List<JSONObject> items) {
        JSONObject values=new JSONObject();
        for(JSONObject item:items) {
            int id=id(item), owned=count(id);
            long next=Math.min(packLimits.getOrDefault(id,0),values.optLong(key(id),owned)+item.optInt("num"));
            if(next>owned) put(values,key(id),next);
        }
        return values;
    }

    private boolean isMaterial(JSONObject item) { return !item.optBoolean("gear")&&!"服装".equals(item.optString("cat")); }
    private int materialLimit(JSONObject item) { int limit=item.optInt("limit");return limit>0?limit:9999; }
    private int count(int id) { return m.material().optInt(key(id)); }

    void refreshMaterials() {
        for(Runnable update:packUpdates) update.run();
        filtered=new ArrayList<>();
        for(JSONObject item:m.catalog)
            if(isMaterial(item) && (category.equals("全部")||category.equals(item.optString("cat")))
                    && matches(name(item),materialSearch.getText().toString())) filtered.add(item);
        bindMaterials();
    }

    private void bindMaterials() {
        int pages=Math.max(1,(filtered.size()+4)/5);
        page=Math.max(0,Math.min(pages-1,page));
        int start=page*5,end=Math.min(start+5,filtered.size());
        boolean hasSelection=false;
        for(int i=start;i<end;i++) if(id(filtered.get(i))==selected) hasSelection=true;
        if(!hasSelection) selected=start<end?id(filtered.get(start)):0;
        for(int i=0;i<materialRows.length;i++) {
            ArtRows.Row row=materialRows[i];
            row.root.setVisibility(start+i<end?View.VISIBLE:View.INVISIBLE);
            if(start+i>=end) continue;
            JSONObject item=filtered.get(start+i);
            int id=id(item);
            row.labels(name(item),"",key(count(id)),MUTED,false);
            row.card.setBackground(ui.shape(id==selected?0xff1c3548:INPUT,id==selected?CYAN:LINE,8));
            editor.art.bind(row.icon,editor.itemPath(item),false,ui.px(34));
            row.card.setOnClickListener(v->{selected=id;highlightMaterials();bindMaterialField();});
        }
        showText(pageLabel,"第 "+(page+1)+" / "+pages+" 页");
        ui.enabled(prev,page>0);ui.enabled(next,page+1<pages);
        bindMaterialField();
    }

    private void highlightMaterials() {
        for(int i=0;i<5&&page*5+i<filtered.size();i++) {
            boolean active=id(filtered.get(page*5+i))==selected;
            materialRows[i].card.setBackground(ui.shape(active?0xff1c3548:INPUT,active?CYAN:LINE,8));
        }
    }

    private void bindMaterialField() {
        materialEdit.setVisibility(selected==0?View.GONE:View.VISIBLE);
        if(selected==0) return;
        showText(materialName,name(m.item(selected)));
        quantity.set(count(selected));
        ui.enabled(apply,quantity.valid());
        bindMaterialShortcuts();
    }

    private void bindMaterialShortcuts() {
        boolean canAdd=selected!=0 && materialDraft()<materialLimit(m.item(selected));
        ui.enabled(plus10,canAdd);
        ui.enabled(plus100,canAdd);
    }

    private long materialDraft() {
        return quantity.valid()?quantity.value():count(selected);
    }

    private void increment(int amount) {
        if(selected==0) return;
        quantity.set(Math.min(materialLimit(m.item(selected)),materialDraft()+amount));
    }

    private void setMaterial(int id,int value) {
        if(value==count(id)) return;
        editor.edit(name(m.item(id))+"："+count(id)+" → "+value,()->put(m.material(),key(id),value));
    }

}
