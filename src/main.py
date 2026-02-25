from __future__ import annotations

import argparse
import tkinter as tk
from queue import Queue

from wx_assistant.adapters.mock_adapter import MockAdapter
from wx_assistant.adapters.windows_wecom_adapter import WindowsWeComAdapter
from wx_assistant.config import load_config
from wx_assistant.core import AssistantBot
from wx_assistant.gui import AppUI


def build_adapter(name: str):
    if name == "mock":
        return MockAdapter()
    if name == "wecom-pc":
        return WindowsWeComAdapter()
    raise ValueError(f"未知适配器: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="微信/企业微信助手机器人")
    parser.add_argument("--adapter", default=None, choices=["mock", "wecom-pc"])
    args = parser.parse_args()

    config = load_config()
    adapter_name = args.adapter or config.adapter

    adapter = build_adapter(adapter_name)
    config.adapter = adapter_name
    bot = AssistantBot(adapter=adapter, event_queue=Queue(), config=config)

    root = tk.Tk()
    AppUI(root, bot, config)
    root.mainloop()


if __name__ == "__main__":
    main()
