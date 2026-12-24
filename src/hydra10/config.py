from pathlib import Path
import os

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hydra10"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "hydra10"
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "hydra10"
CONFIG_PATH = CONFIG_DIR / "config.toml"
SOCKET_PATH = RUNTIME_DIR / "daemon.sock"
