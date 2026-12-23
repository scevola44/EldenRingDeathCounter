import random
import unittest

from fake_save import STEAM_ID, make_save

from erdc.bosses import load_bosses
from erdc.save.parser import IncompleteSave, LayoutError, SaveError, parse_save

SLOT_1 = 0x300


class ParserTest(unittest.TestCase):
    def test_reads_every_active_slot(self):
        save = parse_save(make_save({1: {"deaths": 7}, 4: {"name": "Ranni", "deaths": 1963, "ng_cycle": 2}}))
        self.assertEqual(save.steam_id, STEAM_ID)
        self.assertEqual(save.errors, {})
        self.assertEqual(sorted(save.characters), [1, 4])
        self.assertEqual(save.characters[1].deaths, 7)
        ranni = save.characters[4]
        self.assertEqual((ranni.name, ranni.deaths, ranni.ng_cycle), ("Ranni", 1963, 2))
        self.assertEqual((ranni.level, ranni.seconds_played), (150, 12_345))

    def test_variable_sections_move_the_death_count(self):
        items = [0x80000001, 0x90000001, 0xA0000001, 0xB0000001, 0xC0000001]
        for options in (
            {"items": items * 50},
            {"projectiles": 0, "regions": 0, "menu": 0, "tutorial": 0},
            {"projectiles": 900, "regions": 400, "menu": 0x1000, "tutorial": 0x408},
            {"version": 81},
        ):
            with self.subTest(options=options):
                save = parse_save(make_save({1: {"deaths": 55, "ng_cycle": 1, **options}}))
                self.assertEqual(save.errors, {})
                self.assertEqual((save.characters[1].deaths, save.characters[1].ng_cycle), (55, 1))

    def test_bad_checksum_is_retryable_and_spares_other_slots(self):
        data = bytearray(make_save({1: {}, 2: {"deaths": 9}}))
        data[SLOT_1 + 0x5000] ^= 1
        save = parse_save(data)
        self.assertIsInstance(save.errors[1], IncompleteSave)
        self.assertEqual(save.characters[2].deaths, 9)

    def test_truncated_file_is_retryable(self):
        data = make_save({1: {}})
        for size in (0, 3, 0x100, 0x200000, len(data) - 1):
            with self.subTest(size=size), self.assertRaises(IncompleteSave):
                parse_save(data[:size])

    def test_other_files_are_rejected(self):
        with self.assertRaises(LayoutError):
            parse_save(b"\0" * 0x1000)

    def test_intact_but_implausible_slot_gives_no_number(self):
        for options in ({"projectiles": 10_001}, {"regions": 10_001}, {"ng_cycle": 10_000}, {"version": 0}):
            with self.subTest(options=options):
                save = parse_save(make_save({1: options}))
                self.assertEqual(save.characters, {})
                self.assertIsInstance(save.errors[1], LayoutError)

    def test_random_damage_never_yields_a_wrong_count(self):
        rng = random.Random(1)
        original = make_save({1: {"deaths": 321}})
        for _ in range(60):
            data = bytearray(original)
            for _ in range(rng.randint(1, 5)):
                data[rng.randrange(SLOT_1 + 0x280010)] = rng.randrange(256)
            try:
                character = parse_save(data).characters.get(1)
            except SaveError:
                continue
            if character:
                self.assertEqual(character.deaths, 321)


class BossTest(unittest.TestCase):
    def test_entries_are_unique(self):
        bosses = load_bosses()
        self.assertEqual(len(bosses), 207)
        self.assertEqual(len({boss.flag for boss in bosses}), 207)
        self.assertEqual(len({boss.label for boss in bosses}), 207)

    def test_only_the_set_flag_counts(self):
        tree_sentinel = next(b for b in load_bosses() if b.flag == 1042360800)
        # Flag 800 of its block: byte 100, highest bit.
        flags = [(tree_sentinel.flag_block * 125 + 100, 0x80)]
        character = parse_save(make_save({1: {"flags": flags}})).characters[1]
        self.assertEqual([b for b in load_bosses() if b.defeated(character.event_flags)], [tree_sentinel])


if __name__ == "__main__":
    unittest.main()
