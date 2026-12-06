"""The same session source works without optional readers and with the real router."""
from __future__ import annotations

import json, runpy, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from mcp_toolcall_lab.vendor_support import load_cli_args

SOURCE = ROOT / 'src/mcp_toolcall_lab/mcp_inprocess.py'


class StandaloneSessionTest(unittest.TestCase):
    def test_exact_source_runs_in_an_isolated_stdlib_interpreter(self):
        cli = load_cli_args()
        script = '''
import json, runpy, sys
Session = runpy.run_path(sys.argv[1])['Session']
seen = []
def run(name, args):
    seen.append((name, args))
    return str(args['value']), {'value': args['value']}
tools = {'echo': {'name': 'echo', 'description': 'local value', 'inputSchema': {
    'type': 'object', 'properties': {'value': {'type': 'integer'}},
    'required': ['value'], 'additionalProperties': False}}}
session = Session(tools, run)
route = session.ask('local request')
assert route['fallback_reason'] == 'no_backend' and route['offered'] == ['echo']
assert session.call('echo', {'value': 3})['result'] == '3'
assert session.call('echo', {'value': True})['ok'] is False
assert seen == [('echo', {'value': 3})]
assert not any(n == 'mcp_toolcall_lab' or n.startswith('mcp_toolcall_lab.') for n in sys.modules)
print(json.dumps(session.summary()))
'''
        with tempfile.TemporaryDirectory() as isolated:
            result = cli.run_command(cli.Command([sys.executable, '-I', '-S', '-c', script, str(SOURCE)]),
                                     cwd=isolated, check=True)
        summary = json.loads(result.stdout)
        self.assertEqual(summary['outcomes'], {'✅': 1, '⚠️': 0, '❌': 1})

    def test_standalone_source_can_use_the_canonical_optional_router(self):
        from mcp_toolcall_lab.jev_backend import KeywordBackend

        session_type = runpy.run_path(str(SOURCE))['Session']
        tool = {'name': 'repo', 'description': 'repository', 'inputSchema': {'type': 'object'}}
        session = session_type({'repo': tool}, lambda *_: ('repository', None),
                               families={'github': ('repo',), 'none': ()}, backend=KeywordBackend())
        self.assertEqual(session.ask('GitHub repository metadata')['offered'], ['repo'])
        self.assertTrue(session.call('repo', {})['ok'])


if __name__ == '__main__':
    unittest.main()
