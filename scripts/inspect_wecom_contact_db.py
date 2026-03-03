from __future__ import annotations

import argparse

from wx_assistant.adapters.windows_wecom_adapter import WindowsWeComAdapter


def main() -> None:
    parser = argparse.ArgumentParser(description="扫描企业微信本地数据库并导出联系人诊断报告")
    parser.add_argument("--window-regex", default=".*企业微信.*", help="企业微信窗口正则")
    parser.add_argument("--out", default="wecom_contact_db_scan_report.txt", help="输出文件")
    args = parser.parse_args()

    adapter = WindowsWeComAdapter(window_title_regex=args.window_regex)
    output = adapter.export_contact_db_scan_report(output_path=args.out)
    print(f"数据库扫描报告已导出: {output}")


if __name__ == "__main__":
    main()
