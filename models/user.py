from werkzeug.security import check_password_hash, generate_password_hash
from database.db import get_db


class UserModel:
    @staticmethod
    def get_by_username(username):
        db = get_db()
        return db.execute(
            "SELECT * FROM users WHERE username = ? AND is_active = 1", (username,)
        ).fetchone()

    @staticmethod
    def get_by_id(user_id):
        db = get_db()
        return db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()

    @staticmethod
    def verify_password(user, password):
        return user and check_password_hash(user["password"], password)

    @staticmethod
    def update_password(user_id, new_password):
        db = get_db()
        db.execute(
            "UPDATE users SET password = ? WHERE user_id = ?",
            (generate_password_hash(new_password), user_id),
        )
        db.commit()

    @staticmethod
    def get_all():
        db = get_db()
        return db.execute(
            "SELECT user_id, username, full_name, role, email, phone, is_active, created_at FROM users ORDER BY user_id ASC"
        ).fetchall()

    @staticmethod
    def create(username, full_name, password, role="staff", email="", phone="", customer_id=None):
        db = get_db()
        db.execute(
            """INSERT INTO users (username, full_name, password, role, customer_id, email, phone)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (username, full_name, generate_password_hash(password), role, customer_id, email, phone),
        )
        db.commit()

    @staticmethod
    def toggle_status(user_id):
        db = get_db()
        db.execute(
            "UPDATE users SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END WHERE user_id = ?",
            (user_id,),
        )
        db.commit()
