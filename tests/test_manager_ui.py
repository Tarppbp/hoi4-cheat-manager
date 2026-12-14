"""Windows UI regression checks using a temporary profile and no game connection."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch


def children(widget):
    for child in widget.winfo_children():
        yield child
        yield from children(child)


@unittest.skipUnless(sys.platform == "win32", "Windows desktop manager")
class ManagerInteractionTests(unittest.TestCase):
    def setUp(self):
        from cheat_manager.app import App
        from cheat_manager.win32 import STEAM_27269202

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        for module in ("cheat_manager.app", "cheat_manager.faction_ui"):
            self.enterContext(patch(module + ".DATA", Path(temporary.name)))
        self.enterContext(patch.object(App, "audit"))
        self.enterContext(patch("cheat_manager.app.HotkeyListener"))
        self.enterContext(patch("cheat_manager.app.find_game", return_value=None))
        self.root = root = tk.Tk()
        root.withdraw()
        root.attributes("-alpha", 0)
        self.addCleanup(root.destroy)
        self.addCleanup(self.cancel_timers)
        self.errors = []
        root.report_callback_exception = lambda *exc: self.errors.append(exc)
        self.app = app = App(root, background=True)
        app.listener.healthy = True
        app.queue_cheat = Mock()
        app.handoff_to_game = Mock()
        app.ui_game = Mock(pid=101, hwnd=123)
        app.inventory = {"executable_sha256": STEAM_27269202}
        root.geometry("1280x720+4200+3000")
        root.deiconify()
        root.update()

    def cancel_timers(self):
        for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(timer)

    def tearDown(self):
        self.app.handoff_to_game.assert_not_called()
        self.assertEqual(self.errors, [])

    def test_checkbox_and_row_selection_are_distinct_and_undoable(self):
        app = self.app
        first = app.config.entries.copy()
        self.assertEqual(len(first), 19)
        for column, expected in (("#1", True), ("#0", False)):
            x, y, w, h = app.tree.bbox("0", column)
            for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                app.tree.event_generate(event, x=x+w//2, y=y+h//2)
            self.root.update()
            self.assertEqual(app.config.entries[0].checked, expected)
            self.assertEqual(app.index(), 0)
        app.undo_checks()
        self.assertEqual(app.config.entries, first)
        app.search.set("瞬移")
        app.set_matches(False)
        self.assertEqual(sum(item.checked for item in app.config.entries), 18)
        app.undo_checks()
        self.assertEqual(app.config.entries, first)
        app.toggle_checked(5)
        app.apply_profile(app.config.copy_profile("Other"))
        self.assertIsNone(app.previous_checks)
        app.undo_checks()
        self.assertFalse(app.config.entries[5].checked)
        app.queue_cheat.assert_not_called()

    def test_visible_preview_requires_a_second_confirmation(self):
        app = self.app
        dialog = app.dialog

        def isolated(title):
            window, form = dialog(title)
            window.attributes("-alpha", 0)
            window.geometry("+4200+3100")
            return window, form

        def visible_commands():
            self.root.update()
            window = self.root.grab_current()
            table = next(c for c in children(window) if isinstance(c, ttk.Treeview))
            return [table.set(i, "command") for i in table.get_children()]

        def press(label):
            target = self.root.grab_current()
            button = next(c for c in children(target)
                          if isinstance(c, ttk.Button) and c.cget("text") == app.tr(label))
            button.invoke()

        original = app.config.entries.copy()
        app.dialog = isolated
        app.search.set("ＴＰ")
        app.run_selected.invoke()
        self.assertEqual(len(visible_commands()), 19)
        press("仅预览可见勾选项")
        self.assertEqual(visible_commands(), ["tp"])
        app.queue_cheat.assert_not_called()
        press("返回全部预览")
        self.assertEqual(len(visible_commands()), 19)
        press("仅预览可见勾选项")
        self.assertEqual(visible_commands(), ["tp"])
        app.queue_cheat.assert_not_called()
        press("执行并返回游戏")
        app.queue_cheat.assert_called_once()
        self.assertEqual([row.command for row in app.queue_cheat.call_args.args[2].entries], ["tp"])
        self.assertEqual(app.config.entries, original)

    def test_faction_selection_requires_an_explicit_target(self):
        from cheat_manager.appearance import COLORS
        from cheat_manager.factions import Country, Faction, Snapshot
        from cheat_manager.faction_ui import FactionPanel
        app = self.app
        panel = FactionPanel(app, COLORS[app.config.dark])
        panel.window.withdraw()
        panel.snapshot = Snapshot(
            {"AAA": Country("AAA", "甲", False, True, "neutrality"),
             "BBB": Country("BBB", "乙", False, False, "neutrality")},
            {"AAA": Faction("AAA", "测试组", ("AAA", "BBB"))})
        panel.render()
        self.assertEqual(panel.selected_faction(), "")
        menu, index = panel.menu_actions["dissolve"]
        self.assertEqual(menu.entrycget(index, "state"), "disabled")
        panel.tree.selection_set("BBB")
        panel.describe()
        self.assertFalse(panel.btn["rename"].instate(["disabled"]))
        panel.picker.set(next(iter(panel.group_labels)))
        panel.describe()
        self.assertEqual(menu.entrycget(index, "state"), "normal")
        panel.search.set("甲")
        self.assertEqual(panel.selected_country(), "")
        self.assertTrue(panel.btn["rename"].instate(["disabled"]))
        panel.snapshot = Snapshot({}, {})
        panel.render()
        self.assertEqual(panel.selected_faction(), "")
        self.assertEqual(menu.entrycget(index, "state"), "disabled")

    def test_fuel_feedback_and_restyle_do_not_duplicate_input_bindings(self):
        app = self.app
        before = len(app.fuel_amount.trace_info())
        for language, scale in (("en", 150), ("zh-CN", 100), ("en", 125)):
            self.assertTrue(app.restyle(language=language, ui_scale=scale))
            self.root.update()
            self.assertEqual(len(app.fuel_amount.trace_info()), before)
            if app.profiles.winfo_manager() == "place":
                left = app.profiles.winfo_rootx() - app.pages.winfo_rootx()
                self.assertFalse(app.pages.identify(left-1, 10))
            for value in ("", "-1", "1.5", "0", "1000000000"):
                app.fuel_amount.set(value)
                self.assertTrue(app.refuel_button.instate(["disabled"]))
                app.refuel_button.invoke()
            app.fuel_amount.set("12345")
            self.assertFalse(app.refuel_button.instate(["disabled"]))
            self.assertIn("12,345", app.fuel_note.cget("text"))
        app.queue_cheat.assert_not_called()

    def test_switch_layout_preserves_navigation_and_visible_profile(self):
        app = self.app
        app.search.set("tp")
        for size, expected in (("1650x980", True), ("960x660", False), ("1650x980", True)):
            self.root.geometry(size + "+4200+3000")
            self.root.update()
            self.assertEqual(app.wide, expected)
            self.assertEqual(bool(app.sidebar.winfo_ismapped()), expected)
            self.assertTrue(app.profile_box.winfo_ismapped())
            if expected:
                self.assertLess(self.root.winfo_children()[0].winfo_children().index(app.sidebar),
                                self.root.winfo_children()[0].winfo_children().index(app.profiles))
                app.sidebar.items[1].invoke()
            else:
                app.pages.select(1)
            self.root.update()
            self.assertTrue(app.refuel_button.winfo_ismapped())
            self.assertEqual(bool(app.run_selected.winfo_ismapped()), not expected)
            app.pages.select(0)
            self.root.update()
            self.assertTrue(app.run_selected.winfo_ismapped())
            self.assertEqual(app.selected, 5)
            self.assertEqual(app.search.get(), "tp")
        app.queue_cheat.assert_not_called()

    def test_filter_navigation_and_clear_text_do_not_change_checks(self):
        from cheat_manager.model import SWITCH
        app = self.app
        before = app.config.entries.copy()
        app.kind_links[SWITCH].invoke()
        app.search.set("ＴＰ")
        self.root.update()
        self.assertEqual(app.displayed_rows, (5,))
        app.search_box.clear.invoke()
        self.assertEqual(len(app.displayed_rows), 9)
        self.assertEqual(app.kind_filter.get(), SWITCH)
        app.show_overview()
        self.assertIsNone(app.index())
        app.kind_links[SWITCH].invoke()
        self.assertEqual(len(app.displayed_rows), 19)
        app.search.set("no match here")
        self.assertEqual(app.displayed_rows, ())
        app.empty_reset.invoke()
        self.assertEqual(len(app.displayed_rows), 19)
        self.assertEqual(app.config.entries, before)
        self.assertIsNone(app.previous_checks)
        app.queue_cheat.assert_not_called()

    def test_quick_fuel_choices_only_change_the_field(self):
        app = self.app
        saved = app.config.fuel_amount
        with patch.object(app, "queue_supplies") as send:
            for choice, amount in zip(app.amount_choices, (10000, 100000, 500000)):
                choice.invoke()
                self.assertEqual(app.fuel_amount.get(), str(amount))
                self.assertEqual(app.config.fuel_amount, saved)
                self.assertIn(f"{amount:,}", app.fuel_note.cget("text"))
            send.assert_not_called()
        app.queue_cheat.assert_not_called()

    def test_offline_preview_and_simulated_game_foreground(self):
        app = self.app
        game = app.ui_game
        app.ui_game = None
        app.refresh_connection_label()
        self.assertIn("预览", app.run_selected.cget("text"))
        self.assertIn("预览", app.run_one.cget("text"))
        app.listener.interrupt = 12
        with patch.object(app, "show_main") as show:
            game.active.return_value = False
            app.open_from_game(game, 12)
            show.assert_not_called()
            game.active.return_value = True
            app.open_from_game(game, 11)
            show.assert_not_called()
            app.open_from_game(game, 12)
            show.assert_called_once()
            self.assertIn("执行", app.run_selected.cget("text"))
            self.assertIn("执行", app.run_one.cget("text"))
        app.queue_cheat.assert_not_called()

    def test_theme_switch_uses_both_icon_sets_without_leaks(self):
        app = self.app
        before = app.appearance.window_icon
        app.theme()
        self.root.update()
        self.assertNotEqual(app.appearance.window_icon, before)
        count = len(self.root.tk.call("image", "names"))
        for i in range(3):
            app.theme()
            self.root.update()
        self.assertEqual(app.appearance.window_icon, before)
        self.assertEqual(len(app.appearance.window_images), 2)
        self.assertEqual(len(self.root.tk.call("image", "names")), count)
        app.queue_cheat.assert_not_called()
