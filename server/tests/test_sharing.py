import unittest
from orangeview.sharing import inspect_invite


class SharingInviteTests(unittest.TestCase):
    def test_yoosee_invite_is_recognized_without_exposing_code(self):
        url = ("https://share.yoosee.com/share/index.html?Type=2"
               "&InviteCode=private-token&SharerName=Loja"
               "&AppVersion=3014729&DeviceID=8271544848"
               "&Permission=117&ExpireTime=1798374393")
        result = inspect_invite(url)
        self.assertTrue(result["recognized"])
        self.assertEqual(result["brand"], "yoosee")
        self.assertEqual(result["device_id"], "8271544848")
        self.assertNotIn("invite_code", result)
        self.assertEqual(len(result["invite_hash"]), 64)
        self.assertFalse(result["p2p_available"])

    def test_ycc365_share_link_is_recognized(self):
        result = inspect_invite("https://share.ycc365.com/invite?DeviceID=cam-123&ShareCode=abc")
        self.assertTrue(result["recognized"])
        self.assertEqual(result["brand"], "ycc365")
        self.assertEqual(result["device_id"], "cam-123")

    def test_unrelated_url_is_rejected(self):
        result = inspect_invite("https://example.com/camera")
        self.assertFalse(result["recognized"])


if __name__ == "__main__":
    unittest.main()
