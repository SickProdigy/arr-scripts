import importlib.util
import hashlib
import json
import tempfile
import time
import unittest
from unittest.mock import Mock
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("arr_dashboard", ROOT / "dashboard.py")
DASHBOARD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DASHBOARD)


class DashboardTests(unittest.TestCase):
    def test_apple_artist_relationship_lookup(self):
        client = Mock()
        mbid = "70000000-0000-4000-8000-000000000001"
        client.request_json.side_effect = [
            {"relations": []},
            {"relations": [{"target-type": "artist", "artist": {"id": mbid}}]},
        ]
        self.assertEqual(DASHBOARD.linked_musicbrainz_artist(client, ["canonical", "pasted"]), mbid)
        client.request_json.side_effect = OSError("busy")
        with self.assertRaisesRegex(RuntimeError, "lookup failed"):
            DASHBOARD.linked_musicbrainz_artist(client, ["canonical"])

    def test_config_parser_ignores_comments_and_keeps_empty_values(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "extended.conf"
            config.write_text('enableDashboard="true" # comment\ndashboardPassword=""\nplain=value\n', encoding="utf-8")
            self.assertEqual(DASHBOARD.read_config(config), {
                "enableDashboard": "true", "dashboardPassword": "", "plain": "value"})

    def test_lidarr_catalog_has_preview_gates(self):
        tasks = DASHBOARD.task_catalog("lidarr", {"enableReplaygainTags": "true", "enableRatings": "true"})
        self.assertEqual(tasks["replaygain-backfill"]["preview"], "replaygain-preview")
        self.assertEqual(tasks["lyrics-backfill"]["preview"], "lyrics-preview")
        self.assertEqual(tasks["ratings-backfill"]["preview"], "ratings-preview")
        self.assertEqual(tasks["release-groups-apply"]["preview"], "release-groups-preview")
        self.assertEqual(tasks["musicbrainz-genres-submit"]["preview"], "musicbrainz-genres-preview")
        self.assertEqual(tasks["ratings-backfill"]["section"], "ratings")

    def test_ratings_status_reports_provider_order_and_pending_jobs(self):
        with tempfile.TemporaryDirectory() as directory:
            old = DASHBOARD.SONICRATINGS_STATE_DIR
            DASHBOARD.SONICRATINGS_STATE_DIR = Path(directory)
            job_dir = Path(directory) / "server" / "jobs"
            job_dir.mkdir(parents=True)
            (job_dir / "one.json").write_text("{}", encoding="utf-8")
            try:
                status = DASHBOARD.ratings_status({
                    "enableRatings": "true", "ratingsProvider": "musicbrainz,lastfm",
                    "subsonicUrl": "https://music.example", "subsonicUsername": "user",
                    "subsonicPassword": "secret"})
                self.assertEqual(status["providers"], ["musicbrainz", "lastfm"])
                self.assertEqual(status["pending_jobs"], 1)
                self.assertTrue(status["server_configured"])
            finally:
                DASHBOARD.SONICRATINGS_STATE_DIR = old

    def test_musicbrainz_status_counts_only_pending_job_files(self):
        with tempfile.TemporaryDirectory() as directory:
            old_genres = DASHBOARD.MUSICBRAINZ_STATE_DIR
            old_ratings = DASHBOARD.RATINGS_HELPER_STATE_DIR
            genres = Path(directory) / "genres"
            ratings = Path(directory) / "ratings"
            (genres / "server" / "jobs").mkdir(parents=True)
            (ratings / "server" / "jobs").mkdir(parents=True)
            (genres / "history").mkdir()
            (genres / "server" / "jobs" / "one.json").write_text("{}")
            (genres / "history" / "not-pending.json").write_text("{}")
            (ratings / "server" / "jobs" / "one.json").write_text("{}")
            (ratings / "server" / "jobs" / "two.json").write_text("{}")
            account_hash = hashlib.sha256(b"user").hexdigest()[:16]
            (ratings / "server" / f"submitted-{account_hash}.json").write_text(
                json.dumps({"recording-one": 4, "recording-two": 3}))
            DASHBOARD.MUSICBRAINZ_STATE_DIR = genres
            DASHBOARD.RATINGS_HELPER_STATE_DIR = ratings
            try:
                status = DASHBOARD.musicbrainz_status({
                    "enableMusicBrainzHelper": "true", "musicBrainzUsername": "user",
                    "musicBrainzPassword": "digest"})
                self.assertEqual(status["genre_jobs"], 1)
                self.assertEqual(status["rating_jobs"], 2)
                self.assertEqual(status["pending_jobs"], 3)
                self.assertEqual(status["submitted_ratings"], 2)
                self.assertGreater(status["last_rating_submission"], 0)
                self.assertNotIn("queued_files", status)
            finally:
                DASHBOARD.MUSICBRAINZ_STATE_DIR = old_genres
                DASHBOARD.RATINGS_HELPER_STATE_DIR = old_ratings

    def test_overview_reports_background_workflow_activity(self):
        with tempfile.TemporaryDirectory() as directory:
            old_logs = DASHBOARD.LOG_DIR
            DASHBOARD.LOG_DIR = Path(directory)
            (DASHBOARD.LOG_DIR / "BeetsTagger-test.txt").write_text(
                "Album :: Finished in 0 minutes and 8 seconds!\n", encoding="utf-8")
            (DASHBOARD.LOG_DIR / "lyrics.log").write_text(
                "Lyrics: embedded lyrics\n", encoding="utf-8")
            try:
                status = DASHBOARD.overview_status({
                    "enableBeetsTagging": "true", "enableLyrics": "true",
                    "enableReplaygainTags": "false", "enableSoulseek": "false"})
                self.assertEqual(status["services"]["beets"]["detail"], "Album enrichment completed")
                self.assertEqual(status["services"]["lyrics"]["detail"], "Lyrics embedded in a track")
                self.assertFalse(status["services"]["replaygain"]["enabled"])
            finally:
                DASHBOARD.LOG_DIR = old_logs

    def test_configuration_masks_secrets_and_preserves_layout_on_save(self):
        with tempfile.TemporaryDirectory() as directory:
            old_state = DASHBOARD.STATE_DIR
            DASHBOARD.STATE_DIR = Path(directory) / "dashboard"
            config = Path(directory) / "extended.conf"
            config.write_text('enableDashboard="true" # enabled\ndashboardPassword=\'old$secret\' # hidden\n', encoding="utf-8")
            try:
                groups = DASHBOARD.configuration_fields(config)
                fields = {field["name"]: field for group in groups for field in group["fields"]}
                self.assertEqual(fields["dashboardPassword"]["value"], "")
                self.assertTrue(fields["dashboardPassword"]["configured"])
                backup = DASHBOARD.update_configuration({"enableDashboard": "false", "dashboardPassword": "new'password"}, config)
                self.assertTrue(backup.is_file())
                self.assertEqual(backup.parent, DASHBOARD.STATE_DIR / "backups" / "extended.conf")
                self.assertEqual(DASHBOARD.read_config(config)["dashboardPassword"], "new'password")
                self.assertIn("# enabled", config.read_text())
            finally:
                DASHBOARD.STATE_DIR = old_state

    def test_auxiliary_configuration_is_allowlisted_and_backed_up(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "beets.yaml"
            path.write_text("plugins: musicbrainz\n", encoding="utf-8")
            old, old_state = DASHBOARD.CONFIG_FILES, DASHBOARD.STATE_DIR
            DASHBOARD.CONFIG_FILES = {"beets": (path, "Beets - post-import enrichment")}
            DASHBOARD.STATE_DIR = Path(directory) / "dashboard"
            try:
                self.assertEqual(DASHBOARD.auxiliary_configuration("beets")["content"], "plugins: musicbrainz\n")
                backup = DASHBOARD.update_auxiliary_configuration("beets", "plugins: musicbrainz chroma\n")
                self.assertTrue(backup.is_file())
                self.assertEqual(path.read_text(encoding="utf-8"), "plugins: musicbrainz chroma\n")
                with self.assertRaises(ValueError):
                    DASHBOARD.auxiliary_configuration("../../secret")
            finally:
                DASHBOARD.CONFIG_FILES = old
                DASHBOARD.STATE_DIR = old_state

    def test_configuration_backups_are_limited_to_five(self):
        with tempfile.TemporaryDirectory() as directory:
            old_state = DASHBOARD.STATE_DIR
            DASHBOARD.STATE_DIR = Path(directory) / "dashboard"
            path = Path(directory) / "config.yaml"
            path.write_text("value: one\n", encoding="utf-8")
            try:
                for _ in range(7):
                    DASHBOARD.backup_configuration(path)
                backups = list((DASHBOARD.STATE_DIR / "backups" / path.name).glob("*.bak"))
                self.assertEqual(len(backups), 5)
            finally:
                DASHBOARD.STATE_DIR = old_state

    def test_interface_includes_overview_ratings_and_beets_editors(self):
        self.assertIn('data-page="overview"', DASHBOARD.HTML)
        self.assertNotIn('data-page="streaming"', DASHBOARD.HTML)
        self.assertIn('<h2>Streaming accounts</h2>', DASHBOARD.HTML)
        self.assertIn('data-page="ratings"', DASHBOARD.HTML)
        self.assertNotIn('id="overviewJobs"', DASHBOARD.HTML)
        self.assertNotIn('value="beets-download"', DASHBOARD.HTML)
        self.assertIn('value="beets"', DASHBOARD.HTML)

    def test_streaming_auth_masks_tokens_and_saves_deezer_arl(self):
        with tempfile.TemporaryDirectory() as directory:
            old_tidal = DASHBOARD.TIDAL_CONFIG_DIR
            old_arl = DASHBOARD.DEEMIX_ARL_FILE
            old_state = DASHBOARD.STATE_DIR
            DASHBOARD.TIDAL_CONFIG_DIR = Path(directory) / "tidal"
            DASHBOARD.DEEMIX_ARL_FILE = Path(directory) / "deemix" / ".arl"
            DASHBOARD.STATE_DIR = Path(directory) / "dashboard"
            config = Path(directory) / "extended.conf"
            config.write_text("arlToken='' # Deezer cookie\n", encoding="utf-8")
            arl = "a" * 192
            try:
                status = DASHBOARD.streaming_auth_status({"arlToken": ""})
                self.assertFalse(status["tidal"]["configured"])
                self.assertFalse(status["deezer"]["configured"])
                DASHBOARD.save_deezer_arl(arl, config)
                self.assertEqual(DASHBOARD.read_config(config)["arlToken"], arl)
                self.assertEqual(DASHBOARD.DEEMIX_ARL_FILE.read_text(), arl)
                with self.assertRaises(ValueError):
                    DASHBOARD.save_deezer_arl("not-an-arl", config)
            finally:
                DASHBOARD.TIDAL_CONFIG_DIR = old_tidal
                DASHBOARD.DEEMIX_ARL_FILE = old_arl
                DASHBOARD.STATE_DIR = old_state

    def test_tidal_redirect_requires_tidal_code_url(self):
        auth = DASHBOARD.TidalAuth()
        with self.assertRaises(ValueError):
            auth.complete("https://example.com/?code=secret")
        with self.assertRaises(ValueError):
            auth.complete("https://tidal.com/android/login/auth")

    def test_replaygain_schedule_uses_success_interval_or_hourly_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            old_state, old_dashboard, old_logs = DASHBOARD.REPLAYGAIN_STATE_DIR, DASHBOARD.STATE_DIR, DASHBOARD.LOG_DIR
            DASHBOARD.REPLAYGAIN_STATE_DIR = Path(directory) / "replaygain"
            DASHBOARD.STATE_DIR = Path(directory) / "dashboard"
            DASHBOARD.LOG_DIR = Path(directory) / "logs"
            DASHBOARD.REPLAYGAIN_STATE_DIR.mkdir()
            now = int(time.time())
            (DASHBOARD.REPLAYGAIN_STATE_DIR / "maintenance.last-attempt").write_text(str(now - 60))
            (DASHBOARD.REPLAYGAIN_STATE_DIR / "maintenance.last-success").write_text(str(now - 60))
            try:
                store = DASHBOARD.JobStore("lidarr", {"enableReplaygainTags": "true", "enableReplaygainMaintenance": "true", "replaygainMaintenanceDays": "7"})
                task = next(item for item in store.public_tasks() if item["id"] == "replaygain-maintenance")
                self.assertAlmostEqual(task["next_execution"], now - 60 + 7 * 86400, delta=1)
                (DASHBOARD.REPLAYGAIN_STATE_DIR / "maintenance.last-attempt").write_text(str(now))
                task = next(item for item in store.public_tasks() if item["id"] == "replaygain-maintenance")
                self.assertAlmostEqual(task["next_execution"], now + 3600, delta=1)
            finally:
                DASHBOARD.REPLAYGAIN_STATE_DIR, DASHBOARD.STATE_DIR, DASHBOARD.LOG_DIR = old_state, old_dashboard, old_logs

    def test_other_apps_start_without_unsafe_commands(self):
        self.assertEqual(DASHBOARD.task_catalog("sonarr", {}), {})
        self.assertEqual(DASHBOARD.DEFAULT_PORTS, {
            "lidarr": 8687, "sonarr": 8990, "radarr": 7879, "readarr": 8788})

    def test_catalog_submission_is_recorded_until_rescan(self):
        with tempfile.TemporaryDirectory() as directory:
            old = DASHBOARD.MUSICBRAINZ_CATALOG_DIR
            DASHBOARD.MUSICBRAINZ_CATALOG_DIR = Path(directory)
            mbid = "11111111-2222-3333-4444-555555555555"
            state = {"artists": {mbid: {"artist": "Test", "status": "review", "release_seeds": 2}}}
            (Path(directory) / "state.json").write_text(json.dumps(state), encoding="utf-8")
            try:
                record = DASHBOARD.mark_catalog_submitted(mbid)
                self.assertEqual("awaiting-verification", record["status"])
                status = DASHBOARD.musicbrainz_catalog_status({"enableMusicBrainzCatalog": "true"})
                self.assertEqual(1, status["awaiting_count"])
                self.assertEqual(0, status["review_count"])
            finally:
                DASHBOARD.MUSICBRAINZ_CATALOG_DIR = old

    def test_catalog_review_rows_are_searchable_and_paginated(self):
        with tempfile.TemporaryDirectory() as directory:
            old = DASHBOARD.MUSICBRAINZ_CATALOG_DIR
            DASHBOARD.MUSICBRAINZ_CATALOG_DIR = Path(directory)
            artists = {}
            for index in range(19):
                mbid = f"00000000-0000-4000-8000-{index:012d}"
                artists[mbid] = {"artist": f"Artist {index:02d}", "status": "review",
                                 "release_seeds": index + 1,
                                 "apple_url": f"https://music.apple.com/us/artist/{index}"}
            (Path(directory) / "state.json").write_text(json.dumps({"artists": artists}), encoding="utf-8")
            try:
                first = DASHBOARD.musicbrainz_catalog_status({}, page=1)
                second = DASHBOARD.musicbrainz_catalog_status({}, page=2)
                found = DASHBOARD.musicbrainz_catalog_status({}, "Artist 17", 1, 10, "all")
                self.assertEqual((19, 2, 10), (first["filtered_count"], first["pages"], len(first["artists"])))
                self.assertEqual(9, len(second["artists"]))
                self.assertEqual("Artist 17", found["artists"][0]["artist"])
            finally:
                DASHBOARD.MUSICBRAINZ_CATALOG_DIR = old

    def test_specific_catalog_task_uses_only_selected_artist(self):
        with tempfile.TemporaryDirectory() as directory:
            old = DASHBOARD.MUSICBRAINZ_CATALOG_DIR
            DASHBOARD.MUSICBRAINZ_CATALOG_DIR = Path(directory)
            mbid = "11111111-2222-3333-4444-555555555555"
            state = {"artists": {mbid: {"artist": "Test Artist", "status": "review",
                                         "apple_url": "https://music.apple.com/us/artist/1"}}}
            (Path(directory) / "state.json").write_text(json.dumps(state), encoding="utf-8")
            try:
                task = DASHBOARD.catalog_artist_task({"enableMusicBrainzCatalog": "true"}, mbid)
                self.assertEqual(["--force", "--artist-mbid", mbid], task["command"][-3:])
                self.assertIn("Test Artist", task["name"])
            finally:
                DASHBOARD.MUSICBRAINZ_CATALOG_DIR = old

    def test_log_catalog_only_returns_real_log_files(self):
        with tempfile.TemporaryDirectory() as directory:
            old = DASHBOARD.LOG_DIR
            DASHBOARD.LOG_DIR = Path(directory)
            try:
                (Path(directory) / "Audio-1.txt").write_text("ok")
                (Path(directory) / "secret.conf").write_text("no")
                self.assertEqual(DASHBOARD.available_logs(), {"Audio-1.txt": "Audio-1.txt"})
            finally:
                DASHBOARD.LOG_DIR = old


if __name__ == "__main__":
    unittest.main()
