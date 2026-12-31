package com.visionary.workspace;

import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.test.context.junit.jupiter.SpringJUnitConfig;

import javax.sql.DataSource;
import java.util.List;

import static com.visionary.workspace.Workspace.*;
import static org.assertj.core.api.Assertions.*;

/** Opt-in only. The script provisions a fresh, loopback-only server with a schema-scoped user. */
@EnabledIfEnvironmentVariable(named="V3_MYSQL_SCHEMA",matches="v3_check_[0-9a-f]{16}")
@SpringJUnitConfig(WorkspaceMysqlTest.MysqlConfig.class)
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class WorkspaceMysqlTest extends WorkspaceServiceTest {
    @Configuration
    static class MysqlConfig {
        @Bean @Primary DataSource mysql() {
            int port=Integer.parseInt(System.getenv("V3_MYSQL_PORT"));
            String schema=System.getenv("V3_MYSQL_SCHEMA");
            if (!schema.matches("v3_check_[0-9a-f]{16}") || port<1024 || port>65535)
                throw new IllegalArgumentException("Expected an isolated MySQL test database");
            var ds=new DriverManagerDataSource("jdbc:mysql://127.0.0.1:"+port+"/"+schema
                    +"?sslMode=REQUIRED&serverTimezone=Asia/Shanghai&characterEncoding=UTF-8",
                    "v3_check",System.getenv("V3_MYSQL_PASSWORD"));
            var sql=new JdbcTemplate(ds);
            assertThat(sql.queryForObject("SELECT DATABASE()",String.class)).isEqualTo(schema);
            assertThat(sql.queryForObject("SELECT count(*) FROM information_schema.tables WHERE table_schema=DATABASE()",Integer.class)).isZero();
            var before=Flyway.configure().dataSource(ds).target("30").load();
            before.migrate();
            assertThat(before.info().current().getVersion().getVersion()).isEqualTo("30");
            sql.update("INSERT INTO app_user(id,username) VALUES(10,'check_a'),(20,'check_b'),(30,'prior_user')");
            sql.update("INSERT INTO learning_session(id,user_id,topic) VALUES(3,30,'迁移前会话')");
            var after=Flyway.configure().dataSource(ds).load();
            after.migrate();
            after.validate();
            assertThat(after.info().current().getVersion().getVersion()).isEqualTo("31");
            assertThat(after.migrate().migrationsExecuted).isZero();
            assertThat(sql.queryForObject("SELECT topic FROM learning_session WHERE id=3",String.class)).isEqualTo("迁移前会话");
            return ds;
        }
    }

    @Override void prepareDatabase() {
        assertThat(db.queryForObject("SELECT DATABASE()",String.class)).isEqualTo(System.getenv("V3_MYSQL_SCHEMA"));
        db.update("DELETE FROM learning_session WHERE id IN (1,2) AND user_id IN (10,20)");
        db.update("INSERT INTO learning_session(id,user_id,topic) VALUES(1,10,'中文课件 📚'),(2,20,'另一会话')");
    }

    @Test void mysqlConcurrentRetriesCreateOnlyOneRow() throws Exception {
        var pool=java.util.concurrent.Executors.newFixedThreadPool(2);
        var ready=new java.util.concurrent.CyclicBarrier(2);
        try {
            java.util.concurrent.Callable<Entry> write=()->{
                ready.await(10,java.util.concurrent.TimeUnit.SECONDS);
                return add("same_event", Kind.REQUEST, Role.STUDENT);
            };
            var first=pool.submit(write);
            var second=pool.submit(write);
            assertThat(first.get(20,java.util.concurrent.TimeUnit.SECONDS))
                    .isEqualTo(second.get(20,java.util.concurrent.TimeUnit.SECONDS));
            assertThat(service.list(10,1,null,false)).hasSize(1);
        } finally {
            pool.shutdownNow();
        }
    }

    @Test void mysqlUnicodeAndCrossSessionIsolation() {
        String text="📚 平均速度 = 总路程 ÷ 总时间，单位 km/h。".repeat(1500);
        var item=new Item("unicode",Kind.REQUEST,Role.STUDENT,"长文本",text,List.of(),null,null,null,false,null);
        service.publish(10,1,item,null);
        service.publish(20,2,item,null);
        assertThat(service.list(10,1,null,false)).singleElement().satisfies(e->assertThat(e.item().content()).isEqualTo(text));
        assertThat(db.queryForObject("SELECT @@version",String.class)).startsWith("8.");
        assertThat(db.queryForObject("SELECT COUNT(*) FROM study_workspace_item",Integer.class)).isEqualTo(2);
    }
}
