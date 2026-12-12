import unittest
import os
import tempfile

import database

from app import (
    app, win_rate, rating_series, current_streak, stats_by,
    goal_progress, matches_to_csv,
)


class TestWinRate(unittest.TestCase):
    def test_no_matches(self):
        self.assertEqual(win_rate([]), 0)

    def test_two_wins_one_loss(self):
        matches = [
            {"result": "Win"},
            {"result": "Win"},
            {"result": "Loss"},
        ]
        self.assertEqual(win_rate(matches), 66.7)

    def test_all_losses(self):
        matches = [{"result": "Loss"}, {"result": "Loss"}]
        self.assertEqual(win_rate(matches), 0.0)


class TestRatingSeries(unittest.TestCase):
    def test_running_total_oldest_first(self):
        # The app passes matches newest first, so the oldest is last in the list.
        matches = [
            {"played_at": "2026-11-04", "rr_change": 17},
            {"played_at": "2026-11-03", "rr_change": 20},
            {"played_at": "2026-11-02", "rr_change": -14},
            {"played_at": "2026-11-01", "rr_change": 18},
        ]
        labels, totals = rating_series(matches)
        self.assertEqual(totals, [18, 4, 24, 41])
        self.assertEqual(labels[0], "2026-11-01")

    def test_empty(self):
        self.assertEqual(rating_series([]), ([], []))


class TestInputValidation(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_rejects_non_numeric_rr(self):
        response = self.client.post("/add", data={
            "date": "2026-11-11",
            "map_name": "Ascent",
            "agent": "Jett",
            "result": "Win",
            "rr_change": "abc",
        })
        self.assertEqual(response.status_code, 400)

    def test_rejects_invalid_result(self):
        response = self.client.post("/add", data={
            "date": "2026-11-11",
            "map_name": "Ascent",
            "agent": "Jett",
            "result": "Draw",
            "rr_change": "10",
        })
        self.assertEqual(response.status_code, 400)

class TestDeleteMatch(unittest.TestCase):
    def setUp(self):
        # Use a throwaway database so your real match history is untouched.
        self.original_name = database.DB_NAME
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        database.DB_NAME = self.path
        database.init_db()

    def tearDown(self):
        database.DB_NAME = self.original_name
        os.remove(self.path)

    def test_delete_removes_match(self):
        database.add_match("2026-11-01", "Ascent", "Jett", "Win", 18)
        match_id = database.list_matches()[0]["match_id"]
        database.delete_match(match_id)
        self.assertEqual(len(database.list_matches()), 0)

    def test_delete_only_removes_chosen_match(self):
        database.add_match("2026-11-01", "Ascent", "Jett", "Win", 18)
        database.add_match("2026-11-02", "Bind", "Sage", "Loss", -14)
        first_id = database.list_matches()[0]["match_id"]
        database.delete_match(first_id)
        self.assertEqual(len(database.list_matches()), 1)

class TestEditMatch(unittest.TestCase):
    def setUp(self):
        self.original_name = database.DB_NAME
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        database.DB_NAME = self.path
        database.init_db()
        self.client = app.test_client()
        database.add_match("2026-11-01", "Ascent", "Jett", "Win", 18)
        self.match_id = database.list_matches()[0]["match_id"]

    def tearDown(self):
        database.DB_NAME = self.original_name
        os.remove(self.path)

    def test_update_changes_values(self):
        database.update_match(self.match_id, "2026-11-01", "Bind", "Sage", "Loss", -14)
        updated = database.get_match(self.match_id)
        self.assertEqual(updated["map_name"], "Bind")
        self.assertEqual(updated["rr_change"], -14)

    def test_missing_match_returns_none(self):
        self.assertIsNone(database.get_match(999))

    def test_edit_route_saves_changes(self):
        response = self.client.post(f"/edit/{self.match_id}", data={
            "date": "2026-11-01", "map_name": "Haven", "agent": "Omen",
            "result": "Loss", "rr_change": "-12",
        })
        self.assertEqual(response.status_code, 302)  # redirected home
        self.assertEqual(database.get_match(self.match_id)["map_name"], "Haven")

    def test_edit_rejects_bad_rr_and_keeps_data(self):
        response = self.client.post(f"/edit/{self.match_id}", data={
            "date": "2026-11-01", "map_name": "Haven", "agent": "Omen",
            "result": "Loss", "rr_change": "abc",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(database.get_match(self.match_id)["map_name"], "Ascent")

class TestStreak(unittest.TestCase):
    def test_no_matches(self):
        self.assertEqual(current_streak([]), (None, 0))

    def test_win_streak_of_three(self):
        # Newest first: three wins, then an older loss.
        matches = [
            {"result": "Win"}, {"result": "Win"},
            {"result": "Win"}, {"result": "Loss"},
        ]
        self.assertEqual(current_streak(matches), ("Win", 3))

    def test_streak_broken_by_newest_match(self):
        matches = [{"result": "Loss"}, {"result": "Win"}, {"result": "Win"}]
        self.assertEqual(current_streak(matches), ("Loss", 1))

    def test_all_same_result(self):
        matches = [{"result": "Loss"}, {"result": "Loss"}]
        self.assertEqual(current_streak(matches), ("Loss", 2))

class TestStatsBy(unittest.TestCase):
    def setUp(self):
        self.matches = [
            {"agent": "Jett", "map_name": "Ascent", "result": "Win", "rr_change": 20},
            {"agent": "Jett", "map_name": "Bind", "result": "Loss", "rr_change": -10},
            {"agent": "Sage", "map_name": "Ascent", "result": "Win", "rr_change": 15},
        ]

    def test_empty(self):
        self.assertEqual(stats_by([], "agent"), [])

    def test_stats_by_agent(self):
        rows = stats_by(self.matches, "agent")
        self.assertEqual(rows[0], {"name": "Jett", "games": 2, "win_rate": 50.0, "avg_rr": 5.0})
        self.assertEqual(rows[1], {"name": "Sage", "games": 1, "win_rate": 100.0, "avg_rr": 15.0})

    def test_stats_by_map(self):
        rows = stats_by(self.matches, "map_name")
        self.assertEqual(rows[0]["name"], "Ascent")
        self.assertEqual(rows[0]["games"], 2)
        self.assertEqual(rows[0]["avg_rr"], 17.5)

    def test_names_ignore_capitalization(self):
        matches = [
            {"agent": "jett", "result": "Win", "rr_change": 10},
            {"agent": "Jett ", "result": "Loss", "rr_change": -10},
        ]
        rows = stats_by(matches, "agent")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["games"], 2)

class TestGoalProgress(unittest.TestCase):
    def test_no_goal(self):
        self.assertIsNone(goal_progress(None, []))

    def test_remaining_rr(self):
        goal = {"start_rank": "Gold 1", "start_rr": 50, "target_rank": "Gold 3"}
        matches = [{"rr_change": 30}, {"rr_change": -10}]
        result = goal_progress(goal, matches)
        self.assertEqual(result["current_rank"], "Gold 1")
        self.assertEqual(result["current_rr"], 70)
        self.assertEqual(result["remaining"], 130)
        self.assertFalse(result["reached"])

    def test_goal_reached(self):
        goal = {"start_rank": "Silver 3", "start_rr": 90, "target_rank": "Gold 1"}
        result = goal_progress(goal, [{"rr_change": 20}])
        self.assertEqual(result["remaining"], 0)
        self.assertTrue(result["reached"])
        self.assertEqual(result["current_rank"], "Gold 1")

    def test_rating_never_shown_below_iron_1(self):
        goal = {"start_rank": "Iron 1", "start_rr": 10, "target_rank": "Iron 2"}
        result = goal_progress(goal, [{"rr_change": -50}])
        self.assertEqual(result["current_rank"], "Iron 1")
        self.assertEqual(result["current_rr"], 0)
        self.assertEqual(result["remaining"], 140)

class TestGoalRoute(unittest.TestCase):
    def setUp(self):
        self.original_name = database.DB_NAME
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        database.DB_NAME = self.path
        database.init_db()
        self.client = app.test_client()

    def tearDown(self):
        database.DB_NAME = self.original_name
        os.remove(self.path)

    def test_valid_goal_is_saved(self):
        response = self.client.post("/goal", data={
            "start_rank": "Gold 1", "start_rr": "50", "target_rank": "Platinum 1",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(database.get_goal()["target_rank"], "Platinum 1")

    def test_rejects_unknown_rank(self):
        response = self.client.post("/goal", data={
            "start_rank": "Wood 1", "start_rr": "0", "target_rank": "Gold 1",
        })
        self.assertEqual(response.status_code, 400)
        self.assertIsNone(database.get_goal())

    def test_rejects_rr_out_of_range(self):
        response = self.client.post("/goal", data={
            "start_rank": "Gold 1", "start_rr": "150", "target_rank": "Gold 2",
        })
        self.assertEqual(response.status_code, 400)

    def test_saving_again_replaces_goal(self):
        for target in ("Gold 2", "Diamond 1"):
            self.client.post("/goal", data={
                "start_rank": "Gold 1", "start_rr": "0", "target_rank": target,
            })
        self.assertEqual(database.get_goal()["target_rank"], "Diamond 1")

class TestCsvExport(unittest.TestCase):
    def test_header_and_oldest_first(self):
        matches = [
            {"played_at": "2026-11-02", "map_name": "Bind", "agent": "Sage",
             "result": "Loss", "rr_change": -14},
            {"played_at": "2026-11-01", "map_name": "Ascent", "agent": "Jett",
             "result": "Win", "rr_change": 18},
        ]
        lines = matches_to_csv(matches).splitlines()
        self.assertEqual(lines[0], "date,map,agent,result,rr_change")
        self.assertEqual(lines[1], "2026-11-01,Ascent,Jett,Win,18")
        self.assertEqual(lines[2], "2026-11-02,Bind,Sage,Loss,-14")

    def test_empty_has_only_header(self):
        self.assertEqual(matches_to_csv([]).splitlines(), ["date,map,agent,result,rr_change"])

    def test_formula_text_is_neutralised(self):
        matches = [{"played_at": "2026-11-01", "map_name": "Ascent",
                    "agent": "=SUM(A1)", "result": "Win", "rr_change": 10}]
        lines = matches_to_csv(matches).splitlines()
        self.assertIn("'=SUM(A1)", lines[1])

    def test_commas_are_quoted(self):
        matches = [{"played_at": "2026-11-01", "map_name": "A,B",
                    "agent": "Jett", "result": "Win", "rr_change": 10}]
        lines = matches_to_csv(matches).splitlines()
        self.assertIn('"A,B"', lines[1])

class TestExportRoute(unittest.TestCase):
    def setUp(self):
        self.original_name = database.DB_NAME
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        database.DB_NAME = self.path
        database.init_db()
        self.client = app.test_client()

    def tearDown(self):
        database.DB_NAME = self.original_name
        os.remove(self.path)

    def test_download_is_a_csv_attachment(self):
        database.add_match("2026-11-01", "Ascent", "Jett", "Win", 18)
        response = self.client.get("/export.csv")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/csv")
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertIn(b"Jett", response.data)
        
if __name__ == "__main__":
    unittest.main()