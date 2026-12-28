"""Testes de regressão para compatibilidade RTSP de firmwares OEM."""
import tempfile
import unittest
from pathlib import Path

from orangeview import avsource, yoosee
from orangeview.db import Database


class HiipCameraCompatibilityTests(unittest.TestCase):
    def test_rtsp_credentials_are_percent_encoded(self):
        urls = list(yoosee.candidate_urls(
            "192.168.100.178", "administrator", "p@ss#word$"
        ))
        self.assertIn(
            "rtsp://administrator:p%40ss%23word%24@192.168.100.178:554/onvif1",
            [url for url, _port in urls],
        )

    def test_onvif_paths_are_tried_before_generic_paths(self):
        paths = [url.rsplit("/", 1)[-1] for url, _port in
                 yoosee.candidate_urls("192.168.100.178", "admin", "")]
        self.assertEqual(paths[:2], ["onvif1", "onvif2"])

    def test_rtsp_transport_can_be_tcp_or_udp(self):
        self.assertEqual(avsource.rtsp_input_args("rtsp://camera/live", "tcp")[:2],
                         ["-rtsp_transport", "tcp"])
        self.assertEqual(avsource.rtsp_input_args("rtsp://camera/live", "udp")[:2],
                         ["-rtsp_transport", "udp"])
        self.assertEqual(avsource.rtsp_input_args("rtsp://camera/live", "invalid")[:2],
                         ["-rtsp_transport", "tcp"])

    def test_old_database_is_migrated_without_losing_camera(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.db"
            import sqlite3
            conn = sqlite3.connect(path)
            conn.executescript("""
                CREATE TABLE cameras (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    source_url TEXT NOT NULL DEFAULT '',
                    brand TEXT NOT NULL DEFAULT 'generic',
                    ip TEXT NOT NULL DEFAULT '',
                    rtsp_port INTEGER,
                    onvif_port INTEGER,
                    username TEXT NOT NULL DEFAULT '',
                    password TEXT NOT NULL DEFAULT '',
                    location TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    audio INTEGER NOT NULL DEFAULT 0,
                    ptz INTEGER NOT NULL DEFAULT 0,
                    ptz_mode TEXT NOT NULL DEFAULT 'onvif',
                    ptz_url_template TEXT NOT NULL DEFAULT '',
                    record INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    motion_enabled INTEGER NOT NULL DEFAULT 1,
                    motion_start TEXT NOT NULL DEFAULT '',
                    motion_end TEXT NOT NULL DEFAULT '',
                    motion_zones TEXT NOT NULL DEFAULT ''
                );
                INSERT INTO cameras (name, created_at) VALUES ('Camera antiga', 1);
                CREATE TABLE events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, camera_id INTEGER NOT NULL,
                    type TEXT NOT NULL, ts REAL NOT NULL, snapshot TEXT NOT NULL DEFAULT '',
                    score REAL NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)
            conn.commit()
            conn.close()

            db = Database(path)
            cameras = db.list_cameras()
            self.assertEqual(len(cameras), 1)
            self.assertEqual(cameras[0]["name"], "Camera antiga")
            self.assertEqual(cameras[0]["rtsp_transport"], "tcp")
            db.close()



    def test_rtsp_probe_requires_at_least_one_decoded_frame(self):
        import json
        from unittest.mock import patch, Mock

        ok = Mock(returncode=0, stdout=json.dumps({
            "streams": [{
                "codec_type": "video", "codec_name": "h264",
                "width": 1920, "height": 1080, "nb_read_frames": "1"
            }]
        }).encode(), stderr=b"")
        with patch("orangeview.avsource.subprocess.run", return_value=ok):
            info = avsource.ffprobe_url("rtsp://camera/onvif1")
        self.assertEqual(info["video"]["codec"], "h264")

        no_frames = Mock(returncode=0, stdout=json.dumps({
            "streams": [{
                "codec_type": "video", "codec_name": "h264",
                "width": 1920, "height": 1080, "nb_read_frames": "0"
            }]
        }).encode(), stderr=b"")
        with patch("orangeview.avsource.subprocess.run", return_value=no_frames):
            with self.assertRaisesRegex(RuntimeError, "não entregou nenhum quadro"):
                avsource.ffprobe_url("rtsp://camera/onvif1")

if __name__ == "__main__":
    unittest.main()
