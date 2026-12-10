package local.bh3.server19probe.editor;

import android.content.Context;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;
import java.util.*;

final class SaveModel {
    static final String[] SLOTS={"武器","圣痕·上","圣痕·中","圣痕·下"};
    static final String[] RANKS={"","B","A","S","SS","SSS"};
    static final long UINT=4294967295L;
    final JSONObject data, story;
    final List<JSONObject> catalog, avatars, mainStages, extraChapters;
    final Map<Integer,JSONObject> items=new LinkedHashMap<>();
    final Map<String,JSONObject> namedGear=new HashMap<>();
    private final Map<Integer,JSONObject> nativeGear=new LinkedHashMap<>();
    private final Map<Integer,Integer> gearParents=new HashMap<>();
    private final Map<String,String> translations=new HashMap<>();
    JSONObject serverCatalog;
    private final ArrayDeque<Revision> undo=new ArrayDeque<>();
    private final List<String> changes=new ArrayList<>();
    JSONObject current, saved;

    private static final class Revision {
        final JSONObject snapshot;
        final int count;
        Revision(JSONObject snapshot,int count) { this.snapshot=snapshot;this.count=count; }
    }

    SaveModel(Context activity, JSONObject loaded, String title) throws Exception {
        data=new JSONObject(readAsset(activity,"prototype-data.json"));
        story=new JSONObject(readAsset(activity,"story-data.json"));
        catalog=list(data.optJSONArray("catalog"));
        avatars=list(data.optJSONArray("valkyries"));
        avatars.add(story.getJSONObject("avatar601"));
        put(obj(data,"skills"),"601",story.getJSONArray("skills601"));
        serverCatalog=loaded.getJSONObject("catalog");
        for(JSONObject row:list(serverCatalog.optJSONArray("textmap")))
            translations.put(row.getString("ID"),row.getString("Text"));
        mainStages=new ArrayList<>(); extraChapters=new ArrayList<>();
        Map<Integer,JSONObject> chapters24=new TreeMap<>();
        Map<String,JSONObject> extras24=new LinkedHashMap<>();
        for(JSONObject stage:list(serverCatalog.optJSONArray("stages"))) {
            String kind=stage.optString("kind"); int chapter=stage.optInt("chapter");
            if("main".equals(kind) && chapter>0 && stage.optInt("difficulty")>=1 && stage.optInt("difficulty")<=3) {
                mainStages.add(stage);
                if(!chapters24.containsKey(chapter)) {
                    JSONObject item=new JSONObject(); put(item,"id",chapter); put(item,"name","第 "+chapter+" 章"); chapters24.put(chapter,item);
                }
            } else if(!"main".equals(kind)) {
                String group=kind+":"+chapter;
                JSONObject item=extras24.get(group);
                if(item==null) {
                    item=new JSONObject(); put(item,"id",chapter); put(item,"name",("mp".equals(kind)?"联机":"活动")+" "+chapter);
                    put(item,"stages",new JSONArray()); extras24.put(group,item);
                }
                item.getJSONArray("stages").put(stage);
            }
        }
        JSONArray chapterRows=new JSONArray(); for(JSONObject item:chapters24.values()) chapterRows.put(item);
        if(chapterRows.length()>0) put(story,"chapters",chapterRows);
        extraChapters.addAll(extras24.values());
        loadEquipment();
        for(JSONObject row:list(serverCatalog.optJSONArray("materialdata"))) {
            int itemId=row.optInt("ID");
            if(itemId<=0 || items.containsKey(itemId) || row.optString("name").isEmpty()) continue;
            JSONObject item=new JSONObject();
            put(item,"id",itemId); put(item,"name",row.optString("name")); put(item,"cat","材料");
            put(item,"limit",row.optInt("quantityLimit"));
            catalog.add(item); items.put(itemId,item);
        }
        Map<Integer,JSONObject> knownAvatars=new HashMap<>();
        for(JSONObject row:avatars) knownAvatars.put(id(row),row);
        String[] groups={"", "琪亚娜", "芽衣", "布洛妮娅", "姬子", "德丽莎", "符华"};
        for(JSONObject row:list(serverCatalog.optJSONArray("avatardata"))) {
            int aid=row.optInt("avatarID"), cls=row.optInt("classID");
            if(cls<1 || cls>=groups.length) continue;
            JSONObject entry=knownAvatars.get(aid);
            if(entry==null) {
                entry=new JSONObject(); put(entry,"id",aid); put(entry,"group",groups[cls]); avatars.add(entry);
            }
            put(entry,"name",translate(row,"fullName",row.optString("Comment",name(entry))));
            JSONObject meta=obj(obj(data,"avatars"),key(aid));
            if(aid==111 || aid==511 || aid==602 || aid==603 || aid==604)
                put(meta,"icon","prototype-assets/sea24-avataricon-"+aid+".png");
            put(meta,"initialWeapon",row.optInt("initialWeapon"));
            put(meta,"unlockStar",row.optInt("unlockStar",1));
            JSONArray types=new JSONArray();
            for(String type:row.optString("weaponBaseTypeList").split(","))
                try { if(!type.isEmpty()) types.put(Integer.parseInt(type)); } catch(NumberFormatException ignored) { }
            put(meta,"weaponBaseTypes",types);
        }
        // Project native skill IDs for every 2.4 avatar, including characters absent in 1.9.
        Map<Integer,JSONArray> subskills=new HashMap<>();
        for(JSONObject sub:list(serverCatalog.optJSONArray("avatarsubskilldata"))) {
            JSONObject entry=new JSONObject();
            put(entry,"id",sub.optInt("avatarSubSkillId"));
            put(entry,"name","技能 "+sub.optString("avatarSubSkillId"));
            put(entry,"max",sub.optInt("maxLv"));
            subskills.computeIfAbsent(sub.optInt("skillId"),id->new JSONArray()).put(entry);
        }
        for (JSONObject avatar : list(serverCatalog.optJSONArray("avatardata"))) {
            int aid=avatar.optInt("avatarID");
            JSONArray groups24=new JSONArray();
            for (String raw : avatar.optString("skillList").split(",")) {
                int skill;
                try { skill=Integer.parseInt(raw); } catch (NumberFormatException ignored) { continue; }
                if (skill<=0) continue;
                JSONObject entry=new JSONObject(); put(entry,"id",skill);
                put(entry,"name","技能 "+skill); put(entry,"subs",subskills.getOrDefault(skill,new JSONArray())); groups24.put(entry);
            }
            put(obj(data,"skills"),key(aid),groups24);
        }
        saved=AccountView.project(this,loaded.getJSONObject("account"),title);
        current=copy(saved);
    }

    private String translate(JSONObject row,String field,String original) {
        String localized=translations.get(row.optString(field));
        return localized==null||localized.isEmpty()?original:localized;
    }

    private void loadEquipment() {
        Map<Integer,JSONObject> legacy=new HashMap<>();
        for(JSONObject item:catalog) {
            items.put(id(item),item);
            if(item.optBoolean("gear")) legacy.put(id(item),item);
        }
        catalog.removeIf(item->item.optBoolean("gear"));
        for(String table:new String[]{"weapondata","stigmatadata"}) {
            for(JSONObject row:list(serverCatalog.optJSONArray(table))) {
                int id=row.optInt("ID"), evolvesTo=row.optInt("evoID");
                nativeGear.put(id,row);
                if(evolvesTo>0) gearParents.put(evolvesTo,id);
            }
            for(JSONObject row:list(serverCatalog.optJSONArray(table))) {
                int id=row.optInt("ID");
                JSONObject old=legacy.get(id);
                JSONObject root=legacy.get(gearRoot(id));
                JSONObject item=old==null?new JSONObject():copy(old);
                String nativeName=row.optString("name",key(id));
                boolean deprecated=row.optBoolean("isDeprecated");
                String localized=deprecated?nativeName:translate(row,"displayTitle",nativeName);
                boolean stigmata=table.equals("stigmatadata");
                int slot=row.optInt("baseType");
                if(stigmata && slot>=1 && slot<=3 && !localized.matches(".*[（(][上中下][）)]$"))
                    localized += "("+"上中下".charAt(slot-1)+")";
                put(item,"id",id); put(item,"name",localized); put(item,"gear",true);
                put(item,"cat",stigmata?"圣痕":"武器"); put(item,"baseType",slot);
                put(item,"stars",row.optInt("rarity")); put(item,"maxLevel",row.optInt("maxLv",1));
                put(item,"initialLevel",row.optInt("maxLv",1)); put(item,"initialExpType",row.optInt("expType"));
                if(!item.has("icon") && root!=null && root.has("icon")) put(item,"icon",root.optString("icon"));
                items.put(id,item);
                if(!deprecated && !gearParents.containsKey(id)) {
                    catalog.add(item);
                    namedGear.putIfAbsent(localized,item);
                    namedGear.putIfAbsent(nativeName,item);
                    if(old!=null) namedGear.putIfAbsent(name(old),item);
                }
            }
        }
    }

    private int gearRoot(int id) {
        Set<Integer> seen=new HashSet<>();
        while(gearParents.containsKey(id) && seen.add(id)) id=gearParents.get(id);
        return id;
    }

    JSONObject recommendedPiece(JSONObject avatar,String tier,int slot,boolean max) {
        String[] names={"weapon","st1","st2","st3"};
        if ("superior".equals(tier)) {
            int terminal=obj(obj(avatarMeta(id(avatar)), "adv"), tier).optInt(names[slot]);
            return item(max ? terminal : gearRoot(terminal));
        }
        return namedGear.get(obj(obj(avatar,"adv"),tier).optString(names[slot]));
    }

    private static String readAsset(Context context,String path) throws IOException {
        try(InputStream in=context.getAssets().open(path); ByteArrayOutputStream out=new ByteArrayOutputStream()) {
            byte[] buffer=new byte[8192];
            for(int n;(n=in.read(buffer))!=-1;) out.write(buffer,0,n);
            return new String(out.toByteArray(),StandardCharsets.UTF_8).replaceFirst("^\uFEFF","");
        }
    }

    static List<JSONObject> list(JSONArray a) {
        List<JSONObject> rows=new ArrayList<>();
        if(a!=null) for(int i=0;i<a.length();i++) {
            JSONObject row=a.optJSONObject(i);
            if(row!=null) rows.add(row);
        }
        return rows;
    }
    static JSONObject copy(JSONObject o) {
        try { return new JSONObject(o.toString()); }
        catch(JSONException error) { throw new IllegalStateException(error); }
    }
    static JSONObject obj(JSONObject o,String key) {
        JSONObject child=o.optJSONObject(key);
        if(child==null) { child=new JSONObject(); put(o,key,child); }
        return child;
    }
    static void put(JSONObject o,String key,Object value) {
        try { o.put(key,value); }
        catch(JSONException error) { throw new IllegalArgumentException(error); }
    }
    static int id(JSONObject o) { return o.optInt("id"); }
    static String name(JSONObject o) { return o.optString("name"); }
    static String key(int n) { return Integer.toString(n); }
    static boolean contains(JSONArray a,int value) {
        if(a!=null) for(int i=0;i<a.length();i++) if(a.optInt(i)==value) return true;
        return false;
    }
    static boolean matches(String value,String query) {
        return value.toLowerCase(Locale.ROOT).contains(query.trim().toLowerCase(Locale.ROOT));
    }

    JSONObject captain() { return obj(current,"captain"); }
    JSONObject avatar(int id) { return obj(obj(current,"avatars"),key(id)); }
    JSONObject bag() { return obj(current,"bag"); }
    JSONObject material() { return obj(current,"material"); }
    JSONObject cabin(int id) { return obj(obj(current,"cabins"),key(id)); }
    JSONObject stages() { return obj(current,"stages"); }
    JSONObject gear(int instance) { return bag().optJSONObject(key(instance)); }
    JSONObject item(int id) { return items.get(id); }
    JSONObject gearMeta(JSONObject instance) { return item(id(instance)); }
    JSONObject owner(int instance) {
        for(JSONObject valk:avatars) {
            JSONObject record=avatar(id(valk));
            for(int slot=0;slot<SLOTS.length;slot++) if(record.optInt("slot"+slot)==instance) return valk;
        }
        return null;
    }
    int ownerSlot(int instance) {
        JSONObject owner=owner(instance);
        if(owner!=null) for(int i=0;i<SLOTS.length;i++) if(avatar(id(owner)).optInt("slot"+i)==instance) return i;
        return -1;
    }
    JSONObject avatarMeta(int id) { return obj(obj(data,"avatars"),key(id)); }
    int capLevel() { return captain().optInt("lv"); }
    int valkCap() { return obj(data,"captainCaps").optInt(key(capLevel()),80); }
    int capacityFloor(int level) { return Math.max(500+(level-1)*20,bag().length()+100); }

    int addGear(JSONObject save,JSONObject meta,boolean max) {
        int instance=save.optInt("nextGear",1);
        put(save,"nextGear",instance+1);
        JSONObject gear=obj(obj(save,"bag"),key(instance));
        put(gear,"id",id(meta));
        put(gear,"max",max);
        put(gear,"lv",max?meta.optInt("maxLevel",1):1);
        put(gear,"exp",0);
        put(gear,"locked",false);
        return instance;
    }

    List<JSONObject> gearForms(JSONObject item) {
        int target=id(item);
        JSONObject current=nativeGear.get(target);
        if(current==null) return Collections.emptyList();
        Set<Integer> seen=new HashSet<>();
        List<JSONObject> chain=new ArrayList<>();
        for(int form=gearRoot(target);nativeGear.containsKey(form)&&seen.add(form);form=nativeGear.get(form).optInt("evoID")) {
            JSONObject row=nativeGear.get(form);
            if(row.optInt("baseType")!=current.optInt("baseType")
                    || !row.optString("setID").equals(current.optString("setID"))) break;
            chain.add(row);
        }
        return chain.contains(current)?chain:Collections.singletonList(current);
    }

    JSONObject starterWeapon(int avatar) {
        int id=avatarMeta(avatar).optInt("initialWeapon");
        JSONObject direct=items.get(id);
        return direct!=null?direct:items.get(obj(data,"gearRoots").optInt(key(id)));
    }

    void unlock(JSONObject save,JSONObject db,boolean max) {
        int id=id(db);
        JSONObject row=obj(obj(save,"avatars"),key(id));
        put(row,"unlocked",true);
        put(row,"lv",max?80:1);
        JSONObject meta=avatarMeta(id);
        put(row,"rank",max?"SSS":RANKS[meta.optInt("unlockStar",1)]);
        put(row,"skillsMax",max);
        for(int slot=0;slot<SLOTS.length;slot++) {
            JSONObject piece=max?recommendedPiece(db,"superior",slot,true):null;
            if(slot==0 && piece==null) piece=starterWeapon(id);
            put(row,"slot"+slot,piece==null?0:addGear(save,piece,max));
        }
    }

    boolean undo() {
        Revision old=undo.pollLast();
        if(old==null) return false;
        current=old.snapshot;
        while(changes.size()>old.count) changes.remove(changes.size()-1);
        return true;
    }
    void open(JSONObject snapshot) {
        current=copy(snapshot);
        changes.clear();
        undo.clear();
    }
    void accept(String label, JSONObject projected) {
        undo.addLast(new Revision(current,changes.size()));
        if(undo.size()>5) undo.removeFirst();
        current=projected;
        changes.add(label);
    }

    List<String> changes() { return changes; }
    int undoCount() { return undo.size(); }
    int maxExp(JSONObject meta,boolean max,int level,int limit) {
        JSONArray table=obj(data,"equipmentExp").optJSONArray(key(level));
        int type=meta.optInt(max?"maxExpType":"initialExpType");
        return table==null?0:Math.max(0,table.optInt(type)-(level==limit?0:1));
    }
}

