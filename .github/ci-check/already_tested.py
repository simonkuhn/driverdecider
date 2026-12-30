#!/usr/bin/env python3
"""Did this job's tests already pass on the same files? A job asks this before its tests and leaves them out if so.

    - uses: actions/checkout@v4
    - id: same
      env:
        GH_TOKEN: ${{ github.token }}      # the job needs the permissions contents: read and actions: read
      # (a failure here gives no answer, and then the tests run)
      run: python3 .github/ci-check/already_tested.py --job test --step "Unit tests" >> "$GITHUB_OUTPUT" || echo "::warning::no answer"
    - name: Unit tests
      if: steps.same.outputs.run == ''
      run: ...

  --job NAME      the job that ran the tests, by the name GitHub shows (a matrix job: "site (webkit)")
  --step NAME     its step with the tests. A job that left them out doesn't count: only tests that ran do
  --labels JSON   only a job that asked for a runner with all these labels counts: '["self-hosted","fast-mac"]'
  --hours N       how old the result may be (24): after that the runner's tools may be others
  --except PATH   a file, or a folder with a / at its end, that the tests don't read: it may differ. May be repeated

Prints "run=ID", the run of this workflow in which they passed, or "run=" when the tests have to run. Why goes to stderr.
Every file outside --except must be the same, the workflow's own file always. The tests always run when the run was started
by hand or again ("Re-run jobs"), when they failed on the same files since they passed, and when anything can't be found
out. Exit 0; 2: wrong arguments.

A push tested exactly its commit. A pull request's run tested its branch merged with main, a commit that GitHub doesn't
name: it counts only when the branch had all of main, because the merge then has the branch's own files. (GitHub doesn't
say either which branch a pull request was for when it ran: one that was for another branch than main isn't noticed.)
Python 3.9 (macOS) and its standard library.
"""
import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone


class Unknown(Exception):
    """Something that couldn't be found out: the tests run."""


def say(text):
    print(text, file=sys.stderr)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def github(env):
    """Returns get(path) -> the decoded answer about this repository."""
    base = "%s/repos/%s/" % (env.get("GITHUB_API_URL", "https://api.github.com"), env["GITHUB_REPOSITORY"])
    if not base.startswith("https://"):
        raise Unknown("GITHUB_API_URL is not an https address")
    opener = urllib.request.build_opener(NoRedirect)

    def get(path):
        req = urllib.request.Request(base + path)
        req.add_header("Authorization", "Bearer " + env["GH_TOKEN"])
        req.add_header("Accept", "application/vnd.github+json")
        try:
            with opener.open(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise Unknown("GitHub answered %s with HTTP %d" % (path.split("?")[0], e.code)) from None
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise Unknown("GitHub's answer to %s: %s" % (path.split("?")[0], e)) from None
    return get


def git(*args):
    try:
        p = subprocess.run(["git"] + list(args), capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Unknown("git %s: %s" % (args[0], e)) from None
    if p.returncode != 0:
        raise Unknown("git %s failed (exit %d): %s" % (args[0], p.returncode, p.stderr.decode("utf-8", "replace").strip()[-300:]))
    return p.stdout.decode("utf-8", "surrogateescape")


def files_here():
    """{path: (mode, id)} of the commit that is checked out."""
    found = {}
    for line in git("ls-tree", "-r", "-z", "--full-tree", "HEAD").split("\0"):
        if line:
            about, path = line.split("\t", 1)
            mode, _, sha = about.split()
            found[path] = (mode, sha)
    if not found:
        raise Unknown("the checkout has no files")
    return found


def files_of(get, commit):
    tree = get("git/trees/%s?recursive=1" % commit)
    if tree["truncated"]:
        raise Unknown("GitHub lists only a part of the files")
    return {f["path"]: (f["mode"], f["sha"]) for f in tree["tree"] if f["type"] != "tree"}


def differs(here, there, excepted):
    """The first path that is not the same and counts, or None."""
    for path in sorted(set(here) | set(there)):
        if here.get(path) != there.get(path) and not any(path == e or e.endswith("/") and path.startswith(e) for e in excepted):
            return path
    return None


def base_of(env, event):
    """The commit of main that this run's commit was made on, or None."""
    if env["GITHUB_EVENT_NAME"] == "push":
        before = event.get("before") or ""
        return before if re.fullmatch(r"[0-9a-f]{40}", before) and set(before) != {"0"} else None
    # a pull request's commit is a merge, main first
    parents = re.findall(r"^parent ([0-9a-f]{40})$", git("cat-file", "commit", "HEAD").split("\n\n", 1)[0], re.M)
    return parents[0] if len(parents) == 2 else None


def verdict(get, run, args):
    """"success" or "failure": how the tests ended in that run. None: they didn't run, or haven't ended."""
    for job in get("actions/runs/%d/jobs?per_page=100" % run)["jobs"]:
        if job["name"] == args.job and set(args.labels) <= set(job["labels"]):
            for step in job["steps"]:
                if step["name"] == args.step and step["conclusion"] in ("success", "failure"):
                    return "failure" if job["conclusion"] == "failure" else step["conclusion"] if job["conclusion"] == "success" else None
    return None


def find(args, env, connect=github, now=None):
    """The id of the run that tested the same files, or None."""
    if env["GITHUB_EVENT_NAME"] not in ("push", "pull_request"):
        say("not started by a push or a pull request: the tests run")
        return None
    if env["GITHUB_RUN_ATTEMPT"] != "1":
        say("run again on request: the tests run")
        return None
    repo = env["GITHUB_REPOSITORY"]
    match = re.match(re.escape(repo) + r"/(\.github/workflows/([^/@]+))@", env["GITHUB_WORKFLOW_REF"])
    if not match:
        raise Unknown("GITHUB_WORKFLOW_REF can't be read: %s" % env["GITHUB_WORKFLOW_REF"])
    workflow, name = match.groups()
    if any(workflow == e or e.endswith("/") and workflow.startswith(e) for e in args.excepted):
        raise Unknown("--except may not name the workflow itself")
    with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        event = json.load(f)
    get = connect(env)
    here = files_here()
    base = base_of(env, event)
    since = (now or datetime.now(timezone.utc)) - timedelta(hours=args.hours)
    runs = get("actions/workflows/%s/runs?per_page=50&created=%s" % (
        urllib.parse.quote(name), urllib.parse.quote(">" + since.strftime("%Y-%m-%dT%H:%M:%SZ"))))["workflow_runs"]
    compared = {}
    for run in runs:
        commit = run["head_sha"]
        if (str(run["id"]) == env["GITHUB_RUN_ID"] or run["event"] not in ("push", "pull_request", "workflow_dispatch")
                or (run["head_repository"] or {}).get("full_name") != repo):
            continue
        if commit not in compared:
            compared[commit] = differs(here, files_of(get, commit), args.excepted)
        if compared[commit] is not None:
            say("run %d: %s is another" % (run["id"], compared[commit]))
            continue
        ended = verdict(get, run["id"], args)
        if ended is None:
            say("run %d: the same files, but these tests didn't run there" % run["id"])
        elif ended == "failure":
            say("run %d: the same files, and these tests failed: they run" % run["id"])
            return None
        elif run["event"] == "pull_request" and (base is None or get("compare/%s...%s" % (base, commit))["behind_by"] != 0):
            say("run %d: its branch didn't have all of main, so it tested other files" % run["id"])
        else:
            say("::notice::%s passed on the same files in run %d: not run again" % (args.job, run["id"]))
            return run["id"]
    say("no run of the last %g hours passed these tests on the same files: they run" % args.hours)
    return None


def main(argv=None, env=None, connect=github, now=None):
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Did these tests already pass on the same files?")
    parser.add_argument("--job", required=True)
    parser.add_argument("--step", required=True)
    parser.add_argument("--labels", default="[]")
    parser.add_argument("--hours", type=float, default=24)
    parser.add_argument("--except", dest="excepted", action="append", default=[])
    args = parser.parse_args(argv)
    if not 0 < args.hours <= 24 * 30:
        parser.error("--hours: from 0 to 720")
    try:
        args.labels = json.loads(args.labels)
    except ValueError:
        args.labels = None
    if not isinstance(args.labels, list) or not all(isinstance(l, str) for l in args.labels):
        parser.error("--labels: a JSON list of names")
    if not all(args.excepted):
        parser.error("--except: empty")
    try:
        run = find(args, os.environ if env is None else env, connect, now)
    except Unknown as e:
        say("::warning::can't look for an earlier result, so the tests run: %s" % e)
        run = None
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as e:
        say("::warning::can't look for an earlier result, so the tests run: %s: %s" % (type(e).__name__, e))
        run = None
    print("run=%s" % (run or ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
