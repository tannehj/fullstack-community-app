import psycopg2
import pytest

from conftest import TEST_DATABASE_URL


@pytest.fixture
def db():
    conn = psycopg2.connect(TEST_DATABASE_URL)
    cursor = conn.cursor()

    yield cursor

    conn.rollback()
    cursor.close()
    conn.close()


@pytest.fixture
def sample_data(db):
    db.execute("""
        INSERT INTO users (name, username, password_hash)
        VALUES ('Test User', 'testuser', 'testhash')
        RETURNING id
    """)
    user_id = db.fetchone()[0]

    db.execute("""
        INSERT INTO stories (story, user_id)
        VALUES ('First story', %s)
        RETURNING id
    """, (user_id,))
    story_id = db.fetchone()[0]

    db.execute("""
        INSERT INTO stories (story, user_id)
        VALUES ('Second story', %s)
        RETURNING id
    """, (user_id,))
    second_story_id = db.fetchone()[0]

    return user_id, story_id, second_story_id


def create_reply(db, user_id, story_id,
                 message="Test reply", parent_id=None):

    db.execute("""
        INSERT INTO replies (
            user_id, story_id, message, parent_reply_id
        )
        VALUES (%s, %s, %s, %s)
        RETURNING id
    """, (user_id, story_id, message, parent_id))

    return db.fetchone()[0]


def test_create_valid_reply(db, sample_data):
    user_id, story_id, _ = sample_data

    reply_id = create_reply(db, user_id, story_id)

    assert reply_id is not None


def test_create_nested_reply(db, sample_data):
    user_id, story_id, _ = sample_data

    parent_id = create_reply(db, user_id, story_id)

    reply_id = create_reply(
        db, user_id, story_id, parent_id=parent_id
    )

    db.execute("""
        SELECT parent_reply_id
        FROM replies
        WHERE id = %s
    """, (reply_id,))

    assert db.fetchone()[0] == parent_id


def test_reject_nonexistent_story(db, sample_data):
    user_id, _, _ = sample_data

    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        create_reply(db, user_id, 999999)


def test_reject_nonexistent_user(db, sample_data):
    _, story_id, _ = sample_data

    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        create_reply(db, 999999, story_id)


def test_reject_parent_from_different_story(db, sample_data):
    user_id, story_id, second_story_id = sample_data

    parent_id = create_reply(db, user_id, story_id)

    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        create_reply(
            db, user_id, second_story_id,
            parent_id=parent_id
        )


def test_reject_empty_reply(db, sample_data):
    user_id, story_id, _ = sample_data

    with pytest.raises(psycopg2.errors.CheckViolation):
        create_reply(db, user_id, story_id, message="   ")


def test_delete_story_removes_replies(db, sample_data):
    user_id, story_id, _ = sample_data

    parent_id = create_reply(db, user_id, story_id)

    create_reply(
        db, user_id, story_id, parent_id=parent_id
    )

    db.execute("""
        DELETE FROM stories WHERE id = %s
    """, (story_id,))

    db.execute("""
        SELECT COUNT(*) FROM replies
        WHERE story_id = %s
    """, (story_id,))

    assert db.fetchone()[0] == 0