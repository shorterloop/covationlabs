"""First-time setup from the outside: the setup code is asked for unless the browser runs on the server's own machine."""
import http.client
import json
import os
import pathlib
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

CMS = pathlib.Path(__file__).resolve().parent.parent
PROXIED = [{'Host': 'cms.example.com'}, {'X-Forwarded-For': '203.0.113.9'}, {'X-Real-IP': '203.0.113.9'}, {'X-Forwarded-Proto': 'https'},
           {'Forwarded': 'for=203.0.113.9'}, {'Host': 'localhost', 'X-Forwarded-For': '127.0.0.1'}, {'Host': 'localhost.example.com'}]


class SetupCode(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix='cms-setup-test-')
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CMS_', 'MYSQL', 'DATABASE_URL', 'DOCS_', 'RAILWAY_'))}
        self.log = pathlib.Path(self.home) / 'server.log'
        with open(self.log, 'w') as log:
            proc = subprocess.Popen([sys.executable, str(CMS / 'server.py'), '--port', str(self.port), '--no-browser'], cwd=self.home,
                                    stdout=log, stderr=log, env={**env, 'CMS_HOME': self.home, 'CMS_ALLOW_FILES': '1'})
        self.addCleanup(proc.wait, 10)
        self.addCleanup(proc.terminate)
        for _ in range(150):
            try:
                if self.ask('GET', 'status')[0] == 200 and 'asks for this code' in self.log.read_text():
                    return
            except OSError:
                pass
            time.sleep(.1)
        self.fail(self.log.read_text())

    def ask(self, method, route, body=None, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        c.request(method, '/admin/api/setup/' + route, json.dumps(body) if body else None,
                  {'X-CMS': '1', 'Content-Type': 'application/json', **(headers or {})})
        r = c.getresponse()
        out = r.status, json.loads(r.read() or b'{}')
        c.close()
        return out

    def test_only_this_computer_sets_up_without_the_code(self):
        for host in ('localhost', f'localhost:{self.port}', '127.0.0.1', '[::1]:8765', 'site.localhost'):
            self.assertFalse(self.ask('GET', 'status', headers={'Host': host})[1]['codeNeeded'], host)
        account = {'email': 'owner@example.com', 'password': secrets.token_urlsafe(16), 'siteName': 'Test', 'language': 'en'}
        for headers in PROXIED:
            self.assertTrue(self.ask('GET', 'status', headers=headers)[1]['codeNeeded'], headers)
            s, out = self.ask('POST', 'admin', account, headers)
            self.assertNotEqual(s, 200, headers)
            self.assertIn('setup code', out['error'])
        code = re.search(r'asks for this code: (\w+)', self.log.read_text()).group(1)
        self.assertEqual(self.ask('POST', 'admin', {**account, 'code': code}, PROXIED[0])[0], 200)


if __name__ == '__main__':
    unittest.main()
