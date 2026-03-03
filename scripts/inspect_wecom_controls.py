from __future__ import annotations

import argparse

from wx_assistant.adapters.windows_wecom_adapter import WindowsWeComAdapter


def main() -> None:
    parser = argparse.ArgumentParser(description="导出企业微信控件快照，用于升级后定位新控件")
    parser.add_argument("--window-regex", default=".*企业微信.*", help="企业微信窗口正则")
    parser.add_argument("--out", default="wecom_controls_snapshot.txt", help="输出文件")
    args = parser.parse_args()

    adapter = WindowsWeComAdapter(window_title_regex=args.window_regex)
    output = adapter.export_control_snapshot(output_path=args.out)
    print(f"控件快照已导出: {output}")


if __name__ == "__main__":
    main()
