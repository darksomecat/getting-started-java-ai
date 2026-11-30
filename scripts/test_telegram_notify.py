import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram_notify.py")
TOKEN = "TEST-TOKEN-12345"


class MockTelegramHandler(http.server.BaseHTTPRequestHandler):
    received = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        params = dict(urllib.parse.parse_qsl(self.rfile.read(length).decode()))
        MockTelegramHandler.received.append((self.path, params))
        chat_id = params.get("chat_id", "")
        if chat_id == "-1":
            self._respond(500, {"ok": False})
        elif chat_id == "-2":
            time.sleep(3)
            self._respond(200, {"ok": True, "result": {"message_id": 1}})
        elif chat_id == "0":
            self._respond(200, {"ok": False, "error_code": 400, "description": "chat not found"})
        else:
            self._respond(200, {"ok": True, "result": {"message_id": 1}})

    def _respond(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Runner:
    def __init__(self, server_url):
        self.server_url = server_url
        self.passed = 0
        self.failed = 0

    def run_notify(self, env_overrides, cwd=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("TELEGRAM") and not k.startswith("NOTIFY") and k != "JUNIT_XML_DIR"}
        env.update(
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "TELEGRAM_CHAT_ID": "12345",
                "TELEGRAM_API_BASE": self.server_url,
                "TELEGRAM_TIMEOUT": "2",
                "NOTIFY_PROJECT": "darksomecat/getting-started-java-ai",
                "NOTIFY_CI": "GitHub Actions",
                "NOTIFY_BRANCH": "master",
                "NOTIFY_COMMIT": "abc1234",
                "NOTIFY_BUILD_STATUS": "failure",
                "NOTIFY_RUN_URL": "https://example.com/run/1",
            }
        )
        env.update(env_overrides)
        return subprocess.run(
            [sys.executable, SCRIPT],
            env=env,
            cwd=cwd or os.path.dirname(SCRIPT),
            capture_output=True,
            text=True,
            timeout=30,
        )

    def check(self, name, condition, detail=""):
        if condition:
            self.passed += 1
            print(f"PASS {name}")
        else:
            self.failed += 1
            print(f"FAIL {name} {detail}")

    def last_request(self):
        return MockTelegramHandler.received[-1] if MockTelegramHandler.received else (None, None)


def write(path, content):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


SINGLE_SUITE = """<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="tests.SearchTests" tests="2" failures="0" errors="0" skipped="0" time="12.3">
  <testcase name="successfulSearchTest" time="5.1"/>
  <testcase name="noResultsForImpossibleStarsRangeTest" time="7.2"/>
</testsuite>
"""

NESTED_SUITES = """<?xml version="1.0" encoding="UTF-8"?>
<testsuites>
  <testsuite name="suiteA" tests="1" failures="1" errors="0" skipped="0" time="1.0">
    <testcase name="failingTest" time="1.0"><failure/></testcase>
  </testsuite>
  <testsuite name="suiteB" tests="2" failures="0" errors="1" skipped="1" time="2.0">
    <testcase name="errorTest" time="1.0"><error/></testcase>
    <testcase name="skippedTest" time="1.0"><skipped/></testcase>
    <testsuite name="nestedMustBeIgnored" tests="99" failures="99" errors="99" skipped="99"/>
  </testsuite>
</testsuites>
"""

BROKEN_XML = "<testsuite name='broken' tests='9'>"


def main():
    server = http.server.HTTPServer(("127.0.0.1", 0), MockTelegramHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    server_url = f"http://127.0.0.1:{server.server_address[1]}"
    runner = Runner(server_url)

    workdir = tempfile.mkdtemp(prefix="telegram-notify-test-")
    full_dir = os.path.join(workdir, "full")
    empty_dir = os.path.join(workdir, "empty")
    broken_dir = os.path.join(workdir, "broken")
    os.makedirs(full_dir)
    os.makedirs(empty_dir)
    os.makedirs(broken_dir)
    write(os.path.join(full_dir, "TEST-tests.SearchTests.xml"), SINGLE_SUITE)
    write(os.path.join(full_dir, "TEST-nested.xml"), NESTED_SUITES)
    write(os.path.join(broken_dir, "TEST-broken.xml"), BROKEN_XML)

    MockTelegramHandler.received.clear()
    result = runner.run_notify({"JUNIT_XML_DIR": full_dir, "NOTIFY_BUILD_STATUS": "failure"})
    path, params = runner.last_request()
    text = params.get("text", "") if params else ""
    runner.check("success path exit code", result.returncode == 0, f"rc={result.returncode} stderr={result.stderr.strip()}")
    runner.check("token sent in request path", path == f"/bot{TOKEN}/sendMessage", f"path={path}")
    runner.check("message has project", "darksomecat/getting-started-java-ai" in text)
    runner.check("message has CI", "CI: GitHub Actions" in text)
    runner.check("message has branch and commit", "Branch: master" in text and "Commit: abc1234" in text)
    runner.check("message has status", "FAILURE" in text)
    runner.check("message has run link", "https://example.com/run/1" in text)
    runner.check(
        "totals counted without nested suite duplication",
        "Tests: 5 total · 2 passed · 1 failed · 1 errors · 1 skipped" in text,
        f"text={text!r}",
    )

    MockTelegramHandler.received.clear()
    result = runner.run_notify({"TELEGRAM_BOT_TOKEN": "", "JUNIT_XML_DIR": full_dir})
    runner.check("missing secrets skipped with exit 0", result.returncode == 0 and "skipped" in result.stdout)
    runner.check("no request on missing secrets", len(MockTelegramHandler.received) == 0)

    result = runner.run_notify({"TELEGRAM_CHAT_ID": "-1", "JUNIT_XML_DIR": full_dir})
    runner.check("HTTP 500 fails", result.returncode == 1 and "HTTP error 500" in result.stderr, f"rc={result.returncode} stderr={result.stderr.strip()}")

    result = runner.run_notify({"TELEGRAM_CHAT_ID": "0", "JUNIT_XML_DIR": full_dir})
    runner.check("ok=false fails", result.returncode == 1 and "400" in result.stderr and "chat not found" in result.stderr)

    result = runner.run_notify({"TELEGRAM_CHAT_ID": "-2", "JUNIT_XML_DIR": full_dir})
    runner.check("timeout fails", result.returncode == 1 and "failed" in result.stderr, f"rc={result.returncode} stderr={result.stderr.strip()}")

    MockTelegramHandler.received.clear()
    result = runner.run_notify({"JUNIT_XML_DIR": os.path.join(workdir, "no-such-dir")})
    text = runner.last_request()[1].get("text", "")
    runner.check("missing results dir exit 0", result.returncode == 0, f"rc={result.returncode} stderr={result.stderr.strip()}")
    runner.check("build error distinguished", "Tests: not run" in text and "Result: build error before tests" in text, f"text={text!r}")

    MockTelegramHandler.received.clear()
    result = runner.run_notify({"JUNIT_XML_DIR": empty_dir})
    text = runner.last_request()[1].get("text", "")
    runner.check("empty results dir reports not run", result.returncode == 0 and "Tests: not run" in text)

    MockTelegramHandler.received.clear()
    result = runner.run_notify({"JUNIT_XML_DIR": broken_dir})
    text = runner.last_request()[1].get("text", "")
    runner.check("broken xml warns and reports not run", result.returncode == 0 and "invalid XML" in result.stderr and "Tests: not run" in text)
    runner.check("broken xml does not leak into totals", "99 total" not in text)

    server.shutdown()
    print(f"\n{runner.passed} passed, {runner.failed} failed")
    return 1 if runner.failed else 0


if __name__ == "__main__":
    sys.exit(main())
