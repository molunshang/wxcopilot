from __future__ import annotations

import tkinter as tk
from queue import Empty, Queue
from tkinter import messagebox, ttk

from .config import RuntimeConfig, save_config
from .core import AssistantBot


class AppUI:
    def __init__(self, root: tk.Tk, bot: AssistantBot, config: RuntimeConfig) -> None:
        self.root = root
        self.bot = bot
        self.config = config
        self.events: Queue[str] = bot.event_queue
        self.contacts_by_id: dict[str, str] = {}

        self.root.title("微信/企业微信助手机器人（PC）")
        self.root.geometry("1080x700")
        self._build_ui()
        self._poll_event_queue()

    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=12)
        top.pack(fill=tk.X)

        self.auto_reply_var = tk.BooleanVar(value=self.config.auto_reply_enabled)
        self.auto_accept_var = tk.BooleanVar(value=self.config.auto_accept_friend_enabled)

        ttk.Checkbutton(top, text="自动回复", variable=self.auto_reply_var, command=self._sync_config).pack(side=tk.LEFT)
        ttk.Checkbutton(top, text="自动通过好友", variable=self.auto_accept_var, command=self._sync_config).pack(side=tk.LEFT, padx=12)

        ttk.Label(top, text="欢迎语:").pack(side=tk.LEFT)
        self.welcome_entry = ttk.Entry(top, width=30)
        self.welcome_entry.insert(0, self.config.welcome_text)
        self.welcome_entry.pack(side=tk.LEFT, padx=6)

        ttk.Label(top, text="好友关键词(逗号分隔):").pack(side=tk.LEFT, padx=(8, 0))
        self.req_keywords_entry = ttk.Entry(top, width=26)
        self.req_keywords_entry.insert(0, self.config.friend_request_keywords)
        self.req_keywords_entry.pack(side=tk.LEFT, padx=6)

        ttk.Button(top, text="保存配置", command=self._save_config).pack(side=tk.RIGHT)
        ttk.Button(top, text="启动", command=self._start_bot).pack(side=tk.RIGHT, padx=6)
        ttk.Button(top, text="停止", command=self.bot.stop).pack(side=tk.RIGHT, padx=6)

        body = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        left = ttk.Frame(body)
        right = ttk.Frame(body)
        body.add(left, weight=2)
        body.add(right, weight=3)

        ttk.Label(left, text="联系人/群列表（支持多选）").pack(anchor=tk.W)
        self.contact_list = tk.Listbox(left, selectmode=tk.MULTIPLE, height=22)
        self.contact_list.pack(fill=tk.BOTH, expand=True, pady=6)

        control = ttk.Frame(left)
        control.pack(fill=tk.X)
        ttk.Button(control, text="刷新列表", command=self._reload_contacts).pack(side=tk.LEFT)
        ttk.Button(control, text="导出控件快照", command=self._export_control_snapshot).pack(side=tk.LEFT, padx=6)
        ttk.Button(control, text="导出DB扫描报告", command=self._export_db_scan_report).pack(side=tk.LEFT, padx=6)

        ttk.Label(left, text="群发消息内容").pack(anchor=tk.W, pady=(8, 0))
        self.bulk_msg_text = tk.Text(left, height=6)
        self.bulk_msg_text.pack(fill=tk.X)
        ttk.Button(left, text="发送给已选联系人/群", command=self._send_bulk).pack(anchor=tk.E, pady=6)

        ttk.Label(right, text="运行日志").pack(anchor=tk.W)
        self.log_text = tk.Text(right)
        self.log_text.pack(fill=tk.BOTH, expand=True, pady=6)

    def _sync_config(self) -> None:
        self.bot.config.auto_reply_enabled = self.auto_reply_var.get()
        self.bot.config.auto_accept_friend_enabled = self.auto_accept_var.get()
        self.bot.config.welcome_text = self.welcome_entry.get().strip() or self.bot.config.welcome_text
        self.bot.config.friend_request_keywords = self.req_keywords_entry.get().strip()

    def _save_config(self) -> None:
        self._sync_config()
        save_config(self.bot.config)
        self._append_log("配置已保存到 runtime_config.json")

    def _start_bot(self) -> None:
        self._sync_config()
        try:
            self.bot.start()
            self._reload_contacts()
        except Exception as exc:
            messagebox.showerror("启动失败", str(exc))

    def _reload_contacts(self) -> None:
        self.contacts_by_id.clear()
        self.contact_list.delete(0, tk.END)
        contacts = self.bot.list_contacts()
        for c in contacts:
            prefix = "[群]" if c.is_group else "[人]"
            text = f"{prefix} {c.name} ({c.contact_id})"
            self.contacts_by_id[text] = c.contact_id
            self.contact_list.insert(tk.END, text)
        self._append_log(f"已加载联系人/群：{len(contacts)}")


    def _export_control_snapshot(self) -> None:
        exporter = getattr(self.bot.adapter, "export_control_snapshot", None)
        if exporter is None:
            messagebox.showwarning("提示", "当前适配器不支持控件快照导出")
            return
        try:
            output = exporter()
            self._append_log(f"控件快照已导出: {output}")
            messagebox.showinfo("完成", f"控件快照已导出:\n{output}")
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc))

    def _export_db_scan_report(self) -> None:
        exporter = getattr(self.bot.adapter, "export_contact_db_scan_report", None)
        if exporter is None:
            messagebox.showwarning("提示", "当前适配器不支持DB扫描报告导出")
            return
        try:
            output = exporter()
            self._append_log(f"DB扫描报告已导出: {output}")
            messagebox.showinfo("完成", f"DB扫描报告已导出:\n{output}")
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc))

    def _send_bulk(self) -> None:
        msg = self.bulk_msg_text.get("1.0", tk.END).strip()
        if not msg:
            messagebox.showwarning("提示", "请输入要发送的内容")
            return
        selected_indices = self.contact_list.curselection()
        if not selected_indices:
            messagebox.showwarning("提示", "请至少选择一个联系人或群")
            return

        selected_ids = []
        for idx in selected_indices:
            key = self.contact_list.get(idx)
            selected_ids.append(self.contacts_by_id[key])

        result = self.bot.batch_send(selected_ids, msg)
        ok_count = sum(1 for x in result.values() if x)
        messagebox.showinfo("完成", f"发送完成：成功 {ok_count}/{len(result)}")

    def _append_log(self, text: str) -> None:
        self.log_text.insert(tk.END, f"{text}\n")
        self.log_text.see(tk.END)

    def _poll_event_queue(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                self._append_log(event)
        except Empty:
            pass
        finally:
            self.root.after(300, self._poll_event_queue)
