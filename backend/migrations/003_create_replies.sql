CREATE TABLE replies (
    id SERIAL PRIMARY KEY,
    story_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    parent_reply_id INTEGER,
    message TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP,

    CONSTRAINT fk_replies_story
        FOREIGN KEY (story_id)
        REFERENCES stories(id)
        ON DELETE CASCADE,

    CONSTRAINT fk_replies_user
        FOREIGN KEY (user_id)
        REFERENCES users(id),

    CONSTRAINT unique_reply_story
        UNIQUE (id, story_id),

    CONSTRAINT fk_replies_parent
        FOREIGN KEY (parent_reply_id, story_id)
        REFERENCES replies(id, story_id),

    CONSTRAINT reply_message_check
        CHECK (LENGTH(TRIM(message)) > 0),

    CONSTRAINT reply_not_own_parent
        CHECK (parent_reply_id <> id)
);

CREATE INDEX replies_story_id_idx
    ON replies(story_id);

CREATE INDEX replies_parent_id_idx
    ON replies(parent_reply_id);