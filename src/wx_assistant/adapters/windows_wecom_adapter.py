from __future__ import annotations

import os
import platform
import re
import sqlite3
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable, Sequence

from .base import ChatPlatformAdapter, Contact, FriendRequestEvent, MessageEvent

try:
    from pywinauto import Application
    from pywinauto.keyboard import send_keys
except Exception:  # pywinauto is optional outside Windows
    Application = None
    send_keys = None

try:
    from pysqlcipher3 import dbapi2 as sqlcipher  # optional
except Exception:
    sqlcipher = None


DbKeyProvider = Callable[[], str | None]


class WindowsWeComAdapter(ChatPlatformAdapter):
    """企业微信 Windows 可实战适配器（pywinauto + 可插拔DB解密）。

    联系人获取策略（按优先级）：
    1) 读取本地数据库（支持显式提供密钥）
    2) 读取本地缓存
    3) UI 控件文本兜底
    """

    def __init__(self, window_title_regex: str = ".*企业微信.*") -> None:
        self.window_title_regex = window_title_regex
        self._app = None
        self._main_win = None
        self._seen_message_keys: set[str] = set()
        self._contact_cache_file = Path("wecom_contacts_cache.txt")
        self._db_key_provider: DbKeyProvider = self._default_key_provider

    def set_db_key_provider(self, provider: DbKeyProvider) -> None:
        self._db_key_provider = provider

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
        db_contacts = self._read_contacts_from_local_db()
        if db_contacts:
            self._save_contact_cache(db_contacts)
            return db_contacts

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
            parsed.append(Contact(contact_id=t, name=t, is_group=self._looks_like_group(t)))

        unique: dict[str, Contact] = {c.contact_id: c for c in parsed}
        result = list(unique.values())[:200]
        if result:
            self._save_contact_cache(result)
        return result

    def export_control_snapshot(self, output_path: str = "wecom_controls_snapshot.txt") -> str:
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

    def export_contact_db_scan_report(self, output_path: str = "wecom_contact_db_scan_report.txt") -> str:
        rows: list[str] = []
        rows.append(f"scan_time={time.strftime('%Y-%m-%d %H:%M:%S')}")
        rows.append("提示: 若报告显示 encrypted_like=True，请通过环境变量 WXCOPILOT_WECOM_DB_KEY 显式提供密钥。")
        rows.append("-" * 80)
        for db_file in self._candidate_db_files():
            rows.append(f"DB: {db_file}")
            try:
                encrypted_like = self._is_likely_encrypted_sqlite(db_file)
                rows.append(f"  encrypted_like={encrypted_like}")
                for table, columns in self._list_tables_and_columns(db_file):
                    rows.append(f"  table={table} columns={','.join(columns)}")
            except Exception as exc:
                rows.append(f"  error={exc}")
        path = Path(output_path)
        path.write_text("\n".join(rows), encoding="utf-8")
        return str(path.resolve())

    def _read_contacts_from_local_db(self) -> list[Contact]:
        contacts: dict[str, Contact] = {}
        for db_file in self._candidate_db_files():
            try:
                for table, columns in self._list_tables_and_columns(db_file):
                    table_l = table.lower()
                    cols_l = [c.lower() for c in columns]
                    looks_like_contact_table = (
                        any(k in table_l for k in ["contact", "buddy", "friend", "member", "user"])
                        or ("nickname" in cols_l and ("userid" in cols_l or "wxid" in cols_l or "username" in cols_l))
                    )
                    looks_like_group_table = any(k in table_l for k in ["chatroom", "group"])
                    if not (looks_like_contact_table or looks_like_group_table):
                        continue

                    id_col = self._pick_column(columns, ["userid", "wxid", "username", "id", "chatroomid", "groupid"])
                    name_col = self._pick_column(columns, ["remark", "nickname", "name", "displayname", "alias"])
                    if not id_col and not name_col:
                        continue

                    select_cols = [c for c in [id_col, name_col] if c]
                    query = f"SELECT {', '.join(select_cols)} FROM [{table}] LIMIT 3000"
                    rows = self._query_sqlite_rows(db_file, query)

                    for row in rows:
                        raw_id = ""
                        raw_name = ""
                        if id_col and name_col and len(row) >= 2:
                            raw_id = str(row[0] or "").strip()
                            raw_name = str(row[1] or "").strip()
                        elif id_col and len(row) >= 1:
                            raw_id = str(row[0] or "").strip()
                            raw_name = raw_id
                        elif name_col and len(row) >= 1:
                            raw_name = str(row[0] or "").strip()
                            raw_id = raw_name

                        clean_name = self._clean_contact_text(raw_name)
                        clean_id = self._clean_contact_text(raw_id)
                        if not clean_name:
                            continue
                        if len(clean_name) < 2 or len(clean_name) > 40:
                            continue
                        if self._is_noise_text(clean_name):
                            continue
                        contact_id = clean_id or clean_name
                        is_group = looks_like_group_table or self._looks_like_group(clean_name)
                        contacts[contact_id] = Contact(contact_id=contact_id, name=clean_name, is_group=is_group)
            except Exception:
                continue

        result = list(contacts.values())
        result.sort(key=lambda x: (x.is_group, x.name))
        return result[:2000]

    def _candidate_db_files(self) -> list[Path]:
        roots: list[Path] = []
        user_home = Path.home()
        roots.append(user_home / "Documents" / "WXWork")
        roots.append(user_home / "AppData" / "Roaming" / "Tencent" / "WXWork")
        roots.append(user_home / "AppData" / "Local" / "Tencent" / "WeCom")

        env_override = os.getenv("WXCOPILOT_WECOM_DB_ROOT")
        if env_override:
            roots.append(Path(env_override))

        db_files: list[Path] = []
        for root in roots:
            if not root.exists():
                continue
            for pattern in ["*.db", "*.sqlite", "*.sqlite3"]:
                db_files.extend(root.rglob(pattern))

        filtered: list[Path] = []
        for p in db_files:
            text = str(p).lower()
            if any(k in text for k in ["contact", "msg", "im", "profile", "chat", "wework", "wxwork"]):
                filtered.append(p)
        unique = sorted({x.resolve() for x in filtered if x.is_file()})
        return unique[:200]

    def _list_tables_and_columns(self, db_path: Path) -> list[tuple[str, list[str]]]:
        with self._open_db_connection(db_path) as conn:
            tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            result: list[tuple[str, list[str]]] = []
            for (name,) in tables:
                if not name:
                    continue
                try:
                    col_rows = conn.execute(f"PRAGMA table_info([{name}])").fetchall()
                    columns = [str(x[1]) for x in col_rows if len(x) > 1]
                    result.append((str(name), columns))
                except Exception:
                    continue
            return result

    def _query_sqlite_rows(self, db_path: Path, query: str) -> list[tuple]:
        with self._open_db_connection(db_path) as conn:
            return conn.execute(query).fetchmany(3000)

    def _open_db_connection(self, db_path: Path):
        key = self._db_key_provider() if self._db_key_provider else None
        if key and sqlcipher is not None:
            return self._open_sqlcipher_copy(db_path, key)
        return self._open_sqlite_copy(db_path)

    def _open_sqlite_copy(self, db_path: Path):
        with NamedTemporaryFile(prefix="wxcopilot_", suffix=".db", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            tmp_path.write_bytes(db_path.read_bytes())
            conn = sqlite3.connect(str(tmp_path))
            return _SQLiteConnContext(conn, tmp_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def _open_sqlcipher_copy(self, db_path: Path, key: str):
        with NamedTemporaryFile(prefix="wxcopilot_cipher_", suffix=".db", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            tmp_path.write_bytes(db_path.read_bytes())
            conn = sqlcipher.connect(str(tmp_path))
            escaped = key.replace("'", "''")
            conn.execute(f"PRAGMA key='{escaped}'")
            conn.execute("SELECT count(*) FROM sqlite_master")
            return _SQLiteConnContext(conn, tmp_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _default_key_provider() -> str | None:
        key = os.getenv("WXCOPILOT_WECOM_DB_KEY", "").strip()
        return key or None

    def _is_likely_encrypted_sqlite(self, db_path: Path) -> bool:
        try:
            with self._open_sqlite_copy(db_path) as conn:
                conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
                return False
        except sqlite3.DatabaseError:
            return True
        except Exception:
            return False

    @staticmethod
    def _pick_column(columns: list[str], preferred: list[str]) -> str | None:
        mapping = {c.lower(): c for c in columns}
        for name in preferred:
            if name in mapping:
                return mapping[name]
        return None

    @staticmethod
    def _clean_contact_text(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def _is_noise_text(text: str) -> bool:
        if re.search(r"https?://|[{}<>]", text):
            return True
        if text in {"消息", "通讯录", "工作台", "我", "搜索"}:
            return True
        return False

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
        return any(mark in name for mark in ["群", "项目", "通知", "公告", "chatroom"])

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


class _SQLiteConnContext:
    def __init__(self, conn, db_copy: Path) -> None:
        self.conn = conn
        self.db_copy = db_copy

    def __enter__(self):
        return self.conn

    def __exit__(self, exc_type, exc, tb) -> None:
        self.conn.close()
        self.db_copy.unlink(missing_ok=True)
