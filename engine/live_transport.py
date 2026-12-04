"""Live read-only Moshell transport over SSH to the existing Moshell server (paramiko).
Reads connection settings from input/mission.env internally; never prints or returns them.
Runs one interactive `moshell <node>` per session, sends engine-generated commands, returns raw text.
Read-only enforced here too (defence in depth): only lt/pr/lpr/lget/lst are ever sent."""
import os, re, time
import paramiko
import moshell_parser as P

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


class PromptTimeout(TimeoutError):
    def __init__(self, msg, partial): super().__init__(msg); self.partial = partial


# Set-confirmation dialogue, verbatim from Moshell source (/usr/moshell/other.awk, bldebset_confirmation==1):
#   Set <attr> on following <N> MOs ?  /  ====  /  <proxy>  <LDN>  /  ====  /  [warnings]  /  Set <attr> on <N> MOs. Are you Sure [y/n] ?
CONFIRM_Q = re.compile(r'Set (\S+) on (\d+) MOs\. Are you Sure \[y/n\] \? ?$')
CONFIRM_HEAD = re.compile(r'Set (\S+) on following (\d+) MOs \?')
ANY_QUESTION = re.compile(r'(\[y/n\]|\(y/n\)|\? ?$|: ?$)')


class LiveTransport:
    live = True
    collect_mom = True      # may run read-only mom/momrf/momt for model construction

    def __init__(self, env_path=ENV, timeout=60, moshell_cmd='moshell', write_enabled=None, write_nodes=None):
        self._e = _load_env(env_path); self.timeout = timeout; self.moshell_cmd = moshell_cmd
        # Writes are OFF by default. Enabled only by TELECOM_WRITE_ENABLED=1 AND a node allowlist (TELECOM_WRITE_NODES, ManagedElement ids, comma separated)
        self.write_enabled = (os.environ.get('TELECOM_WRITE_ENABLED') == '1') if write_enabled is None else bool(write_enabled)
        self.write_nodes = {x.strip() for x in (os.environ.get('TELECOM_WRITE_NODES', '') if write_nodes is None else ','.join(write_nodes)).split(',') if x.strip()}
        self._c = None; self._ch = None; self.root = None; self.release = None; self.tainted = False

    def _read_until(self, limit, patterns):
        """Read until the tail matches one of patterns; returns (index, text). Timeout keeps partial output."""
        buf = ''; end = time.time() + limit
        while time.time() < end:
            if self._ch.recv_ready():
                buf += ANSI.sub('', self._ch.recv(65536).decode('utf-8', 'replace').replace('\r', ''))
                tail = buf[-400:]
                for i, p in enumerate(patterns):
                    if p.search(tail): return i, buf
            else:
                if self._ch.exit_status_ready(): break
                time.sleep(0.1)
        raise PromptTimeout('No Moshell prompt within %ss' % limit, buf)

    def _read_until_prompt(self, limit):   # prompt is tested on the tail only: MOM dumps are many MB
        return self._read_until(limit, [PROMPT])[1]

    def open(self):
        e = self._e; c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            c.connect(e['MOSHELL_HOST'], username=e['MOSHELL_USER'], password=e['MOSHELL_PASSWORD'], timeout=20, look_for_keys=False, allow_agent=False)
        except Exception as ex:   # never include credentials / host in the message
            raise ConnectionError('SSH connect failed: ' + type(ex).__name__)
        self._c = c; self.tainted = False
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

    def _exec(self, command, timeout=None):
        if self.tainted: raise RuntimeError('Session state uncertain after timeout; open a fresh session')
        self._ch.send(command + '\n')
        try: out = self._read_until_prompt(timeout or self.timeout)
        except PromptTimeout: self.tainted = True; raise
        lines = out.split('\n')
        if lines and command in lines[0]: lines = lines[1:]          # drop echo
        return '\n'.join(lines)

    def run(self, command, timeout=None):
        if command.split()[0] not in ALLOWED: raise PermissionError('Command not read-only')
        if not re.fullmatch(r'[\w ^$=,.\-]+', command): raise PermissionError('Unsafe characters in command')
        return self._exec(command, timeout)

    def can_write(self, root): return self.write_enabled and root in self.write_nodes

    def write(self, command, timeout=None, record=None):
        """Only 'lset ^<full LDN>$ <attr> <int|bool>' on an authorized node's own tree.
        Handles exactly the documented Moshell Set confirmation for THIS command: answers 'y' only if it names the same
        attribute, exactly 1 MO and the exact target LDN, with no warning lines. Anything else: answer 'n' and fail.
        record(event, text) is called BEFORE sending and with all output (also partial output on timeout)."""
        m = P.WRITE_RE.fullmatch(command)
        if not m: raise PermissionError('Not a permitted write command')
        if not self.can_write(self.root) or not m.group(1).startswith(self.root + ','): raise PermissionError('Write not enabled/authorized for this node')
        if self.tainted: raise RuntimeError('Session state uncertain after timeout; open a fresh session')
        ldn, attr = m.group(1), m.group(2); rel = ldn.split(',', 1)[1]
        rec = record or (lambda e, x: None); rec('send', command)
        self._ch.send(command + '\n')
        try: idx, out = self._read_until(timeout or self.timeout, [PROMPT, CONFIRM_Q])
        except PromptTimeout as ex: rec('timeout_partial', ex.partial); self.tainted = True; raise
        if idx == 0: rec('output', out); return out                                   # no confirmation configured
        ok, why = self._check_confirmation(out, attr, rel)
        answer = 'y' if ok else 'n'; rec('confirmation_prompt', out); rec('answer', answer + ('' if ok else ' (' + why + ')'))
        self._ch.send(answer + '\n')
        try: out2 = self._read_until_prompt(timeout or self.timeout)
        except PromptTimeout as ex: rec('timeout_partial', ex.partial); self.tainted = True; raise
        rec('output', out2)
        if not ok: raise RuntimeError('Unrecognized/mismatched confirmation; answered n: ' + why)
        return out + out2

    @staticmethod
    def _check_confirmation(text, attr, rel_ldn):
        """Strict match of the documented dialogue for a single-MO set of `attr` on `rel_ldn`."""
        lines = [l.rstrip() for l in text.split('\n')]
        heads = [i for i, l in enumerate(lines) if CONFIRM_HEAD.fullmatch(l.strip())]
        if len(heads) != 1: return False, 'confirmation header not found exactly once'
        h = CONFIRM_HEAD.fullmatch(lines[heads[0]].strip())
        q = CONFIRM_Q.search(text.rstrip() + ' ')
        if not q or h.group(1) != attr or q.group(1) != attr: return False, 'attribute differs'
        if h.group(2) != '1' or q.group(2) != '1': return False, 'not exactly one MO'
        body = lines[heads[0] + 1:]
        bars = [i for i, l in enumerate(body) if re.fullmatch(r'={20,}', l.strip())]
        if len(bars) < 2: return False, 'MO list not delimited'
        mos = [l for l in body[bars[0] + 1:bars[1]] if l.strip()]
        if len(mos) != 1 or not re.fullmatch(r'\s*\d+\s+' + re.escape(rel_ldn) + r'\s*', mos[0]): return False, 'listed MO differs from target'
        extra = [l for l in body[bars[1] + 1:] if l.strip() and not CONFIRM_Q.search(l.strip() + ' ')]
        if extra: return False, 'unexpected warning/text: ' + extra[0].strip()[:120]
        return True, ''

    def close(self):
        for o in (self._ch, self._c):
            try:
                if o is not None: o.close()
            except Exception: pass
        self._ch = self._c = None
