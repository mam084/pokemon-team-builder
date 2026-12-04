import unittest

from src.build_sheet import sheet_rows, sheet_text
from src.dex import load_dex
from src.paste import parse_paste
from tests.test_core import GARGANACL_TEAM


class TestBuildSheet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dex = load_dex("regmc")
        cls.team, _ = parse_paste(GARGANACL_TEAM, cls.dex)

    def test_rows(self):
        rows = sheet_rows(self.team, self.dex)
        self.assertEqual([r["name"] for r in rows], [p.species for p in self.team])
        gar = rows[0]
        self.assertEqual(gar["nature_effect"], "+Sp. Def, −Sp. Atk")
        self.assertEqual(gar["spent"], 66)
        # Stat Points in the game's order, zeros left out
        self.assertEqual(gar["sps"], [("HP", 32), ("Defense", 2), ("Sp. Def", 32)])
        # a Mega's sheet shows the ability and stats before Mega Evolving (what the summary screen shows)
        chomp = rows[1]
        self.assertEqual(chomp["ability"], "Rough Skin")
        self.assertIn("Spe 169", chomp["stats"])

    def test_text(self):
        text = sheet_text(self.team, self.dex)
        self.assertEqual(text.count("Level 50 stats:"), len(self.team))
        self.assertIn("Stat Points (66): HP 32, Defense 2, Sp. Def 32", text)



class TestTeamCard(unittest.TestCase):
    def test_png(self):
        import io
        from PIL import Image
        from src.team_card import H, W, team_card
        dex = load_dex("regmc")
        team, _ = parse_paste(GARGANACL_TEAM, dex)
        png = team_card(team, dex, title="A very long team title that should be cut to fit the card nicely",
                        subtitle="VGC Reg M-C", fetch=False)
        img = Image.open(io.BytesIO(png))
        self.assertEqual(img.size, (W, H))
        self.assertEqual(img.format, "PNG")
        # a short team still draws
        self.assertTrue(team_card(team[:2], dex, fetch=False))


if __name__ == "__main__":
    unittest.main()
