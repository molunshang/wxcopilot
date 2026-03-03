# 微信 / 企业微信助手机器人（PC 实战版）

技术栈：**Python + Tkinter + pywinauto**。

本项目交付一个可直接运行的 GUI 程序，覆盖以下能力：

1. 监控新消息并自动回复
2. 监控好友请求并自动通过后发送欢迎语
3. 获取联系人及群列表
4. 多选联系人/群并批量发送消息

> ⚠️ 建议优先用于企业内部合规场景。请遵守微信/企业微信平台规则与公司安全规范。

## 已实现能力

- GUI 主界面：启动/停止、实时日志、联系人列表、群发区。
- 自动回复：支持群聊和单聊模板。
- 好友自动通过：支持关键词过滤（白名单式）。
- 风控策略：发送与通过动作加入随机延迟，减少机械行为特征。
- 企业微信接入：`WindowsWeComAdapter` 提供可实战 UI 自动化实现。
- 配置持久化：运行参数保存到 `runtime_config.json`。
- 可打包 EXE：附带 PyInstaller 配置与脚本。

## 目录结构

- `src/main.py`：程序入口
- `src/wx_assistant/config.py`：配置加载/保存
- `src/wx_assistant/core.py`：调度逻辑与风控策略
- `src/wx_assistant/gui.py`：图形界面
- `src/wx_assistant/adapters/base.py`：平台适配器接口
- `src/wx_assistant/adapters/mock_adapter.py`：本地联调适配器
- `src/wx_assistant/adapters/windows_wecom_adapter.py`：企业微信 Windows 适配器
- `packaging/wx_assistant.spec`：PyInstaller 打包配置
- `scripts/build_exe.bat`：Windows 一键打包脚本

## 本地运行（开发）

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python src/main.py --adapter mock
```

真实接入企业微信：

```bash
python src/main.py --adapter wecom-pc
```

## 运行前准备（企业微信）

1. 在 Windows 上安装并登录企业微信桌面端。
2. 将企业微信窗口保持前台（首次运行便于控件定位）。
3. 若控件命名与默认版本不一致，请在 `windows_wecom_adapter.py` 中按 UI 文本微调匹配关键字。



## 联系人/群获取方案（避免控件抓取不全）

`WindowsWeComAdapter.list_contacts()` 已改为优先读取**本地数据库**：

1. 扫描企业微信常见数据目录下的 SQLite 数据库（可通过环境变量 `WXCOPILOT_WECOM_DB_ROOT` 指定目录）。
2. 自动识别疑似联系人/群表并提取联系人和群。
3. 再回退到本地缓存与控件文本兜底。

若数据库加密：

- 程序支持**可插拔解密**（SQLCipher），但仅支持你**显式提供密钥**。
- 通过环境变量传入：`WXCOPILOT_WECOM_DB_KEY`。
- 不包含、也不会实现自动提取系统密钥功能（合规与安全原因）。

这样在企业微信升级、UI 控件变化时，联系人/群列表通常仍能保持完整。

可导出数据库扫描报告帮助定位表结构及是否疑似加密：

```bash
PYTHONPATH=src python scripts/inspect_wecom_contact_db.py --out wecom_contact_db_scan_report.txt
```

GUI 也提供“导出DB扫描报告”按钮。

## 微信升级后控件变更快速定位工具

已提供两种方式快速定位新控件：

1. GUI 中点击 **“导出控件快照”** 按钮，会导出 `wecom_controls_snapshot.txt`。
2. 命令行执行：

```bash
PYTHONPATH=src python scripts/inspect_wecom_controls.py --out wecom_controls_snapshot.txt
```

快照中包含每个控件的 `name / control_type / class_name / automation_id / rect`，可用于快速更新匹配规则。

## EXE 打包（Windows）

### 方法一：双击脚本

运行：`scripts/build_exe.bat`

### 方法二：PowerShell

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_exe.ps1
```

打包成功后产物路径：`dist/WxCopilot.exe`

## 风控建议

- 开启关键词过滤，只自动通过业务相关好友请求。
- 不要将最小延迟设置过低。
- 建议配置每日发送上限（可在 `core.py` 扩展）。
