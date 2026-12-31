import unittest

from constants import Tag
from player import Player


class PlayerTests(unittest.TestCase):
    def test_die_and_revive_update_alive_tag(self):
        player = Player(0, "Villager", [Tag.VILLAGER, Tag.ALIVE], "token")

        player.die()
        self.assertNotIn(Tag.ALIVE, player.get_tags())

        player.revive()
        self.assertIn(Tag.ALIVE, player.get_tags())

    def test_get_tags_returns_a_copy(self):
        tags = [Tag.VILLAGER, Tag.ALIVE]
        player = Player(0, "Villager", tags, "token")

        returned_tags = player.get_tags()
        returned_tags.clear()

        self.assertEqual([Tag.VILLAGER, Tag.ALIVE], player.get_tags())


if __name__ == "__main__":
    unittest.main()
