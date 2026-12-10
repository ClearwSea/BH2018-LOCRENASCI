package local.bh3.server19probe.editor;

import android.view.View;
import android.widget.*;
import org.json.JSONObject;
import java.util.*;
import static local.bh3.server19probe.editor.SaveModel.*;
import static local.bh3.server19probe.editor.Ui.*;

final class Cabins {
    final View root;
    private final Editor editor;
    private final Ui ui;
    private final SaveModel m;
    private final TextView maxAll,error;
    private final List<Panel> panels=new ArrayList<>();
    private final List<Runnable> facilityBindings=new ArrayList<>();

    Cabins(Editor editor) {
        this.editor=editor;ui=editor.ui;m=editor.model;
        LinearLayout content=editor.content();
        LinearLayout intro=ui.card(content,"");
        LinearLayout heading=ui.row();
        ui.weight(heading,ui.title("家园与枢纽"));
        maxAll=ui.button("全部设施一键满级",true,this::maxAll);
        heading.addView(maxAll);
        intro.addView(heading);
        error=ui.text("",12,ERROR);
        content.addView(error);
        ui.space(content,15);
        for(int id=3;id<=5;id++) panels.add(new Panel(content,id));
        LinearLayout dorm=ui.card(content,"宿舍设施");
        for (JSONObject facility:list(m.serverCatalog.optJSONArray("facilities"))) {
            int type=id(facility), max=facility.optInt("max");
            LinearLayout row=ui.row();
            ui.weight(row,ui.text(name(facility),14,TEXT));
            Ui.Numeric level=ui.new Numeric(1,()->1,()->max);
            row.addView(level.box,ui.size(72,-2));
            row.addView(ui.button("保存",false,()->{
                if(level.valid()) editor.apply(name(facility),Collections.singletonList(
                    AccountView.operation("dorm_facility","type",type,"level",(int)level.value())));
            }));
            dorm.addView(row);
            facilityBindings.add(()->level.set(obj(m.current,"dormFacilityLevels").optInt(key(type),1)));
        }
        root=ui.scroll(content);
        refresh();
    }

    private static JSONObject metadata(SaveModel m,int id) {return obj(obj(m.data,"cabins"),key(id));}

    private static int maxKey(JSONObject object) {
        int max=1;
        Iterator<String> keys=object.keys();
        while(keys.hasNext()) max=Math.max(max,Integer.parseInt(keys.next()));
        return max;
    }

    private static boolean unlocked(SaveModel m,int level,JSONObject tech) {
        int avatar=tech.optInt("avatar");
        JSONObject character=avatar==0?null:m.avatar(avatar);
        return level>=tech.optInt("level") && (character==null||
                (character.optBoolean("unlocked")&&character.optInt("lv")>=tech.optInt("avatarLevel")));
    }

    static int bonus(SaveModel m) {
        int bonus=0;
        int level=m.cabin(4).optInt("lv");
        for(JSONObject tech:list(metadata(m,4).optJSONArray("tech")))
            if(unlocked(m,level,tech)) bonus+=tech.optInt("bonus");
        return bonus;
    }

    private void maxAll() {
        if(!maxAll.isEnabled()) return;
        editor.edit("家园全部设施已满级",()->{
            for(Panel panel:panels) panel.commit(panel.maxLevel,panel.maxGrade);
            updateSkillLimit();
        });
    }

    private void updateSkillLimit() {
        long old=m.captain().optLong("skillLimit");
        put(m.captain(),"skillLimit",Math.max(old,50+bonus(m)));
    }

    void refresh() {
        facilityBindings.forEach(Runnable::run);
        int required=1;
        boolean allMax=true;
        for(Panel panel:panels) {
            panel.bind();
            required=Math.max(required,panel.levels.optInt(key(panel.maxLevel)));
            allMax &= panel.state().optInt("lv")==panel.maxLevel && panel.state().optInt("grade")==panel.maxGrade;
        }
        boolean allowed=m.capLevel()>=required;
        ui.enabled(maxAll,allowed&&!allMax);
        showText(error,"全部设施满级需舰长达到 Lv."+required);
        error.setVisibility(allowed?View.GONE:View.VISIBLE);
    }

    private final class Panel {
        final int id,maxLevel,maxGrade;
        final JSONObject meta,levels,grades;
        final Ui.Numeric level,grade;
        final TextView save,validation;
        final List<Runnable> techBindings=new ArrayList<>();

        Panel(LinearLayout content,int id) {
            this.id=id;
            meta=metadata(m,id);
            levels=obj(meta,"levels");grades=obj(meta,"grades");
            maxLevel=maxKey(levels);maxGrade=maxKey(grades);
            LinearLayout card=ui.card(content,name(meta));
            level=ui.new Numeric(state().optInt("lv"),()->1,()->grades.optInt(key((int)gradeValue()),maxLevel));
            field(card,"等级",level);
            grade=ui.new Numeric(state().optInt("grade"),()->1,()->maxGrade);
            field(card,"扩建",grade);
            validation=ui.text("",12,ERROR);
            card.addView(validation);
            save=ui.button("保存舱室",false,()->{
                if(!reason().isEmpty()) return;
                if(level.value()==state().optInt("lv")&&grade.value()==state().optInt("grade")) return;
                editor.edit(name(meta)+" · Lv."+level.value()+"，扩建 "+grade.value(),()->{
                    commit((int)level.value(),(int)grade.value());
                    updateSkillLimit();
                });
            });
            card.addView(save);
            TextView fold=ui.text("▸ 科技",15,TEXT);
            ui.padding(fold,0,9);
            LinearLayout techPanel=ui.column();
            techPanel.setVisibility(View.GONE);
            fold.setOnClickListener(v->{
                boolean show=techPanel.getVisibility()!=View.VISIBLE;
                techPanel.setVisibility(show?View.VISIBLE:View.GONE);
                showText(fold,show?"▾ 科技":"▸ 科技");
            });
            card.addView(fold);card.addView(techPanel);
            for(JSONObject tech:list(meta.optJSONArray("tech"))) {
                LinearLayout row=ui.row();
                ui.weight(row,ui.text(name(tech),13,TEXT));
                TextView status=ui.text("",11,MUTED);
                row.addView(status);
                techPanel.addView(row);ui.space(techPanel,4);
                techBindings.add(()->showText(status,unlocked(m,state().optInt("lv"),tech)?"已解锁":
                        "需舱室 Lv."+tech.optInt("level")+
                        (tech.optInt("avatarLevel")>0?"、角色 Lv."+tech.optInt("avatarLevel"):"")));
            }
            ui.watch(level.input,this::validate);
            ui.watch(grade.input,this::validate);
        }

        JSONObject state() { return m.cabin(id); }
        long gradeValue() {return grade==null?state().optInt("grade"):grade.value();}
        void bind() {
            grade.set(state().optInt("grade"));
            level.set(state().optInt("lv"));
            validate();
            techBindings.forEach(Runnable::run);
        }
        String reason() {
            if(!level.valid()||!grade.valid()) return "等级须在扩建上限内";
            if(level.value()<state().optInt("lv")||grade.value()<state().optInt("grade")) return "舱室等级与扩建只能提升";
            int required=levels.optInt(key((int)level.value()));
            if(level.value()>state().optInt("lv")&&m.capLevel()<required) return "需舰长达到 Lv."+required;
            return "";
        }
        void commit(int level,int grade) {
            put(state(),"lv",level);put(state(),"grade",grade);
        }
        void validate() {
            level.validate();
            String message=reason();
            showText(validation,message);
            validation.setVisibility(message.isEmpty()?View.GONE:View.VISIBLE);
            ui.enabled(save,message.isEmpty());
        }
        void field(LinearLayout card,String name,Ui.Numeric number) {
            LinearLayout row=ui.row();
            row.addView(ui.text(name,15,TEXT));
            ui.space(row,5);
            row.addView(number.box,ui.size(120,-2));
            card.addView(row);ui.space(card,6);
        }
    }
}

