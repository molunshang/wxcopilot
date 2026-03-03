import os
import unittest

from wx_assistant.adapters.windows_wecom_adapter import WindowsWeComAdapter


class WeComDbParserTestCase(unittest.TestCase):
    def test_pick_column(self) -> None:
        columns = ["UserID", "NickName", "Alias"]
        self.assertEqual(WindowsWeComAdapter._pick_column(columns, ["userid"]), "UserID")
        self.assertEqual(WindowsWeComAdapter._pick_column(columns, ["nickname"]), "NickName")
        self.assertIsNone(WindowsWeComAdapter._pick_column(columns, ["wxid"]))

    def test_is_noise_text(self) -> None:
        self.assertTrue(WindowsWeComAdapter._is_noise_text("https://example.com"))
        self.assertTrue(WindowsWeComAdapter._is_noise_text("消息"))
        self.assertFalse(WindowsWeComAdapter._is_noise_text("张三"))

    def test_default_key_provider(self) -> None:
        os.environ["WXCOPILOT_WECOM_DB_KEY"] = "test-key"
        self.assertEqual(WindowsWeComAdapter._default_key_provider(), "test-key")
        del os.environ["WXCOPILOT_WECOM_DB_KEY"]
        self.assertIsNone(WindowsWeComAdapter._default_key_provider())


if __name__ == "__main__":
    unittest.main()
