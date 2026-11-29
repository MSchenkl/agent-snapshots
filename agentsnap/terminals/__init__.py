"""Terminal adapters. Each module offers NAME, LABEL, list_windows(), restore_script()."""
from . import apple_terminal, iterm2

ALL = (apple_terminal, iterm2)
BY_NAME = {t.NAME: t for t in ALL}
