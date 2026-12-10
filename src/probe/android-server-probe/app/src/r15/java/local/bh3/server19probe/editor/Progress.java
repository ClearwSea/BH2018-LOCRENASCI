package local.bh3.server19probe.editor;

import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;
import java.util.function.IntConsumer;
import static local.bh3.server19probe.editor.SaveModel.*;
import static local.bh3.server19probe.editor.Ui.*;

final class Progress {
    final LinearLayout root;
    private final Editor e;
    private final Ui ui;
    private final SaveModel m;
    private final List<JSONObject> chapters,groups,missions;
    private List<JSONObject> visibleStages=Collections.emptyList(),visibleMissions=Collections.emptyList();
    private final TextView main,extra,chapter,difficulty,stage,state,cycle,mission,group,abyssSave,abyssError;
    private final LinearLayout difficultyRow;
    private final TextView sakuraSave,sakuraError;
    private final ImageView chapterArt,sakuraArt;
    private final Ui.Numeric floor;
    private boolean external;
    private int mainIndex,extraIndex,diff=1,stageIndex,cycleIndex=1,missionIndex,groupIndex;
    private final boolean compact;
    private final int upper,coverWidth;
    private static final int PANEL=CARD;
    private static final List<String> DIFFICULTIES=Arrays.asList("普通","困难","噩梦");

    Progress(Editor editor) {
        e=editor;ui=e.ui;m=e.model;
        compact=ui.compact;
        upper=compact?132:173;
        coverWidth=Math.round(upper*324f/456f);
        chapters=list(m.story.optJSONArray("chapters"));
        groups=new ArrayList<>();
        missions=list(m.story.optJSONArray("story"));
        root=ui.column();
        ui.padding(root,10,8);
        CoverPanel story=new CoverPanel();
        chapterArt=story.cover;
        LinearLayout switcher=ui.row();
        main=ui.button("主线",true,()->setExternal(false));
        extra=ui.button("外传",false,()->setExternal(true));
        switcher.addView(main,ui.size(-2,compact?24:29));ui.space(switcher,3);switcher.addView(extra,ui.size(-2,compact?24:29));
        story.fields.addView(switcher);
        chapter=selector(story.fields,"章节");
        difficultyRow=field(story.fields,"难度");
        difficulty=ui.choice("");
        difficultyRow.addView(difficulty,ui.size(-2,compact?24:29));
        stage=selector(story.fields,"关卡");
        state=ui.text("",12,MUTED);
        ui.space(story.fields,compact?2:5);story.fields.addView(state);
        chapter.setOnClickListener(v->select(chapter,external?m.extraChapters:chapters,i->{
            if(external) extraIndex=i;else mainIndex=i;
            stageIndex=0;bindChapter();
        }));
        difficulty.setOnClickListener(v->ui.choose(difficulty,DIFFICULTIES,i->{diff=i+1;stageIndex=0;bindChapter();}));
        stage.setOnClickListener(v->select(stage,visibleStages,i->{stageIndex=i;bindStage();}));
        story.action("解锁到所选关卡",false,()->applyStages(0));
        story.action("本章全满星",false,()->applyStages(1));
        story.action("全部满星",true,()->applyStages(2));

        CoverPanel sakura=new CoverPanel();
        sakuraArt=sakura.cover;
        sakura.fields.addView(ui.title("樱色轮回"));
        cycle=selector(sakura.fields,"轮回");
        mission=selector(sakura.fields,"主线任务");
        cycle.setOnClickListener(v->ui.choose(cycle,Arrays.asList("第 1 轮回","第 2 轮回","第 3 轮回","第 4 轮回"),i->{
            cycleIndex=i+1;missionIndex=0;bindSakura();
        }));
        mission.setOnClickListener(v->select(mission,visibleMissions,i->{missionIndex=i;bindSakura();}));
        sakuraError=ui.text("",11,ERROR);
        sakura.fields.addView(sakuraError);
        sakuraSave=sakura.action("切换至所选任务",true,()->{
            if(!sakuraBlocker().isEmpty()) return;
            JSONObject task=visibleMissions.get(missionIndex);
            e.apply("樱色轮回 · "+name(task),Collections.singletonList(
                    AccountView.operation("sakura_set_part","cycle",cycleIndex,"story_id",id(task))));
        });

        LinearLayout abyss=ui.card(root,"深渊");
        LinearLayout abyssRow=ui.row();
        LinearLayout inputs=ui.column();
        ui.weight(abyssRow,inputs);
        group=selector(inputs,"段位");
        group.setOnClickListener(v->select(group,groups,i->{groupIndex=i;bindGroup();}));
        LinearLayout floorRow=field(inputs,"层数");
        floor=ui.new Numeric(1,()->1,()->groups.isEmpty()?1:groups.get(groupIndex).optInt("maxFloor"));
        floorRow.addView(floor.box,ui.size(72,-2));
        abyss.addView(abyssRow);
        abyssSave=ui.button("保存深渊进度",true,()->{
            String blocker=abyssBlocker();
            if(!floor.valid()||!blocker.isEmpty()) {
                bindAbyssValidation();
                return;
            }
            int id=id(groups.get(groupIndex)), n=(int)floor.value();
            e.apply("深渊进度 · "+name(groups.get(groupIndex))+" 第 "+n+" 层",Collections.singletonList(
                    AccountView.operation("abyss_set","group",id,"floor",n)));
        });
        abyssRow.addView(abyssSave);
        abyssError=ui.text("",11,ERROR);
        abyss.addView(abyssError);
        if(compact) ui.padding(abyss,10,7);
        ui.watch(floor.input,this::bindAbyssValidation);
        refresh();
    }

    private final class CoverPanel {
        final ImageView cover=new ImageView(e.activity);
        final LinearLayout fields=ui.column(), actions=ui.row();
        CoverPanel() {
            LinearLayout card=ui.column();
            card.setBackground(ui.shape(PANEL,LINE,11));
            card.setForeground(ui.shape(0,LINE,11));
            card.setClipToOutline(true);
            int stroke=Math.max(1,ui.px(1));
            card.setPadding(stroke,stroke,stroke,stroke);
            LinearLayout.LayoutParams cardSize=ui.size(-1,-2);
            cardSize.bottomMargin=ui.px(7);
            root.addView(card,cardSize);
            FrameLayout artworkArea=new FrameLayout(e.activity);
            cover.setScaleType(ImageView.ScaleType.CENTER_CROP);
            artworkArea.addView(cover,new FrameLayout.LayoutParams(ui.px(coverWidth),-1,Gravity.RIGHT));
            View fade=new View(e.activity);
            fade.setBackground(new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,new int[]{PANEL,0xa0182231,0x00182231}));
            artworkArea.addView(fade,new FrameLayout.LayoutParams(ui.px(coverWidth),-1,Gravity.RIGHT));
            View bottom=new View(e.activity);
            bottom.setBackground(new GradientDrawable(GradientDrawable.Orientation.BOTTOM_TOP,new int[]{PANEL,0x00182231}));
            artworkArea.addView(bottom,new FrameLayout.LayoutParams(ui.px(coverWidth),ui.px(29),Gravity.RIGHT|Gravity.BOTTOM));
            ui.padding(fields,11,compact?5:9);
            artworkArea.addView(fields,new FrameLayout.LayoutParams(ui.px(216),-1,Gravity.LEFT));
            card.addView(artworkArea,ui.size(-1,upper));
            actions.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            ui.padding(actions,8,5);
            card.addView(actions,ui.size(-1,compact?34:40));
        }
        TextView action(String label,boolean primary,Runnable run) {
            if(actions.getChildCount()>0) ui.space(actions,4);
            TextView button=ui.button(label,primary,run);
            actions.addView(button);
            return button;
        }
    }

    private LinearLayout field(LinearLayout parent,String label) {
        LinearLayout row=ui.row();
        row.addView(ui.text(label,14,TEXT));
        ui.space(row,5);ui.space(parent,compact?2:4);parent.addView(row);
        return row;
    }

    private TextView selector(LinearLayout panel,String label) {
        LinearLayout row=field(panel,label);
        TextView button=ui.choice("");
        button.setMaxLines(1);
        button.setEllipsize(android.text.TextUtils.TruncateAt.END);
        row.addView(button,ui.size(-2,compact?24:29));
        return button;
    }

    private void select(TextView view,List<JSONObject> options,IntConsumer action) {
        List<String> names=new ArrayList<>();
        for(JSONObject entry:options) names.add(name(entry));
        if(!names.isEmpty()) ui.choose(view,names,action::accept);
    }

    private void setExternal(boolean value) {
        if(external==value) return;
        external=value;stageIndex=0;bindChapter();
    }

    private List<JSONObject> stagesFor(int index,int difficulty) {
        if(external) return list(m.extraChapters.get(index).optJSONArray("stages"));
        int chapterId=id(chapters.get(index));
        List<JSONObject> rows=new ArrayList<>();
        for(JSONObject row:m.mainStages)
            if(row.optInt("chapter")==chapterId&&row.optInt("difficulty")==difficulty) rows.add(row);
        return rows;
    }

    private void bindChapter() {
        ui.style(main,!external);ui.style(extra,external);
        JSONObject current=external?m.extraChapters.get(extraIndex):chapters.get(mainIndex);
        showText(chapter,name(current)+"  ⌄");
        difficultyRow.setVisibility(external?View.GONE:View.VISIBLE);
        showText(difficulty,DIFFICULTIES.get(diff-1)+"  ⌄");
        String cover=external?current.optString("cover"):obj(m.data,"chapterCovers").optString(key(id(current)));
        e.art.bind(chapterArt,cover,false,ui.px(upper));
        visibleStages=stagesFor(external?extraIndex:mainIndex,diff);
        stageIndex=Math.max(0,Math.min(stageIndex,visibleStages.size()-1));
        bindStage();
    }

    private void bindStage() {
        if(visibleStages.isEmpty()) { showText(stage,"暂无关卡");showText(state,"");return; }
        JSONObject selected=visibleStages.get(stageIndex);
        showText(stage,name(selected)+"  ⌄");
        int stars=m.stages().optInt(key(id(selected)),-1);
        showText(state,stars<0?"未解锁":"已解锁 · "+stars+" 星");
    }

    private void applyStages(int action) {
        if(action!=2 && visibleStages.isEmpty()) return;
        List<JSONObject> affected=new ArrayList<>();
        if(action==2) {
            if(external) for(JSONObject chapter:m.extraChapters) affected.addAll(list(chapter.optJSONArray("stages")));
            else affected.addAll(m.mainStages);
        } else if(action==1) affected.addAll(visibleStages);
        String title=(external?"外传":"主线")+" · "+(action==0?"解锁到所选关卡":action==1?"本章全满星":"全部满星");
        JSONObject op;
        if(action==0) {
            op=AccountView.operation("story_unlock","stage_id",id(visibleStages.get(stageIndex)));
        } else {
            if(affected.isEmpty()) return;
            JSONArray ids=new JSONArray();
            for(JSONObject row:affected) ids.put(id(row));
            op=AccountView.operation("story_max_stars","stage_ids",ids);
        }
        e.apply(title,Collections.singletonList(op));
    }

    private void bindSakura() {
        showText(cycle,"第 "+cycleIndex+" 轮回  ⌄");
        visibleMissions=new ArrayList<>();
        JSONObject main=obj(m.data,"sakuraMain");
        for(JSONObject mission:missions) if(main.optInt(key(id(mission)))==cycleIndex) visibleMissions.add(mission);
        missionIndex=Math.max(0,Math.min(missionIndex,visibleMissions.size()-1));
        showText(mission,visibleMissions.isEmpty()?"无任务":name(visibleMissions.get(missionIndex))+"  ⌄");
        ui.enabled(mission,!visibleMissions.isEmpty());
        bindAvailability(sakuraSave,sakuraError,sakuraBlocker(),true);
        String path=obj(obj(m.data,"sakuraEntryCovers"),key(cycleIndex)).optString("file");
        e.art.bind(sakuraArt,path,false,ui.px(upper));
    }

    private String sakuraBlocker() {
        if(visibleMissions.isEmpty()) return "当前轮回没有可选任务";
        JSONObject catalog=m.serverCatalog.optJSONObject("sakura");
        String[] cycles={"cycle","second_cycle","third_cycle","fourth_cycle"};
        JSONObject cycleData=catalog==null?null:catalog.optJSONObject(cycles[cycleIndex-1]);
        int required=cycleData==null?0:cycleData.optInt("level");
        if(m.capLevel()<required) return "需舰长达到 Lv."+required;
        JSONObject runtime=m.current.optJSONObject("openworld_runtime");
        return runtime!=null&&!runtime.isNull("active")?"请先离开樱色轮回地图":"";
    }

    private String abyssBlocker() {
        if(groups.isEmpty() || m.capLevel()<25) return "需舰长达到 Lv.25";
        JSONObject runtime=m.current.optJSONObject("endless_runtime");
        return runtime!=null&&!runtime.isNull("active")?"请先结束深渊战斗":"";
    }

    private void bindAvailability(TextView action,TextView hint,String blocker,boolean valid) {
        showText(hint,blocker);
        hint.setVisibility(blocker.isEmpty()?View.GONE:View.VISIBLE);
        ui.enabled(action,valid&&blocker.isEmpty());
    }

    private void bindAbyssValidation() {
        bindAvailability(abyssSave,abyssError,abyssBlocker(),floor.valid());
    }

    private void bindGroup() {
        showText(group,groups.isEmpty()?"未解锁":name(groups.get(groupIndex))+"  ⌄");
        ui.enabled(group,!groups.isEmpty());
    }

    void refresh() {
        bindChapter();
        int savedMission=m.current.optInt("sakura");
        JSONObject world=m.current.optJSONObject("openworld_runtime");
        int savedCycle=world==null?1:world.optInt("cycle",1);
        cycleIndex=obj(m.data,"sakuraMain").optInt(key(savedMission),Math.max(1,Math.min(4,savedCycle)));
        missionIndex=0;
        bindSakura();
        for(int i=0;i<visibleMissions.size();i++) {
            int missionId=id(visibleMissions.get(i));
            if(missionId==savedMission || (savedMission==0 && world!=null
                    && !contains(world.optJSONArray("finished_stories"),missionId))) {
                missionIndex=i;
                break;
            }
        }
        bindSakura();
        groups.clear();
        groupIndex=0;
        for (JSONObject tier:list(m.serverCatalog.optJSONArray("endlessTiers"))) {
            if (m.capLevel()<tier.optInt("min") || m.capLevel()>tier.optInt("max")) continue;
            for (JSONObject g:list(m.serverCatalog.optJSONArray("endlessGroups"))) {
                if (g.optInt("tier")==id(tier)) groups.add(g);
            }
        }
        for(int i=0;i<groups.size();i++) if(id(groups.get(i))==m.current.optInt("abyssGroup")) groupIndex=i;
        bindGroup();
        floor.set(m.current.optInt("abyssFloor",1));
        bindAbyssValidation();
    }
}

