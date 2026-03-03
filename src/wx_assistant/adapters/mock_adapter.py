from __future__ import annotations

import random
import time
from collections import deque
from typing import Sequence

from .base import ChatPlatformAdapter, Contact, FriendRequestEvent, MessageEvent


class MockAdapter(ChatPlatformAdapter):
    """本地模拟适配器：用于无依赖演示全部业务流。"""

    def __init__(self) -> None:
        self._messages = deque(
            [
                MessageEvent(sender="张三", content="你好", conversation_id="u_zhangsan"),
                MessageEvent(sender="项目群", content="今晚9点开会", conversation_id="g_project", is_group=True),
            ]
        )
        self._friend_requests = deque(
            [FriendRequestEvent(request_id="fr_1", from_user="李四", greeting="朋友介绍")]
        )
        self._contacts = [
            Contact(contact_id="u_zhangsan", name="张三"),
            Contact(contact_id="u_lisi", name="李四"),
            Contact(contact_id="g_project", name="项目群", is_group=True),
            Contact(contact_id="g_ops", name="运维群", is_group=True),
        ]

    def connect(self) -> None:
        time.sleep(0.2)

    def poll_messages(self) -> Sequence[MessageEvent]:
        if random.random() < 0.25:
            self._messages.append(
                MessageEvent(sender="王五", content="有空吗", conversation_id="u_wangwu")
            )
            if not any(c.contact_id == "u_wangwu" for c in self._contacts):
                self._contacts.append(Contact(contact_id="u_wangwu", name="王五"))
        if not self._messages:
            return []
        return [self._messages.popleft()]

    def poll_friend_requests(self) -> Sequence[FriendRequestEvent]:
        if not self._friend_requests:
            return []
        return [self._friend_requests.popleft()]

    def approve_friend_request(self, request: FriendRequestEvent) -> bool:
        if not any(c.contact_id == f"u_{request.from_user}" for c in self._contacts):
            self._contacts.append(Contact(contact_id=f"u_{request.from_user}", name=request.from_user))
        return True

    def send_message(self, target_id: str, text: str) -> bool:
        _ = (target_id, text)
        return True

    def list_contacts(self) -> Sequence[Contact]:
        return list(self._contacts)
