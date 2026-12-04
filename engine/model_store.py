"""Knowledge models stored by exact MOM release: <root>/<release>/model.json.
select(release): reuse if a valid model exists. ensure(release, transport): otherwise collect the MOM through read-only
Moshell commands and build with the M1 builder (build_files), validate, then store. Nothing node- or filename-specific."""
import json, re, shutil, tempfile
from pathlib import Path
import build_knowledge as B

RELEASE = re.compile(r'MSRBS_NODE_MODEL_[A-Za-z0-9_.]+')
# command -> role understood by the M1 builder; the only commands the collector ever sends
COLLECT = (('mom . .', 'detail'), ('momrf . .', 'constraints'), ('momt', 'tree'), ('mom .', 'summary'))


class ModelStore:
    def __init__(self, root): self.root = Path(root)

    def path(self, release):
        if not RELEASE.fullmatch(release or ''): raise ValueError('Invalid release string')
        return self.root / release / 'model.json'

    def select(self, release):
        p = self.path(release)
        if not p.exists(): return None
        try: m = json.loads(p.read_text())
        except Exception: return None
        return p if m.get('release') == release and m.get('classes') else None

    def ensure(self, release, transport, log=None):
        p = self.select(release)
        if p: return p, 'reused'
        if not getattr(transport, 'collect_mom', None): raise RuntimeError('No matching model and transport cannot collect MOM')
        tmp = Path(tempfile.mkdtemp(prefix='build_', dir=self._mk()))
        try:
            raw = tmp / 'raw'; raw.mkdir(); files = {}
            for cmd, role in COLLECT:
                text = transport.run(cmd, timeout=1800)
                if len(text) < 1000 or release not in text[:3000]: raise RuntimeError('MOM collection incomplete or release mismatch for: ' + cmd)
                f = raw / (role + '.txt'); f.write_bytes(text.encode('cp1252', 'replace')); files[role] = f
                if log: log('collected %s (%d KB)' % (cmd, len(text) // 1024))
            report = B.build_files(files, tmp / 'out')
            m = json.loads((tmp / 'out' / 'model.json').read_text())
            if m['release'] != release or report['unique_classes'] < 1 or report['unique_attributes'] < 1 or report['issues'] or report['unmatched_constraints']:
                raise RuntimeError('Built model failed validation (release/counts/issues)')
            dest = self.root / release; dest.mkdir(parents=True, exist_ok=True)
            for n in ('model.json', 'validation_report.json'): shutil.move(str(tmp / 'out' / n), dest / n)
            shutil.move(str(raw), dest / 'raw')
            return dest / 'model.json', 'built'
        finally: shutil.rmtree(tmp, ignore_errors=True)

    def _mk(self): self.root.mkdir(parents=True, exist_ok=True); return self.root
