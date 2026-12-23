import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("musicbrainz_catalog", ROOT / "python" / "MusicBrainzCatalog.py")
catalog = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(catalog)


class MusicBrainzCatalogTests(unittest.TestCase):
    def test_apple_url_reads_lidarr_relationship(self):
        artist = {"links": [{"name": "homepage", "url": "https://example.com"},
                            {"name": "apple music", "url": "https://music.apple.com/us/artist/test/123"}]}
        self.assertEqual("https://music.apple.com/us/artist/test/123", catalog.apple_url(artist))

    def test_helper_result_ignores_leading_output(self):
        expected = {"artist": "Test", "release_seeds": 3}
        self.assertEqual(expected, catalog.helper_result("Preparing report\n" + json.dumps(expected) + "\n"))

    def test_positive_int_rejects_zero_and_invalid_values(self):
        self.assertEqual(5, catalog.positive_int("0", 5))
        self.assertEqual(5, catalog.positive_int("bad", 5))
        self.assertEqual(7, catalog.positive_int("7", 5))

    def test_main_returns_failure_when_lidarr_is_not_ready(self):
        with mock.patch.object(catalog, "scan", side_effect=OSError("connection refused")):
            self.assertEqual(1, catalog.main([]))

    def test_scan_uses_existing_helper_and_saves_review(self):
        artist = {"monitored": True, "artistName": "Test Artist",
                  "foreignArtistId": "11111111-2222-3333-4444-555555555555",
                  "links": [{"url": "https://music.apple.com/us/artist/test/123"}]}
        summary = {"apple_releases": 4, "exact_musicbrainz_releases": 3, "release_seeds": 1}
        with tempfile.TemporaryDirectory() as root:
            state_dir = Path(root)
            with mock.patch.object(catalog, "STATE_DIR", state_dir), \
                 mock.patch.object(catalog, "STATE_FILE", state_dir / "state.json"), \
                 mock.patch.object(catalog, "read_config", return_value={"enableMusicBrainzCatalog": "true"}), \
                 mock.patch.object(catalog, "lidarr_artists", return_value=[artist]), \
                 mock.patch.object(catalog.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=json.dumps(summary), stderr="")) as run:
                self.assertEqual(0, catalog.scan())
            saved = json.loads((state_dir / "state.json").read_text(encoding="utf-8"))
            record = saved["artists"][artist["foreignArtistId"]]
            self.assertEqual("review", record["status"])
            self.assertEqual(1, record["release_seeds"])
            self.assertIn("--artist-mbid", run.call_args.args[0])

    def test_failed_artist_is_retried_before_rescan_interval(self):
        artist = {"monitored": True, "artistName": "Retry Artist",
                  "foreignArtistId": "11111111-2222-3333-4444-555555555555",
                  "links": [{"url": "https://music.apple.com/us/artist/894820464"}]}
        summary = {"apple_releases": 1, "exact_musicbrainz_releases": 1, "release_seeds": 0}
        with tempfile.TemporaryDirectory() as root:
            state_dir = Path(root)
            state = {"artists": {artist["foreignArtistId"]: {
                "artist": "Retry Artist", "status": "error", "scanned_at": 9999999999,
                "apple_url": artist["links"][0]["url"]}}}
            (state_dir / "state.json").write_text(json.dumps(state), encoding="utf-8")
            with mock.patch.object(catalog, "STATE_DIR", state_dir), \
                 mock.patch.object(catalog, "STATE_FILE", state_dir / "state.json"), \
                 mock.patch.object(catalog, "read_config", return_value={"enableMusicBrainzCatalog": "true"}), \
                 mock.patch.object(catalog, "lidarr_artists", return_value=[artist]), \
                 mock.patch.object(catalog.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=json.dumps(summary), stderr="")) as run:
                self.assertEqual(0, catalog.scan())
            run.assert_called_once()

    def test_repeated_failures_leave_room_for_unscanned_artists(self):
        artists = [{"foreignArtistId": str(i), "artistName": f"Artist {i}", "monitored": True,
                    "links": [{"url": f"https://music.apple.com/us/artist/{i}"}]} for i in range(4)]
        records = {str(i): {"status": "error", "scanned_at": 100 + i} for i in (0, 1)}
        records["retired"] = {"artist": "Retired"}
        config = {"enableMusicBrainzCatalog": "true", "musicBrainzCatalogBatchSize": "2"}
        with tempfile.TemporaryDirectory() as root, mock.patch.object(catalog, "STATE_DIR", Path(root)), \
             mock.patch.object(catalog, "STATE_FILE", Path(root) / "state.json"), \
             mock.patch.object(catalog, "read_config", return_value=config), \
             mock.patch.object(catalog, "lidarr_artists", return_value=artists), \
             mock.patch.object(catalog.subprocess, "run", return_value=mock.Mock(returncode=1, stderr="busy")) as run:
            catalog.save_state({"artists": records})
            catalog.scan()
            self.assertEqual([call.args[0][3] for call in run.call_args_list], ["2", "0"])
            self.assertFalse(catalog.load_state()["artists"]["retired"]["monitored"])

    def test_outage_stops_batch_and_persists_pause(self):
        artists = [{"foreignArtistId": str(i), "artistName": str(i), "monitored": True,
                    "links": [{"url": f"https://music.apple.com/us/artist/{i}"}]} for i in range(5)]
        busy = mock.Mock(returncode=1, stderr="503 Server Error: unavailable for url: https://musicbrainz.org/ws/2/release")
        with tempfile.TemporaryDirectory() as root, mock.patch.object(catalog, "STATE_DIR", Path(root)), \
             mock.patch.object(catalog, "STATE_FILE", Path(root) / "state.json"), \
             mock.patch.object(catalog, "read_config", return_value={"enableMusicBrainzCatalog": "true"}), \
             mock.patch.object(catalog, "lidarr_artists", return_value=artists), \
             mock.patch.object(catalog.subprocess, "run", return_value=busy) as run:
            catalog.scan()
            catalog.scan()
            self.assertEqual(2, run.call_count)
            self.assertNotIn("scanned_at", catalog.load_state()["artists"]["2"])

    def test_specific_artist_scan_ignores_batch_order_and_due_date(self):
        first = {"monitored": True, "foreignArtistId": "11111111-1111-1111-1111-111111111111",
                 "artistName": "First", "links": [{"url": "https://music.apple.com/us/artist/1"}]}
        selected = {"monitored": True, "foreignArtistId": "22222222-2222-2222-2222-222222222222",
                    "artistName": "Selected", "links": [{"url": "https://music.apple.com/us/artist/2"}]}
        summary = {"release_seeds": 0, "apple_releases": 2, "exact_musicbrainz_releases": 2}
        with tempfile.TemporaryDirectory() as root:
            state_dir = Path(root)
            with mock.patch.object(catalog, "STATE_DIR", state_dir), \
                 mock.patch.object(catalog, "STATE_FILE", state_dir / "state.json"), \
                 mock.patch.object(catalog, "read_config", return_value={"enableMusicBrainzCatalog": "true"}), \
                 mock.patch.object(catalog, "lidarr_artists", return_value=[first, selected]), \
                 mock.patch.object(catalog.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=json.dumps(summary), stderr="")) as run:
                self.assertEqual(0, catalog.scan(artist_mbid=selected["foreignArtistId"]))
            command = run.call_args.args[0]
            self.assertIn(selected["foreignArtistId"], command)
            self.assertNotIn(first["foreignArtistId"], command)


if __name__ == "__main__":
    unittest.main()
