"""Identify only the generated artwork paths of degradation-detector."""
from pathlib import Path, PurePosixPath
import posixpath


class DetectorPaths:
    """Translate container paths, including custom bind mounts, to host paths."""

    def __init__(self, objects=(), volumes=()):
        self.artifacts = set()
        self.container_artifacts = {}
        for volume in volumes:
            name = volume.get('Name', '')
            if name == 'degradation-detector-data' or name.endswith('_degradation-detector-data'):
                self.artifacts.add(Path(volume['Mountpoint']) / 'artifacts')
        for obj in objects:
            config = obj.get('Config', {})
            labels = config.get('Labels') or {}
            env = dict(e.split('=', 1) for e in config.get('Env') or [] if '=' in e)
            name = obj['Name'].lstrip('/')
            image = config.get('Image', '').rsplit('/', 1)[-1].split('@')[0].split(':')[0]
            if not (name == 'degradation-detector' or name.endswith('-degradation-detector')
                    or labels.get('com.docker.compose.service') == 'degradation-detector'
                    or image == 'degradation-detector' or image.endswith('-degradation-detector')
                    or 'DEGRADATION_DETECTOR_DATA_DIR' in env):
                continue
            data = env.get('DEGRADATION_DETECTOR_DATA_DIR') or 'data'
            artifacts = PurePosixPath(posixpath.normpath(posixpath.join('/app', data, 'artifacts')))
            self.container_artifacts[name] = artifacts
            for mount in obj.get('Mounts', []):
                if mount['Type'] not in ('bind', 'volume'):
                    continue
                target = PurePosixPath(mount['Destination'])
                source = Path(mount['Source'])
                if artifacts.is_relative_to(target):
                    self.artifacts.add(source / artifacts.relative_to(target))
                elif target.is_relative_to(artifacts):
                    self.artifacts.add(source)

    def overlaps_runtime(self, entry):
        root = self.container_artifacts.get(entry['container'].lstrip('/'))
        if not root:
            return False
        path = PurePosixPath(posixpath.normpath('/' + entry['path'].lstrip('/')))
        return path.is_relative_to(root) or root.is_relative_to(path)

    def exclude(self, path):
        if any(path.is_relative_to(root) for root in self.artifacts):
            return True
        # The policy may also name a subdirectory of an unmounted data tree.
        if 'artifacts' in path.parts:
            for candidate in (path, *path.parents):
                if candidate.name == 'artifacts' and (candidate.parent / 'degradation-detector.db').is_file():
                    self.artifacts.add(candidate)
                    return True
        return False
