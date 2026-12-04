import pytest

from app import app, socketio, get_db_connection
from test_stories import register_and_login
from test_replies import post_reply


@pytest.fixture
def community(client):
    headers = register_and_login(client, "Owner", "owner")
    other = app.test_client()
    other_headers = register_and_login(other, "Other", "other")
    response = client.post("/stories", json={"story": "Integration story"}, headers=headers)
    assert response.status_code == 201
    story_id = response.get_json()["id"]
    sockets = []
    try:
        for http_client in (client, other):
            connection = socketio.test_client(app, flask_test_client=http_client)
            sockets.append(connection)
            assert connection.is_connected()
            connection.get_received()
        yield client, headers, other, other_headers, story_id, sockets
    finally:
        for connection in sockets:
            if connection.is_connected():
                connection.disconnect()


def assert_event(sockets, name, payload):
    for connection in sockets:
        events = connection.get_received()
        assert [(event["name"], event["args"]) for event in events] == [(name, [payload])]


def assert_no_events(sockets):
    for connection in sockets:
        assert connection.get_received() == []


def create_reply(community):
    client, headers, _, _, story_id, sockets = community
    response = post_reply(client, headers, story_id)
    assert response.status_code == 201
    reply = response.get_json()
    assert_event(sockets, "reply_created", reply)
    return reply


def test_create_reply_broadcast(community):
    reply = create_reply(community)
    _, _, other, headers, story_id, sockets = community
    response = post_reply(other, headers, story_id, "Nested reply", reply["id"])
    assert response.status_code == 201
    child = response.get_json()
    assert_event(sockets, "reply_created", child)
    assert other.get(f"/stories/{story_id}/replies").get_json() == [reply, child]


def test_edit_reply_broadcast(community):
    reply = create_reply(community)
    client, headers, other, _, story_id, sockets = community
    response = client.patch(f"/replies/{reply['id']}", json={"message": "Edited"}, headers=headers)
    assert response.status_code == 200
    updated = response.get_json()
    assert updated["message"] == "Edited"
    assert_event(sockets, "reply_updated", updated)
    assert other.get(f"/stories/{story_id}/replies").get_json() == [updated]


def test_delete_reply_broadcast(community):
    reply = create_reply(community)
    client, headers, other, other_headers, story_id, sockets = community
    response = post_reply(other, other_headers, story_id, "Child", reply["id"])
    assert response.status_code == 201
    child = response.get_json()
    assert_event(sockets, "reply_created", child)
    response = client.delete(f"/replies/{reply['id']}", headers=headers)
    assert response.status_code == 200
    deleted = response.get_json()
    assert deleted["message"] is None
    assert deleted["deleted_at"]
    assert_event(sockets, "reply_deleted", deleted)
    assert other.get(f"/stories/{story_id}/replies").get_json() == [deleted, child]


def test_unauthorized_mutations_do_not_broadcast(community):
    reply = create_reply(community)
    _, _, other, headers, story_id, sockets = community
    url = f"/replies/{reply['id']}"
    assert other.patch(url, json={"message": "Changed"}, headers=headers).status_code == 403
    assert other.delete(url, headers=headers).status_code == 403
    assert_no_events(sockets)
    assert other.get(f"/stories/{story_id}/replies").get_json() == [reply]


def test_invalid_mutations_do_not_broadcast(community):
    reply = create_reply(community)
    client, headers, _, _, story_id, sockets = community
    assert post_reply(client, headers, story_id, " ").status_code == 400
    assert post_reply(client, headers, story_id, parent_id=999999).status_code == 404
    assert client.patch(f"/replies/{reply['id']}", json={"message": ""}, headers=headers).status_code == 400
    assert post_reply(client, {}, story_id).status_code == 403
    assert_no_events(sockets)
    assert client.get(f"/stories/{story_id}/replies").get_json() == [reply]


def test_unauthenticated_socket_rejected(client):
    connection = socketio.test_client(app, flask_test_client=client)
    try:
        assert not connection.is_connected()
    finally:
        if connection.is_connected():
            connection.disconnect()


def test_story_deletion_removes_reply_thread(community):
    reply = create_reply(community)
    client, headers, other, other_headers, story_id, sockets = community
    response = post_reply(other, other_headers, story_id, "Child", reply["id"])
    assert response.status_code == 201
    assert_event(sockets, "reply_created", response.get_json())
    response = client.delete(f"/stories/{story_id}", headers=headers)
    assert response.status_code == 200
    assert_event(sockets, "story_deleted", {"id": story_id})
    assert other.get(f"/stories/{story_id}/replies").status_code == 404
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM replies WHERE story_id = %s", (story_id,))
            assert cursor.fetchone()[0] == 0
    finally:
        conn.close()
