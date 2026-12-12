import sqlite3

DB_NAME = "ranktrack.db"


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row  # lets us read columns by name
    return conn

def init_db():
    """Create the tables if they don't exist yet."""
    conn = get_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS matches (
            match_id INTEGER PRIMARY KEY AUTOINCREMENT,
            played_at TEXT NOT NULL,
            map_name TEXT NOT NULL,
            agent TEXT NOT NULL,
            result TEXT NOT NULL,
            rr_change INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS goal (
            goal_id INTEGER PRIMARY KEY,
            start_rank TEXT NOT NULL,
            start_rr INTEGER NOT NULL,
            target_rank TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()

def add_match(played_at, map_name, agent, result, rr_change):
    """Save one match. The ? placeholders keep user input safe from SQL injection."""
    conn = get_connection()
    conn.execute(
        "INSERT INTO matches (played_at, map_name, agent, result, rr_change) "
        "VALUES (?, ?, ?, ?, ?)",
        (played_at, map_name, agent, result, rr_change),
    )
    conn.commit()
    conn.close()

def list_matches():
    """Return all matches, newest first."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM matches ORDER BY played_at DESC, match_id DESC"
    ).fetchall()
    conn.close()
    return rows

def delete_match(match_id):
    """Remove one match by its id."""
    conn = get_connection()
    conn.execute("DELETE FROM matches WHERE match_id = ?", (match_id,))
    conn.commit()
    conn.close()

def get_match(match_id):
    """Return one match as a row, or None if it doesn't exist."""
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM matches WHERE match_id = ?", (match_id,)
    ).fetchone()
    conn.close()
    return row

def update_match(match_id, played_at, map_name, agent, result, rr_change):
    """Overwrite the saved values for one match."""
    conn = get_connection()
    conn.execute(
        "UPDATE matches SET played_at = ?, map_name = ?, agent = ?, "
        "result = ?, rr_change = ? WHERE match_id = ?",
        (played_at, map_name, agent, result, rr_change, match_id),
    )
    conn.commit()
    conn.close()

def save_goal(start_rank, start_rr, target_rank):
    """Save the one goal, replacing any earlier one."""
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO goal (goal_id, start_rank, start_rr, target_rank) "
        "VALUES (1, ?, ?, ?)",
        (start_rank, start_rr, target_rank),
    )
    conn.commit()
    conn.close()


def get_goal():
    """Return the saved goal as a row, or None if none is set."""
    conn = get_connection()
    row = conn.execute("SELECT * FROM goal WHERE goal_id = 1").fetchone()
    conn.close()
    return row