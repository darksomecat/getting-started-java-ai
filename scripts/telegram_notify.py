import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


def parse_junit_results(xml_dir):
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    found = False
    problems = []
    if not os.path.isdir(xml_dir):
        return found, totals, problems
    for name in sorted(os.listdir(xml_dir)):
        if not name.endswith(".xml"):
            continue
        path = os.path.join(xml_dir, name)
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as exc:
            problems.append(f"{name}: invalid XML ({exc})")
            continue
        if root.tag == "testsuite":
            suites = [root]
        elif root.tag == "testsuites":
            parent = {child: element for element in root.iter() for child in element}
            suites = [
                element
                for element in root.iter("testsuite")
                if parent.get(element) is None or parent[element].tag != "testsuite"
            ]
        else:
            problems.append(f"{name}: unexpected root element <{root.tag}>")
            continue
        if not suites:
            problems.append(f"{name}: no <testsuite> elements")
            continue
        found = True
        for suite in suites:
            for key in totals:
                totals[key] += int(suite.attrib.get(key, 0) or 0)
    return found, totals, problems


def build_message():
    project = os.environ.get("NOTIFY_PROJECT", "")
    ci = os.environ.get("NOTIFY_CI", "")
    branch = os.environ.get("NOTIFY_BRANCH", "")
    commit = os.environ.get("NOTIFY_COMMIT", "")
    status = os.environ.get("NOTIFY_BUILD_STATUS", "failure")
    run_url = os.environ.get("NOTIFY_RUN_URL", "")
    xml_dir = os.environ.get("JUNIT_XML_DIR", os.path.join("build", "test-results", "test"))
    found, totals, problems = parse_junit_results(xml_dir)
    for problem in problems:
        print(f"warning: {problem}", file=sys.stderr)
    success = status == "success"
    lines = [
        f"{project} — {'SUCCESS' if success else 'FAILURE'}",
        f"CI: {ci}",
        f"Branch: {branch}",
        f"Commit: {commit}",
    ]
    if found:
        passed = max(totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"], 0)
        lines.append(
            f"Tests: {totals['tests']} total · {passed} passed · {totals['failures']} failed · "
            f"{totals['errors']} errors · {totals['skipped']} skipped"
        )
    else:
        lines.append("Tests: not run (no JUnit results)")
        if not success:
            lines.append("Result: build error before tests")
    lines.append(run_url)
    return "\n".join(lines)


def send_message(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        print("Telegram notification skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is not set")
        return 0
    base = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
    timeout = float(os.environ.get("TELEGRAM_TIMEOUT", "15"))
    url = f"{base}/bot{token}/sendMessage"
    payload = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    request = urllib.request.Request(url, data=payload)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        description = ""
        try:
            description = json.loads(exc.read()).get("description", "")
        except (ValueError, OSError):
            pass
        detail = f": {description}" if description else ""
        print(f"Telegram API HTTP error {exc.code}{detail}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"Telegram API request failed: {exc.__class__.__name__}", file=sys.stderr)
        return 1
    try:
        data = json.loads(body)
    except ValueError:
        print("Telegram API returned a non-JSON response", file=sys.stderr)
        return 1
    if not data.get("ok"):
        print(f"Telegram API error {data.get('error_code')}: {data.get('description')}", file=sys.stderr)
        return 1
    print("Telegram notification sent")
    return 0


def main():
    sys.exit(send_message(build_message()))


if __name__ == "__main__":
    main()
