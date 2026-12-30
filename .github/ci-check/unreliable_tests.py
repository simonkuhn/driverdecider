#!/usr/bin/env python3
"""Finds tests that fail without a fault in the code, in the runs of the last days, and keeps a GitHub issue for each.

    env:
      GH_TOKEN: ${{ github.token }}        # the job needs the permissions actions: read, contents: read and issues: write
    run: python3 .github/ci-check/unreliable_tests.py --issues tests.yml build.yml

  WORKFLOW...   the workflow files whose jobs run tests
  --days N      how far back to look (7)
  --issues      open the issues; without it what was found is only printed

What counts:
  same files    a job's step failed, and passed on the same files (run again, or another run of the same files)
  came back     a test failed, its step passed after that, and the test failed again: on the same branch, or on two branches
                that are tested by pushes (trains, main). This can also be a fault that was put in twice
  the machine   the log of a failed job names a cause outside the code: a program killed for want of memory, a full disk, a
                port that is in use, no Simulator, Apple's timestamp service. Or none of its steps failed: the runner was lost

An issue is found again by its title. One that is open gets a comment for new cases; one that was closed is opened again
when the test failed after that. Close it with the fix. Nothing is run again here, and no failure is taken away.

Exit 0, also when something was found: the issue says so. 1: it couldn't be found out. 2: wrong arguments.
Python 3.9 and its standard library.
"""
import argparse
import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

# How the test programs in use name a test that failed: XCTest, xcodebuild's list, cargo, pytest, unittest, this owner's shell tests.
FAILED_TESTS = [re.compile(p) for p in (
    r"error: -\[(?:\w+\.)?(\w+ \w+)\]",
    r"error: (\w+\.test\w+) : ",
    r"^\t(?:-\[)?(\w+[. ]test\w+)(?:\(\))?\]?$",
    r"^test (\S+) \.\.\. FAILED$",
    r"^(?:FAILED|ERROR) (\S+?::\S+)",
    r"^(?:FAIL|ERROR): (test\w+ \([\w.]+\))",
    r"^FAIL {2}(\S.*)$",
)]
# What a log says when it wasn't the code. Only the log of a job that failed is read.
MACHINE = [(re.compile(p), what) for p, what in (
    (r"\bsignal:? 9\b|\bKilled: 9\b|title=out of memory::", "a program was killed (signal 9): for want of memory, or by the test itself"),
    (r"No space left on device", "the disk was full"),
    (r"Address already in use|AddrInUse", "a port was in use"),
    (r"^no iPhone Simulator here|Unable to boot the Simulator|Timeout waiting for screen surfaces", "the Simulator wasn't ready"),
    (r"timestamp was expected but was not found|timestamp service is not available", "Apple's timestamp service didn't answer"),
)]
AT_ONCE = 8         # questions to GitHub at the same time
SEVERAL = 3         # more tests than this in one failed job have one cause: they are named together, by their job
MARK = "<!-- unreliable-test -->"


class Unknown(Exception):
    """Something that couldn't be found out."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def github(env):
    """Returns call(method, path, body=None) -> the decoded answer about this repository, and log(job) -> its text."""
    base = "%s/repos/%s/" % (env.get("GITHUB_API_URL", "https://api.github.com"), env["GITHUB_REPOSITORY"])
    if not base.startswith("https://"):
        raise Unknown("GITHUB_API_URL is not an https address")
    opener = urllib.request.build_opener(NoRedirect)

    def ask(method, path, body=None):
        req = urllib.request.Request(base + path, method=method, data=None if body is None else json.dumps(body).encode())
        req.add_header("Authorization", "Bearer " + env["GH_TOKEN"])
        req.add_header("Accept", "application/vnd.github+json")
        return opener.open(req, timeout=60)

    def call(method, path, body=None):
        try:
            with ask(method, path, body) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise Unknown("GitHub answered %s %s with HTTP %d" % (method, path.split("?")[0], e.code)) from None
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise Unknown("GitHub's answer to %s %s: %s" % (method, path.split("?")[0], e)) from None

    def log(job):
        """The job's log; "" when GitHub no longer has it. It is on another server, which must not get the token."""
        try:
            try:
                with ask("GET", "actions/jobs/%d/logs" % job) as resp:
                    return resp.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    return ""
                there = e.headers.get("Location") or ""
                if e.code not in (302, 307) or not there.startswith("https://"):
                    raise Unknown("GitHub answered for the log of job %d with HTTP %d" % (job, e.code)) from None
            with urllib.request.urlopen(there, timeout=60) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return ""
            raise Unknown("the log of job %d: HTTP %d" % (job, e.code)) from None
        except (OSError, http.client.HTTPException) as e:
            raise Unknown("the log of job %d: %s" % (job, e)) from None
    return call, log


def pages(call, path, key=None):
    """All items of a list that comes in pages."""
    found = []
    for page in range(1, 11):       # GitHub gives no more than 1000
        answer = call("GET", "%s%sper_page=100&page=%d" % (path, "&" if "?" in path else "?", page))
        items = answer[key] if key else answer
        found += items
        if len(items) < 100:
            break
    return found


def read_log(text):
    """(the tests that failed, the causes outside the code) in a job's log."""
    tests, causes = [], []
    for line in text.splitlines():
        line = re.sub(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ", "", line)
        if line.startswith("\x1b[36;1m"):       # the step's own script, which GitHub prints before it runs
            continue
        line = re.sub(r"\x1b\[[0-9;]*m", "", line)
        for pattern in FAILED_TESTS:
            m = pattern.search(line)
            if m:
                name = re.sub(r"^(\w+) (test\w+)$", r"\1.\2", m.group(1).strip())[:150]
                if name not in tests:
                    tests.append(name)
                break
        for pattern, what in MACHINE:
            if what not in causes and pattern.search(line):
                causes.append(what)
    return tests, causes


def workflow_of(run):
    return run["path"].split("/")[-1].split("@")[0]


def files_of(run):
    return (run.get("head_commit") or {}).get("tree_id") or run["id"]


class Job:
    """One time a job ran to its end."""
    def __init__(self, run, job):
        self.workflow, self.name, self.id = workflow_of(run), job["name"], job["id"]
        self.key, self.passed = (self.workflow, self.name), job["conclusion"] == "success"
        self.run, self.attempt, self.url = run["id"], job.get("run_attempt", 1), job["html_url"]
        self.branch, self.at, self.commit = run["head_branch"] or "", job["started_at"], run["head_sha"]
        self.files, self.pushed = files_of(run), run["event"] == "push"
        steps = job.get("steps") or []
        self.step = next((s["name"] for s in steps if s["conclusion"] == "failure"), "")
        self.lost = not self.passed and not self.step       # (GitHub then has no log of it)
        self.good = {s["name"] for s in steps if s["conclusion"] == "success"}
        self.tests, self.causes = [], []

    def did(self, step):
        """The step ran and passed (a job can pass without it, when it was left out)."""
        return step in self.good if step else self.passed

    def names(self):
        """What an issue is about: each test, or the job when there are none or too many to be separate faults."""
        return self.tests if 0 < len(self.tests) <= SEVERAL else ["%s: %s" % (self.name, self.step or "the runner was lost")]


def same_place(before, job):
    """Two failures that a pass between them can connect: on one branch, or on two that are tested by pushes (trains, main)."""
    return before.branch == job.branch or before.pushed and job.pushed


def read_jobs(call, log, workflows, since):
    """The jobs of these workflows since then that find() needs, oldest first, the failed ones with what their log says. GitHub is asked
    for the jobs of a run that passed at once only when it had the files of a failed job, or lies between two failures of a test."""
    failed_runs, passed_runs = [], []
    for workflow in workflows:
        for run in pages(call, "actions/workflows/%s/runs?created=%s" % (
                urllib.parse.quote(workflow), urllib.parse.quote(">" + since.strftime("%Y-%m-%dT%H:%M:%SZ"))), "workflow_runs"):
            if run["status"] == "completed" and run["conclusion"] not in ("skipped", "startup_failure", "action_required"):
                good = run["conclusion"] == "success" and run.get("run_attempt", 1) == 1
                (passed_runs if good else failed_runs).append(run)
    with ThreadPoolExecutor(AT_ONCE) as pool:
        def ask(runs):
            answers = pool.map(lambda run: pages(call, "actions/runs/%d/jobs?filter=all" % run["id"], "jobs"), runs)
            return [Job(run, j) for run, answer in zip(runs, answers) for j in answer if j["conclusion"] in ("success", "failure") and j["started_at"]]
        jobs = ask(failed_runs)
        failed = sorted((job for job in jobs if not job.passed), key=lambda job: (job.at, job.id))
        for job, text in zip(failed, pool.map(lambda job: log(job.id), failed)):
            job.tests, job.causes = read_log(text)
            if job.lost and not job.tests:
                job.causes.append("no step of it failed, most likely the runner was lost")
        files, between, last = {(job.workflow, job.files) for job in failed}, [], {}
        for job in failed:
            for name in job.names():
                before = last.get((job.key, name))
                if before and name in job.tests and same_place(before, job):
                    between.append((job.workflow, before.at, job.at))
                last[job.key, name] = job
        jobs += ask([run for run in passed_runs if (workflow_of(run), files_of(run)) in files
                     or any(w == workflow_of(run) and a < run["updated_at"] and run["created_at"] < b for w, a, b in between)])
    return sorted(jobs, key=lambda j: (j.at, j.id))


def find(jobs):
    """{what an issue is about: [(the job that failed, why it counts)]}"""
    found, by_key, last = defaultdict(list), defaultdict(list), {}
    for job in jobs:
        by_key[job.key].append(job)
    for same in by_key.values():
        for job in same:
            if job.passed:
                continue
            passed = next((p for p in same if p is not job and p.did(job.step) and p.files == job.files), None)
            why = []
            if passed:
                # (a pull request's run tests its branch merged with main, a commit that GitHub doesn't name)
                sure = passed.run == job.run or passed.pushed and job.pushed
                why.append("passed on the same files%s: %s" % ("" if sure else " of the branch (main's may be others)", passed.url))
            why += job.causes
            for name in job.names():
                before = last.get((job.key, name))
                # (without a test's name it is only a step, which fails for many reasons)
                again = None
                if before and name in job.tests and same_place(before, job):
                    again = next((p for p in same if p.did(job.step) and before.at < p.at < job.at
                                  and (before.branch != job.branch or p.branch == job.branch)), None)
                if again:
                    found[name].append((job, "; ".join(["failed before in %s, and passed since: %s" % (before.url, again.url)] + why)))
                elif why:
                    found[name].append((job, "; ".join(why)))
                last[job.key, name] = job
    return found


def title(name):
    return "Unreliable test: " + name


def lines(cases):
    return ["- %s, `%s` on `%s` at %s (%s): %s" % (j.at.replace("T", " ").replace("Z", " UTC"), j.workflow, j.branch, j.commit[:8], j.url, why)
            for j, why in cases]


def report(call, found):
    """Opens, adds to or opens again the issue of each test. Returns what was done, in words."""
    if not found:
        return []
    issues, done = {}, []
    for i in pages(call, "issues?state=all&sort=updated"):
        # (only the workflow's own: somebody else's issue with such a title is left alone)
        if "pull_request" not in i and MARK in (i["body"] or ""):
            issues.setdefault(i["title"], i)
    for name, cases in sorted(found.items()):
        issue = issues.get(title(name))
        if issue is None:
            body = "\n".join([MARK, "This failed without a fault in the code, or it looks so. Found in the runs of the last days:", ""] + lines(cases) + [
                "", "Fix the cause: the machine, where the lines above name it, and else the test. Remove the test if another one checks the same. Running it again until it passes is no fix. Close this "
                    "issue with the fix: it is opened again if the test fails like this after that."])
            made = call("POST", "issues", {"title": title(name), "body": body})
            done.append("%s: opened #%d" % (name, made["number"]))
            continue
        said = issue["body"] + "\n".join(c["body"] or "" for c in pages(call, "issues/%d/comments" % issue["number"]))
        closed = issue["state"] == "closed"
        new = [(j, why) for j, why in cases if j.url not in said and not (closed and j.at <= issue["closed_at"])]
        if not new:
            done.append("%s: #%d has it already" % (name, issue["number"]))
            continue
        if closed:          # (first: with the comment there and the issue still closed, the next run would leave it closed)
            call("PATCH", "issues/%d" % issue["number"], {"state": "open"})
        call("POST", "issues/%d/comments" % issue["number"], {"body": "\n".join(["It failed again:", ""] + lines(new))})
        done.append("%s: %s #%d" % (name, "opened again" if closed else "added to", issue["number"]))
    return done


def main(argv=None, env=None, connect=github, now=None):
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Which tests fail without a fault in the code?")
    parser.add_argument("workflows", nargs="+", metavar="WORKFLOW")
    parser.add_argument("--days", type=float, default=7)
    parser.add_argument("--issues", action="store_true")
    args = parser.parse_args(argv)
    if not 0 < args.days <= 30:
        parser.error("--days: from 0 to 30")
    env = os.environ if env is None else env
    try:
        call, log = connect(env)
        jobs = read_jobs(call, log, args.workflows, (now or datetime.now(timezone.utc)) - timedelta(days=args.days))
        found = find(jobs)
        print("%d jobs failed; %d tests or steps failed without a fault in the code" % (sum(not j.passed for j in jobs), len(found)))
        for name, cases in sorted(found.items()):
            print("\n".join([name] + ["  " + line for line in lines(cases)]))
        for line in report(call, found) if args.issues else []:
            print(line)
    except (Unknown, KeyError, TypeError, ValueError) as e:
        print("::error::can't find out which tests are unreliable: %s: %s" % (type(e).__name__, e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
