import unittest
from queue import Queue

from wx_assistant.adapters.mock_adapter import MockAdapter
from wx_assistant.config import RuntimeConfig
from wx_assistant.core import AssistantBot


class CoreTestCase(unittest.TestCase):
    def test_friend_request_keyword_filter(self) -> None:
        bot = AssistantBot(MockAdapter(), Queue(), RuntimeConfig(friend_request_keywords="客户,合作"))
        self.assertTrue(bot._friend_request_allowed("客户介绍"))
        self.assertFalse(bot._friend_request_allowed("随便加一下"))

    def test_group_reply_template(self) -> None:
        bot = AssistantBot(MockAdapter(), Queue(), RuntimeConfig())

        class Msg:
            sender = "项目群"
            is_group = True

        text = bot._build_reply(Msg())
        self.assertTrue(text.startswith("@项目群"))


if __name__ == "__main__":
    unittest.main()
