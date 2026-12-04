import pytest

from app import app
from test_stories import register_and_login


@pytest.fixture
def setup_story(client):
    headers = register_and_login(client, "Owner", "owner")
    response = client.post("/stories", json={"story": "Original story"}, headers=headers)
    assert response.status_code == 201
    return headers, response.get_json()["id"]


def post_reply(client, headers, story_id, message="Test reply", parent_id=None):
    return client.post(
        f"/stories/{story_id}/replies",
        json={"message": message, "parent_reply_id": parent_id},
        headers=headers,
    )


def test_reply_flow(client, setup_story):
    headers, story_id = setup_story
    url = f"/stories/{story_id}/replies"
    assert client.get(url).get_json() == []
    response = post_reply(client, headers, story_id, "  Hello  ")
    assert response.status_code == 201
    parent = response.get_json()
    assert parent["message"] == "Hello"
    assert parent["name"] == "Owner"
    assert parent["story_id"] == story_id
    assert parent["parent_reply_id"] is None
    assert parent["created_at"]
    other = app.test_client()
    other_headers = register_and_login(other, "Other", "other")
    response = post_reply(other, other_headers, story_id, "Welcome", parent["id"])
    assert response.status_code == 201
    child = response.get_json()
    assert child["parent_reply_id"] == parent["id"]
    assert child["name"] == "Other"
    assert child["user_id"] != parent["user_id"]
    assert client.get(url).get_json() == [parent, child]
    reply_url = f"/replies/{parent['id']}"
    response = client.patch(reply_url, json={"message": "Edited"}, headers=headers)
    assert response.status_code == 200
    assert response.get_json()["message"] == "Edited"
    assert client.get(url).get_json()[0]["message"] == "Edited"
    response = client.delete(reply_url, headers=headers)
    assert response.status_code == 200
    assert response.get_json()["deleted_at"]
    assert response.get_json()["message"] is None
    replies = client.get(url).get_json()
    assert replies[0]["message"] is None
    assert replies[1] == child
    assert client.patch(reply_url, json={"message": "Restore"}, headers=headers).status_code == 404
    assert post_reply(client, headers, story_id, parent_id=parent["id"]).status_code == 400


def test_unauthenticated_replies(client, csrf_headers):
    assert client.get("/stories/1/replies").status_code == 401
    assert post_reply(client, csrf_headers, 1).status_code == 401
    assert client.patch("/replies/1", json={"message": "Edit"}, headers=csrf_headers).status_code == 401
    assert client.delete("/replies/1", headers=csrf_headers).status_code == 401


def test_non_owner_cannot_modify_reply(client, setup_story):
    headers, story_id = setup_story
    response = post_reply(client, headers, story_id)
    assert response.status_code == 201
    reply = response.get_json()
    other = app.test_client()
    other_headers = register_and_login(other, "Other", "other")
    url = f"/replies/{reply['id']}"
    assert other.patch(url, json={"message": "Changed"}, headers=other_headers).status_code == 403
    assert other.delete(url, headers=other_headers).status_code == 403
    assert client.get(f"/stories/{story_id}/replies").get_json() == [reply]


@pytest.mark.parametrize("message", ["", "   ", None, 123, "x" * 501])
def test_invalid_reply_message(client, setup_story, message):
    headers, story_id = setup_story
    assert post_reply(client, headers, story_id, message).status_code == 400
    response = post_reply(client, headers, story_id)
    assert response.status_code == 201
    assert client.patch(
        f"/replies/{response.get_json()['id']}",
        json={"message": message}, headers=headers,
    ).status_code == 400


@pytest.mark.parametrize("length", [1, 500])
def test_reply_boundary_lengths(client, setup_story, length):
    headers, story_id = setup_story
    assert post_reply(client, headers, story_id, "x" * length).status_code == 201


@pytest.mark.parametrize("parent_id", [True, 0, -1, "1", 1.5, 2147483648])
def test_invalid_parent_id(client, setup_story, parent_id):
    headers, story_id = setup_story
    assert post_reply(client, headers, story_id, parent_id=parent_id).status_code == 400


def test_parent_must_belong_to_same_story(client, setup_story):
    headers, story_id = setup_story
    response = post_reply(client, headers, story_id)
    assert response.status_code == 201
    parent_id = response.get_json()["id"]
    response = client.post("/stories", json={"story": "Second story"}, headers=headers)
    assert response.status_code == 201
    second_id = response.get_json()["id"]
    assert post_reply(client, headers, second_id, parent_id=parent_id).status_code == 404
    assert client.get(f"/stories/{second_id}/replies").get_json() == []


def test_excessive_nesting_rejected(client, setup_story):
    headers, story_id = setup_story
    response = post_reply(client, headers, story_id)
    assert response.status_code == 201
    response = post_reply(client, headers, story_id, parent_id=response.get_json()["id"])
    assert response.status_code == 201
    assert post_reply(client, headers, story_id, parent_id=response.get_json()["id"]).status_code == 400


def test_missing_resources(client, setup_story):
    headers, story_id = setup_story
    assert client.get("/stories/999999/replies").status_code == 404
    assert post_reply(client, headers, 999999).status_code == 404
    assert post_reply(client, headers, story_id, parent_id=999999).status_code == 404
    assert client.patch("/replies/999999", json={"message": "Edit"}, headers=headers).status_code == 404
    assert client.delete("/replies/999999", headers=headers).status_code == 404


def test_reply_mutations_require_csrf(client, setup_story):
    headers, story_id = setup_story
    response = post_reply(client, headers, story_id)
    assert response.status_code == 201
    url = f"/replies/{response.get_json()['id']}"
    assert post_reply(client, {}, story_id).status_code == 403
    assert client.patch(url, json={"message": "Edit"}).status_code == 403
    assert client.delete(url).status_code == 403
