package local.bh3.server19probe.gm;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.text.Editable;
import android.text.TextWatcher;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import java.util.function.IntConsumer;

final class GmUi {
    static final int BG=0xff121a27, CARD=0xff192332, FIELD=0xff101722, EDGE=0xff29394f,
        BORDER=0xff395172, TEXT=0xffe6eef9, DIM=0xff94a9c3, BLUE=0xff34b9e8, INK=0xff071827,
        RED=0xffff9893;
    final Activity activity;
    final float unit;
    GmUi(Activity activity) {
        this.activity=activity;
        android.util.DisplayMetrics m=new android.util.DisplayMetrics();
        activity.getWindowManager().getDefaultDisplay().getRealMetrics(m);
        unit=Math.min(m.density, Math.min((Math.max(m.widthPixels,m.heightPixels)-24*m.density)/540f,
            (Math.min(m.widthPixels,m.heightPixels)-12*m.density)/331f));
    }
    int px(float n) { return Math.round(n*unit); }
    GradientDrawable shape(int color,int edge,int radius) {
        GradientDrawable d=new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(px(radius));
        if(edge!=0) d.setStroke(Math.max(1,px(1)),edge);
        return d;
    }
    LinearLayout col() { LinearLayout l=new LinearLayout(activity); l.setOrientation(1); return l; }
    LinearLayout row() { LinearLayout l=new LinearLayout(activity); l.setGravity(Gravity.CENTER_VERTICAL); return l; }
    LinearLayout card(int pad) {
        LinearLayout l=col(); l.setBackground(shape(CARD,EDGE,10)); pad(l,pad); return l;
    }
    void pad(View v,int p) { v.setPadding(px(p),px(p),px(p),px(p)); }
    void add(LinearLayout l,View v,int width,int height) {
        l.addView(v,new LinearLayout.LayoutParams(width<0?width:px(width),height<0?height:px(height)));
    }
    void weight(LinearLayout l,View v,float w) {
        boolean vertical=l.getOrientation()==1;
        l.addView(v,new LinearLayout.LayoutParams(vertical?-1:0,vertical?0:-1,w));
    }
    void gap(LinearLayout l,int n) { add(l,new View(activity),n,n); }
    void spring(LinearLayout l) { weight(l,new View(activity),1); }
    void line(LinearLayout l) { View v=new View(activity); v.setBackgroundColor(EDGE); add(l,v,-1,1); }
    TextView label(String s,int size,int color) {
        TextView t=new TextView(activity);
        t.setText(s); t.setTextColor(color); t.setTextSize(TypedValue.COMPLEX_UNIT_PX,size*unit);
        t.setIncludeFontPadding(false); t.setGravity(Gravity.CENTER_VERTICAL); return t;
    }
    TextView title(String s) { TextView t=label(s,13,TEXT); t.setTypeface(null,Typeface.BOLD); return t; }
    void single(TextView t) { t.setSingleLine(true); t.setEllipsize(TextUtils.TruncateAt.END); }
    TextView button(String s,Runnable run) {
        TextView t=label(s,12,TEXT);
        t.setGravity(Gravity.CENTER); t.setPadding(px(9),0,px(9),0);
        t.setFocusable(true); t.setOnClickListener(v->run.run());
        if(Build.VERSION.SDK_INT>=23) {
            TypedValue value=new TypedValue();
            if(activity.getTheme().resolveAttribute(android.R.attr.selectableItemBackground,value,true))
                t.setForeground(activity.getDrawable(value.resourceId));
        }
        style(t,false);
        return t;
    }
    void style(TextView t,boolean active) {
        t.setBackground(shape(active?BLUE:CARD,active?0:BORDER,7));
        t.setTextColor(active?INK:TEXT); t.setTypeface(null,active?Typeface.BOLD:Typeface.NORMAL);
        t.setAlpha(t.isEnabled()?1f:.48f);
    }
    void enabled(TextView t,boolean enabled) { t.setEnabled(enabled); t.setAlpha(enabled?1f:.48f); }
    void chip(TextView t,boolean active) {
        t.setBackground(shape(active?0xff162f40:FIELD,active?BLUE:EDGE,15));
        t.setTextColor(active?0xffb7eaff:DIM); t.setTypeface(null,active?Typeface.BOLD:Typeface.NORMAL);
    }
    ScrollView scroll(LinearLayout host,LinearLayout contents) {
        ScrollView s=new ScrollView(activity); s.setFillViewport(false);
        s.addView(contents,new ScrollView.LayoutParams(-1,-2)); weight(host,s,1); return s;
    }
    EditText input(String value,String hint,boolean numeric) {
        EditText e=new EditText(activity); e.setSingleLine(true); e.setSelectAllOnFocus(numeric);
        e.setTextSize(TypedValue.COMPLEX_UNIT_PX,12*unit); e.setTextColor(TEXT); e.setHintTextColor(DIM);
        e.setBackground(shape(FIELD,EDGE,7)); e.setPadding(px(10),0,px(8),0);
        e.setInputType(numeric?android.text.InputType.TYPE_CLASS_NUMBER:android.text.InputType.TYPE_CLASS_TEXT);
        e.setText(value); e.setHint(hint); return e;
    }
    void watch(EditText e,Runnable update) {
        e.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) { update.run(); }
            public void afterTextChanged(Editable s) {}
        });
    }
    TextView choice(String label,String[] options,int index,IntConsumer change) {
        TextView button=button(options[index]+"  ⌄",()->{});
        single(button);
        button.setContentDescription(label+"，"+options[index]);
        button.setOnClickListener(v->new AlertDialog.Builder(activity).setTitle(label)
            .setItems(options,(dialog,i)->{ setChoice(button,label,options[i]); change.accept(i); }).show());
        button.setBackground(shape(FIELD,EDGE,7));
        return button;
    }
    void setChoice(TextView button,String label,String value) {
        button.setText(value+"  ⌄");
        button.setContentDescription(label+"，"+value);
    }
    void toast(String s) { Toast.makeText(activity,s,Toast.LENGTH_SHORT).show(); }
    static long integer(EditText e,long max) {
        try { long n=Long.parseLong(e.getText().toString()); return n>=0&&n<=max?n:-1; }
        catch(NumberFormatException ex) { return -1; }
    }
}

