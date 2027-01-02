package com.visionary.workspace;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import java.util.*;
import static com.visionary.workspace.Workspace.*;

@Service
@RequiredArgsConstructor
public class WorkspaceService {
    private final JdbcTemplate db;
    private final ObjectMapper json;

    private void owner(long user, long session, boolean lock) {
        var found = db.queryForList("SELECT id FROM learning_session WHERE id=? AND user_id=?"
                + (lock ? " FOR UPDATE" : ""), Long.class, session, user);
        if (found.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "会话不存在");
    }

    void lockSession(long user,long session) {
        owner(user,session,true);
    }

    private String encode(Item value) {
        try { return json.writeValueAsString(value); }
        catch (JsonProcessingException ex) { throw new IllegalStateException(ex); }
    }

    private Item decode(String value) {
        try { return json.readValue(value, Item.class); }
        catch (JsonProcessingException ex) { throw new IllegalStateException(ex); }
    }

    private List<Entry> read(long session, Section section, boolean history) {
        String sql = "SELECT public_json, created_at, invalidated_by FROM study_workspace_item WHERE session_id=?"
                + (section == null ? "" : " AND section_name=?")
                + (history ? "" : " AND invalidated_by IS NULL") + " ORDER BY id";
        return db.query(sql, (rs, n) -> {
            Item item = MaterialImport.readableSource(decode(rs.getString(1)));
            return new Entry(item, item.kind().section, rs.getTimestamp(2).toInstant(), rs.getString(3));
        }, section == null ? new Object[]{session} : new Object[]{session, section.name()});
    }

    @Transactional(readOnly=true)
    public List<Entry> list(long user, long session, Section section, boolean history) {
        owner(user, session, false);
        return read(session, section, history);
    }

    @Transactional(readOnly=true)
    public List<Entry> trace(long user, long session, String key) {
        owner(user, session, false);
        var all = new LinkedHashMap<String,Entry>();
        for (Entry e : read(session,null,true)) all.put(e.item().key(),e);
        if (!all.containsKey(key)) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        var pending = new ArrayDeque<String>();
        var result = new LinkedHashSet<Entry>();
        pending.add(key);
        while (!pending.isEmpty()) {
            Entry e = all.get(pending.remove());
            if (result.add(e)) pending.addAll(e.item().refs());
        }
        return List.copyOf(result);
    }

    static void require(boolean valid, String error) {
        if (!valid) throw new IllegalArgumentException(error);
    }

    static boolean present(String s) { return s != null && !s.isBlank(); }

    private void validate(Item i, String rubric, Map<String,Entry> live) {
        require(i != null && i.kind()!=null && i.role()!=null && i.kind().writers.contains(i.role()), "角色不能写入此类成果");
        require(i.key()!=null && i.key().matches("[a-zA-Z0-9_-]{1,96}"), "无效成果编号");
        require(present(i.content()) && i.content().length()<=100000 && present(i.title()) && i.title().length()<=256, "标题或正文无效");
        require(i.refs()!=null && i.refs().size()<=256 && i.refs().stream().allMatch(live::containsKey)
                && new HashSet<>(i.refs()).size()==i.refs().size(), "依据须为同一会话内有效且不重复的成果");
        require(i.minutes()==null || (i.minutes()>0 && i.kind().section==Section.PATH), "时长仅适用于路径且须为正");
        require(!i.hinted() || i.kind()==Kind.ANSWER, "提示标记仅适用于作答");
        require(i.kind()==Kind.SOURCE || i.location()==null, "只有原始材料可声明定位");
        boolean exercise=i.kind()==Kind.QUIZ || i.kind()==Kind.PRACTICAL;
        require(exercise ? present(rubric) : rubric==null, "练习须单独保存评分标准");
        var kinds=i.refs().stream().map(k -> live.get(k).item().kind()).toList();
        switch (i.kind()) {
            case SOURCE -> {
                require(i.refs().isEmpty(), "材料不得引用下游成果");
                MaterialImport.validate(i.location());
                for (Entry e:live.values()) {
                    Location loc=e.item().location();
                    if (loc==null) continue;
                    require(loc.courseId().equals(i.location().courseId()), "同一会话不能混入其他课程");
                    require(e.item().key().equals(i.replaces()) || !loc.sourceId().equals(i.location().sourceId())
                            || !loc.segmentId().equals(i.location().segmentId()), "材料片段编号已存在");
                }
            }
            case REQUEST -> require(kinds.isEmpty() || kinds.equals(List.of(Kind.CLARIFY)), "补充信息必须关联有效澄清卡");
            case INDEX, CONCEPT -> require(kinds.contains(Kind.SOURCE), "知识点必须引用原材料");
            case ANSWER -> require(kinds.size()==1 && (kinds.contains(Kind.QUIZ) || kinds.contains(Kind.PRACTICAL)), "作答必须对应一道有效练习");
            case MASTERY -> require(kinds.contains(Kind.ANSWER) && kinds.contains(Kind.CONCEPT), "掌握记录必须关联知识点和实际作答");
            default -> require(!kinds.isEmpty(), "必须引用依据");
        }
    }

    /** Called only by backend tools, using the actual scheduled role and its assigned activity. */
    @Transactional(readOnly=true)
    public String gradingKey(long user, long session, Role role, String exercise) {
        owner(user,session,false);
        if (role!=Role.DIAGNOSTICIAN) throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        var keys=db.queryForList("SELECT teacher_rubric FROM study_workspace_item WHERE session_id=? AND item_key=?"
                +" AND invalidated_by IS NULL AND teacher_rubric IS NOT NULL",String.class,session,exercise);
        if (keys.isEmpty()) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        return keys.get(0);
    }

    /** Called by trusted backend tools. No public endpoint accepts a role or grading key. */
    @Transactional
    public Entry publish(long user, long session, Item item, String rubric) {
        owner(user,session,true);
        var live=new LinkedHashMap<String,Entry>();
        for (Entry e:read(session,null,false)) live.put(e.item().key(),e);
        return append(session,item,rubric,live);
    }

    @Transactional
    public List<Entry> importMaterial(long user, long session, MaterialImport input) {
        owner(user,session,true);
        var live=new LinkedHashMap<String,Entry>();
        for (Entry e:read(session,null,false)) live.put(e.item().key(),e);
        var result=new ArrayList<Entry>();
        for (Item i:input.items()) result.add(append(session,i,null,live));
        return result;
    }

    @Transactional
    public Entry review(long user,long session,String key,String corrected) {
        owner(user,session,true);
        var live=new LinkedHashMap<String,Entry>();
        for (Entry entry:read(session,null,false)) live.put(entry.item().key(),entry);
        require(live.containsKey(key) && MaterialImport.pending(live.get(key).item()),"片段不存在或已核对");
        Item old=live.get(key).item();
        Location l=old.location();
        Evidence e=l.evidence();
        var checked=new Evidence(e.filename(),e.contentSha256(),e.imagePath(),e.confidence(),
                e.section(),e.model(),e.originalText(),false,java.time.Instant.now().truncatedTo(java.time.temporal.ChronoUnit.MILLIS).toString());
        var location=new Location(l.courseId(),l.sourceId(),l.segmentId(),l.media(),l.method(),
                l.page(),l.startSeconds(),l.endSeconds(),checked);
        return append(session,new Item("review_"+UUID.randomUUID(),Kind.SOURCE,Role.PLUGIN,old.title(),
                corrected,List.of(),key,location,null,false,null),null,live);
    }

    private Entry append(long session, Item item, String rubric, Map<String,Entry> live) {
        require(item!=null && present(item.key()), "缺少编号");
        var existing=db.query("SELECT public_json,teacher_rubric,invalidated_by FROM study_workspace_item WHERE session_id=? AND item_key=?",
                (rs,n)->item.equals(decode(rs.getString(1))) && Objects.equals(rubric,rs.getString(2)) && rs.getString(3)==null,
                session,item.key());
        if (!existing.isEmpty()) {
            if (existing.get(0)) return live.get(item.key());
            throw new ResponseStatusException(HttpStatus.CONFLICT, "编号已使用，请更换编号或显式修订");
        }
        validate(item,rubric,live);
        if (item.replaces()!=null) {
            Entry old=live.get(item.replaces());
            require(old!=null && old.item().kind()==item.kind() && old.item().role()==item.role(), "修订目标无效");
            if (item.kind()==Kind.ANSWER) require(old.item().refs().equals(item.refs()), "更正不能更换原题");
            // References always point backwards, so insertion order is a topological order.
            Set<String> stale=new HashSet<>();
            stale.add(item.replaces());
            for (Entry e:live.values()) {
                if (!Collections.disjoint(stale,e.item().refs())) stale.add(e.item().key());
            }
            require(Collections.disjoint(stale,item.refs()), "新版本不能依赖失效内容");
            for (String key:stale) {
                db.update("UPDATE study_workspace_item SET invalidated_by=? WHERE session_id=? AND item_key=?",item.key(),session,key);
                live.remove(key);
            }
        }
        db.update("INSERT INTO study_workspace_item(session_id,item_key,section_name,public_json,teacher_rubric) VALUES(?,?,?,?,?)",
                session,item.key(),item.kind().section.name(),encode(item),rubric);
        var created=db.queryForObject("SELECT created_at FROM study_workspace_item WHERE session_id=? AND item_key=?",
                java.sql.Timestamp.class,session,item.key());
        Entry entry=new Entry(item,item.kind().section,created.toInstant(),null);
        live.put(item.key(),entry);
        return entry;
    }
}
