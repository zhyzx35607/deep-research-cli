from pathlib import Path
import socket
_EVENT_LOG = Path('/data/factory-workspaces/auto-20261220-research-current-ci-causal-recovery/.tmp-ci-recovery/runtime/local-report-search-p6us48sb/network-events.log')
_READY_LOG = Path('/data/factory-workspaces/auto-20261220-research-current-ci-causal-recovery/.tmp-ci-recovery/runtime/local-report-search-p6us48sb/network-guard-ready.log')
_READY_LOG.open('a', encoding='utf-8').write('ready\n')
def _denied(*args, **kwargs):
    _EVENT_LOG.open('a', encoding='utf-8').write('network\n')
    raise RuntimeError('network access is disabled during report search smoke test')
socket.create_connection = _denied
socket.getaddrinfo = _denied
socket.socket.connect = _denied
socket.socket.connect_ex = _denied
socket.socket.send = _denied
socket.socket.sendall = _denied
socket.socket.sendto = _denied
import importlib
def _model_denied(*args, **kwargs):
    _EVENT_LOG.open('a', encoding='utf-8').write('model\n')
    raise RuntimeError('model calls are disabled during local report search smoke')
for _module, _name in (("deep_research.synthesis", "synthesize"), ("deep_research.providers", "analyze_source"), ("deep_research.followup.core", "_call_model"), ("deep_research.event_timeline.core", "_model_events")):
    setattr(importlib.import_module(_module), _name, _model_denied)
_READY_LOG.open('a', encoding='utf-8').write('model-ready\n')
