from __future__ import annotations

import platform
import re
import time
from pathlib import Path
from typing import Sequence

from .base import ChatPlatformAdapter, Contact, FriendRequestEvent, MessageEvent

try:
    from pywinauto import Application
    from pywinauto.keyboard import send_keys
except Exception:  # pywinauto is optional outside Windows
    Application = None
    send_keys = None


class WindowsWeComAdapter(ChatPlatformAdapter):
    """企业微信 Windows 可实战适配器（基于 pywinauto）。

    默认通过控件文本匹配方式完成常见动作：
    - 监听会话列表中新消息（去重）
    - 自动通过好友请求（通过“新的客户/好友”页）
    - 搜索联系人并发送消息
    - 获取联系人（优先读取缓存）

    注意：不同企业微信版本控件名略有差异，必要时可按实际 UI 调整匹配文本。
    """

    def __init__(self, window_title_regex: str = ".*企业微信.*") -> None:
        self.window_title_regex = window_title_regex
        self._app = None
        self._main_win = None
        self._seen_message_keys: set[str] = set()
        self._contact_cache_file = Path("wecom_contacts_cache.txt")

    def connect(self) -> None:
        if platform.system() != "Windows":
            raise RuntimeError("wecom-pc 适配器仅支持 Windows 系统")
        if Application is None:
            raise RuntimeError("缺少 pywinauto，请先 pip install -r requirements.txt")

        self._app = Application(backend="uia").connect(title_re=self.window_title_regex, timeout=10)
        self._main_win = self._app.window(title_re=self.window_title_regex)
        self._main_win.set_focus()

    def poll_messages(self) -> Sequence[MessageEvent]:
        if not self._main_win:
            return []
        events: list[MessageEvent] = []

        candidate_texts = self._read_descendants_text(max_items=120)
        for text in candidate_texts:
            if ":" not in text or len(text) < 3:
                continue
            sender, content = text.split(":", 1)
            sender = sender.strip()
            content = content.strip()
            if not sender or not content:
                continue
            key = f"{sender}|{content}"
            if key in self._seen_message_keys:
                continue
            self._seen_message_keys.add(key)
            events.append(
                MessageEvent(
                    sender=sender,
                    content=content,
                    conversation_id=sender,
                    is_group=self._looks_like_group(sender),
                )
            )
        return events[-5:]

    def poll_friend_requests(self) -> Sequence[FriendRequestEvent]:
        if not self._main_win:
            return []
        texts = self._read_descendants_text(max_items=200)
        if not any("新的" in t and ("客户" in t or "朋友" in t) for t in texts):
            return []

        requests: list[FriendRequestEvent] = []
        for t in texts:
            if "验证" in t and len(t) > 4:
                from_user = f"request_{abs(hash(t)) % 10000}"
                requests.append(FriendRequestEvent(request_id=from_user, from_user=from_user, greeting=t))
        return requests[:3]

    def approve_friend_request(self, request: FriendRequestEvent) -> bool:
        if not self._main_win:
            return False
        for btn in ["通过", "接受", "同意"]:
            try:
                control = self._main_win.child_window(title=btn, control_type="Button")
                if control.exists(timeout=0.5):
                    control.click_input()
                    time.sleep(0.3)
                    return True
            except Exception:
                continue
        _ = request
        return False

    def send_message(self, target_id: str, text: str) -> bool:
        if not self._main_win or send_keys is None:
            return False
        try:
            self._main_win.set_focus()
            send_keys("^f")
            time.sleep(0.2)
            send_keys("^a{BACKSPACE}")
            send_keys(target_id.replace(" ", "{SPACE}"), with_spaces=True)
            time.sleep(0.4)
            send_keys("{ENTER}")
            time.sleep(0.3)
            send_keys(text.replace("\n", "{ENTER}"), with_spaces=True)
            send_keys("{ENTER}")
            return True
        except Exception:
            return False

    def list_contacts(self) -> Sequence[Contact]:
        contacts = self._read_contact_cache()
        if contacts:
            return contacts
        if not self._main_win:
            return []

        texts = self._read_descendants_text(max_items=300)
        parsed: list[Contact] = []
        for t in texts:
            if not t or len(t) < 2 or len(t) > 24:
                continue
            if re.search(r"[\d@:/\\]", t):
                continue
            is_group = "群" in t or "项目" in t
            parsed.append(Contact(contact_id=t, name=t, is_group=is_group))

        unique: dict[str, Contact] = {c.contact_id: c for c in parsed}
        result = list(unique.values())[:200]
        if result:
            self._save_contact_cache(result)
        return result

    def export_control_snapshot(self, output_path: str = "wecom_controls_snapshot.txt") -> str:
        """导出当前企业微信窗口控件树，便于升级后快速定位控件。"""
        if not self._main_win:
            self.connect()

        rows: list[str] = []
        rows.append(f"window_regex={self.window_title_regex}")
        rows.append(f"snapshot_time={time.strftime('%Y-%m-%d %H:%M:%S')}")
        rows.append("-" * 80)

        descendants = self._main_win.descendants()[:1200]
        for idx, control in enumerate(descendants, start=1):
            name = ""
            control_type = ""
            class_name = ""
            automation_id = ""
            rectangle = ""
            try:
                info = getattr(control, "element_info", None)
                if info:
                    name = (info.name or "").strip()
                    control_type = (info.control_type or "").strip()
                    class_name = (info.class_name or "").strip()
                    automation_id = (info.automation_id or "").strip()
                    rectangle = str(getattr(info, "rectangle", ""))
            except Exception:
                pass

            if not any([name, control_type, class_name, automation_id]):
                continue
            rows.append(
                f"[{idx:04d}] name={name!r} | type={control_type!r} | class={class_name!r} | auto_id={automation_id!r} | rect={rectangle}"
            )

        path = Path(output_path)
        path.write_text("\n".join(rows), encoding="utf-8")
        return str(path.resolve())

    def _read_descendants_text(self, max_items: int) -> list[str]:
        texts: list[str] = []
        try:
            descendants = self._main_win.descendants()[:max_items]
            for d in descendants:
                name = ""
                try:
                    element_info = getattr(d, "element_info", None)
                    if element_info:
                        name = (element_info.name or "").strip()
                except Exception:
                    name = ""
                if name:
                    texts.append(name)
        except Exception:
            return []
        return texts

    @staticmethod
    def _looks_like_group(name: str) -> bool:
        return any(mark in name for mark in ["群", "项目", "通知", "公告"])

    def _read_contact_cache(self) -> list[Contact]:
        if not self._contact_cache_file.exists():
            return []
        rows = self._contact_cache_file.read_text(encoding="utf-8").splitlines()
        contacts: list[Contact] = []
        for row in rows:
            parts = row.split("\t")
            if len(parts) != 3:
                continue
            contacts.append(Contact(contact_id=parts[0], name=parts[1], is_group=(parts[2] == "1")))
        return contacts

    def _save_contact_cache(self, contacts: Sequence[Contact]) -> None:
        rows = [f"{c.contact_id}\t{c.name}\t{1 if c.is_group else 0}" for c in contacts]
        self._contact_cache_file.write_text("\n".join(rows), encoding="utf-8")
