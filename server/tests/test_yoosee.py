import unittest
from urllib.parse import urlsplit

from orangeview.yoosee import candidate_urls


class YooseeUrlTests(unittest.TestCase):
    def test_credentials_are_percent_encoded(self):
        urls = list(candidate_urls("192.168.1.20", "user@local", "p@ss:/#?"))
        first = urlsplit(urls[0][0])
        self.assertEqual(first.username, "user%40local")
        self.assertEqual(first.password, "p%40ss%3A%2F%23%3F")
        self.assertEqual(first.hostname, "192.168.1.20")
        self.assertEqual(first.port, 8554)

    def test_empty_password_keeps_valid_rtsp_userinfo(self):
        url, port = next(candidate_urls("192.168.1.21", "admin", ""))
        parsed = urlsplit(url)
        self.assertEqual(parsed.username, "admin")
        self.assertEqual(parsed.password, "")
        self.assertEqual(port, 8554)


if __name__ == "__main__":
    unittest.main()
