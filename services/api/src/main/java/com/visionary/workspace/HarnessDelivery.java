package com.visionary.workspace;

import com.fasterxml.jackson.databind.JsonNode;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;

import static com.visionary.workspace.Workspace.*;
import static com.visionary.workspace.WorkspaceService.*;

/** Server-side mapping of approved Harness artifacts to persistent workspace entries. */
@Service
@RequiredArgsConstructor
public class HarnessDelivery {
    private final WorkspaceService workspace;

    // The orchestrator supplies the assignment and session-specific bindings, never the browser.
    public record Assignment(String runId, String key, Role role, Kind kind, String replaces,
                             Integer minutes, Map<String,String> bindings) {}

    public Entry deliver(long user, long session, Assignment job, JsonNode output) {
        require(job!=null && present(job.runId()) && job.role()!=null && job.kind()!=null
                && job.role()!=Role.PLUGIN && job.role()!=Role.STUDENT && job.bindings()!=null, "缺少有效的智能体任务");
        require(output!=null && "active".equals(output.path("status").asText())
                && job.role().name().equalsIgnoreCase(output.path("role").asText()), "产物状态或执行角色不符");
        require(output.path("refs").isArray() && output.path("content").isTextual(), "缺失正文或引用");
        var refs=new LinkedHashSet<String>();
        for (var ref:output.get("refs")) {
            String target=job.bindings().get(ref.asText());
            require(ref.isTextual() && present(target), "无法定位依据 "+ref.asText());
            refs.add(target);
        }
        String title=output.path("title").asText(output.path("focus").asText(""));
        String quote=job.kind()==Kind.CONCEPT && output.hasNonNull("quote")
                ? output.path("quote").asText() : null;
        if (quote!=null) {
            require(present(quote) && workspace.list(user,session,Section.MATERIALS,false).stream()
                    .anyMatch(e->refs.contains(e.item().key()) && e.item().content().contains(quote)), "引句与原文不符");
        }
        if (!present(title)) title=job.kind().name();
        var item=new Item(job.key(),job.kind(),job.role(),title,output.get("content").asText(),
                List.copyOf(refs),job.replaces(),null,job.minutes(),false,job.runId(),quote);
        return workspace.publish(user,session,item,output.path("rubric").asText(null));
    }
}
