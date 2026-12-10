package local.bh3.server19probe.editor;

import android.app.Dialog;
import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.ColorDrawable;
import android.text.*;
import android.util.TypedValue;
import android.view.*;
import android.widget.*;
import java.util.function.LongSupplier;
import java.util.function.LongConsumer;
import java.util.function.Consumer;

final class Ui {
    static final int BG=0xff131b27, BAR=0xff101722, CARD=0xff182231, INPUT=0xff101620;
    static final int LINE=0xff2a3a50, BORDER=0xff395474, TEXT=0xffe6eef9, MUTED=0xff94a9c3;
    static final int CYAN=0xff36bcec, ACTIVE=0xff142e40, ERROR=0xffffa49d;
    final Context context;
    final float scale;
    final boolean compact;

    Ui(Context context) {
        this.context=context;
        android.util.DisplayMetrics display=context.getResources().getDisplayMetrics();
        int width=Math.min(display.widthPixels,display.heightPixels);
        int height=Math.max(display.widthPixels,display.heightPixels);
        compact=height<width*1.94f;
        scale=width/360f;
    }

    int px(float n) { return Math.round(n*scale); }
    LinearLayout.LayoutParams size(int w,int h) {
        return new LinearLayout.LayoutParams(w<0?w:px(w),h<0?h:px(h));
    }
    GradientDrawable shape(int color,int edge,int radius) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(px(radius));
        if(edge!=0) bg.setStroke(Math.max(1, px(1)),edge);
        return bg;
    }
    void padding(View view,int h,int v) { view.setPadding(px(h),px(v),px(h),px(v)); }
    LinearLayout column() {
        LinearLayout v=new LinearLayout(context);
        v.setOrientation(LinearLayout.VERTICAL);
        return v;
    }
    LinearLayout row() {
        LinearLayout v=new LinearLayout(context);
        v.setGravity(Gravity.CENTER_VERTICAL);
        return v;
    }
    void weight(LinearLayout row,View view) {
        row.addView(view,new LinearLayout.LayoutParams(0,-2,1));
    }
    void space(LinearLayout column,int n) {
        column.addView(new View(context),size(column.getOrientation()==1?1:n,column.getOrientation()==1?n:1));
    }
    TextView text(String value,int size,int color) {
        TextView t=new TextView(context);
        t.setTextSize(TypedValue.COMPLEX_UNIT_PX,px(size));
        t.setTextColor(color);
        t.setText(value);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setIncludeFontPadding(false);
        return t;
    }
    TextView title(String value) {
        TextView t=text(value,15,TEXT);
        bold(t);
        return t;
    }
    void bold(TextView t) { t.setTypeface(Typeface.DEFAULT,Typeface.BOLD); }
    TextView button(String name,boolean primary,Runnable click) {
        TextView b=text(name,13,TEXT);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(px(29));
        padding(b,8,4);
        style(b,primary);
        b.setOnClickListener(v->click.run());
        b.setFocusable(true);
        b.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, android.view.accessibility.AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host,info);
                info.setClassName(Button.class.getName());
            }
        });
        return b;
    }
    void style(TextView b,boolean primary) {
        b.setTextColor(primary?0xff071823:TEXT);
        b.setBackground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(0x338bdcff),
            shape(primary?CYAN:CARD,primary?0:BORDER,8),null));
        b.setTypeface(Typeface.DEFAULT,primary?Typeface.BOLD:Typeface.NORMAL);
    }
    static void showText(TextView view,String value) {
        if(!android.text.TextUtils.equals(view.getText(),value)) view.setText(value);
    }
    void enabled(View v,boolean on) {
        if(v.isEnabled()!=on) v.setEnabled(on);
        float alpha=on?1f:.48f;
        if(v.getAlpha()!=alpha) v.setAlpha(alpha);
    }
    LinearLayout card(LinearLayout parent,String heading) {
        LinearLayout c=column();
        padding(c,compact?10:13,compact?8:12);
        c.setBackground(shape(CARD,LINE,11));
        LinearLayout.LayoutParams p=size(-1,-2);
        p.bottomMargin=px(compact?6:10);
        parent.addView(c,p);
        if(!heading.isEmpty()) { c.addView(title(heading)); space(c,8); }
        return c;
    }
    ScrollView scroll(View child) {
        ScrollView s=new ScrollView(context);
        s.setFillViewport(false);
        s.addView(child,new ScrollView.LayoutParams(-1,-2));
        return s;
    }
    EditText input(String value,String hint,boolean numeric) {
        EditText e=new EditText(context);
        e.setSingleLine(true);
        e.setInputType(numeric?InputType.TYPE_CLASS_NUMBER:InputType.TYPE_CLASS_TEXT);
        e.setTextColor(TEXT);
        e.setHintTextColor(MUTED);
        e.setTextSize(TypedValue.COMPLEX_UNIT_PX,px(13));
        e.setBackground(shape(INPUT,LINE,8));
        padding(e,10,5);
        e.setMinHeight(px(34));
        e.setText(value);
        e.setHint(hint);
        return e;
    }
    void watch(EditText e,Runnable action) {
        e.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) { action.run(); }
            public void afterTextChanged(Editable text) {}
        });
    }
    static long number(EditText e) {
        try { return Long.parseLong(e.getText().toString()); }
        catch(NumberFormatException invalid) { return Long.MIN_VALUE; }
    }
    final class Numeric {
        final LinearLayout box=column();
        final EditText input;
        final TextView range=text("",11,MUTED);
        final LongSupplier low,high;
        Numeric(long value,LongSupplier low,LongSupplier high) {
            this.low=low; this.high=high;
            input=input(Long.toString(value),"",true);
            box.addView(input,size(-1,-2));
            box.addView(range);
            watch(input,this::validate);
            validate();
        }
        long value() { return number(input); }
        boolean valid() { return value()>=low.getAsLong() && value()<=high.getAsLong(); }
        void validate() {
            long a=low.getAsLong(), b=high.getAsLong();
            showText(range,"范围 "+a+(a==b?"":"–"+b));
            range.setTextColor(valid()?MUTED:ERROR);
        }
        void set(long n) { if(value()!=n) input.setText(Long.toString(n)); validate(); }
        TextView apply(String label,boolean primary,LongConsumer action) {
            TextView b=button(label,primary,()-> { if(valid()) action.accept(value()); });
            Runnable sync=()->enabled(b,valid());
            watch(input,sync);
            sync.run();
            return b;
        }
    }

    TextView choice(String value) {
        TextView t=button(value+"  ⌄",false,()->{});
        t.setBackground(shape(INPUT,LINE,8));
        return t;
    }

    void choose(View anchor,java.util.List<String> values,Consumer<Integer> select) {
        PopupMenu popup=new PopupMenu(context,anchor);
        for(int i=0;i<values.size();i++) popup.getMenu().add(0,i,i,values.get(i));
        popup.setOnMenuItemClickListener(item->{select.accept(item.getItemId());return true;});
        popup.show();
    }

    Sheet sheet(String heading) { return new Sheet(heading); }
    final class Sheet {
        final Dialog dialog=new Dialog(context);
        final LinearLayout content=column();
        Sheet(String heading) {
            dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            LinearLayout panel=column();
            panel.setBackground(shape(BG,BORDER,15));
            LinearLayout head=row();
            padding(head,13,10);
            weight(head,title(heading));
            head.addView(button("关闭",false,dialog::dismiss));
            panel.addView(head);
            padding(content,13,10);
            ScrollView scroll=scroll(content);
            int max=context.getResources().getDisplayMetrics().heightPixels*3/4;
            panel.addView(new FrameLayout(context) {
                @Override protected void onMeasure(int w,int h) {
                    super.onMeasure(w,MeasureSpec.makeMeasureSpec(Math.min(max,MeasureSpec.getSize(h)),MeasureSpec.AT_MOST));
                }
            },size(-1,-2));
            ((FrameLayout)panel.getChildAt(1)).addView(scroll,new FrameLayout.LayoutParams(-1,-2));
            dialog.setContentView(panel);
        }
        void show() {
            dialog.show();
            Window w=dialog.getWindow();
            w.setBackgroundDrawable(new ColorDrawable(0));
            w.setGravity(Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);
            w.setLayout(px(334),-2);
            w.setDimAmount(.68f);
            w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        }
        void close() { dialog.dismiss(); }
    }
}

