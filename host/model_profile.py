"""Read DSH model profiles and optionally migrate only reasoning/compatibility settings."""
import re
import yaml


class ProfileLoader(yaml.SafeLoader):
    """Use the YAML 1.2 boolean spellings without mutating PyYAML's shared loader."""


_BOOL = 'tag:yaml.org,2002:bool'
ProfileLoader.yaml_implicit_resolvers = {
    first: [(tag, pattern) for tag, pattern in entries if tag != _BOOL]
    for first, entries in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
ProfileLoader.add_implicit_resolver(
    _BOOL, re.compile(r'^(?:true|True|TRUE|false|False|FALSE)$'), list('tTfF'))


def providers(rows):
    for row in rows:
        if isinstance(row, dict) and row.get('id') == 'llm-pi-ai':
            return row['config']['providers']
    return {}


def load_profile(data):
    rows = yaml.load(data, Loader=ProfileLoader)
    for provider in providers(rows).values():
        for model in provider.get('models', []):
            levels = model.get('reasoningEfforts')
            if not isinstance(levels, dict):
                continue
            # Old PyYAML rewrites produced exactly false: null. Do not guess
            # when both names occur or the boolean key has another meaning.
            clean = {}
            for key, value in levels.items():
                if key is False and value is None:
                    key = 'off'
                if not isinstance(key, str) or not key or key in clean:
                    raise ValueError('Invalid or ambiguous reasoning effort name')
                clean[key] = value
            model['reasoningEfforts'] = clean
    return rows


def migrate(source, template):
    """Use the target as the base. Never copy a provider, credentials or a whole model."""
    old = providers(load_profile(source))
    rows = load_profile(template)
    targets = providers(rows)
    if not old or not targets:
        raise ValueError('Missing model providers')
    for name, target in targets.items():
        previous = old.get(name)
        if not previous:
            continue
        field = previous.get('compat', {}).get('maxTokensField')
        if field in ('max_tokens', 'max_completion_tokens'):
            target.setdefault('compat', {})['maxTokensField'] = field
        models = {m['id']: m for m in previous.get('models', [])}
        for model in target.get('models', []):
            levels = models.get(model['id'], {}).get('reasoningEfforts')
            if isinstance(levels, dict):
                if any(v is not None and not isinstance(v, str) for v in levels.values()):
                    raise ValueError('Invalid reasoning effort value')
                model['reasoningEfforts'] = levels
    return yaml.safe_dump(rows, sort_keys=False, allow_unicode=True)


if __name__ == '__main__':
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('template', type=Path)
    parser.add_argument('output', type=Path, help='new local file; existing files are never overwritten')
    args = parser.parse_args()
    try:
        result = migrate(args.source.read_bytes(), args.template.read_bytes())
        with args.output.open('x', encoding='utf-8') as stream:
            stream.write(result)
    except (OSError, yaml.YAMLError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        parser.error('Check the model profiles and provide a new, writable output path.')
