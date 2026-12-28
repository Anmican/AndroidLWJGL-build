import re
from dataclasses import dataclass
from pathlib import Path

from .common import ABI


@dataclass(frozen=True)
class Component:
    key: str
    name: str
    artifact: str
    filename: str
    source: str
    version: str
    compatible: tuple[str, ...]
    is_binding: bool

    @property
    def installed_path(self):
        directory = Path(ABI) / self.source if self.is_binding else Path(ABI)
        return directory / self.filename

    @property
    def package_path(self):
        # Keep the existing archive layout for LWJGL Core.
        directory = 'lwjgl' if self.key == 'core' else self.key
        return Path(ABI) / directory / self.version / self.filename


def components(config, sources):
    result = []
    seen = set()

    def add(key, spec, source, versions, *, is_binding):
        if not re.fullmatch(r'lib[A-Za-z0-9_.+-]+[.]so', spec['filename']):
            raise ValueError(f'Invalid shared library filename for {key}')
        if source not in sources:
            raise ValueError(f'Unknown source for {key}: {source}')
        upstream = sources[source]
        if is_binding and upstream['repo'] != 'LWJGL/lwjgl3':
            raise ValueError(f'{key} requires an LWJGL source')
        if not isinstance(versions, list) or not versions:
            raise ValueError(f'Empty compatibleVersions for {key}')
        for version in versions:
            pair = (spec['artifact'], version)
            if not isinstance(version, str) or not version or pair in seen:
                raise ValueError(f'Invalid or ambiguous component: {key} {version}')
            seen.add(pair)
        result.append(Component(
            key, spec['name'], spec['artifact'], spec['filename'], source,
            upstream['ref' if is_binding else 'version'], tuple(versions), is_binding,
        ))

    for module, spec in config['bindings'].items():
        if not spec['variants']:
            raise ValueError(f'Empty binding: {module}')
        for source, versions in spec['variants'].items():
            add(module, spec, source, versions, is_binding=True)

    for key, spec in config['libraries'].items():
        add(key, spec, key, spec['compatibleVersions'], is_binding=False)

    if not result or len({c.installed_path for c in result}) != len(result):
        raise ValueError('Expected a nonempty list of unique library paths')
    return result


def select_components(available, only, version):
    selected = [c for c in available if (not only or c.key in only)
                and (not version or version in c.compatible)]
    if not selected or set(only or []) - {c.key for c in selected}:
        raise ValueError('No matching implementation for requested component(s)')
    return selected, selected == available
