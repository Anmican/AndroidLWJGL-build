import re
from dataclasses import dataclass
from pathlib import Path

from .common import ABI


@dataclass(frozen=True)
class Component:
    key: str
    source: str
    filename: str
    series: str | None = None

    @property
    def installed_path(self):
        directory = Path(ABI) / self.source if self.series else Path(ABI)
        return directory / self.filename

    @property
    def package_path(self):
        return Path('lwjgl', self.series, self.filename) if self.series else Path(self.filename)


def components(config, sources):
    result = []
    for key, spec in config['bindings'].items():
        refs = spec.get('sources')
        if not isinstance(refs, list) or not refs:
            raise ValueError(f'{key}: sources must be a non-empty list')
        for source in refs:
            item = sources[source]
            if item['repo'] != 'LWJGL/lwjgl3' or not re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+', item['ref']):
                raise ValueError(f'Invalid LWJGL source: {source}')
            result.append(Component(key, source, spec['filename'], item['ref'].rsplit('.', 1)[0]))
    for key, filename in config['libraries'].items():
        result.append(Component(key, key, filename))
    for c in result:
        if c.source not in sources or not re.fullmatch(r'lib[A-Za-z0-9_.+-]+[.]so', c.filename):
            raise ValueError(f'Invalid component: {c.key}')
    if not result or len({c.package_path for c in result}) != len(result):
        raise ValueError('Expected unique output paths')
    return result


def select_components(available, only, series):
    selected = [c for c in available if (not only or c.key in only)
                and (not series or c.series in (None, series))]
    if not selected or set(only or []) - {c.key for c in selected}:
        raise ValueError('No matching implementation for requested component(s)')
    return selected, selected == available
