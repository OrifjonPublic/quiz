import aiosqlite
import json
import random

DB_NAME = "quiz.db"

async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        # Foydalanuvchilar jadvali
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT,
                username TEXT
            )
        """)
        # Fanlar jadvali
        await db.execute("""
            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            )
        """)
        # Savollar jadvali
        await db.execute("""
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                correct_answer TEXT NOT NULL,
                wrong_answers TEXT NOT NULL
            )
        """)
        # Natijalar jadvali
        await db.execute("""
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                score INTEGER NOT NULL,
                total INTEGER NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Migratsiyalar: subject_id ustuni yoq bolsa qoshamiz
        try:
            await db.execute("ALTER TABLE results ADD COLUMN subject_id INTEGER")
        except: pass

        try:
            await db.execute("ALTER TABLE questions ADD COLUMN subject_id INTEGER")
        except: pass
            
        await db.commit()

async def update_user(user_id, full_name, username):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR REPLACE INTO users (user_id, full_name, username) VALUES (?, ?, ?)",
            (user_id, full_name, username)
        )
        await db.commit()

async def get_leaderboard(admin_ids, limit=10):
    async with aiosqlite.connect(DB_NAME) as db:
        admin_placeholders = ",".join(["?" for _ in admin_ids])
        query = f"""
            SELECT u.full_name, MAX(r.score) as top_score, r.total, s.name
            FROM users u
            JOIN results r ON u.user_id = r.user_id
            LEFT JOIN subjects s ON r.subject_id = s.id
            WHERE u.user_id NOT IN ({admin_placeholders})
            GROUP BY u.user_id
            ORDER BY top_score DESC, r.timestamp ASC
            LIMIT ?
        """
        async with db.execute(query, (*admin_ids, limit)) as cursor:
            return await cursor.fetchall()

# --- Fanlar bilan ishlash ---
async def add_subject(name):
    async with aiosqlite.connect(DB_NAME) as db:
        try:
            await db.execute("INSERT INTO subjects (name) VALUES (?)", (name,))
            await db.commit()
            return True
        except:
            return False

async def get_subjects():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT id, name FROM subjects") as cursor:
            return await cursor.fetchall()

async def delete_subject(subject_id):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
        await db.commit()

# --- Savollar bilan ishlash ---
async def add_question(subject_id, question, correct, wrong_list):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO questions (subject_id, question, correct_answer, wrong_answers) VALUES (?, ?, ?, ?)",
            (subject_id, question, correct, json.dumps(wrong_list))
        )
        await db.commit()

async def get_random_questions(subject_id, limit=20):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT question, correct_answer, wrong_answers FROM questions WHERE subject_id = ? ORDER BY RANDOM() LIMIT ?", 
            (subject_id, limit)
        ) as cursor:
            rows = await cursor.fetchall()
            return [{"question": r[0], "correct": r[1], "wrong": json.loads(r[2])} for r in rows]

async def delete_subject_questions(subject_id):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM questions WHERE subject_id = ?", (subject_id,))
        await db.commit()

# --- Statistika ---
async def save_result(user_id, subject_id, score, total):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO results (user_id, subject_id, score, total) VALUES (?, ?, ?, ?)",
            (user_id, subject_id, score, total)
        )
        await db.commit()

async def get_user_stats(user_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT COUNT(*), SUM(score), SUM(total) FROM results WHERE user_id = ?", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row or row[0] == 0: return None
            return {"total_quizzes": row[0], "total_correct": row[1], "total_questions": row[2], "avg_score": (row[1]/row[2]*100)}

async def get_detailed_stats(user_id, limit=10):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("""
            SELECT r.score, r.total, r.timestamp, s.name 
            FROM results r 
            LEFT JOIN subjects s ON r.subject_id = s.id 
            WHERE r.user_id = ? 
            ORDER BY r.timestamp DESC LIMIT ?""", (user_id, limit)) as cursor:
            return await cursor.fetchall()
