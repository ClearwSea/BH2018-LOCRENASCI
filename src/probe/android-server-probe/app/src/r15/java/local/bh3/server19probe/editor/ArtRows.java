package local.bh3.server19probe.editor;

import android.graphics.Typeface;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.util.function.Consumer;
import static local.bh3.server19probe.editor.Ui.*;

final class ArtRows<T> extends BaseAdapter {
    interface Bind<T> { void bind(Row row,T value); }
    static final class Row {
        final LinearLayout root, card;
        final ImageView icon;
        final TextView title,badge,description,action;
        Row(Editor editor,int height) {
            Ui ui=editor.ui;
            root=ui.column();
            card=ui.row();
            ui.padding(card,12,8);
            card.setBackground(ui.shape(CARD,LINE,11));
            LinearLayout.LayoutParams p=ui.size(-1,height);
            p.bottomMargin=ui.px(6);
            root.addView(card,p);
            icon=editor.icon(48);
            card.addView(icon);
            ui.space(card,12);
            LinearLayout text=ui.column();
            ui.weight(card,text);
            LinearLayout heading=ui.row();
            title=ui.title("");
            ui.weight(heading,title);
            badge=ui.text("",11,TEXT);
            ui.bold(badge);
            heading.addView(badge);
            text.addView(heading);
            description=ui.text("",12,MUTED);
            description.setMaxLines(2);
            text.addView(description);
            ui.space(card,6);
            action=ui.button("",false,()->{});
            card.addView(action);
            root.setTag(this);
        }
        void labels(String name,String detail,String rank,int color,boolean disabled) {
            showText(title,name);
            title.setTextColor(disabled?MUTED:TEXT);
            showText(badge,rank);
            badge.setTextColor(color);
            badge.setVisibility(rank.isEmpty()?View.GONE:View.VISIBLE);
            showText(description,detail);
            description.setVisibility(detail.isEmpty()?View.GONE:View.VISIBLE);
        }
        void action(String label,Runnable click) {
            showText(action,label);
            action.setOnClickListener(v->click.run());
            card.setOnClickListener(v->click.run());
        }
    }

    private final Editor editor;
    private final Bind<T> binder;
    private final int height;
    private List<T> values=Collections.emptyList();
    final ListView list;
    ArtRows(Editor editor,int height,Bind<T> binder) {
        this.editor=editor; this.height=height; this.binder=binder;
        list=new ListView(editor.activity);
        list.setDivider(null);
        list.setAdapter(this);
    }
    void set(List<T> updated) {
        values=updated;
        notifyDataSetChanged();
    }
    void refreshVisible() {
        int first=list.getFirstVisiblePosition();
        for(int i=0;i<list.getChildCount();i++) {
            Object tag=list.getChildAt(i).getTag();
            if(tag instanceof Row && first+i<values.size()) binder.bind((Row)tag,values.get(first+i));
        }
    }
    public int getCount() { return values.size(); }
    public T getItem(int position) { return values.get(position); }
    public long getItemId(int position) { return position; }
    public View getView(int position,View convert,ViewGroup parent) {
        Row row=convert==null?new Row(editor,height):(Row)convert.getTag();
        binder.bind(row,getItem(position));
        return row.root;
    }

    static final class Picker<T> {
        final LinearLayout root;
        final EditText search;
        private final Editor editor;
        private final ArtRows<T> rows;
        private final List<String> filters;
        private final java.util.function.BiFunction<String,Integer,List<T>> query;
        private final TextView prev,next,label;
        private int page, filter;

        Picker(Editor editor,String hint,List<String> filters,java.util.function.BiFunction<String,Integer,List<T>> query,Bind<T> binder) {
            this.editor=editor; this.query=query; this.filters=filters;
            Ui ui=editor.ui;
            root=ui.column();
            search=ui.input("",hint,false);
            root.addView(search);
            if(filters.size()>1) {
                TextView menu=ui.choice(filters.get(0));
                menu.setOnClickListener(v->ui.choose(menu,filters,i->{
                    filter=i; showText(menu,filters.get(i)+"  ⌄");page=0;refresh();
                }));
                ui.space(root,5);
                root.addView(menu);
            }
            ui.space(root,5);
            rows=new ArtRows<>(editor,58,binder);
            root.addView(rows.list,ui.size(-1,195));
            LinearLayout nav=ui.row();
            prev=ui.button("上一页",false,()->{page--;refresh();});
            next=ui.button("下一页",false,()->{page++;refresh();});
            label=ui.text("",13,TEXT);
            label.setGravity(Gravity.CENTER);
            nav.addView(prev);ui.weight(nav,label);nav.addView(next);
            root.addView(nav);
            ui.watch(search,()->{page=0;refresh();});
            refresh();
        }

        void refresh() {
            List<T> filtered=query.apply(search.getText().toString(),filter);
            int size=5;
            int pages=Math.max(1,(filtered.size()+size-1)/size);
            page=Math.max(0,Math.min(page,pages-1));
            int first=Math.min(page*size,filtered.size());
            rows.set(filtered.subList(first,Math.min(first+size,filtered.size())));
            rows.list.setSelection(0);
            showText(label,"第 "+(page+1)+" / "+pages+" 页");
            editor.ui.enabled(prev,page>0);
            editor.ui.enabled(next,page+1<pages);
        }
    }
}

