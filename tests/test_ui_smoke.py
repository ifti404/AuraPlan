"""Headless Qt interface smoke tests.

These build the real shell, pages and dialogs with Qt's offscreen platform.
They do not check pixels; they check that every screen builds without an
exception, that the actions wired to buttons change the database, and that
undo, focus pause/resume, reminders, themes and the interface scale all run.
"""
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
for part in ("app/backend", "app/ui", "app/voices"):
    path = str(ROOT / part)
    if path not in sys.path:
        sys.path.insert(0, path)

import preferences  # noqa: E402

from PyQt6.QtWidgets import QApplication, QDialog  # noqa: E402

import theme  # noqa: E402
from settings_sheet import SettingsSheet  # noqa: E402
from shell import Shell  # noqa: E402
from task_form import TaskForm  # noqa: E402
from task_repository import TaskRepository  # noqa: E402
from widgets import PillButton, TaskTile  # noqa: E402


class _FakeSpeaker:
    """Records what would have been spoken."""

    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    def stop(self):
        pass

    def close(self):
        pass


def pump(milliseconds=80):
    app = QApplication.instance()
    end = time.time() + milliseconds / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


class ShellSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.preferences_path = preferences.path
        cls.addClassCleanup(setattr, preferences, "path", cls.preferences_path)
        preferences.path = lambda: Path(cls.temporary.name) / "ui.json"
        theme.set_mode("dark")
        theme.set_ui_scale(1.0)
        theme.set_choice("100%")
        theme.apply(cls.app)

    @classmethod
    def tearDownClass(cls):
        theme.set_choice("Auto")
        theme.set_ui_scale(1.0)

    def setUp(self):
        self.repo = TaskRepository(Path(self.temporary.name) / f"{self.id()}.sqlite3")
        for key in ("focus_session", "seeded"):
            preferences.set_value(key, None)

    # -- helpers -------------------------------------------------------
    def make_shell(self, speaker=None, on_theme=None, on_scale=None):
        shell = Shell(repository=self.repo,
                      profile={"name": "Test User", "id": "t"},
                      on_switch_profile=lambda: None,
                      on_toggle_theme=on_theme or (lambda: None),
                      on_interface_scale=on_scale,
                      voice=None, voice_error=None, speaker=speaker)
        shell.show()
        pump()
        self.addCleanup(self._teardown_shell, shell)
        return shell

    @staticmethod
    def _teardown_shell(shell):
        try:
            shell.shutdown()
            shell.deleteLater()
            pump(30)
        except RuntimeError:
            pass

    def add_task(self, title="Read chapter", *, hours=6, minutes=45, **extra):
        now = datetime.now().astimezone()
        return self.repo.create_task(
            title=title, deadline=(now + timedelta(hours=hours)).isoformat(),
            estimated_minutes=minutes, load_level="medium", **extra)

    # -- tests ---------------------------------------------------------
    def test_every_page_builds(self):
        self.add_task()
        shell = self.make_shell()
        for key in ("today", "week", "tasks", "review", "assistant"):
            with self.subTest(page=key):
                shell.navigate(key)
                pump()
                self.assertEqual(shell.current, key)
                self.assertIs(shell.stack.currentWidget(), shell.pages[key])
                page = shell.pages[key]
                if key == "assistant":
                    self.assertGreaterEqual(page.thread_layout.count(), 1)
                else:
                    self.assertGreater(page.layout.count(), 0)

    def test_nav_buttons_switch_pages(self):
        shell = self.make_shell()
        for key in ("week", "tasks", "review", "assistant", "today"):
            shell.nav_buttons[key][0].click()
            pump(20)
            self.assertEqual(shell.current, key)
            self.assertTrue(shell.nav_buttons[key][0].isChecked())

    def test_dashboard_new_task_button_is_connected_and_unique(self):
        shell = self.make_shell()
        page = shell.pages["today"]
        buttons = [button for button in page.findChildren(PillButton)
                   if button.text() == "New task"]
        self.assertEqual(len(buttons), 1)
        buttons[0].click()
        pump(30)
        forms = [widget for widget in self.app.topLevelWidgets()
                 if isinstance(widget, TaskForm) and widget.isVisible()]
        self.assertEqual(len(forms), 1)
        forms[0].close()

    def test_task_panels_build_grid_tiles(self):
        self.add_task()
        shell = self.make_shell()
        self.assertTrue(shell.pages["today"].findChildren(TaskTile))
        shell.navigate("tasks")
        self.assertTrue(shell.pages["tasks"].findChildren(TaskTile))

    def test_first_run_seeds_two_tasks(self):
        shell = self.make_shell()
        self.assertGreaterEqual(len(self.repo.list_tasks()), 2)
        self.assertIsNotNone(shell)

    def test_settings_sheet_opens_and_closes(self):
        shell = self.make_shell()
        sheet = shell.open_settings()
        pump()
        self.assertIsInstance(sheet, SettingsSheet)
        sheet.accept()
        pump(30)
        self.assertFalse(sheet.isVisible())

    def test_timer_and_stopwatch_sheets_keep_running_state_in_shell(self):
        shell = self.make_shell()
        timer_sheet = shell.open_timer()
        self.assertEqual(timer_sheet.stack.currentIndex(), 0)
        timer_sheet._choose_minutes(5)
        timer_sheet._toggle_timer()
        self.assertTrue(shell.countdown.running)
        timer_sheet.accept()
        self.assertTrue(shell.countdown.running)
        shell.countdown.reset()

        watch_sheet = shell.open_stopwatch()
        self.assertEqual(watch_sheet.stack.currentIndex(), 1)
        watch_sheet._toggle_stopwatch()
        self.assertTrue(shell.stopwatch.running)
        watch_sheet.accept()
        self.assertTrue(shell.stopwatch.running)
        shell.stopwatch.pause()

    def test_manual_backup_uses_the_active_profile_database(self):
        shell = self.make_shell()
        with patch("shell.run_backup", return_value=Path(self.temporary.name) / "backup.sqlite3") as backup:
            shell.backup_now()
        backup.assert_called_once_with(self.repo.db_path, force=True)
        self.assertIn(self.repo.db_path, shell.data_folder())

    def test_task_form_returns_a_repeat_rule(self):
        shell = self.make_shell()
        captured = {}
        form = TaskForm(shell, lambda values, task: captured.update(values))
        form.title_field.setText("Weekly lab")
        form._repeat_changed("Weekly")
        form.save()
        self.assertEqual(captured["title"], "Weekly lab")
        self.assertEqual(captured["repeat_rule"], "weekly")

    def test_task_form_without_repeat_sends_none(self):
        shell = self.make_shell()
        captured = {}
        form = TaskForm(shell, lambda values, task: captured.update(values))
        form.title_field.setText("One off")
        form.save()
        self.assertIsNone(captured["repeat_rule"])

    def test_task_calendar_arrows_are_visible_and_step_months(self):
        shell = self.make_shell()
        form = TaskForm(shell, lambda values, task: None)
        calendar = form.calendar
        self.assertFalse(calendar.previous.icon().isNull())
        self.assertFalse(calendar.next.icon().isNull())
        before = (calendar.view.yearShown(), calendar.view.monthShown())
        calendar.next.click()
        pump(20)
        after = (calendar.view.yearShown(), calendar.view.monthShown())
        self.assertNotEqual(before, after)
        self.assertTrue(calendar.month.text())
        form.close()

    def test_task_form_validates_title_and_custom_time(self):
        shell = self.make_shell()
        form = TaskForm(shell, lambda values, task: None)
        form.save()
        self.assertIn("title", form.error.text().casefold())
        form.title_field.setText("Physics")
        form.time_field.setText("nonsense")
        form._apply_custom_time()
        self.assertIn("HH:MM", form.error.text())
        form.time_field.setText("17:30")
        form._apply_custom_time()
        self.assertEqual((form._hour, form._minute), (17, 30))
        self.assertEqual(form.error.text(), "")

    def test_focus_session_can_pause_and_resume(self):
        task = self.add_task()
        shell = self.make_shell()
        shell.start_focus(task)
        self.assertEqual(self.repo.get_task(task.id).status, "in_progress")
        shell.pause_focus()
        self.assertTrue(shell.focus["paused"])
        paused_at = shell.focus_seconds()
        pump(120)
        self.assertEqual(shell.focus_seconds(), paused_at)
        shell.resume_focus()
        self.assertFalse(shell.focus["paused"])
        # A minute of real time has to pass before the session is worth saving.
        shell.focus["started"] = datetime.now().astimezone() - timedelta(seconds=90)
        shell.finish_focus(False)
        self.assertIsNone(shell.focus)
        self.assertEqual(self.repo.get_task(task.id).status, "pending")
        sessions = self.repo.list_study_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["actual_minutes"], 1)

    def test_stopping_a_focus_session_immediately_records_nothing(self):
        task = self.add_task(title="Quick click", minutes=45)
        shell = self.make_shell()
        shell.start_focus(task)
        shell.finish_focus(False)
        self.assertEqual(self.repo.list_study_sessions(), [])
        updated = self.repo.get_task(task.id)
        self.assertEqual(updated.estimated_minutes, 45)
        self.assertEqual(updated.status, "pending")

    def test_finishing_immediately_completes_without_adding_minutes(self):
        task = self.add_task(title="Already done", minutes=30)
        shell = self.make_shell()
        shell.start_focus(task)
        shell.finish_focus(True)
        self.assertEqual(self.repo.list_study_sessions(), [])
        updated = self.repo.get_task(task.id)
        self.assertEqual(updated.status, "completed")
        self.assertEqual(updated.estimated_minutes, 30)

    def test_focus_is_a_countdown_and_stopped_minutes_reduce_task_estimate(self):
        task = self.add_task(title="Focused reading", minutes=2)
        shell = self.make_shell()
        shell.start_focus(task)
        self.assertEqual(shell.clock_text, "02:00")
        shell.focus["started"] = datetime.now().astimezone() - timedelta(seconds=62)
        with patch("shell.idle_seconds", return_value=0):
            shell._tick_focus()
        self.assertEqual(shell.clock_text, "00:58")
        shell.finish_focus(False)
        updated = self.repo.get_task(task.id)
        self.assertEqual(updated.estimated_minutes, 1)
        self.assertEqual(updated.status, "pending")
        self.assertEqual(self.repo.list_study_sessions()[0]["actual_minutes"], 1)

    def test_focus_countdown_finishes_and_completes_at_zero(self):
        task = self.add_task(title="One minute focus", minutes=1)
        shell = self.make_shell()
        shell.start_focus(task)
        shell.focus["started"] = datetime.now().astimezone() - timedelta(seconds=60)
        with patch("shell.idle_seconds", return_value=0):
            shell._tick_focus()
        self.assertIsNone(shell.focus)
        updated = self.repo.get_task(task.id)
        self.assertEqual(updated.status, "completed")
        self.assertEqual(updated.estimated_minutes, 0)

    def test_study_time_over_six_hours_requires_confirmation(self):
        preferences.set_value("minutes", 180)
        shell = self.make_shell()
        with patch("shell.ConfirmDialog.exec",
                   return_value=QDialog.DialogCode.Rejected) as ask:
            self.assertFalse(shell.set_minutes(390))
        ask.assert_called_once()
        self.assertEqual(shell.minutes, 180)
        with patch("shell.ConfirmDialog.exec",
                   return_value=QDialog.DialogCode.Accepted):
            self.assertTrue(shell.set_minutes(390))
        self.assertEqual(shell.minutes, 390)

    def test_complete_then_undo(self):
        task = self.add_task()
        shell = self.make_shell()
        shell.complete_task(task)
        self.assertEqual(self.repo.get_task(task.id).status, "completed")
        shell.undo()
        self.assertEqual(self.repo.get_task(task.id).status, "pending")

    def test_undo_delete_restores_the_task(self):
        task = self.add_task(title="Delete me")
        shell = self.make_shell()
        shell.delete_task(task)
        self.assertIsNone(self.repo.get_task(task.id))
        shell.undo()
        titles = [item.title for item in self.repo.list_tasks()]
        self.assertIn("Delete me", titles)

    def test_undo_delete_preserves_repeating_series(self):
        template = self.add_task(title="Weekly lab", hours=30, repeat_rule="weekly")
        occurrence = self.repo.create_task(
            title="Weekly lab", deadline=template.deadline, estimated_minutes=45,
            load_level="medium", series_id=template.id)
        shell = self.make_shell()
        shell.delete_task(occurrence)
        shell.undo()
        restored = next(task for task in self.repo.list_tasks()
                        if task.title == "Weekly lab" and task.series_id == template.id
                        and task.deadline == occurrence.deadline)
        self.assertEqual(restored.series_id, template.id)

    def test_undo_edit_restores_recurrence_fields(self):
        task = self.add_task(title="Weekly lab", hours=30, repeat_rule="weekly")
        shell = self.make_shell()
        shell._save_task({"title": task.title, "repeat_rule": None}, task)
        self.assertIsNone(self.repo.get_task(task.id).repeat_rule)
        shell.undo()
        self.assertEqual(self.repo.get_task(task.id).repeat_rule, "weekly")

    def test_repeating_tasks_are_created(self):
        self.add_task(title="Weekly lab", hours=30, repeat_rule="weekly")
        shell = self.make_shell()
        copies = [task for task in self.repo.list_tasks() if task.series_id]
        self.assertGreaterEqual(len(copies), 1)
        self.assertEqual(shell.materialize_repeats(), 0)   # idempotent

    def test_reminder_poll_does_not_raise(self):
        self.add_task(title="Due soon", hours=0.2)
        shell = self.make_shell()
        shell._poll_reminders()
        pump(30)

    def test_reduced_motion_preference_is_remembered(self):
        shell = self.make_shell()
        shell.set_reduce_motion(True)
        self.assertTrue(preferences.get("reduce_motion"))
        shell.navigate("week")
        shell.navigate("review")
        pump(20)
        self.assertEqual(shell.current, "review")
        shell.set_reduce_motion(False)
        self.assertFalse(preferences.get("reduce_motion"))

    def test_review_page_with_a_session(self):
        task = self.add_task()
        self.repo.record_study_session(
            task_id=task.id, actual_minutes=30, completed=1,
            started_at=(datetime.now().astimezone() - timedelta(hours=2)).isoformat())
        shell = self.make_shell()
        shell.navigate("review")
        pump(60)
        self.assertGreater(shell.pages["review"].layout.count(), 2)

    def test_speech_modes_are_remembered(self):
        speaker = _FakeSpeaker()
        shell = self.make_shell(speaker=speaker)
        shell.set_speech_mode("answers")
        self.assertEqual(preferences.get("speech_mode"), "answers")
        self.assertTrue(shell.speech_enabled)
        shell.set_speech_mode("off")
        self.assertFalse(shell.speech_enabled)
        self.assertEqual(preferences.get("speech"), False)

    def test_assistant_answers_and_adds_a_task(self):
        shell = self.make_shell()
        page = shell.pages["assistant"]
        page.submit("what's next?")
        pump(30)
        self.assertEqual(len(page.history), 2)
        page.submit("add essay tomorrow for 90 minutes")
        pump(30)
        self.assertEqual(len(page.history), 4)
        titles = [task.title.casefold() for task in self.repo.list_tasks()]
        self.assertTrue(any("essay" in title for title in titles), titles)

    def test_theme_and_scale_call_the_host(self):
        calls = {"theme": 0, "scale": None}
        shell = self.make_shell(on_theme=lambda: calls.__setitem__("theme",
                                                                  calls["theme"] + 1),
                                on_scale=lambda: calls.__setitem__("scale",
                                                                   theme.choice()))
        shell.apply_theme("light")
        self.assertEqual(calls["theme"], 1)
        shell.apply_theme("dark")
        self.assertEqual(calls["theme"], 1)          # already dark: no rebuild
        shell.set_interface_scale("125%")
        self.assertEqual(theme.scale(), 1.25)
        self.assertEqual(calls["scale"], "125%")
        theme.set_choice("100%")

    def test_stepper_and_energy_change_the_shell(self):
        shell = self.make_shell()
        shell.set_minutes(shell.minutes + 30)
        self.assertEqual(shell.minutes, 210)
        self.assertEqual(preferences.get("minutes"), 210)
        shell.set_energy("High")
        self.assertEqual(shell.energy_value(), 5)
        self.assertEqual(preferences.get("energy"), "High")


class ProfileSwitchTests(unittest.TestCase):
    """Switching profiles must build another workspace instead of freezing.

    The window used to keep its "startup already finished" flag, so opening a
    profile after Switch profile stopped at the splash with no shell.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        theme.set_mode("dark")
        theme.apply(cls.app)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        original = preferences.path
        self.addCleanup(setattr, preferences, "path", original)
        preferences.path = lambda: self.root / "ui.json"

    @staticmethod
    def _wait(condition, seconds=25):
        end = time.time() + seconds
        while time.time() < end:
            QApplication.instance().processEvents()
            if condition():
                return True
            time.sleep(0.01)
        return condition()

    def _launch(self):
        import main_window
        from profile_store import ProfileStore
        patcher = patch.object(main_window, "ProfileStore",
                               lambda: ProfileStore(self.root))
        patcher.start()
        self.addCleanup(patcher.stop)
        window_app = main_window.AuraPlanApp(["auraplan-test"])
        self.addCleanup(window_app.window.close)
        return window_app

    def test_switch_profile_opens_the_selected_workspace(self):
        window_app = self._launch()
        self.assertTrue(self._wait(lambda: bool(window_app.profiles), 5))
        profile = window_app.profile_store.create_profile("Second")

        window_app._select_profile(profile)
        self.assertTrue(self._wait(lambda: window_app.shell is not None))
        first_shell = window_app.shell

        window_app._switch_profile()
        self.assertIsNone(window_app.shell)
        self.assertIsNotNone(window_app.window.centralWidget())

        window_app._select_profile(profile)
        self.assertTrue(self._wait(lambda: window_app.shell is not None
                                   and window_app.shell is not first_shell))
        self.assertEqual(window_app.shell.profile["id"], profile["id"])


class VoiceModelPathTests(unittest.TestCase):
    """The packaged build reads ``model`` beside the executable."""

    def test_frozen_build_reads_the_model_beside_the_executable(self):
        import main_window
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary) / "AuraPlan"
            (bundle / "model").mkdir(parents=True)
            executable = bundle / "AuraPlan.exe"
            executable.write_bytes(b"")
            with patch.object(sys, "frozen", True, create=True), \
                    patch.object(sys, "executable", str(executable)), \
                    patch.object(sys, "_MEIPASS", str(bundle / "_internal"), create=True):
                self.assertEqual(main_window.voice_model_path(), bundle / "model")

    def test_frozen_build_falls_back_to_the_bundled_model(self):
        import main_window
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary) / "AuraPlan"
            bundled = bundle / "_internal" / "model"
            bundled.mkdir(parents=True)
            executable = bundle / "AuraPlan.exe"
            executable.write_bytes(b"")
            with patch.object(sys, "frozen", True, create=True), \
                    patch.object(sys, "executable", str(executable)), \
                    patch.object(sys, "_MEIPASS", str(bundle / "_internal"), create=True):
                self.assertEqual(main_window.voice_model_path(), bundled)

    def test_source_run_reads_the_project_model_folder(self):
        import main_window
        with patch.object(sys, "frozen", False, create=True):
            self.assertEqual(main_window.voice_model_path(), ROOT / "model")


if __name__ == "__main__":
    unittest.main()
