package com.visionary.workspace;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.github.houbb.opencc4j.util.ZhConverterUtil;
import java.util.*;
import static com.visionary.workspace.Workspace.*;
import static com.visionary.workspace.WorkspaceService.*;

/** Same names as the course plugin. Missing locations remain absent. */
public record MaterialImport(@JsonProperty("course_id") String course,
                             @JsonProperty("source_id") String source,
                             String kind, List<Segment> segments,
                             String filename, @JsonProperty("content_sha256") String digest, List<PageAsset> images) {
    public MaterialImport(String course,String source,String kind,List<Segment> segments) {
        this(course,source,kind,segments,null,null,null);
    }
    public record PageAsset(Integer page, String scope, @JsonProperty("image_path") String path) {}

    static String speechText(String method, String text) {
        return "asr".equals(method) && text!=null ? ZhConverterUtil.toSimple(text) : text;
    }

    static Item readableSource(Item item) {
        if (item.kind()!=Kind.SOURCE || item.location()==null) return item;
        String text=speechText(item.location().method(),item.content());
        if (Objects.equals(text,item.content())) return item;
        return new Item(item.key(),item.kind(),item.role(),item.title(),text,item.refs(),
                item.replaces(),item.location(),item.minutes(),item.hinted(),item.runId(),item.quote());
    }

    public record Segment(@JsonProperty("segment_id") String id, String method, String text, Integer page,
                          @JsonProperty("start_s") Double start, @JsonProperty("end_s") Double end,
                          @JsonProperty("image_path") String imagePath, Double confidence, String section, String model) {
        public Segment(String id,String method,String text,Integer page,Double start,Double end) {
            this(id,method,text,page,start,end,null,null,null,null);
        }
    }

    static boolean pending(Item item) {
        return item.kind()==Kind.SOURCE && item.location().evidence()!=null && item.location().evidence().pending();
    }

    static void validate(Location l) {
        require(l!=null && present(l.courseId()) && present(l.sourceId()) && present(l.segmentId()), "缺少材料标识");
        String m=Objects.toString(l.method(),"");
        boolean visual=m.equals("ocr")||m.equals("visual");
        boolean video="video".equals(l.media());
        boolean slides="pptx".equals(l.media())||"ppt".equals(l.media());
        boolean pdf="pdf".equals(l.media());
        boolean paged=slides||pdf;
        boolean legacy=m.isEmpty() && (video||slides);
        require(legacy || (video&&(visual||m.equals("asr"))) || (slides&&(visual||m.equals("slide_text"))) ||
                (pdf&&(visual||m.equals("pdf_text"))) || ("image".equals(l.media())&&visual)
                || ("text".equals(l.media())&&(m.isEmpty()||m.equals("text"))),"材料类型与提取方式不匹配");
        require(paged ? (l.page()==null ? legacy : l.page()>0) : l.page()==null,"页码无效");
        if (video) {
            if (legacy && l.startSeconds()==null && l.endSeconds()==null) return;
            require(l.startSeconds()!=null && l.endSeconds()!=null && Double.isFinite(l.endSeconds())
                    && l.startSeconds()>=0 && (visual ? l.startSeconds()<=l.endSeconds() : l.startSeconds()<l.endSeconds()),
                    "视频时间范围无效");
        } else require(l.startSeconds()==null && l.endSeconds()==null,"非视频材料不应包含时间范围");
    }

    private static boolean validImage(String path) {
        return path!=null && path.matches("images/[a-f0-9]{64}[.]png");
    }

    List<Item> items() {
        require(segments!=null && !segments.isEmpty() && segments.size()<=1000, "每批须提供 1 至 1000 个片段");
        require(digest==null||digest.matches("[a-f0-9]{64}"),"材料摘要无效");
        var previews=new HashMap<Integer,String>();
        if (images!=null) for (PageAsset image:images) {
            if (image==null || !"page".equals(image.scope())) continue;
            require(image.page()!=null && image.page()>0 && validImage(image.path()),"页面预览引用无效");
            previews.putIfAbsent(image.page(),image.path());
        }
        var result=new ArrayList<Item>();
        var seen=new HashSet<String>();
        for (Segment seg:segments) {
            require(seg!=null && seen.add(seg.id()), "无效或重复片段");
            require(seg.confidence()==null || (seg.confidence()>=0 && seg.confidence()<=1),"置信度无效");
            require(seg.imagePath()==null || validImage(seg.imagePath()),"图片引用无效");
            boolean recognized=Set.of("asr","ocr","visual").contains(Objects.toString(seg.method(),""));
            var evidence=new Evidence(filename,digest,previews.getOrDefault(seg.page(),seg.imagePath()),
                    seg.confidence(),seg.section(),seg.model(),recognized?seg.text():null,false,null);
            Location loc=new Location(course,source,seg.id(),kind,seg.method(),seg.page(),seg.start(),seg.end(),evidence);
            validate(loc);
            String identity=course.length()+":"+course+source.length()+":"+source+seg.id();
            String key="src_"+UUID.nameUUIDFromBytes(identity.getBytes(java.nio.charset.StandardCharsets.UTF_8));
            result.add(new Item(key,Kind.SOURCE,Role.PLUGIN,(present(filename)?filename:source)+" / "+seg.id(),
                    speechText(seg.method(),seg.text()),List.of(),null,loc,null,false,null));
        }
        return result;
    }
}
