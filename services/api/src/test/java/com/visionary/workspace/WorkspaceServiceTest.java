package com.visionary.workspace;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.visionary.security.CustomUserDetails;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Import;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.*;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.test.context.junit.jupiter.SpringJUnitConfig;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.EnableTransactionManagement;
import org.springframework.web.server.ResponseStatusException;

import javax.sql.DataSource;
import java.util.*;

import static com.visionary.workspace.Workspace.*;
import static org.assertj.core.api.Assertions.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringJUnitConfig(WorkspaceServiceTest.Config.class)
class WorkspaceServiceTest {
    @Configuration
    @EnableTransactionManagement
    @Import(WorkspaceService.class)
    static class Config {
        @Bean DataSource dataSource() {
            return new DriverManagerDataSource("jdbc:h2:mem:workspace;MODE=MySQL;DB_CLOSE_DELAY=-1","sa","");
        }
        @Bean JdbcTemplate jdbc(DataSource ds) { return new JdbcTemplate(ds); }
        @Bean DataSourceTransactionManager tx(DataSource ds) { return new DataSourceTransactionManager(ds); }
        @Bean ObjectMapper mapper() { return new ObjectMapper(); }
    }

    @Autowired WorkspaceService service;
    @Autowired JdbcTemplate db;
    @Autowired ObjectMapper json;
    @Autowired DataSourceTransactionManager tx;
    MockMvc mvc;
    static final String URL="/api/learning-sessions/1/workspace";

    @BeforeEach void setup() {
        prepareDatabase();
        mvc=MockMvcBuilders.standaloneSetup(new WorkspaceController(service)).build();
        var user=new CustomUserDetails(10L,"test","","","",List.of(),true,true,true,true);
        SecurityContextHolder.getContext().setAuthentication(new UsernamePasswordAuthenticationToken(user,"",List.of()));
    }

    void prepareDatabase() {
        assertThat(db.getDataSource()).isInstanceOf(DriverManagerDataSource.class);
        assertThat(((DriverManagerDataSource) db.getDataSource()).getUrl()).startsWith("jdbc:h2:mem:");
        db.execute("DROP TABLE IF EXISTS study_workspace_item");
        db.execute("DROP TABLE IF EXISTS learning_session");
        db.execute("CREATE TABLE learning_session(id BIGINT PRIMARY KEY,user_id BIGINT)");
        db.update("INSERT INTO learning_session VALUES(1,10),(2,20)");
        new ResourceDatabasePopulator(new ClassPathResource("db/migration/V31__study_workspace.sql")).execute(db.getDataSource());
    }

    @AfterEach void clear() { SecurityContextHolder.clearContext(); }

    WorkspaceTurns turns(String token,int port) {
        return new WorkspaceTurns(service,new HarnessDelivery(service),json,
                new org.springframework.transaction.support.TransactionTemplate(tx),token,port);
    }

    @Test void baselineAndModelCanCoexistWithoutLoggingKey() throws Exception {
        var opt=json.readValue("""
                {"provider":"qwen-plus","apiKey":"sample-test-secret","baseline":true}
                """,WorkspaceTurns.Options.class);
        assertThat(opt.provider()).isEqualTo("qwen-plus");
        assertThat(opt.apiKey()).isEqualTo("sample-test-secret");
        assertThat(opt.baseline()).isTrue();
        assertThat(opt.toString()).doesNotContain("sample-test-secret");
        assertThat(new WorkspaceTurns.Options(null,null,true).baseline()).isFalse();
    }

    @Test void clarificationReferencesOnlyTheOriginalCard() throws Exception {
        add("req",Kind.REQUEST,Role.STUDENT);
        add("card",Kind.CLARIFY,Role.TUTOR,"req");
        mvc.perform(post(URL+"/submissions").contentType("application/json")
                .content("{\"key\":\"info\",\"text\":\"more\",\"clarification\":\"card\"}"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.item.refs[0]").value("card"));
        assertThatThrownBy(()->add("bad",Kind.REQUEST,Role.STUDENT,"req")).isInstanceOf(IllegalArgumentException.class);
    }

    @Test void failedBatchOrStaleSnapshotCannotPublish() throws Exception {
        var input=add("u",Kind.REQUEST,Role.STUDENT).item();
        var snapshot=service.list(10,1,null,false);
        var handler=turns("",8765);
        var opt=new WorkspaceTurns.Options(null,10,true);
        var result=json.readTree("""
                {"runId":"v3_11111111111111111111111111111111","status":"completed","calls":[],
                "outputs":[{"key":"v3_11111111111111111111111111111111_N1","kind":"LESSON",
                "role":"TUTOR","status":"active","content":"first","refs":["u"]},
                {"key":"v3_11111111111111111111111111111111_N2","kind":"QUIZ",
                "role":"ASSESSOR","status":"active","content":"missing rubric","refs":["u"]}]}
                """);
        assertThatThrownBy(()->handler.commit(10,1,input,opt,snapshot,result)).isInstanceOf(IllegalArgumentException.class);
        assertThat(service.list(10,1,null,false)).isEqualTo(snapshot);
        add("new",Kind.REQUEST,Role.STUDENT);
        assertThatThrownBy(()->handler.commit(10,1,input,opt,snapshot,result)).isInstanceOf(ResponseStatusException.class);
    }

    @Test
    @Order(Integer.MAX_VALUE)
    @org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable(named="V3_LIVE",matches="yes")
    void liveBridge() throws Exception {
        String token=UUID.randomUUID().toString();
        int port;
        try(var socket=new java.net.ServerSocket(0,0,java.net.InetAddress.getByName("127.0.0.1"))) {
            port=socket.getLocalPort();
        }
        var dir=java.nio.file.Path.of("../mentors").toAbsolutePath().normalize();
        var start=new ProcessBuilder(System.getenv("V3_PYTHON"),"-X","utf8","run.py")
                .directory(dir.toFile()).redirectErrorStream(true).redirectOutput(new java.io.File("target/v3-server.log"));
        start.environment().put("WORKSPACE_AGENT_TOKEN",token);
        start.environment().put("WORKSPACE_AGENT_PORT",Integer.toString(port));
        var process=start.start();
        try {
            for(int i=0;i<60;i++) {
                if(!process.isAlive()) fail("See target/v3-server.log");
                try(var socket=new java.net.Socket("127.0.0.1",port)) { break; }
                catch(java.io.IOException ex) { Thread.sleep(500); }
            }
            var client=MockMvcBuilders.standaloneSetup(new WorkspaceTurnController(turns(token,port))).build();
            service.importMaterial(10,1,json.readValue(dir.resolve("speed.example.json").toFile(),MaterialImport.class));
            var output=new ArrayList<Object>();
            String exercise=null;
            for(String event:List.of("intro","wrong","reschedule")) {
                var request=switch(event) {
                    case "intro" -> new Submission(event,"提炼知识点，制定12分钟自学计划，讲解等路程的平均速度，再出一道相关的等路程计算题让我做。",null,false,null);
                    case "wrong" -> new Submission(event,"我的答案是把两段速度直接相加，不用除以时间，因为路程一样长。",exercise,false,null);
                    default -> new Submission(event,"只剩4分钟，只重新规划学习任务，不要出题。",null,false,null);
                };
                new WorkspaceController(service).submit(1,request);
                String options=event.equals("reschedule")?"{\"minutes\":4,\"allowTest\":false}":"{\"minutes\":12}";
                String body=client.perform(post(URL+"/turns/"+event).contentType("application/json").content(options))
                        .andExpect(status().isOk()).andReturn().getResponse().getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
                assertThat(body).doesNotContain("teacher_rubric","\"rubric\"");
                var response=json.readTree(body);
                output.add(response);
                json.writerWithDefaultPrettyPrinter().writeValue(new java.io.File(
                        System.getenv("V3_MYSQL_SCHEMA")==null?"target/v3-live.json":"target/v3-mysql-live.json"),output);
                if(event.equals("intro")) {
                    assertThat(service.list(10,1,Section.LESSONS,false)).isNotEmpty();
                    assertThat(service.list(10,1,Section.PATH,false)).isNotEmpty();
                    exercise=service.list(10,1,Section.PRACTICE,false).stream()
                            .filter(e->e.item().kind()==Kind.QUIZ || e.item().kind()==Kind.PRACTICAL)
                            .findFirst().orElseThrow().item().key();
                    assertThat(service.trace(10,1,exercise)).extracting(e->e.item().kind()).contains(Kind.SOURCE,Kind.CONCEPT);
                }
                if(event.equals("reschedule")) {
                    assertThat(body).doesNotContain("\"kind\":\"QUIZ\"","\"kind\":\"PRACTICAL\"");
                    client.perform(post(URL+"/turns/"+event).contentType("application/json").content(options))
                            .andExpect(status().isConflict());
                }
                System.out.println("V3 saved "+event+" "+response.path("status"));
            }
            assertThat(service.list(10,1,Section.PATH,false)).filteredOn(e->e.item().kind()==Kind.TASK)
                    .isNotEmpty().allSatisfy(e->assertThat(e.item().minutes()).isLessThanOrEqualTo(4));
            assertThat(service.list(10,1,Section.PROGRESS,false)).extracting(e->e.item().kind()).contains(Kind.DIAGNOSIS,Kind.MASTERY);
        } finally {
            process.destroyForcibly().waitFor();
        }
    }

    Entry add(String key,Kind kind,Role role,String...refs) {
        return service.publish(10,1,new Item(key,kind,role,key,"测试内容",List.of(refs),null,null,null,false,"test"),null);
    }

    void loadRealRun() throws Exception {
        var delivery=new HarnessDelivery(service);
        var state=json.readTree(new ClassPathResource("workspace-v2.json").getInputStream());
        var src=state.path("sources").path("S1");
        var loc=new Location("speed-demo",src.get("source_id").asText(),src.get("segment_id").asText(),
                "pptx","slide_text",src.get("page").asInt(),null,null);
        String run=state.get("session_id").asText();
        service.publish(10,1,new Item("S1",Kind.SOURCE,Role.PLUGIN,"课件",src.get("text").asText(),List.of(),null,loc,null,false,run),null);
        service.publish(10,1,new Item("U1",Kind.REQUEST,Role.STUDENT,"目标",state.get("goal").asText(),List.of(),null,null,null,false,run),null);
        for (String id:List.of("A1","A2","A3")) {
            var a=state.path("artifacts").path(id);
            Role role=Role.valueOf(a.get("role").asText().toUpperCase(Locale.ROOT));
            Kind kind=switch(role) {
                case GUIDE -> Kind.INDEX;
                case TUTOR -> Kind.LESSON;
                case ASSESSOR -> Kind.QUIZ;
                default -> throw new AssertionError();
            };
            var job=new HarnessDelivery.Assignment(run,id,role,kind,null,null,Map.of("S1","S1","U1","U1","A1","A1","A2","A2"));
            delivery.deliver(10,1,job,a);
        }
    }

    @Test void realOutputCanBeReadBySectionAndTraced() throws Exception {
        loadRealRun();
        mvc.perform(get(URL).param("section","PRACTICE")).andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(1)).andExpect(jsonPath("$[0].item.key").value("A3"));
        String body=mvc.perform(get(URL+"/A3/trace")).andExpect(status().isOk()).andReturn().getResponse().getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        assertThat(body).contains("A2","A1","S1","U1","240","page").doesNotContain("rubric","480÷10");
        assertThat(service.gradingKey(10,1,Role.DIAGNOSTICIAN,"A3")).contains("480÷10");
        assertThatThrownBy(()->service.gradingKey(10,1,Role.COMPANION,"A3")).isInstanceOf(ResponseStatusException.class);
    }

    @Test void correctOnlyDependentOutputs() throws Exception {
        loadRealRun();
        add("plan",Kind.PLAN,Role.PLANNER,"A1");
        add("task",Kind.TASK,Role.PLANNER,"plan");
        add("reply",Kind.REPLY,Role.COMPANION,"U1","A2");
        add("decision",Kind.DECISION,Role.HARNESS,"A3");
        mvc.perform(post(URL+"/submissions").contentType("application/json")
                .content("{\"key\":\"U2\",\"exercise\":\"A3\",\"text\":\"50\"}")).andExpect(status().isOk());
        add("D",Kind.DIAGNOSIS,Role.DIAGNOSTICIAN,"U2");
        add("K1",Kind.CONCEPT,Role.GUIDE,"S1");
        add("M",Kind.MASTERY,Role.DIAGNOSTICIAN,"U2","K1");
        add("R",Kind.REPORT,Role.PLANNER,"D");
        assertThat(service.list(10,1,null,false)).extracting(Entry::section).contains(Section.values());
        mvc.perform(post(URL+"/submissions").contentType("application/json")
                .content("{\"key\":\"U3\",\"exercise\":\"A3\",\"text\":\"48\",\"replaces\":\"U2\"}")).andExpect(status().isOk());
        assertThat(service.list(10,1,null,false)).extracting(e->e.item().key())
                .contains("plan","task","A3","U3").doesNotContain("U2","D","M","R");
        assertThat(service.trace(10,1,"R").get(0).invalidatedBy()).isEqualTo("U3");
        assertThatThrownBy(()->add("stale",Kind.REPORT,Role.PLANNER,"D")).isInstanceOf(IllegalArgumentException.class);
    }

    @Test void speechImportUsesSimplifiedChineseWithoutReview() throws Exception {
        String data="""
            {"course_id":"c","source_id":"v","kind":"video","segments":[
              {"segment_id":"s","text":"我們就把它稱為隨機試驗，Python 3","method":"asr","start_s":2,"end_s":4}]}
            """;
        mvc.perform(post(URL+"/materials").contentType("application/json").content(data))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].item.location.evidence.pending").value(false))
                .andExpect(jsonPath("$[0].item.content").value("我们就把它称为随机试验，Python 3"));
    }

    @Test void scopedGuideReceivesLegacySpeechInSimplifiedChineseAndOnlySelectedSources() throws Exception {
        var evidence=new Evidence("lecture.mp4",null,null,.55,null,null,"隨機試驗",true,null);
        var location=new Location("c","v","1","video","asr",null,0.0,5.0,evidence);
        service.publish(10,1,new Item("legacy",Kind.SOURCE,Role.PLUGIN,"video","隨機試驗",
                List.of(),null,location,null,false,null),null);
        service.importMaterial(10,1,new MaterialImport("c","another","text",
                List.of(new MaterialImport.Segment("1","text","别的资料",null,null,null))));
        add("request",Kind.REQUEST,Role.STUDENT);
        try (var mentor=new okhttp3.mockwebserver.MockWebServer()) {
            mentor.start();
            mentor.enqueue(new okhttp3.mockwebserver.MockResponse().setResponseCode(503));
            var turn=turns("local-test",mentor.getPort());
            var options=new WorkspaceTurns.Options("guide",null,false,null,null,false,List.of("legacy"));
            assertThatThrownBy(()->turn.run(10,1,"request",options)).isInstanceOf(ResponseStatusException.class);
            var request=mentor.takeRequest(5,java.util.concurrent.TimeUnit.SECONDS);
            assertThat(request).isNotNull();
            var items=json.readTree(request.getBody().readUtf8()).path("items");
            assertThat(items).hasSize(2);
            assertThat(items.get(0).path("content").asText()).isEqualTo("随机试验");
            assertThat(items.get(0).path("location").has("evidence")).isFalse();
        }
    }

    @Test void slideTextGetsFullPagePreview() throws Exception {
        String image="images/"+"a".repeat(64)+".png";
        String data="""
            {"course_id":"c","source_id":"s","kind":"pptx","segments":[
              {"segment_id":"s","text":"课件正文","method":"slide_text","page":2}],
              "images":[{"scope":"page","page":2,"image_path":"%s"}]}
            """.formatted(image);
        mvc.perform(post(URL+"/materials").contentType("application/json").content(data))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].item.location.evidence.imagePath").value(image));
    }

    @Test void pluginAndFallback() throws Exception {
        String data="{\"course_id\":\"c\",\"source_id\":\"v\",\"kind\":\"video\",\"segments\":["
                +"{\"segment_id\":\"p1\",\"text\":\"a\",\"start_s\":0,\"end_s\":10},"
                +"{\"segment_id\":\"p2\",\"text\":\"b\"}]}";
        for(int i=0;i<2;i++) mvc.perform(post(URL+"/materials").contentType("application/json").content(data))
                .andExpect(status().isOk()).andExpect(jsonPath("$[0].item.location.endSeconds").value(10.0))
                .andExpect(jsonPath("$[1].item.location.page").doesNotExist());
        assertThat(service.list(10,1,null,false)).hasSize(2);
        db.update("DELETE FROM learning_session WHERE id=1");
        assertThat(db.queryForObject("SELECT COUNT(*) FROM study_workspace_item",Integer.class)).isZero();
    }

    @Test void rejectUnverifiedDeliveries() throws Exception {
        var delivery=new HarnessDelivery(service);
        var job=new HarnessDelivery.Assignment("run","A1",Role.GUIDE,Kind.INDEX,null,null,Map.of());
        var output=json.createObjectNode().put("status","pending").put("role","guide").put("content","unverified");
        output.putArray("refs").add("S1");
        assertThatThrownBy(()->delivery.deliver(10,1,job,output)).isInstanceOf(IllegalArgumentException.class);
        output.put("status","active");
        assertThatThrownBy(()->delivery.deliver(10,1,job,output)).isInstanceOf(IllegalArgumentException.class);
        assertThat(service.list(10,1,null,false)).isEmpty();
    }

    @Test void batchIsAtomic() {
        var input=new MaterialImport("c","s","text",List.of(
                new MaterialImport.Segment("1",null,"OK",null,null,null),
                new MaterialImport.Segment("2",null," ",null,null,null)));
        assertThatThrownBy(()->service.importMaterial(10,1,input)).isInstanceOf(IllegalArgumentException.class);
        assertThat(service.list(10,1,null,false)).isEmpty();
    }

    @Test void roleEvidenceAndOwnership() throws Exception {
        add("U1",Kind.REQUEST,Role.STUDENT);
        assertThatThrownBy(()->add("f",Kind.LESSON,Role.PLANNER,"U1")).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(()->add("m",Kind.MASTERY,Role.DIAGNOSTICIAN,"U1")).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(()->add("x",Kind.CONCEPT,Role.GUIDE,"S99")).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(()->add("U1",Kind.DECISION,Role.HARNESS,"U1")).isInstanceOf(ResponseStatusException.class);
        mvc.perform(get("/api/learning-sessions/2/workspace")).andExpect(status().isNotFound());
        SecurityContextHolder.clearContext();
        mvc.perform(get(URL)).andExpect(status().isUnauthorized());
    }
}
