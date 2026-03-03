from __future__ import annotations

import random
import threading
import time
from queue import Queue
from typing import Optional

from .adapters.base import ChatPlatformAdapter, Contact, MessageEvent
from .config import RuntimeConfig


class AssistantBot:
    def __init__(self, adapter: ChatPlatformAdapter, event_queue: Queue[str], config: RuntimeConfig) -> None:
        self.adapter = adapter
        self.event_queue = event_queue
        self.config = config
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._running:
            return
        self.adapter.connect()
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self.event_queue.put("机器人已启动")

    def stop(self) -> None:
        self._running = False
        self.event_queue.put("机器人已停止")

    def list_contacts(self) -> list[Contact]:
        return list(self.adapter.list_contacts())

    def batch_send(self, targets: list[str], message: str) -> dict[str, bool]:
        result: dict[str, bool] = {}
        for target in targets:
            self._human_delay()
            result[target] = self.adapter.send_message(target, message)
        self.event_queue.put(f"批量发送完成，目标数={len(targets)}")
        return result

    def _run_loop(self) -> None:
        while self._running:
            self._handle_messages()
            self._handle_friend_requests()
            time.sleep(self.config.poll_interval_sec)

    def _handle_messages(self) -> None:
        for msg in self.adapter.poll_messages():
            self.event_queue.put(f"新消息 [{msg.sender}]: {msg.content}")
            if self.config.auto_reply_enabled:
                reply = self._build_reply(msg)
                self._human_delay()
                ok = self.adapter.send_message(msg.conversation_id, reply)
                status = "成功" if ok else "失败"
                self.event_queue.put(f"自动回复{status} -> {msg.sender}")

    def _handle_friend_requests(self) -> None:
        for req in self.adapter.poll_friend_requests():
            self.event_queue.put(f"新好友请求 [{req.from_user}] {req.greeting}")
            if not self.config.auto_accept_friend_enabled:
                continue
            if not self._friend_request_allowed(req.greeting):
                self.event_queue.put(f"已拦截好友请求 -> {req.from_user}（关键词不匹配）")
                continue
            self._human_delay()
            approved = self.adapter.approve_friend_request(req)
            if approved:
                self._human_delay()
                self.adapter.send_message(f"u_{req.from_user}", self.config.welcome_text)
                self.event_queue.put(f"已通过并发送欢迎语 -> {req.from_user}")
            else:
                self.event_queue.put(f"自动通过失败 -> {req.from_user}")

    def _friend_request_allowed(self, greeting: str) -> bool:
        keywords = [x.strip() for x in self.config.friend_request_keywords.split(",") if x.strip()]
        if not keywords:
            return True
        return any(k in greeting for k in keywords)

    def _build_reply(self, msg: MessageEvent) -> str:
        if msg.is_group:
            return f"@{msg.sender} {self.config.auto_reply_template}"
        return self.config.auto_reply_template

    def _human_delay(self) -> None:
        time.sleep(random.uniform(self.config.min_delay_sec, self.config.max_delay_sec))
