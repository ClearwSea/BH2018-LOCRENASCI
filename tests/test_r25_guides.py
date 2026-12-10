import sys
"""Exercise the compiled client's guide reports against the bundled table."""
from pathlib import Path
import tempfile
import unittest

from modules24.presets_gm import (_available, client_compat_guide_ids,
                                  native_guide_ids, read_json_catalog)
from server24 import AccountState, response

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
IDS = [1040, 1042, 1050, 1052, 1053, 1054, 1055]


class GuideReports(unittest.TestCase):
    def test_force_finish_and_reopen(self):
        cat_p = ROOT / 'work/r24-release/_intermediate/runtime/docs/native-catalog.json'
        if not cat_p.is_file():
            self.skipTest('dev catalog not present')
        catalog = read_json_catalog(cat_p)
        compatible = set(client_compat_guide_ids(catalog))
        native = {identity: None for identity in native_guide_ids(catalog)}
        for row in catalog['tutorialdata']:
            if _available(row) or int(row['id']) in compatible:
                native[int(row['id'])] = (int(row['Reward']), bool(int(row['SkipReward'])))
        self.assertEqual([native[x] for x in IDS], [(0, False)] * len(IDS))
        context = {'native_guides': native}
        work = ROOT / 'work/r25-release'
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work) as directory:
            path = Path(directory) / 'account.json'
            account = AccountState(path)
            request = {'guide_id_list': IDS, 'is_force_finish': True}
            expected = {'retcode': 0, 'guide_id_list': IDS, 'is_finish': True}
            self.assertEqual(response('FinishGuideReport', request, account, context), expected)
            self.assertEqual(response('FinishGuideReport', request, account, context), expected)
            self.assertTrue(set(IDS) <= set(AccountState(path).data['guide_id_list']))
            before = account.data.copy()
            self.assertEqual(response('FinishGuideReport', {'guide_id_list': [999999]}, account, context), {'retcode': 1})
            self.assertEqual(account.data, before)


if __name__ == '__main__':
    unittest.main()
