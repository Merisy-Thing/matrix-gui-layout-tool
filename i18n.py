import json
import locale
import os
from pathlib import Path
from typing import Any, Callable, Dict, Optional

_lang_data: Dict[str, str] = {}
_current_lang: str = ""
_on_language_change_callbacks: list[Callable[[], None]] = []

CONFIG_DIR = Path.home() / ".rectangle_layout"
CONFIG_FILE = CONFIG_DIR / "config.json"

SUPPORTED_LANGUAGES = {
    "zh_CN": "简体中文",
    "en_US": "English",
}

def get_system_language() -> str:
    try:
        lang = locale.getdefaultlocale()[0]
        if lang:
            if lang.startswith("zh"):
                return "zh_CN"
            elif lang.startswith("en"):
                return "en_US"
    except Exception:
        pass
    return "en_US"

def get_saved_language() -> Optional[str]:
    try:
        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                config = json.load(f)
                return config.get("language")
    except Exception:
        pass
    return None

def save_language(lang: str) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        config = {}
        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                config = json.load(f)
        config["language"] = lang
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def get_language_dir() -> Path:
    return Path(__file__).parent / "locales"

def load_language(lang: str) -> bool:
    global _lang_data, _current_lang
    
    if lang not in SUPPORTED_LANGUAGES:
        lang = "en_US"
    
    lang_file = get_language_dir() / f"{lang}.json"
    
    if not lang_file.exists():
        if lang == "zh_CN":
            lang = "en_US"
            lang_file = get_language_dir() / f"{lang}.json"
    
    if not lang_file.exists():
        _lang_data = {}
        _current_lang = lang
        return False
    
    try:
        with open(lang_file, "r", encoding="utf-8") as f:
            _lang_data = json.load(f)
        _current_lang = lang
        return True
    except Exception:
        _lang_data = {}
        _current_lang = lang
        return False

def _(key: str, default: Optional[str] = None) -> str:
    if not _lang_data:
        return default if default is not None else key
    return _lang_data.get(key, default if default is not None else key)

def tr(key: str, *args, **kwargs) -> str:
    text = _(key)
    if args or kwargs:
        try:
            return text.format(*args, **kwargs)
        except Exception:
            return text
    return text

def get_current_language() -> str:
    return _current_lang

def get_language_name(lang: str) -> str:
    return SUPPORTED_LANGUAGES.get(lang, lang)

def set_language(lang: str) -> bool:
    if lang not in SUPPORTED_LANGUAGES:
        return False
    
    if load_language(lang):
        save_language(lang)
        for callback in _on_language_change_callbacks:
            try:
                callback()
            except Exception:
                pass
        return True
    return False

def on_language_change(callback: Callable[[], None]) -> None:
    _on_language_change_callbacks.append(callback)

def remove_language_change_callback(callback: Callable[[], None]) -> None:
    if callback in _on_language_change_callbacks:
        _on_language_change_callbacks.remove(callback)

def init_language() -> str:
    saved_lang = get_saved_language()
    if saved_lang and saved_lang in SUPPORTED_LANGUAGES:
        lang = saved_lang
    else:
        lang = get_system_language()
    
    load_language(lang)
    return lang
