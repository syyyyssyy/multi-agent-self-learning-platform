package com.visionary.workspace;

import java.time.Instant;
import java.util.List;
import java.util.Set;

/** Public data is deliberately separate from a teacher's grading key. */
public final class Workspace {
    private Workspace() {}

    public enum Section { MATERIALS, KNOWLEDGE, PATH, LESSONS, PRACTICE, PROGRESS, CHAT, COLLABORATION }
    public enum Role { STUDENT, PLUGIN, GUIDE, PLANNER, TUTOR, ASSESSOR, DIAGNOSTICIAN, COMPANION, HARNESS }
    public enum Kind {
        SOURCE(Section.MATERIALS, Role.PLUGIN),
        INDEX(Section.KNOWLEDGE, Role.GUIDE),
        CONCEPT(Section.KNOWLEDGE, Role.GUIDE),
        PLAN(Section.PATH, Role.PLANNER),
        TASK(Section.PATH, Role.PLANNER),
        LESSON(Section.LESSONS, Role.TUTOR),
        QUIZ(Section.PRACTICE, Role.ASSESSOR),
        PRACTICAL(Section.PRACTICE, Role.ASSESSOR),
        ANSWER(Section.PRACTICE, Role.STUDENT),
        DIAGNOSIS(Section.PROGRESS, Role.DIAGNOSTICIAN),
        MASTERY(Section.PROGRESS, Role.DIAGNOSTICIAN),
        REPORT(Section.PROGRESS, Role.PLANNER),
        REQUEST(Section.CHAT, Role.STUDENT),
        REPLY(Section.CHAT, Role.COMPANION),
        CLARIFY(Section.CHAT, Role.TUTOR, Role.GUIDE, Role.COMPANION),
        SUMMARY(Section.PROGRESS, Role.COMPANION),
        REVIEW(Section.COLLABORATION, Role.GUIDE, Role.TUTOR, Role.DIAGNOSTICIAN),
        DECISION(Section.COLLABORATION, Role.HARNESS);

        final Section section;
        final Set<Role> writers;
        Kind(Section section, Role... writers) {
            this.section = section;
            this.writers = Set.of(writers);
        }
    }

    public record Evidence(String filename, String contentSha256, String imagePath, Double confidence,
                           String section, String model, String originalText, boolean pending, String reviewedAt) {}
    public record Location(String courseId, String sourceId, String segmentId, String media,
                           String method, Integer page, Double startSeconds, Double endSeconds, Evidence evidence) {
        public Location(String courseId,String sourceId,String segmentId,String media,String method,
                        Integer page,Double startSeconds,Double endSeconds) {
            this(courseId,sourceId,segmentId,media,method,page,startSeconds,endSeconds,null);
        }
    }
    public record Item(String key, Kind kind, Role role, String title, String content,
                       List<String> refs, String replaces, Location location, Integer minutes,
                       boolean hinted, String runId, String quote) {
        public Item(String key, Kind kind, Role role, String title, String content,
                    List<String> refs, String replaces, Location location, Integer minutes,
                    boolean hinted, String runId) {
            this(key, kind, role, title, content, refs, replaces, location, minutes, hinted, runId, null);
        }
    }
    public record Entry(Item item, Section section, Instant createdAt, String invalidatedBy) {}
    public record Submission(String key, String text, String exercise, boolean hinted, String replaces, String clarification) {
        public Submission(String key,String text,String exercise,boolean hinted,String replaces) {
            this(key,text,exercise,hinted,replaces,null);
        }
    }
}
