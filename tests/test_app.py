"""Automated tests for SmartChat AI."""

import pytest
from app import create_app
from config import Config
from gemini_service import build_contents, build_system_instruction, GeminiServiceError
from models import Conversation, Message, db


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    GEMINI_API_KEY = "test-key"
    MAX_HISTORY_MESSAGES = 30


class FakeGeminiService:
    """Deterministic fake Gemini service for testing context-aware chat."""

    def __init__(self, should_fail: bool = False):
        self.is_configured = True
        self.model_name = "gemini-3.5-flash-lite"
        self.should_fail = should_fail
        self.calls = []

    def generate_reply(self, history_messages, user_message, mode="general", language="auto"):
        self.calls.append(
            {
                "history": [(m.role, m.content) for m in history_messages],
                "user_message": user_message,
                "mode": mode,
                "language": language,
            }
        )
        if self.should_fail:
            raise GeminiServiceError("Simulated API failure")
        return f"[{mode}/{language}] Echo: {user_message} (history={len(history_messages)})"


@pytest.fixture
def client():
    fake_gemini = FakeGeminiService()
    app = create_app(config_object=TestConfig, gemini_service=fake_gemini)
    app.fake_gemini = fake_gemini
    with app.test_client() as test_client:
        yield test_client, app


def test_index_renders(client):
    test_client, _ = client
    res = test_client.get("/")
    assert res.status_code == 200
    assert b"SmartChat AI" in res.data


def test_health_endpoint(client):
    test_client, _ = client
    res = test_client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["gemini_configured"] is True


def test_context_aware_conversation_flow(client):
    test_client, app = client

    # Turn 1: creates conversation automatically
    res1 = test_client.post(
        "/api/chat",
        json={"message": "Hello, I am learning Python.", "mode": "learning", "language": "English"},
    )
    assert res1.status_code == 200
    d1 = res1.get_json()
    conv_id = d1["conversation"]["id"]
    assert d1["conversation"]["mode"] == "learning"
    assert "history=0" in d1["assistant_message"]["content"]

    # Turn 2: sends prior history to Gemini
    res2 = test_client.post(
        "/api/chat",
        json={"conversation_id": conv_id, "message": "Give me a list comprehension example."},
    )
    assert res2.status_code == 200
    d2 = res2.get_json()
    assert "history=2" in d2["assistant_message"]["content"]
    assert len(app.fake_gemini.calls[1]["history"]) == 2
    assert app.fake_gemini.calls[1]["history"][0][0] == "user"
    assert app.fake_gemini.calls[1]["history"][1][0] == "model"

    # Fetch full conversation history
    res_get = test_client.get(f"/api/conversations/{conv_id}")
    assert res_get.status_code == 200
    conv_data = res_get.get_json()["conversation"]
    assert len(conv_data["messages"]) == 4


def test_conversation_crud(client):
    test_client, _ = client
    res_create = test_client.post(
        "/api/conversations",
        json={"title": "My Coding Session", "mode": "programming", "language": "auto"},
    )
    assert res_create.status_code == 201
    conv_id = res_create.get_json()["conversation"]["id"]

    res_patch = test_client.patch(
        f"/api/conversations/{conv_id}",
        json={"title": "Updated Title", "mode": "summarize"},
    )
    assert res_patch.status_code == 200
    assert res_patch.get_json()["conversation"]["title"] == "Updated Title"
    assert res_patch.get_json()["conversation"]["mode"] == "summarize"

    res_list = test_client.get("/api/conversations")
    assert res_list.status_code == 200
    assert len(res_list.get_json()["conversations"]) == 1

    res_del = test_client.delete(f"/api/conversations/{conv_id}")
    assert res_del.status_code == 200
    assert test_client.get(f"/api/conversations/{conv_id}").status_code == 404


def test_empty_message_rejected(client):
    test_client, _ = client
    res = test_client.post("/api/chat", json={"message": "   "})
    assert res.status_code == 400


def test_gemini_failure_rolls_back_user_message():
    failing_gemini = FakeGeminiService(should_fail=True)
    app = create_app(config_object=TestConfig, gemini_service=failing_gemini)
    with app.test_client() as test_client:
        res = test_client.post("/api/chat", json={"message": "Will this persist?"})
        assert res.status_code == 502
        with app.app_context():
            assert Message.query.count() == 0
            assert Conversation.query.count() == 0


def test_gemini_helpers():
    inst = build_system_instruction("summarize", "French")
    assert "Summarization" in inst
    assert "French" in inst

    class DummyMsg:
        def __init__(self, role, content):
            self.role = role
            self.content = content

    contents = build_contents([DummyMsg("user", "Hi"), DummyMsg("model", "Hello!")], "How are you?")
    assert len(contents) == 3
    assert contents[0].role == "user"
    assert contents[1].role == "model"
    assert contents[2].role == "user"


def test_export_conversation(client):
    test_client, _ = client
    res = test_client.post(
        "/api/chat",
        json={"message": "Explain REST APIs", "mode": "learning"},
    )
    assert res.status_code == 200
    conv_id = res.get_json()["conversation"]["id"]

    res_export = test_client.get(f"/api/conversations/{conv_id}/export")
    assert res_export.status_code == 200
    assert b"SmartChat AI" in res_export.data


def test_runtime_config_blocked_in_production():
    class ProdTestConfig(TestConfig):
        ALLOW_UI_KEY_CONFIG = False

    app = create_app(config_object=ProdTestConfig, gemini_service=FakeGeminiService())
    with app.test_client() as test_client:
        res = test_client.post("/api/config", json={"gemini_api_key": "AIza-test"})
        assert res.status_code == 403
