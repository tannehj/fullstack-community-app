# import sqlite3 #database
from flask import Flask, jsonify, request
from flask_cors import CORS
import hashlib
import hmac
import ipaddress
import os
import psycopg2
import secrets
from dotenv import load_dotenv
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash, check_password_hash
from flask import session
from flask_socketio import SocketIO, join_room
from resources import resources

load_dotenv() #lRead the .env file and make
#those variables available to my program.



frontend_directory = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "frontend-react", "dist")
)

app = Flask(
    __name__,
    static_folder=frontend_directory,
    static_url_path=""
)

secret_key = os.getenv("SECRET_KEY")

if not secret_key:
    raise RuntimeError("SECRET_KEY environment variable is required")

app.secret_key = secret_key
app.register_blueprint(resources)

is_production = os.getenv("APP_ENV", "development").lower() == "production"

app.config["SESSION_COOKIE_SECURE"] = is_production
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "None" if is_production else "Lax"

trusted_proxy_count_value = os.getenv("TRUSTED_PROXY_COUNT")

if is_production and not trusted_proxy_count_value:
    raise RuntimeError(
        "TRUSTED_PROXY_COUNT environment variable is required in production"
    )

try:
    trusted_proxy_count = int(trusted_proxy_count_value or "0")
except ValueError as error:
    raise RuntimeError(
        "TRUSTED_PROXY_COUNT must be a non-negative integer"
    ) from error

if trusted_proxy_count < 0:
    raise RuntimeError(
        "TRUSTED_PROXY_COUNT must be a non-negative integer"
    )

if is_production and trusted_proxy_count == 0:
    raise RuntimeError(
        "TRUSTED_PROXY_COUNT must be at least 1 in production"
    )



frontend_origin = os.environ.get("FRONTEND_ORIGIN")

allowed_origins = [
    "http://127.0.0.1:5500"
]

if frontend_origin:
    allowed_origins.append(frontend_origin)


CORS(app,
     origins=allowed_origins,
     supports_credentials=True)

socketio = SocketIO(app, async_mode="threading", cors_allowed_origins=allowed_origins + ["http://localhost:5173", "http://127.0.0.1:5173"] if not is_production else allowed_origins)

if trusted_proxy_count:
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=trusted_proxy_count,
        x_proto=trusted_proxy_count
    )

# Support the same API URLs with or without the Vite development proxy.
class ApiPrefixMiddleware:
    def __init__(self, application):
        self.application = application

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "")
        if path.startswith("/api/") and path != "/api/":
            environ = environ.copy()
            environ["PATH_INFO"] = path[4:]
        return self.application(environ, start_response)


app.wsgi_app = ApiPrefixMiddleware(app.wsgi_app)

@socketio.on("connect")
def community_connect(auth=None):
    if not session.get("user_id"):
        return False
    join_room("community")
    join_room(f"user:{session['user_id']}")

LOGIN_ACCOUNT_ATTEMPT_LIMIT = 10
LOGIN_IP_ATTEMPT_LIMIT = 30
LOGIN_RATE_LIMIT_WINDOW_MINUTES = 15
LOGIN_RATE_LIMIT_ERROR = "Too many login attempts. Please try again later."
DUMMY_PASSWORD_HASH = generate_password_hash(
    "login-rate-limit-dummy-password"
)

@app.route("/", methods=["GET"])
def serve_frontend():
    return app.send_static_file("index.html")
    
def normalize_client_ip(client_ip):
    if not isinstance(client_ip, str):
        return "invalid"

    client_ip = client_ip.strip()

    try:
        return ipaddress.ip_address(client_ip).compressed
    except ValueError:
        pass

    if client_ip.startswith("[") and "]" in client_ip:
        address = client_ip[1:client_ip.index("]")]

        try:
            return ipaddress.ip_address(address).compressed
        except ValueError:
            return "invalid"

    address, separator, port = client_ip.rpartition(":")

    if separator and port.isdigit():
        try:
            return ipaddress.ip_address(address).compressed
        except ValueError:
            return "invalid"

    return "invalid"


def get_login_rate_limit_key(bucket_type, identifier):
    message = f"login-{bucket_type}:{identifier}".encode()
    return hmac.new(
        secret_key.encode(),
        message,
        hashlib.sha256
    ).hexdigest()


def record_login_attempt(cursor, bucket_type, bucket_key):
    cursor.execute(
        """
        INSERT INTO login_rate_limits (
            bucket_type,
            bucket_key,
            window_started_at,
            expires_at,
            attempt_count
        )
        VALUES (
            %s,
            %s,
            CURRENT_TIMESTAMP,
            CURRENT_TIMESTAMP + (%s * INTERVAL '1 minute'),
            1
        )
        ON CONFLICT (bucket_type, bucket_key)
        DO UPDATE SET
            window_started_at = CASE
                WHEN login_rate_limits.expires_at <= CURRENT_TIMESTAMP
                THEN CURRENT_TIMESTAMP
                ELSE login_rate_limits.window_started_at
            END,
            expires_at = CASE
                WHEN login_rate_limits.expires_at <= CURRENT_TIMESTAMP
                THEN CURRENT_TIMESTAMP + (%s * INTERVAL '1 minute')
                ELSE login_rate_limits.expires_at
            END,
            attempt_count = CASE
                WHEN login_rate_limits.expires_at <= CURRENT_TIMESTAMP
                THEN 1
                ELSE login_rate_limits.attempt_count + 1
            END
        RETURNING
            attempt_count,
            GREATEST(
                1,
                CEIL(
                    EXTRACT(
                        EPOCH FROM expires_at - CURRENT_TIMESTAMP
                    )
                )
            )::INTEGER
        """,
        (
            bucket_type,
            bucket_key,
            LOGIN_RATE_LIMIT_WINDOW_MINUTES,
            LOGIN_RATE_LIMIT_WINDOW_MINUTES
        )
    )

    return cursor.fetchone()


def login_rate_limit_response(retry_after):
    response = jsonify({"error": LOGIN_RATE_LIMIT_ERROR})
    response.status_code = 429
    response.headers["Retry-After"] = str(retry_after)
    response.headers["Cache-Control"] = "no-store"
    return response


def get_db_connection():
    database_url = os.getenv("DATABASE_URL")
    sslmode = os.getenv("DB_SSLMODE")

    connection_options = {}

    if sslmode:
        connection_options["sslmode"] = sslmode

    if database_url:
        return psycopg2.connect(
            database_url,
            **connection_options
        )

    return psycopg2.connect(
        host=os.getenv("DB_HOST"),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        port=os.getenv("DB_PORT", "5432"),
        **connection_options
    )




@app.before_request
def validate_csrf_token():
    if request.method not in {"POST", "PATCH", "DELETE"}:
        return None

    session_token = session.get("csrf_token")
    request_token = request.headers.get("X-CSRF-Token")

    if (
        not isinstance(session_token, str)
        or not isinstance(request_token, str)
        or not hmac.compare_digest(session_token, request_token)
    ):
        return jsonify({"error": "Invalid CSRF token"}), 403

    return None

@app.route("/csrf-token", methods=["GET"])
def get_csrf_token():
    csrf_token = session.get("csrf_token")

    if not csrf_token:
        csrf_token = secrets.token_urlsafe(32)
        session["csrf_token"] = csrf_token

    response = jsonify({"csrf_token": csrf_token})
    response.headers["Cache-Control"] = "no-store"
    return response

#json test stories

stories=[{"id":1,
         "name": "Tanneh",
         "story": "This is my first backend"

}]

@app.route("/stories", methods=["GET"])
def get_stories():
    user_id =session.get("user_id")
    if not user_id:
        return jsonify({"error": "user not authentiated"}), 401


    conn = get_db_connection()
    cursor=conn.cursor()
    cursor.execute("""
    SELECT stories.id, stories.user_id, users.name, stories.story, stories.created_at
    FROM stories
    JOIN users ON stories.user_id = users.id
    ORDER BY stories.created_at DESC
""")


    rows=cursor.fetchall()

    conn.close()
    stories_list = []

    for row in rows:
        stories_list.append({
            "id": row[0],
            "user_id": row[1],
            "name": row[2],
            "story": row[3],
            "created_at": row[4].isoformat()
        })


    return jsonify(stories_list)


@app.route("/stories", methods=["POST"])
def create_story():
     user_id = session.get("user_id")

     if not user_id:
        return jsonify({"error": "User not authenticated"}), 401

     data=request.get_json(silent=True)

     if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a valid JSON object"}), 400

     story=data.get("story")

     if not isinstance(story, str):
        return jsonify({"error": "Story must be a string"}), 400

     story=story.strip()

     if not story or len(story) > 500:
        return jsonify({"error": "Story must be between 1 and 500 characters"}), 400

     conn = get_db_connection()

     cursor=conn.cursor()

     cursor.execute("SELECT name FROM users WHERE id =%s", (user_id,))

     registered_name=cursor.fetchone()

     if not registered_name:
         session.pop("user_id", None)
         conn.close()
         return jsonify({"error": "User not authenticated"}), 401

     cursor.execute(
   """
    INSERT INTO stories (user_id, story)
    VALUES (%s, %s)
    RETURNING id, story, created_at, user_id
""",  ( user_id, story))



     new_story = cursor.fetchone()
     conn.commit()
     conn.close()

     payload = {
    "id": new_story[0],
    "name": registered_name[0],
    "story": new_story[1],
    "created_at": new_story[2].isoformat(),
    "user_id":new_story[3]
     }
     socketio.emit("story_created", payload, to="community")
     return jsonify(payload), 201

@app.route("/register", methods=["POST"])
def register():
    data=request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"message": "Request body must be a valid JSON object"}), 400

    name=data.get("name")
    username=data.get("username")
    password=data.get("password")

    if not all(isinstance(value, str) for value in (name, username, password)):
        return jsonify({"message": "Name, username, and password must be strings"}), 400

    name=name.strip()
    username=username.strip()

    #validate
    if not name or not username or not password:
        return jsonify({"message": "All fields are required"}), 400
    if len(name) > 100:
       return jsonify({"message": "Name must be 100 characters or fewer"}), 400
    if len(username) > 30:
       return jsonify({"message": "Username must be 30 characters or fewer"}), 400
    if len(password) < 8 or len(password) > 128:
       return jsonify({"message": "Password must be between 8 and 128 characters"}), 400
    conn=get_db_connection()
    cursor=conn.cursor()
    cursor.execute("SELECT id FROM users "
            "WHERE username=%s" ,(username,)
            )
    exsiting_user=cursor.fetchone()
    if exsiting_user:
            conn.close()
            return jsonify({"message":"Username already exists"}),400


    password_hash=generate_password_hash(password)
    cursor.execute("INSERT INTO users "
    "(name,username,password_hash)VALUES"
    " (%s, %s,%s)",
    (name,username,password_hash))
    conn.commit()
    conn.close()
    return jsonify({"message":"Account created"}),201

@app.route("/login", methods=["POST"])
def app_login():
    data=request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a valid JSON object"}), 400

    username=data.get("username")
    password=data.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "Username and password must be strings."}), 400

    if not username.strip() or not password:
        return jsonify({"error": "Username or password is missing."}), 400

    username=username.strip()
    account_bucket_key=get_login_rate_limit_key("account", username)
    client_ip=normalize_client_ip(request.remote_addr)
    ip_bucket_key=get_login_rate_limit_key("ip", client_ip)

    conn=get_db_connection()
    cursor=conn.cursor()

    cursor.execute(
        "DELETE FROM login_rate_limits WHERE expires_at <= CURRENT_TIMESTAMP"
    )

    account_attempts, account_retry_after=record_login_attempt(
        cursor,
        "account",
        account_bucket_key
    )
    ip_attempts, ip_retry_after=record_login_attempt(
        cursor,
        "ip",
        ip_bucket_key
    )

    if (
        account_attempts > LOGIN_ACCOUNT_ATTEMPT_LIMIT
        or ip_attempts > LOGIN_IP_ATTEMPT_LIMIT
    ):
        retry_after = 0

        if account_attempts > LOGIN_ACCOUNT_ATTEMPT_LIMIT:
            retry_after = account_retry_after

        if ip_attempts > LOGIN_IP_ATTEMPT_LIMIT:
            retry_after = max(retry_after, ip_retry_after)

        conn.commit()
        conn.close()
        return login_rate_limit_response(retry_after)

    cursor.execute("SELECT id, password_hash FROM users WHERE username =%s", (username,) )

    user=cursor.fetchone()
    password_hash=user[1] if user else DUMMY_PASSWORD_HASH

    if not check_password_hash(password_hash, password) or not user:
        conn.commit()
        conn.close()
        return jsonify({"error": "wrong username or password"}), 401

    session["user_id"]=user[0]

    cursor.execute(
        """
        DELETE FROM login_rate_limits
        WHERE bucket_type = 'account' AND bucket_key = %s
        """,
        (account_bucket_key,)
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Login successful"}), 200

@app.route("/logout", methods=["POST"])

def logout():
    user_id = session.pop("user_id", None)
    if user_id:
        for sid, _ in list(socketio.server.manager.get_participants("/", f"user:{user_id}")):
            socketio.server.disconnect(sid, namespace="/")
    return jsonify({"message": "Logged out successfully"}), 200

@app.route("/current-user", methods=["GET"])
def current_user():
 user_id=session.get("user_id")

 if not user_id:
     return jsonify({"error": "User not authenticated"}), 401
 conn =get_db_connection()
 cursor=conn.cursor()

 cursor.execute(
    "SELECT id, name FROM users WHERE id = %s",
    (user_id,)
)
 user=cursor.fetchone()

 if not user:
    session.pop("user_id", None)
    conn.close()
    return jsonify({"error": "User not authenticated"}), 401

 conn.close()
 return jsonify({
    "id": user[0],
    "name":user[1]}), 200

@app.route("/stories/<int:story_id>", methods=["DELETE"])
def delete_story(story_id):
    user_id=session.get("user_id")
    if not user_id:
        return jsonify({"error":"user is not authorized"}), 401

    conn = get_db_connection()
    cursor=conn.cursor()

    cursor.execute("SELECT id FROM users WHERE id=%s ",
                   (user_id,))

    user =cursor.fetchone()
    if not user:
        session.pop("user_id", None)
        conn.close()
        return jsonify({"error": "user not found"}), 401

    cursor.execute("SELECT user_id FROM stories WHERE id =%s",
                   (story_id,))
    found_story=cursor.fetchone()

    if not found_story:
        conn.close()
        return({"error":"story not found"}), 404

    found_id=found_story[0]

    if found_id != user_id:
        conn.close()
        return({"error" : "not authorized to delete this story"}), 403


    cursor.execute("DELETE FROM stories WHERE id=%s",
                   (story_id,))
    conn.commit()
    conn.close()

    socketio.emit("story_deleted", {"id": story_id}, to="community")
    return jsonify({"message": "Story deleted"}), 200

@app.route("/stories/<int:story_id>", methods=["PATCH"])
def update_story(story_id):
    user_id = session.get("user_id")

    if not user_id:
        return jsonify({"error": "User is not authorized"}), 401

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a valid JSON object"}), 400

    story = data.get("story")

    if not isinstance(story, str):
        return jsonify({"error": "Story must be a string"}), 400

    story = story.strip()

    if not story or len(story) > 500:
        return jsonify({"error": "Story must be between 1 and 500 characters"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            "SELECT id FROM users WHERE id = %s",
            (user_id,)
        )

        existing_user = cursor.fetchone()

        if not existing_user:
            session.pop("user_id", None)
            return jsonify({"error": "No user found"}), 401

        cursor.execute(
            "SELECT user_id FROM stories WHERE id = %s",
            (story_id,)
        )

        story_owner = cursor.fetchone()

        if not story_owner:
            return jsonify({"error": "Story not found"}), 404

        if story_owner[0] != user_id:
            return jsonify({
                "error": "Not authorized to edit this story"
            }), 403

        cursor.execute("""
            UPDATE stories
            SET story = %s
            WHERE id = %s
            RETURNING id, story, created_at, user_id
        """, (story, story_id))

        updated_story = cursor.fetchone()
        conn.commit()

        payload = {
            "id": updated_story[0],
            "story": updated_story[1],
            "created_at": updated_story[2].isoformat(),
            "user_id": updated_story[3]
        }
        socketio.emit("story_updated", payload, to="community")
        return jsonify(payload), 200

    except Exception:
        conn.rollback()
        raise

    finally:
        cursor.close()
        conn.close()








# Threaded reply API
def reply_payload(row):
    return {
        "id": row[0], "story_id": row[1], "user_id": row[2],
        "parent_reply_id": row[3],
        "message": None if row[6] else row[4],
        "created_at": row[5].isoformat(),
        "deleted_at": row[6].isoformat() if row[6] else None,
        "name": row[7]
    }


@app.route("/stories/<int:story_id>/replies", methods=["GET", "POST"])
def story_replies(story_id):
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "User not authenticated"}), 401

    if request.method == "POST":
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "Request body must be a valid JSON object"}), 400
        message = data.get("message")
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 500:
            return jsonify({"error": "Reply must be between 1 and 500 characters"}), 400
        parent_id = data.get("parent_reply_id")
        if parent_id is not None and (
            type(parent_id) is not int or not 1 <= parent_id <= 2147483647
        ):
            return jsonify({"error": "Invalid parent reply ID"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT name FROM users WHERE id = %s FOR KEY SHARE", (user_id,))
            user = cursor.fetchone()
            if not user:
                session.pop("user_id", None)
                return jsonify({"error": "User not authenticated"}), 401
            cursor.execute("SELECT id FROM stories WHERE id = %s FOR KEY SHARE", (story_id,))
            if not cursor.fetchone():
                return jsonify({"error": "Story not found"}), 404

            if request.method == "GET":
                cursor.execute("""
                    SELECT r.id, r.story_id, r.user_id, r.parent_reply_id,
                           r.message, r.created_at, r.deleted_at, u.name
                    FROM replies r JOIN users u ON u.id = r.user_id
                    WHERE r.story_id = %s
                    ORDER BY r.created_at, r.id
                """, (story_id,))
                return jsonify([reply_payload(row) for row in cursor.fetchall()]), 200

            if parent_id is not None:
                cursor.execute("""
                    SELECT parent_reply_id, deleted_at FROM replies
                    WHERE id = %s AND story_id = %s FOR UPDATE
                """, (parent_id, story_id))
                parent = cursor.fetchone()
                if not parent:
                    return jsonify({"error": "Parent reply not found in this story"}), 404
                if parent[0] is not None or parent[1] is not None:
                    return jsonify({"error": "Cannot reply to a nested or deleted reply"}), 400

            cursor.execute("""
                INSERT INTO replies (story_id, user_id, parent_reply_id, message)
                VALUES (%s, %s, %s, %s)
                RETURNING id, story_id, user_id, parent_reply_id,
                          message, created_at, deleted_at
            """, (story_id, user_id, parent_id, message.strip()))
            row = cursor.fetchone() + (user[0],)
            conn.commit()
            payload = reply_payload(row)
            socketio.emit("reply_created", payload, to="community")
            return jsonify(payload), 201
    finally:
        conn.close()


@app.route("/replies/<int:reply_id>", methods=["PATCH", "DELETE"])
def modify_reply(reply_id):
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "User not authenticated"}), 401

    if request.method == "PATCH":
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "Request body must be a valid JSON object"}), 400
        message = data.get("message")
        if not isinstance(message, str) or not 1 <= len(message.strip()) <= 500:
            return jsonify({"error": "Reply must be between 1 and 500 characters"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT name FROM users WHERE id = %s FOR KEY SHARE", (user_id,))
            user = cursor.fetchone()
            if not user:
                session.pop("user_id", None)
                return jsonify({"error": "User not authenticated"}), 401

            cursor.execute("""
                SELECT user_id, deleted_at FROM replies WHERE id = %s FOR UPDATE
            """, (reply_id,))
            reply = cursor.fetchone()
            if not reply:
                return jsonify({"error": "Reply not found"}), 404
            if reply[0] != user_id:
                return jsonify({"error": "Not authorized to modify this reply"}), 403
            if reply[1] is not None:
                return jsonify({"error": "Reply has been deleted"}), 404

            if request.method == "DELETE":
                cursor.execute("""
                    UPDATE replies SET deleted_at = CURRENT_TIMESTAMP,
                        message = '[Deleted]'
                    WHERE id = %s
                    RETURNING id, story_id, user_id, parent_reply_id,
                              message, created_at, deleted_at
                """, (reply_id,))
            else:
                cursor.execute("""
                    UPDATE replies SET message = %s WHERE id = %s
                    RETURNING id, story_id, user_id, parent_reply_id,
                              message, created_at, deleted_at
                """, (message.strip(), reply_id))

            row = cursor.fetchone() + (user[0],)
            conn.commit()
            payload = reply_payload(row)
            socketio.emit("reply_deleted" if request.method == "DELETE" else "reply_updated", payload, to="community")
            return jsonify(payload), 200
    finally:
        conn.close()

@app.route("/discovery/categories",methods=["GET"])
def get_discovery_category():
    conn=get_db_connection()

    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT id, slug, title, description, icon_key, sort_order
                FROM discovery_categories
                WHERE is_active = TRUE
                ORDER BY sort_order, id
            """)
            rows = cursor.fetchall()

        categories = [
            {
                "id": row[0],
                "slug": row[1],
                "title": row[2],
                "description": row[3],
                "icon_key": row[4],
                "sort_order": row[5],
            }
            for row in rows
        ]

        return jsonify(categories), 200
    finally:
        conn.close()

if __name__== "__main__":
     socketio.run(app, debug=True, port=5000, allow_unsafe_werkzeug=True)
