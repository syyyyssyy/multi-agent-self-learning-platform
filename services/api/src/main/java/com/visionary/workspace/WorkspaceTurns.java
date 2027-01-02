package com.visionary.workspace;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.server.ResponseStatusException;

import java.io.IOException;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import static com.visionary.workspace.Workspace.*;
import static com.visionary.workspace.WorkspaceService.*;

/** Never hold the session lock during model calls. Re-check the snapshot at commit. */
@Service
public class WorkspaceTurns {
    public record Options(String role,Integer minutes,Boolean allowTest,String provider,String apiKey,Boolean baseline,List<String> sourceKeys) {
        public Options(String role,Integer minutes,Boolean allowTest) { this(role,minutes,allowTest,null,null,false,null); }
        @Override public String toString() { return "Options[redacted]"; }
    }
    public record Result(String runId,String status,List<Entry> entries) {}
    private final WorkspaceService workspace;
    private final HarnessDelivery delivery;
    private final ObjectMapper json;
    private final TransactionTemplate transaction;
    private final String token;
    private final URI url;
    private final HttpClient client=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5))
            .version(HttpClient.Version.HTTP_1_1).proxy(HttpClient.Builder.NO_PROXY).build();

    public WorkspaceTurns(WorkspaceService workspace,HarnessDelivery delivery,ObjectMapper json,
                          TransactionTemplate transaction,@Value("${WORKSPACE_AGENT_TOKEN:}") String token,
                          @Value("${WORKSPACE_AGENT_PORT:8765}") int port) {
        this.workspace=workspace;
        this.delivery=delivery;
        this.json=json;
        this.transaction=transaction;
        this.token=token;
        this.url=URI.create("http://127.0.0.1:"+port+"/v4/turn");
    }

    private record Turn(long user,long session,String event) {}
    private final Map<Turn,String> active=new java.util.concurrent.ConcurrentHashMap<>();

    public JsonNode progress(long user,long session,String event,boolean stop) {
        var key=new Turn(user,session,event);
        String ticket=stop ? active.remove(key) : active.get(key);
        if(ticket==null) return json.createArrayNode();
        var builder=HttpRequest.newBuilder(url.resolve((stop?"stop/":"progress/")+ticket))
                .timeout(Duration.ofSeconds(4)).header("X-Workspace-Token",token);
        try {
            var request=stop?builder.POST(HttpRequest.BodyPublishers.noBody()).build():builder.GET().build();
            var response=client.send(request,HttpResponse.BodyHandlers.ofString());
            if(response.statusCode()==200 && !stop) return json.readTree(response.body());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (IOException ignored) {
            // A lost preview must never prevent the final transaction.
        }
        return json.createArrayNode();
    }

    public Result run(long user,long session,String event,Options options) {
        List<Entry> snapshot=workspace.list(user,session,null,false);
        Item input=snapshot.stream().map(Entry::item).filter(i->i.key().equals(event) && i.role()==Role.STUDENT)
                .findFirst().orElseThrow(()->new ResponseStatusException(HttpStatus.NOT_FOUND,"没有有效学生事件"));
        require(options.minutes()==null || options.minutes()>0,"时间必须为正");
        if (options.role()!=null) require(Set.of("companion","guide","planner","tutor","assessor","diagnostician")
                .contains(options.role()) && options.role().equals("diagnostician")== (input.kind()==Kind.ANSWER),"指定角色与事件不匹配");
        if (workspace.list(user,session,Section.COLLABORATION,true).stream()
                .anyMatch(e->e.item().kind()==Kind.DECISION && e.item().refs().contains(event)))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"此事件已经处理，请读取工作台");
        var body=json.createObjectNode().put("event",event).put("role",options.role())
                .put("minutes",options.minutes()).put("allowTest",!Boolean.FALSE.equals(options.allowTest()));
        if(options.provider()!=null && !options.provider().equals("default")) {
            require(Set.of("ecnu-plus","ecnu-max","qwen-plus","glm-4-flash").contains(options.provider()),"生成模型不支持");
            require(options.apiKey()!=null && options.apiKey().matches("[!-~]{1,512}"),"请检查生成 API Key");
            body.putObject("generation").put("provider",options.provider()).put("key",options.apiKey());
        }
        if (Boolean.TRUE.equals(options.baseline())) body.put("baseline",true);
        var items=body.putArray("items");
        Set<String> sourceKeys=new HashSet<>();
        if (options.sourceKeys()!=null) {
            require("guide".equals(options.role()) && !Boolean.TRUE.equals(options.baseline())
                    && !options.sourceKeys().isEmpty(),"请选择要提取知识点的资料");
            snapshot.stream().map(Entry::item).filter(item -> item.kind()==Kind.SOURCE)
                    .map(Item::key).forEach(sourceKeys::add);
            require(sourceKeys.containsAll(options.sourceKeys()),"所选资料不在当前课程中");
            sourceKeys.retainAll(options.sourceKeys());
        }
        for (Entry entry:snapshot) {
            var item=entry.item();
            if (!inScope(item,event,sourceKeys)) continue;
            if(item.kind()==Kind.DECISION) continue;
            com.fasterxml.jackson.databind.node.ObjectNode row=json.valueToTree(item);
            // The original (possibly incorrect) transcript must not leak via metadata.
            if(row.get("location") instanceof com.fasterxml.jackson.databind.node.ObjectNode loc) loc.remove("evidence");
            items.add(row);
        }
        if (input.kind()==Kind.ANSWER)
            body.put("rubric",workspace.gradingKey(user,session,Role.DIAGNOSTICIAN,input.refs().get(0)));
        var key=new Turn(user,session,event);
        String ticket=UUID.randomUUID().toString();
        if(active.putIfAbsent(key,ticket)!=null)
            throw new ResponseStatusException(HttpStatus.CONFLICT,"该讨论正在进行");
        try {
            JsonNode result=invoke(body.put("ticket",ticket));
            if(!active.remove(key,ticket))
                throw new ResponseStatusException(HttpStatus.CONFLICT,"该讨论已停止");
            return commit(user,session,input,options,snapshot,result);
        } finally {
            active.remove(key,ticket);
        }
    }

    private static boolean inScope(Item item,String event,Collection<String> sourceKeys) {
        return sourceKeys.isEmpty() || item.key().equals(event)
                || (item.kind()==Kind.SOURCE && sourceKeys.contains(item.key()));
    }

    private JsonNode invoke(JsonNode body) {
        if (!present(token)) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"未配置本地智能体服务");
        var request=HttpRequest.newBuilder(url).timeout(Duration.ofMinutes(10))
                .header("Content-Type","application/json").header("X-Workspace-Token",token)
                .POST(HttpRequest.BodyPublishers.ofString(body.toString())).build();
        try {
            var response=client.send(request,HttpResponse.BodyHandlers.ofString());
            if (response.statusCode()!=200)
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY,"智能体服务未交付，状态 "+response.statusCode());
            return json.readTree(response.body());
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"调用已中断");
        } catch (IOException ex) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY,"本地智能体服务不可用");
        }
    }

    Result commit(long user,long session,Item input,Options options,List<Entry> snapshot,JsonNode result) {
        return transaction.execute(tx->{
            workspace.lockSession(user,session);
            if (!snapshot.equals(workspace.list(user,session,null,false)))
                throw new ResponseStatusException(HttpStatus.CONFLICT,"学习状态已变化，旧结果尚未写入");
            String run=result.path("runId").asText(),status=result.path("status").asText();
            var outputs=result.path("outputs");
            require(run.matches("v3_[a-f0-9]{32}") && outputs.isArray() && !outputs.isEmpty() && outputs.size()<=32
                    && result.path("calls").isArray() && Set.of("completed","waiting").contains(status),"无效交付");
            var bindings=new HashMap<String,String>();
            Set<String> scope=options.sourceKeys()==null?Set.of():new HashSet<>(options.sourceKeys());
            for (Entry entry:snapshot) {
                var item=entry.item();
                if (inScope(item,input.key(),scope)) bindings.put(item.key(),item.key());
            }
            var entries=new ArrayList<Entry>();
            var refs=new ArrayList<String>();
            refs.add(input.key());
            int minutes=0,planned=0;
            for (JsonNode row:outputs) {
                String key=row.path("key").asText();
                Kind kind=Kind.valueOf(row.path("kind").asText());
                Role role=Role.valueOf(row.path("role").asText());
                require(key.equals(run+"_N"+(entries.size()+1)) && role!=Role.HARNESS,"无效成果编号或角色");
                if(options.role()!=null) require(role.name().equalsIgnoreCase(options.role()),"独立任务不可越权");
                if(Boolean.FALSE.equals(options.allowTest())) require(kind!=Kind.QUIZ && kind!=Kind.PRACTICAL,"禁止出题");
                Integer time=row.hasNonNull("minutes")?row.get("minutes").intValue():null;
                if(kind==Kind.TASK || kind==Kind.PLAN) {
                    require(time!=null && time>0 && time<=10080,"任务分钟数无效");
                    if(kind==Kind.TASK) minutes+=time;
                    else planned+=time;
                }
                String replaces=row.path("replaces").asText(null);
                require(replaces==null || kind==Kind.PLAN,"只允许规划师替换旧计划");
                var job=new HarnessDelivery.Assignment(run,key,role,kind,replaces,time,bindings);
                Entry saved=delivery.deliver(user,session,job,row);
                require(saved.item().refs().contains(input.key()),"交付未关联本轮学生事件");
                entries.add(saved);
                bindings.put(key,key);
                refs.add(key);
            }
            require(planned==minutes && (options.minutes()==null || minutes<=options.minutes()),"计划时长不合规");
            var audit=json.createObjectNode().put("status",status)
                    .put("baseline",options.role()==null && Boolean.TRUE.equals(options.baseline()));
            var calls=audit.putArray("calls");
            for (var call:result.path("calls")) {
                var clean=calls.addObject();
                for(String field:List.of("role","stage","reason","usage","outputs","next","error","withdrawn","message","id","respond_to","pending",
                        "action","verdict","actions","hinted"))
                    if(call.has(field)) clean.set(field,call.get(field));
            }
            entries.add(workspace.publish(user,session,new Item(run+"_log",Kind.DECISION,Role.HARNESS,
                    "协作记录",audit.toString(),refs,null,null,null,false,run),null));
            return new Result(run,status,entries);
        });
    }
}
