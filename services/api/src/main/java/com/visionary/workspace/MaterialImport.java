package com.visionary.workspace;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.*;
import static com.visionary.workspace.Workspace.*;
import static com.visionary.workspace.WorkspaceService.*;

/** Same names as the course plugin. Missing locations remain absent. */
public record MaterialImport(@JsonProperty("course_id") String course,
                             @JsonProperty("source_id") String source,
                             String kind, List<Segment> segments) {
    public record Segment(@JsonProperty("segment_id") String id, String method, String text, Integer page,
                          @JsonProperty("start_s") Double start, @JsonProperty("end_s") Double end) {}

    static void validate(Location l) {
        require(l!=null && present(l.courseId()) && present(l.sourceId()) && present(l.segmentId()), "缺少材料标识");
        require(present(l.media()) && Set.of("pptx","video","text").contains(l.media()), "材料类型无效");
        require(l.page()==null || (l.media().equals("pptx") && l.page()>0), "课件页码无效");
        if (l.startSeconds()!=null || l.endSeconds()!=null) {
            require(l.media().equals("video") && l.startSeconds()!=null && l.endSeconds()!=null
                    && l.startSeconds()>=0 && l.startSeconds()<l.endSeconds() && Double.isFinite(l.endSeconds()), "视频时间范围无效");
        }
    }

    List<Item> items() {
        require(segments!=null && !segments.isEmpty() && segments.size()<=1000, "每批须提供 1 至 1000 个片段");
        var result=new ArrayList<Item>();
        var seen=new HashSet<String>();
        for (Segment seg:segments) {
            require(seg!=null && seen.add(seg.id()), "无效或重复片段");
            Location loc=new Location(course,source,seg.id(),kind,seg.method(),seg.page(),seg.start(),seg.end());
            validate(loc);
            String identity=course.length()+":"+course+source.length()+":"+source+seg.id();
            String key="src_"+UUID.nameUUIDFromBytes(identity.getBytes(java.nio.charset.StandardCharsets.UTF_8));
            result.add(new Item(key,Kind.SOURCE,Role.PLUGIN,source+" / "+seg.id(),seg.text(),List.of(),null,loc,null,false,null));
        }
        return result;
    }
}
