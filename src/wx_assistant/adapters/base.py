from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence


@dataclass
class MessageEvent:
    sender: str
    content: str
    conversation_id: str
    is_group: bool = False


@dataclass
class FriendRequestEvent:
    request_id: str
    from_user: str
    greeting: str


@dataclass
class Contact:
    contact_id: str
    name: str
    is_group: bool = False


class ChatPlatformAdapter(Protocol):
    """平台适配器接口。"""

    def connect(self) -> None:
        ...

    def poll_messages(self) -> Sequence[MessageEvent]:
        ...

    def poll_friend_requests(self) -> Sequence[FriendRequestEvent]:
        ...

    def approve_friend_request(self, request: FriendRequestEvent) -> bool:
        ...

    def send_message(self, target_id: str, text: str) -> bool:
        ...

    def list_contacts(self) -> Sequence[Contact]:
        ...
