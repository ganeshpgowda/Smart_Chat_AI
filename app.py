"""Flask application and REST API for SmartChat AI."""

import os
from datetime import datetime, timezone
from flask import Flask, Response, jsonify, render_template, request

from config import Config
from gemini_service import GeminiService, GeminiServiceError
from models import Conversation, Message, db


VALID_MODES = {
    "general",
    "programming",
    "summarize",
    "learning",
    "writing",
}


def create_app(config_object=Config, gemini_service=None) -> Flask:
    """Application factory for SmartChat AI."""
    app = Flask(__name__)
    app.config.from_object(config_object)

    db.init_app(app)

    if gemini_service is None:
        gemini_service = GeminiService(
            api_key=app.config.get("GEMINI_API_KEY", ""),
            model_name=app.config.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        )
    app.extensions["gemini_service"] = gemini_service

    with app.app_context():
        db.create_all()

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/api/health", methods=["GET"])
    def health():
        service: GeminiService = app.extensions["gemini_service"]
        return jsonify(
            {
                "status": "ok",
                "gemini_configured": service.is_configured,
                "model": service.model_name,
            }
        )

    @app.route("/api/config", methods=["POST"])
    def update_config():
        if not app.config.get("ALLOW_UI_KEY_CONFIG", False):
            return jsonify({"error": "Runtime API key updates are disabled in production."}), 403
        payload = request.get_json(silent=True) or {}
        api_key = (payload.get("gemini_api_key") or "").strip()
        if not api_key:
            return jsonify({"error": "Please provide a valid Gemini API key."}), 400

        service: GeminiService = app.extensions["gemini_service"]
        service.set_api_key(api_key)

        # Persist to .env so it survives server restarts
        from config import BASE_DIR
        dot_env = BASE_DIR / ".env"
        lines = dot_env.read_text(encoding="utf-8").splitlines() if dot_env.exists() else []
        updated = False
        new_lines = []
        for line in lines:
            if line.startswith("GEMINI_API_KEY="):
                new_lines.append(f"GEMINI_API_KEY={api_key}")
                updated = True
            else:
                new_lines.append(line)
        if not updated:
            new_lines.append(f"GEMINI_API_KEY={api_key}")
        dot_env.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

        return jsonify({"configured": service.is_configured, "model": service.model_name})

    @app.route("/api/conversations", methods=["GET"])
    def list_conversations():
        conversations = (
            Conversation.query.order_by(
                Conversation.updated_at.desc(), Conversation.id.desc()
            ).all()
        )
        return jsonify({"conversations": [c.to_dict() for c in conversations]})

    @app.route("/api/conversations", methods=["POST"])
    def create_conversation():
        payload = request.get_json(silent=True) or {}
        title = (payload.get("title") or "New Conversation").strip()[:200] or "New Conversation"
        mode = payload.get("mode", "general")
        if mode not in VALID_MODES:
            mode = "general"
        language = (payload.get("language") or "auto").strip()[:32] or "auto"

        conv = Conversation(title=title, mode=mode, language=language)
        db.session.add(conv)
        db.session.commit()
        return jsonify({"conversation": conv.to_dict(include_messages=True)}), 201

    @app.route("/api/conversations/<int:conversation_id>", methods=["GET"])
    def get_conversation(conversation_id: int):
        conv = db.session.get(Conversation, conversation_id)
        if conv is None:
            return jsonify({"error": "Conversation not found"}), 404
        return jsonify({"conversation": conv.to_dict(include_messages=True)})

    @app.route("/api/conversations/<int:conversation_id>", methods=["PATCH"])
    def update_conversation(conversation_id: int):
        conv = db.session.get(Conversation, conversation_id)
        if conv is None:
            return jsonify({"error": "Conversation not found"}), 404

        payload = request.get_json(silent=True) or {}
        if "title" in payload and isinstance(payload["title"], str):
            cleaned = payload["title"].strip()[:200]
            if cleaned:
                conv.title = cleaned
        if "mode" in payload and payload["mode"] in VALID_MODES:
            conv.mode = payload["mode"]
        if "language" in payload and isinstance(payload["language"], str):
            cleaned_lang = payload["language"].strip()[:32]
            if cleaned_lang:
                conv.language = cleaned_lang

        conv.updated_at = datetime.now(timezone.utc)
        db.session.commit()
        return jsonify({"conversation": conv.to_dict()})

    @app.route("/api/conversations/<int:conversation_id>", methods=["DELETE"])
    def delete_conversation(conversation_id: int):
        conv = db.session.get(Conversation, conversation_id)
        if conv is None:
            return jsonify({"error": "Conversation not found"}), 404
        db.session.delete(conv)
        db.session.commit()
        return jsonify({"deleted": True, "id": conversation_id})

    @app.route("/api/conversations/<int:conversation_id>/export", methods=["GET"])
    def export_conversation(conversation_id: int):
        conv = db.session.get(Conversation, conversation_id)
        if conv is None:
            return jsonify({"error": "Conversation not found"}), 404
        lines = [f"# {conv.title}", f"*Mode: {conv.mode} | Language: {conv.language}*", ""]
        for msg in conv.messages:
            speaker = "User" if msg.role == "user" else "SmartChat AI"
            lines.append(f"## {speaker}\n\n{msg.content}\n")
        md_content = "\n".join(lines)
        return Response(
            md_content,
            mimetype="text/markdown",
            headers={
                "Content-Disposition": f'attachment; filename="smartchat-{conv.id}.md"'
            },
        )

    @app.route("/api/chat", methods=["POST"])
    def chat():
        payload = request.get_json(silent=True) or {}
        user_text = (payload.get("message") or "").strip()
        if not user_text:
            return jsonify({"error": "Message cannot be empty."}), 400

        conversation_id = payload.get("conversation_id")
        mode = payload.get("mode")
        language = payload.get("language")

        conv = None
        if conversation_id is not None:
            conv = db.session.get(Conversation, conversation_id)
            if conv is None:
                return jsonify({"error": "Conversation not found."}), 404
        else:
            conv = Conversation(
                title=_derive_title(user_text),
                mode=mode if mode in VALID_MODES else "general",
                language=(language or "auto").strip()[:32] or "auto",
            )
            db.session.add(conv)
            db.session.flush()

        if mode in VALID_MODES:
            conv.mode = mode
        if isinstance(language, str) and language.strip():
            conv.language = language.strip()[:32]

        max_history = app.config.get("MAX_HISTORY_MESSAGES", 30)
        prior_messages = (
            Message.query.filter_by(conversation_id=conv.id)
            .order_by(Message.created_at.asc(), Message.id.asc())
            .all()
        )
        if max_history > 0 and len(prior_messages) > max_history:
            prior_messages = prior_messages[-max_history:]

        service: GeminiService = app.extensions["gemini_service"]
        try:
            reply_text = service.generate_reply(
                history_messages=prior_messages,
                user_message=user_text,
                mode=conv.mode,
                language=conv.language,
            )
        except GeminiServiceError as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 502

        if conv.title == "New Conversation" and not prior_messages:
            conv.title = _derive_title(user_text)

        user_msg = Message(conversation_id=conv.id, role="user", content=user_text)
        model_msg = Message(conversation_id=conv.id, role="model", content=reply_text)
        conv.updated_at = datetime.now(timezone.utc)

        db.session.add(user_msg)
        db.session.add(model_msg)
        db.session.commit()

        return jsonify(
            {
                "conversation": conv.to_dict(),
                "user_message": user_msg.to_dict(),
                "assistant_message": model_msg.to_dict(),
            }
        )

    return app


def _derive_title(text: str, max_len: int = 48) -> str:
    single_line = " ".join(text.split())
    if len(single_line) <= max_len:
        return single_line
    return single_line[: max_len - 3].rstrip() + "..."


app = create_app()

if __name__ == "__main__":
    is_dev = os.getenv("FLASK_ENV", "development") != "production"
    app.run(
        debug=is_dev,
        host=os.getenv("HOST", "127.0.0.1" if is_dev else "0.0.0.0"),
        port=int(os.getenv("PORT", "5000")),
    )
