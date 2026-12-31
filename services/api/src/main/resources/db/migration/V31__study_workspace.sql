CREATE TABLE study_workspace_item (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    session_id BIGINT NOT NULL,
    item_key VARCHAR(96) NOT NULL,
    section_name VARCHAR(24) NOT NULL,
    public_json LONGTEXT NOT NULL,
    teacher_rubric LONGTEXT,
    invalidated_by VARCHAR(96),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_workspace_key UNIQUE (session_id, item_key),
    CONSTRAINT fk_workspace_session FOREIGN KEY (session_id) REFERENCES learning_session(id) ON DELETE CASCADE
);
CREATE INDEX idx_workspace_section ON study_workspace_item(session_id, section_name, invalidated_by);
