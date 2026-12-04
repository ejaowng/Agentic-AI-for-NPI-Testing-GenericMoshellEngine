"""Live read-only Moshell transport over SSH to the existing Moshell server (paramiko).
Reads connection settings from input/mission.env internally; never prints or returns them.
Runs one interactive `moshell <node>` per session, sends engine-generated commands, returns raw text.
Read-only enforced here too (defence in depth): only lt/pr/lpr/lget/lst are ever sent."""
import os, re, time
import paramiko

ALLOWED = ('lt', 'pr', 'lpr', 'lget', 'lst', 'mom', 'momrf', 'momt')   # last three: read-only MOM metadata
PROMPT = re.compile(r'(?:^|\n)[^\s>]+> ?$')
ANSI = re.compile(r'\x1b(\[[0-9;?]*[A-Za-z]|\][^\x07]*\x07)')
ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'input', 'mission.env')


def _load_env(path=ENV):
    d = {}
    for l in open(path):
        l = l.strip()
        if l and not l.startswith('#') and '=' in l:
            k, v = l.split('=', 1); d[k.strip()] = v.strip().strip('"\'')
    return d


class LiveTransport:
    live = True
    collect_mom = True      # may run read-only mom/momrf/momt for model construction

    def __init__(self, env_path=ENV, timeout=60, moshell_cmd='moshell'):
        self._e = _load_env(env_path); self.timeout = timeout; self.moshell_cmd = moshell_cmd
        self._c = None; self._ch = None; self.root = None; self.release = None

    def _read_until_prompt(self, limit):   # prompt is tested on the tail only: MOM dumps are many MB
        buf = ''; end = time.time() + limit
        while time.time() < end:
            if self._ch.recv_ready():
                buf += ANSI.sub('', self._ch.recv(65536).decode('utf-8', 'replace').replace('\r', ''))
                if PROMPT.search(buf[-300:]): return buf
            else:
                if self._ch.exit_status_ready(): break
                time.sleep(0.1)
        raise TimeoutError('No Moshell prompt within %ss' % limit)

    def open(self):
        e = self._e; c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            c.connect(e['MOSHELL_HOST'], username=e['MOSHELL_USER'], password=e['MOSHELL_PASSWORD'], timeout=20, look_for_keys=False, allow_agent=False)
        except Exception as ex:   # never include credentials / host in the message
            raise ConnectionError('SSH connect failed: ' + type(ex).__name__)
        self._c = c
        self._ch = c.get_transport().open_session(); self._ch.get_pty(width=250); self._ch.settimeout(5)
        self._ch.exec_command('%s %s' % (self.moshell_cmd, e['NODE_IP']))
        self._read_until_prompt(self.timeout)
        self._ch.send('lt root\n')          # handshake: loads only the root MO; prints MOM version and root identity
        banner = self._read_until_prompt(self.timeout)
        m = re.search(r'Checking MOM version\.\.\.(MSRBS_NODE_MODEL_\S+)', banner)
        r = re.search(r'Connected to \S+ \(.*?ManagedElement=([^)\s,]+)\)', banner)
        if not m or not r: self.close(); raise ConnectionError('Moshell started but release/root not identified')
        self.release = m.group(1); self.root = 'ManagedElement=' + r.group(1)
        return {'release': self.release, 'root': self.root}

    def run(self, command, timeout=None):
        if command.split()[0] not in ALLOWED: raise PermissionError('Command not read-only')
        if not re.fullmatch(r'[\w ^$=,.\-]+', command): raise PermissionError('Unsafe characters in command')
        self._ch.send(command + '\n')
        out = self._read_until_prompt(timeout or self.timeout)
        lines = out.split('\n')
        if lines and command in lines[0]: lines = lines[1:]          # drop echo
        return '\n'.join(lines)

    def close(self):
        for o in (self._ch, self._c):
            try:
                if o is not None: o.close()
            except Exception: pass
        self._ch = self._c = None
