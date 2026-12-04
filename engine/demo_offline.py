"""Offline S2 demo: same generic code path for different classes/attributes, replayed from the DL15 capture (26.Q3).
Replay only: release differs from the 27.Q1 model, so this uses the explicit replay override. Never valid for live."""
import json, sys
from engine import Engine
from replay_transport import ReplayTransport
cap = sys.argv[1] if len(sys.argv) > 1 else '../input/DL15.txt'
e = Engine(ReplayTransport(cap), replay_release_override=True)
reqs = [('discover_instances', dict(mo='NRCellDU')),
        ('read_attributes', dict(mo='NRCellDU', attributes=['cellBarred', 'administrativeState'], name_filter='0001_10')),
        ('read_attributes', dict(mo='NRSectorCarrier', attributes=['configuredMaxTxPower'])),
        ('read_attributes', dict(mo='FieldReplaceableUnit', attributes=['administrativeState', 'operationalState'], name_filter='RRU-110')),
        ('read_attributes', dict(mo='GNBDUFunction', attributes=['gNBId', 'userLabel']))]
for name, a in reqs:
    r = getattr(e, name)(**a)
    print('###', name, a); print(json.dumps({k: r[k] for k in r if k not in ('instances',) or True}, indent=1)[:900])
