package local.bh3.server19probe.editor;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.util.Log;
import android.widget.EditText;
import android.widget.Toast;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONObject;

public final class EditorSession {
    public interface Backend {
        JSONArray sources() throws Exception;
        JSONObject load(String sourceId) throws Exception;
        JSONObject create(long uid, String kind) throws Exception;
        JSONObject apply(JSONObject account, JSONObject operation) throws Exception;
        void save(JSONObject account) throws Exception;
        void close() throws Exception;
    }

    private final Activity activity;
    private final Backend backend;
    private final Runnable exit;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ArrayDeque<JSONObject> undo = new ArrayDeque<>();
    private final ArtCache artwork;
    private Editor editor;
    private JSONObject account, saved;
    private boolean newSave, busy, closed;
    private AlertDialog loading;

    public EditorSession(Activity activity, Backend backend, Runnable exit) {
        this.activity=activity;
        this.backend=backend;
        this.exit=exit;
        artwork=new ArtCache(activity);
    }

    public void show() { sources(); }
    public void render() {
        if(editor!=null && !closed) editor.syncAll();
    }

    void sources() {
        if(dirty()) {
            new AlertDialog.Builder(activity).setTitle("放弃修改并切换存档？")
                .setNegativeButton("继续编辑",null)
                .setPositiveButton("选择存档",(dialog,button)->chooseSources()).show();
        } else chooseSources();
    }

    private void chooseSources() {
        run("读取存档列表",backend::sources,rows->{
            List<String> names=new ArrayList<>();
            List<String> ids=new ArrayList<>();
            List<JSONObject> history=new ArrayList<>();
            for(JSONObject row:SaveModel.list(rows)) {
                if("selected".equals(row.optString("id"))) {
                    names.add("当前存档"); ids.add("selected");
                } else history.add(row);
            }
            names.add("新建满级存档");
            ids.add("@full_level");
            names.add("新建开荒存档 · 含首登引导");
            ids.add("@starter_first_login");
            names.add("新建开荒存档 · 跳过首登引导");
            ids.add("@starter");
            for(JSONObject row:history) {
                names.add(row.optString("title")); ids.add(row.optString("id"));
            }
            new AlertDialog.Builder(activity).setTitle("选择存档")
                .setItems(names.toArray(new String[0]),(dialog,index)->{
                    String id=ids.get(index);
                    if(id.startsWith("@")) template(names.get(index),id.substring(1));
                    else open(names.get(index),false,()->backend.load(id));
                }).setNegativeButton("返回",(dialog,button)->{if(editor==null) finish();})
                .setOnCancelListener(dialog->{if(editor==null) finish();}).show();
        });
    }

    private void template(String title,String kind) {
        EditText uid=new EditText(activity);
        uid.setInputType(InputType.TYPE_CLASS_NUMBER);
        uid.setHint("舰长编号");
        uid.setText("1");
        AlertDialog dialog=new AlertDialog.Builder(activity).setTitle(title).setView(uid)
            .setNegativeButton("返回",(view,button)->{if(editor==null) chooseSources();})
            .setPositiveButton("新建存档",null)
            .setOnCancelListener(view->{if(editor==null) chooseSources();}).create();
        dialog.setOnShowListener(view->dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(button->{
            long id;
            try { id=Long.parseLong(uid.getText().toString()); }
            catch(NumberFormatException error) { id=0; }
            if(id<1 || id>SaveModel.UINT) { uid.setError("输入 1–4294967295 的整数"); return; }
            final long identity=id;
            dialog.dismiss();
            open(title,true,()->backend.create(identity,kind));
        }));
        dialog.show();
    }

    private void open(String title,boolean created,Task<JSONObject> load) {
        run(created?"新建存档":"读取存档",()->{
            JSONObject result=load.run();
            return new Loaded(result.getJSONObject("account"),new SaveModel(activity,result,title));
        },result->{
            Editor next=new Editor(activity,artwork,this,result.model);
            account=result.account;
            saved=account;
            newSave=created;
            undo.clear();
            editor=next;
            editor.syncAll();
            activity.setContentView(editor.root);
        });
    }

    private static final class Loaded {
        final JSONObject account;
        final SaveModel model;
        Loaded(JSONObject account,SaveModel model) { this.account=account; this.model=model; }
    }

    private static final class Draft {
        final JSONObject account, projection;
        final int changedStages;
        Draft(JSONObject account,JSONObject projection,int changedStages) {
            this.account=account; this.projection=projection; this.changedStages=changedStages;
        }
    }

    boolean dirty() { return newSave || (editor!=null && !editor.model.changes().isEmpty()); }

    void edit(String label,Runnable commit) {
        if(busy || closed) return;
        SaveModel model=editor.model;
        JSONObject before=model.current;
        model.current=SaveModel.copy(before);
        try {
            commit.run();
            apply(label,AccountView.operations(model,before,model.current));
        } catch(Exception error) { failure("修改存档",error); }
        finally { model.current=before; }
    }

    void apply(String label,List<JSONObject> operations) {
        if(operations.isEmpty()) return;
        JSONObject before=account;
        SaveModel model=editor.model;
        String title=model.current.optString("name");
        run("修改存档",()->{
            JSONObject result=before;
            int changedStages=-1;
            java.util.Map<Integer,Integer> allocated=new java.util.HashMap<>();
            for(JSONObject pending:operations) {
                JSONObject operation=SaveModel.copy(pending);
                int ref=operation.optInt("new_slot_ref");
                operation.remove("new_slot_ref");
                if("equipment_equip".equals(operation.optString("op"))) {
                    Integer actual=allocated.get(operation.optInt("unique_id"));
                    if(actual!=null) operation.put("unique_id",actual);
                }
                java.util.Set<Integer> previous=ref==0?null:AccountView.equipmentIds(result);
                JSONObject reply=backend.apply(result,operation);
                result=reply.getJSONObject("account");
                changedStages=reply.optInt("changed_stages",changedStages);
                if(previous!=null) {
                    java.util.Set<Integer> added=AccountView.equipmentIds(result);
                    added.removeAll(previous);
                    if(added.size()!=1) throw new IllegalStateException("Expected one new equipment instance");
                    allocated.put(ref,added.iterator().next());
                }
            }
            boolean changed=changedStages>=0 ? changedStages>0 : !result.toString().equals(before.toString());
            return new Draft(result,changed?AccountView.project(model,result,title):null,changedStages);
        },result->{
            if(result.changedStages>=0) Toast.makeText(activity,
                result.changedStages==0?"所选关卡已满星":"已将 "+result.changedStages+" 关设为满星",Toast.LENGTH_SHORT).show();
            if(result.projection==null) return;
            if(undo.size()==5) undo.removeFirst();
            undo.addLast(before);
            account=result.account;
            model.accept(label,result.projection);
            editor.syncAll();
        });
    }

    boolean undo() {
        if(busy || undo.isEmpty() || !editor.model.undo()) return false;
        account=undo.removeLast();
        return true;
    }

    void discard() {
        account=saved;
        undo.clear();
        editor.model.open(editor.model.saved);
        if(newSave) chooseSources();
    }

    void save() {
        if(!dirty()) return;
        JSONObject snapshot=account;
        run("保存存档",()->{backend.save(snapshot); return snapshot;},committed->{
            newSave=false;
            saved=committed;
            undo.clear();
            editor.model.saved=AccountView.project(editor.model,committed,"当前存档");
            editor.model.open(editor.model.saved);
            editor.syncAll();
            Toast.makeText(activity,"存档已保存",Toast.LENGTH_SHORT).show();
        });
    }

    public void close() {
        if(closed || busy) return;
        if(editor!=null && editor.back()) return;
        if(!dirty()) { finish(); return; }
        new AlertDialog.Builder(activity).setTitle("放弃未保存的修改？")
            .setNegativeButton("继续编辑",null).setPositiveButton("放弃修改",(dialog,button)->finish()).show();
    }

    private void finish() { destroy(); exit.run(); }

    public void destroy() {
        if(closed) return;
        closed=true;
        if(loading!=null) loading.dismiss();
        artwork.close();
        worker.execute(()->{
            try { backend.close(); }
            catch(Exception error) { Log.e("SaveEditor","Close failed",error); }
        });
        worker.shutdown();
    }

    private interface Task<T> { T run() throws Exception; }
    private interface Result<T> { void receive(T result) throws Exception; }

    private <T> void run(String action,Task<T> task,Result<T> done) {
        if(busy || closed) return;
        busy=true;
        loading=new AlertDialog.Builder(activity).setMessage("正在"+action+"…").setCancelable(false).show();
        worker.execute(()->{
            try {
                T result=task.run();
                main.post(()->{
                    if(closed) return;
                    complete();
                    try { done.receive(result); }
                    catch(Exception error) { failure(action,error); }
                });
            } catch(Exception error) {
                main.post(()->{
                    if(closed) return;
                    complete();
                    failure(action,error);
                });
            }
        });
    }

    private void complete() {
        loading.dismiss();
        loading=null;
        busy=false;
    }

    private void failure(String action,Exception error) {
        Log.e("SaveEditor",action,error);
        new AlertDialog.Builder(activity).setMessage(action+"失败："+(error.getMessage()==null?"请重试":error.getMessage()))
            .setPositiveButton("返回",(dialog,button)->{if(editor==null) finish();})
            .setOnCancelListener(dialog->{if(editor==null) finish();}).show();
    }
}
