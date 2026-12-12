import csv
import io

from flask import Flask, render_template, request, redirect, url_for, abort, Response

import database

app = Flask(__name__)
database.init_db()

# Iron 1 up to Immortal 1, in order. Each tier is treated as 100 RR.
RANKS = [
    f"{tier} {n}"
    for tier in ("Iron", "Bronze", "Silver", "Gold", "Platinum", "Diamond", "Ascendant")
    for n in (1, 2, 3)
] + ["Immortal 1"]


def win_rate(matches):
    """Return the percentage of matches won, rounded to one decimal."""
    if not matches:
        return 0
    wins = sum(1 for m in matches if m["result"] == "Win")
    return round(100 * wins / len(matches), 1)


def rating_series(matches):
    """Return chart labels and the running total of RR change, oldest match first."""
    labels, totals = [], []
    running = 0
    for m in reversed(matches):  # the list is newest first, so reverse it
        running += m["rr_change"]
        labels.append(m["played_at"])
        totals.append(running)
    return labels, totals


def current_streak(matches):
    """Return (result, length) of the current streak. The list is newest first."""
    if not matches:
        return None, 0
    latest = matches[0]["result"]
    count = 0
    for m in matches:
        if m["result"] != latest:
            break
        count += 1
    return latest, count


def stats_by(matches, field):
    """Group matches by a field ("agent" or "map_name") and return stats per group."""
    groups = {}
    for m in matches:
        name = m[field].strip().title()  # so "jett" and "Jett" count as one agent
        g = groups.setdefault(name, {"games": 0, "wins": 0, "rr_total": 0})
        g["games"] += 1
        g["rr_total"] += m["rr_change"]
        if m["result"] == "Win":
            g["wins"] += 1

    rows = []
    for name, g in groups.items():
        rows.append({
            "name": name,
            "games": g["games"],
            "win_rate": round(100 * g["wins"] / g["games"], 1),
            "avg_rr": round(g["rr_total"] / g["games"], 1),
        })
    rows.sort(key=lambda r: (-r["games"], r["name"]))  # most played first
    return rows


def goal_progress(goal, matches):
    """Return progress toward the goal rank, or None if no goal is set."""
    if goal is None:
        return None
    start_points = RANKS.index(goal["start_rank"]) * 100 + goal["start_rr"]
    current_points = start_points + sum(m["rr_change"] for m in matches)
    target_points = RANKS.index(goal["target_rank"]) * 100

    shown_points = max(current_points, 0)
    index = min(shown_points // 100, len(RANKS) - 1)
    remaining = max(target_points - current_points, 0)
    return {
        "current_rank": RANKS[index],
        "current_rr": shown_points - index * 100,
        "target_rank": goal["target_rank"],
        "remaining": remaining,
        "reached": remaining == 0,
    }

def safe_cell(text):
    """Stop spreadsheet programs from treating typed text as a formula."""
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def matches_to_csv(matches):
    """Return the matches as CSV text, oldest first."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["date", "map", "agent", "result", "rr_change"])
    for m in reversed(matches):  # the list is newest first
        writer.writerow([
            m["played_at"],
            safe_cell(m["map_name"]),
            safe_cell(m["agent"]),
            m["result"],
            m["rr_change"],
        ])
    return output.getvalue()

def read_match_form(form):
    """Validate the match form. Return (values, error_message)."""
    try:
        rr_change = int(form["rr_change"])
    except ValueError:
        return None, "RR change must be a whole number, like 18 or -14."

    result = form["result"]
    if result not in ("Win", "Loss"):
        return None, "Result must be Win or Loss."

    values = (
        form["date"],
        form["map_name"].strip(),
        form["agent"].strip(),
        result,
        rr_change,
    )
    return values, None


@app.route("/")
def home():
    matches = database.list_matches()
    labels, totals = rating_series(matches)
    streak_result, streak_length = current_streak(matches)
    streak_label = (
        f"{streak_result} streak: {streak_length}" if streak_length else "No streak yet"
    )
    return render_template(
        "index.html",
        matches=matches,
        total=len(matches),
        win_rate=win_rate(matches),
        streak=streak_label,
        labels=labels,
        totals=totals,
        agent_stats=stats_by(matches, "agent"),
        map_stats=stats_by(matches, "map_name"),
        goal=goal_progress(database.get_goal(), matches),
        ranks=RANKS,
    )


@app.route("/add", methods=["POST"])
def add_match():
    values, error = read_match_form(request.form)
    if error:
        return error, 400
    database.add_match(*values)
    return redirect(url_for("home"))


@app.route("/edit/<int:match_id>")
def edit_match(match_id):
    match = database.get_match(match_id)
    if match is None:
        abort(404)
    return render_template("edit.html", match=match)


@app.route("/edit/<int:match_id>", methods=["POST"])
def save_edit(match_id):
    if database.get_match(match_id) is None:
        abort(404)
    values, error = read_match_form(request.form)
    if error:
        return error, 400
    database.update_match(match_id, *values)
    return redirect(url_for("home"))


@app.route("/delete/<int:match_id>", methods=["POST"])
def delete_match(match_id):
    database.delete_match(match_id)
    return redirect(url_for("home"))


@app.route("/goal", methods=["POST"])
def set_goal():
    start_rank = request.form["start_rank"]
    target_rank = request.form["target_rank"]
    if start_rank not in RANKS or target_rank not in RANKS:
        return "Please choose ranks from the list.", 400
    try:
        start_rr = int(request.form["start_rr"])
    except ValueError:
        return "Starting RR must be a whole number from 0 to 99.", 400
    if not 0 <= start_rr <= 99:
        return "Starting RR must be a whole number from 0 to 99.", 400
    database.save_goal(start_rank, start_rr, target_rank)
    return redirect(url_for("home"))

@app.route("/export.csv")
def export_csv():
    csv_text = matches_to_csv(database.list_matches())
    return Response(
        csv_text,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=ranktrack_matches.csv"},
    )

@app.route("/log")
def log_match():
    return render_template("log.html")

if __name__ == "__main__":
    app.run(debug=True)