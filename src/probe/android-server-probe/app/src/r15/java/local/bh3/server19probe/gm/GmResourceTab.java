package local.bh3.server19probe.gm;

import org.json.JSONArray;
import java.util.ArrayList;
import java.util.List;
import android.widget.*;
import android.view.View;
import org.json.JSONObject;
import java.util.Locale;

final class GmResourceTab {
    final LinearLayout view;
    private final GmUi ui;
    private final GmData data;
    private final String[] names={"水晶","金币","体力"};
    private final long[] max={4294967295L,100000000,999};
    private final long[] values=new long[3];
    private final String[] fields={"hcoin","scoin","stamina"};
    private final TextView[] balances=new TextView[3];
    private final EditText[] inputs=new EditText[3];

    GmResourceTab(GmUi ui,GmData data) {
        this.ui=ui; this.data=data;
        view=ui.col(); LinearLayout content=ui.col(); ui.pad(content,10); ui.scroll(view,content);
        LinearLayout card=ui.card(12); ui.add(content,card,-1,-2); ui.add(card,ui.title("资源调整"),-1,21);
        String[][] labels={{"+2800","+10000"},{"+10万","+100万"},{"补满","+100","清空"}};
        long[][] delta={{2800,10000},{100000,1000000},{0,100,0}};
        for(int i=0;i<3;i++) {
            final int index=i;
            LinearLayout row=ui.row(); ui.add(card,row,-1,34);
            balances[i]=ui.label(names[i],12,GmUi.DIM); ui.add(row,balances[i],-2,-1); ui.spring(row);
            for(int j=0;j<labels[i].length;j++) {
                final int button=j;
                ui.gap(row,8);
                ui.add(row,ui.button(labels[i][j],()->{
                    long next=index==2&&button!=1?(button==0?160:0):Math.min(max[index],values[index]+delta[index][button]);
                    apply(index,next);
                }),-2,26);
            }
        }
        for(int i=0;i<3;i++) {
            final int index=i;
            LinearLayout row=ui.row(); ui.add(card,row,-1,52);
            ui.add(row,ui.title(names[i]),-2,-1); ui.spring(row);
            LinearLayout field=ui.col(); ui.add(row,field,110,-2);
            EditText input=ui.input("","",true); inputs[i]=input;
            input.setContentDescription(names[i]); ui.add(field,input,-1,31);
            TextView range=ui.label("",10,GmUi.DIM); ui.add(field,range,-1,18); ui.gap(row,8);
            TextView apply=ui.button("应用",()->apply(index,GmUi.integer(input,max[index]))); ui.add(row,apply,-2,26);
            Runnable validate=()->{
                boolean valid=GmUi.integer(input,max[index])>=0;
                range.setText((valid?"范围 ":"输入整数 ")+"0–"+max[index]);
                range.setTextColor(valid?GmUi.DIM:GmUi.RED); ui.enabled(apply,valid);
            };
            ui.watch(input,validate); validate.run();
        }
        ui.gap(content,8);
        LinearLayout materials=ui.card(12); ui.add(content,materials,-1,-2);
        ui.add(materials,ui.title("常用材料包"),-1,24);
        List<View> rows=new ArrayList<>();
        data.observers.add(() -> {
            JSONObject resources=data.section("resources");
            for(int i=0;i<fields.length;i++) {
                values[i]=resources.optLong(fields[i]);
                balances[i].setText(balance(i));
                inputs[i].setText(Long.toString(values[i]));
            }
            for(View row:rows) materials.removeView(row);
            rows.clear();
            JSONArray presets=data.state.optJSONArray("presets");
            if(presets==null) return;
            for(JSONObject pack:GmData.objects(presets)) {
                LinearLayout row=ui.row(); ui.add(materials,row,-1,36); rows.add(row);
                ui.add(row,ui.label(pack.optString("name"),12,GmUi.TEXT),-2,-1);
                ui.spring(row);
                ui.add(row,ui.button("获取",()->data.commands.send(
                        GmCommands.command("replenish","group",pack.optString("id")),
                        reply->{
                            data.accept(reply);
                            if(reply.optBoolean("already_full")) ui.toast("已达上限");
                            else if(reply.has("added_total")) ui.toast("已提供 "+reply.optLong("added_total")+" 个材料");
                            else ui.toast(reply.optString("message","材料数量已刷新"));
                        })),-2,28);
            }
        });
    }

    private String balance(int i) {
        return names[i]+"（当前 "+(i==1?String.format(Locale.US,"%,d",values[i]):values[i]+(i==2?"/160":""))+"）";
    }
    private void apply(int index,long value) {
        if(value<0 || !data.section("resources").has(fields[index])) return;
        data.commands.send(GmCommands.command("resources","field",fields[index],"value",value),data::accept);
    }
}
