"""Six-group generation mode: all seven groups minus video-orientation."""
import unittest
from pathlib import Path
from features import FEATURES, selected_features

SIX = tuple(f for f in FEATURES if f != 'video-orientation')
ROOT = Path(__file__).resolve().parent.parent
FIRMWARE = ROOT / 'firmware' / 'Z_8_0311.bin'


class TestSelection(unittest.TestCase):
    def test_selected_features_accepts_the_six_group_selection(self):
        self.assertEqual(selected_features(list(SIX)), list(SIX))

    def test_selected_features_still_rejects_other_subsets(self):
        with self.assertRaises(ValueError):
            selected_features([f for f in FEATURES if f != 'sp-af'])


@unittest.skipUnless(FIRMWARE.is_file(), 'stock firmware fixture not present')
class TestCompose(unittest.TestCase):
    def test_compose_six_group_shape(self):
        import features
        from z8prores.package import Package
        eg = Package(FIRMWARE.read_bytes()).eg
        img, detail, rows = features.compose(eg, list(SIX), check_recipe=False)
        self.assertNotIn('video-orientation', detail)
        menu = detail['menu']
        self.assertEqual(menu['count'], 45)
        self.assertEqual(menu['mask'], 7)
        self.assertNotIn('0x315b', menu['items'])
        self.assertNotIn('video-orientation', menu['callbacks'])


@unittest.skipUnless(FIRMWARE.is_file(), 'stock firmware fixture not present')
class TestContract(unittest.TestCase):
    def test_contract_accepts_six_group_image(self):
        import features
        from z8patch.contract import verify_contract
        from z8prores.package import Package
        eg = Package(FIRMWARE.read_bytes()).eg
        img, _, _ = features.compose(eg, list(SIX), check_recipe=False)
        verify_contract(eg, bytes(img.new), list(SIX))  # must not raise


@unittest.skipUnless(FIRMWARE.is_file(), 'stock firmware fixture not present')
class TestFrozenRecipe(unittest.TestCase):
    def test_compose_six_group_matches_frozen_recipe(self):
        import features
        from z8prores.package import Package
        eg = Package(FIRMWARE.read_bytes()).eg
        img, detail, rows = features.compose(eg, list(SIX))  # check_recipe=True
        self.assertTrue(rows)
