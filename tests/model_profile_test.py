"""Offline model migration regressions. Only synthetic input and the public template."""
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'host'))
import model_profile as profile


def sample(efforts):
    return f"""- id: llm-pi-ai
  config:
    providers:
      example:
        compat: {{supportsDeveloperRole: false, maxTokensField: max_tokens}}
        models:
          - id: demo
            reasoningEfforts: {{{efforts}}}
      other:
        models:
          - id: demo
            reasoningEfforts: {{high: high}}
"""


def provider(rows):
    return rows[0]['config']['providers']['example']


class ProfileTest(unittest.TestCase):
    def test_round_trip_does_not_turn_off_into_false(self):
        text = sample('off: null, low: low, high: high, max: max')
        original = yaml.safe_load('off: null')
        rows = profile.load_profile(text)
        self.assertIs(provider(rows)['compat']['supportsDeveloperRole'], False)
        raw = profile.migrate(text, sample('low: low'))
        for loader in (profile.load_profile, yaml.safe_load):
            model = provider(loader(raw))['models'][0]
            self.assertEqual(model['reasoningEfforts'],
                             {'off': None, 'low': 'low', 'high': 'high', 'max': 'max'})
        self.assertEqual(yaml.safe_load('off: null'), original)

    def test_repair_legacy_boolean_only_inside_effort_map(self):
        text = sample('false: null, custom: custom')
        rows = profile.load_profile(text)
        self.assertEqual(provider(rows)['models'][0]['reasoningEfforts'], {'off': None, 'custom': 'custom'})
        self.assertIs(provider(rows)['compat']['supportsDeveloperRole'], False)
        self.assertEqual(profile.load_profile('[off, on, yes, no, true, false]'),
                         ['off','on','yes','no',True,False])

    def test_reject_ambiguous_or_invalid_levels(self):
        for fields in ('off: null, false: null', 'false: low', 'true: null', '0: null'):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                profile.migrate(sample(fields), sample('low: low'))

    def test_migration_is_scoped_and_never_imports_provider_credentials(self):
        old = sample('off: null, x: x').replace('example:', 'example:\n        apiKey: PRIVATE_FIXTURE')
        old = old.replace('maxTokensField: max_tokens', 'maxTokensField: max_completion_tokens')
        template = sample('low: low').replace('high: high', 'fixed: fixed')
        output = profile.migrate(old, template)
        self.assertNotIn('PRIVATE_FIXTURE', output)
        new = yaml.safe_load(output)
        self.assertEqual(provider(new)['compat']['maxTokensField'], 'max_completion_tokens')
        self.assertEqual(new[0]['config']['providers']['other']['models'][0]['reasoningEfforts'], {'high':'high'})
        self.assertEqual(profile.migrate(output, template), output)

    def test_chatecnu_multimodal_defaults(self):
        rows = profile.load_profile((ROOT/'profiles/web/cordis.patch.yml').read_text())
        providers = next(r for r in rows if r.get('id') == 'llm-pi-ai')['config']['providers']
        self.assertEqual(providers['chatecnu']['compat']['maxTokensField'], 'max_tokens')
        models = {m['id']: m for m in providers['chatecnu']['models']}
        for name, top in [('ecnu-plus', 'xhigh'), ('ecnu-max', 'max')]:
            with self.subTest(model=name):
                model = models[name]
                self.assertEqual(model['input'], ['text', 'image'])
                self.assertEqual(model['contextWindow'], 512000)
                self.assertEqual(model['maxTokens'], 64000)
                self.assertEqual(model['reasoningEfforts'],
                                 {'off': None, 'low': 'low', 'high': 'high', top: top})

    def test_public_defaults_survive_ordinary_pyyaml(self):
        patch = ROOT/'profiles/web/cordis.patch.yml'
        rows = yaml.safe_load(patch.read_bytes())
        providers = next(r for r in rows if r.get('id') == 'llm-pi-ai')['config']['providers']
        maps = [m['reasoningEfforts'] for p in providers.values() for m in p['models'] if 'reasoningEfforts' in m]
        self.assertTrue(maps)
        for levels in maps:
            self.assertIn('off', levels)
            self.assertNotIn(False, levels)
            self.assertIsNone(levels['off'])


if __name__ == '__main__':
    unittest.main()
