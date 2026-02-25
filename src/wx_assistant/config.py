from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class RuntimeConfig:
    adapter: str = "wecom-pc"
    auto_reply_enabled: bool = True
    auto_reply_template: str = "收到，我稍后回复你。"
    auto_accept_friend_enabled: bool = True
    welcome_text: str = "你好，已通过好友验证。"
    min_delay_sec: float = 0.8
    max_delay_sec: float = 2.0
    poll_interval_sec: float = 1.0
    friend_request_keywords: str = "合作,客户,同事"


DEFAULT_CONFIG_PATH = Path("runtime_config.json")


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> RuntimeConfig:
    if not path.exists():
        return RuntimeConfig()
    raw = json.loads(path.read_text(encoding="utf-8"))
    default = asdict(RuntimeConfig())
    default.update(raw)
    return RuntimeConfig(**default)


def save_config(config: RuntimeConfig, path: Path = DEFAULT_CONFIG_PATH) -> None:
    path.write_text(
        json.dumps(asdict(config), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
