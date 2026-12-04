from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cheat_manager.i18n import translate
from cheat_manager.model import defaults, filtered_entries, load_config, save_config


class LanguageTests(unittest.TestCase):
    def test_language_persists_without_changing_presets(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "presets.json"
            old = defaults()
            old.entries[0] = type(old.entries[0])("research all", old.entries[0].kind, False)
            old.language = "en"
            save_config(path, old)
            after = load_config(path)
        self.assertEqual(after.language, "en")
        self.assertEqual(after.entries, old.entries)
        self.assertEqual(after.hotkeys, old.hotkeys)

    def test_english_search_preserves_native_commands_and_chinese_keywords(self):
        items = defaults().entries
        self.assertEqual([item.command for _, item in filtered_entries(items, "mouse teleport", language="en")], ["tp"])
        self.assertEqual([item.command for _, item in filtered_entries(items, "瞬间移动", language="en")], ["tp"])

    def test_dynamic_badges_and_progress_are_translated(self):
        self.assertEqual(translate("正在处理 cp 9999", "en"), "Processing cp 9999")
        self.assertEqual(translate("已确认 8 · 已发送待核验 11", "en"), "Confirmed 8 · Sent, unverified 11")
        self.assertEqual(translate("2 个国家  ·  1 个阵营  ·  玩家 CHI  ·  可使用原生阵营操作", "en"),
                         "2 countries · 1 factions · Player CHI · Native faction actions available")
        self.assertEqual(translate("保留当前政体", "zh-CN"), "保留当前政体")
