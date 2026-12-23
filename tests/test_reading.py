import builtins
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from fake_save import make_save

from erdc.probe import DelayLog, _display_path
from erdc.save.locate import SAVE_GLOB, find_saves
from erdc.save.parser import IncompleteSave
from erdc.save.watcher import read_save, watch_save


SPLIT_INSIDE_SLOT_1 = 0x10000  # after its checksum, before its death count


class TempDirTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()


class WatcherTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.path = self.home / "ER0000.sl2"
        self.path.write_bytes(make_save({1: {"deaths": 1}}))

    def watch(self, write):
        """Run `write` after the first reading and return the second one."""
        readings = watch_save(self.path, settle=0.15, poll=0.01)
        self.assertEqual(next(readings).save.characters[1].deaths, 1)
        writer = threading.Thread(target=write)
        writer.start()
        try:
            return next(readings)
        finally:
            writer.join()

    def test_slow_write_is_only_seen_when_complete(self):
        new = make_save({1: {"deaths": 2}})
        half = SPLIT_INSIDE_SLOT_1

        def write():
            with open(self.path, "r+b") as file:
                file.write(new[:half])
                file.flush()
                time.sleep(0.5)  # longer than the settle time: the checksum must catch it
                file.write(new[half:])

        self.assertEqual(self.watch(write).save.characters[1].deaths, 2)

    def test_replaced_file_is_noticed(self):
        def write():
            other = self.home / "new"
            other.write_bytes(make_save({1: {"deaths": 3}}))
            other.replace(self.path)

        self.assertEqual(self.watch(write).save.characters[1].deaths, 3)

    def test_save_is_only_opened_for_reading(self):
        real_open, modes = builtins.open, []

        def spy(file, mode="r", *args, **kwargs):
            modes.append(mode)
            return real_open(file, mode, *args, **kwargs)

        before = self.path.stat().st_mtime_ns
        with mock.patch("builtins.open", spy):
            read_save(self.path)
        self.assertEqual(modes, ["rb"])
        self.assertEqual(self.path.stat().st_mtime_ns, before)

    def test_gives_up_on_a_broken_save(self):
        self.path.write_bytes(self.path.read_bytes()[:-1])
        with self.assertRaises(IncompleteSave):
            read_save(self.path, attempts=2, delay=0)


class LocateTest(TempDirTest):
    def test_finds_saves_in_extra_libraries_once(self):
        steam = self.home / ".local/share/Steam"
        library = self.home / "games" / 'my "lib"'
        expected = library / SAVE_GLOB.replace("*", "76561190000000000")
        expected.parent.mkdir(parents=True)
        expected.touch()
        (steam / "steamapps").mkdir(parents=True)
        escaped = str(library).replace('"', '\\"')
        (steam / "steamapps/libraryfolders.vdf").write_text(
            f'"libraryfolders"\n{{\n"0"\n{{\n"path"\t\t"{steam}"\n}}\n"1"\n{{\n"path"\t\t"{escaped}"\n}}\n}}\n'
        )
        (self.home / ".steam").mkdir()
        (self.home / ".steam/steam").symlink_to(steam)
        self.assertEqual(find_saves(self.home), [expected])

    def test_no_steam(self):
        self.assertEqual(find_saves(self.home), [])


class ProbeTest(unittest.TestCase):
    def test_delay_needs_one_mark_and_one_death(self):
        log = DelayLog()
        log.add_mark(100.0)
        self.assertEqual(log.deaths_seen(1, 103.5), 3.5)
        self.assertIsNone(log.deaths_seen(1, 110.0))
        log.add_mark(120.0)
        log.add_mark(121.0)
        self.assertIsNone(log.deaths_seen(1, 125.0))
        self.assertEqual(log.delays, [3.5])

    def test_steam_id_is_hidden(self):
        shown = _display_path(Path("/x/EldenRing/76561190000000000/ER0000.sl2"))
        self.assertEqual(shown, "/x/EldenRing/<SteamID>/ER0000.sl2")


if __name__ == "__main__":
    unittest.main()
