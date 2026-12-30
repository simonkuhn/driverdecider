#!/usr/bin/env python3
"""Checks a repository's GitHub Actions workflows for five problems that kept coming back (2026-12-25):

  runner    a job runs on GitHub's machines, not on the owner's own runners
  every-run a job does something expensive on every run (makes or wipes a simulator, downloads a platform,
            builds from nothing in a folder that is thrown away)
  repeat    the same tests run again for the same change: on main after the pull request or train tested it,
            for every push while an older run still goes, or on a Mac for a pull request that is still a draft
  unrelated tests run whatever the change touched (no paths filter)
  storage   a job stores files (upload-artifact) without saying for how long: GitHub keeps them 90 days and bills them

    python3 check_workflows.py [--public] [--known FILE] [--write-known] [REPOSITORY]

A finding fails the check (exit 1) unless FILE lists it (one "file rule job" line each): those were there when
the check arrived and are only counted. --write-known writes FILE from what is found now. A workflow may keep
one on purpose with a comment that says why:   # ci-check: allow RULE: the reason
--public is for a public repository, which stays on GitHub's machines: the runner rule is not checked.
Exit 0: nothing new; 1: findings; 2: it could not be checked.
"""
import os
import re
import sys

RULES = ("runner", "every-run", "repeat", "unrelated", "storage")
GITHUB_MACHINES = re.compile(r"\b(ubuntu|macos|windows)-[\w.-]+")
UPLOAD = re.compile(r"^\s*(-\s+)?['\"]?uses['\"]?\s*:\s*['\"]?actions/upload-artifact@")
RETENTION = re.compile(r"^\s*['\"]?retention-days['\"]?\s*:\s*['\"]?([1-9]|\$\{\{)")
MAC = re.compile(r"\b(minilla|megalon|fast-mac|xcode|macos)\b", re.I)
EVERY_RUN = [
    (re.compile(r"simctl\s+(create|erase)\b"), "makes or wipes a simulator"),
    (re.compile(r"-downloadPlatform\b"), "downloads a platform"),
    (re.compile(r"xcodebuild\b[^\n]*\sclean\b"), "cleans before it builds"),
    (re.compile(r"-derivedDataPath\s+\S*(runner\.temp|RUNNER_TEMP)"), "builds in a folder that is thrown away"),
    (re.compile(r"rm\s+-rf?\s+\S*DerivedData"), "deletes the build folder"),
]
# What finds an earlier result: the shared script, Tethys' plan of its build, or a job named `tested` that others wait for.
LOOKS_FOR_A_RESULT = re.compile(r"already_tested\.py\s+--job|build-plan\.py|needs\.tested\.outputs")
ALLOW = re.compile(r"^[ \t]*#[ \t]*ci-check:[ \t]*allow[ \t]+([\w-]+)[ \t]*:[ \t]*(\S.*)$", re.M)


def indent(line):
    return len(line) - len(line.lstrip(" "))


def block(lines, key, depth):
    """The lines of the mapping entry `key` at this indentation, its own line first; [] when there is none."""
    for i, line in enumerate(lines):
        if indent(line) == depth and re.match(r"['\"]?%s['\"]?\s*:" % re.escape(key), line.strip()):
            out = [line]
            for more in lines[i + 1:]:
                if more.strip() and not more.lstrip().startswith("#") and indent(more) <= depth:
                    break
                out.append(more)
            return out
    return []


def keys(lines, depth):
    return [m.group(1) for line in lines if indent(line) == depth
            for m in [re.match(r"\s*['\"]?([\w.-]+)['\"]?\s*:", line)] if m]


def stored_without_limit(body):
    """How many upload-artifact steps of a job have no retention-days."""
    n = 0
    for i, line in enumerate(body):
        if not UPLOAD.match(line):
            continue
        # The step: from its "- " line to the next line that is not further in than that dash.
        start = i
        while start > 0 and not (re.match(r"\s*-\s", body[start]) and (start == i or indent(body[start]) < indent(line))):
            start -= 1
        step = [body[start]]
        for more in body[start + 1:]:
            if more.strip() and not more.lstrip().startswith("#") and indent(more) <= indent(body[start]):
                break
            step.append(more)
        n += not any(RETENTION.match(l) for l in step)
    return n


def check(name, text, public=False):
    """The findings of one workflow, as (rule, job, what)."""
    lines = [l for l in text.split("\n")]
    allowed = {m.group(1) for m in ALLOW.finditer(text)}
    found = [("allow", "-", "an allow comment names %s, which is not a rule (%s)" % (a, ", ".join(RULES)))
             for a in sorted(allowed - set(RULES))]

    def add(rule, job, what):
        if rule not in allowed:
            found.append((rule, job, what))

    on = block(lines, "on", 0) or block(lines, "true", 0)
    head = on[0].split(":", 1)[1] if on else ""
    under = [l for l in on[1:] if l.strip() and not l.lstrip().startswith("#")]
    if under and not any(indent(l) == 2 for l in under):
        raise ValueError("%s: what starts it could not be read (the lines under on: should be indented by two spaces)" % name)
    events = {}
    for event in ("push", "pull_request", "pull_request_target"):
        body = block(on[1:], event, 2) if on else []
        listed = any(re.match(r"  -\s*['\"]?%s['\"]?\s*(#.*)?$" % event, l) for l in on[1:])
        if body or listed or re.search(r"\b%s\b(?!_)" % event, head):
            events[event] = "\n".join(body)
    tested = [e for e in events]
    jobs = block(lines, "jobs", 0)
    names = keys(jobs[1:], 2) if jobs else []
    if re.search(r"^(on|['\"]on['\"]|true)\s*:", text, re.M) and re.search(r"^jobs\s*:", text, re.M) and not names:
        raise ValueError("%s: its jobs could not be read (they should be indented by two spaces)" % name)
    if not names:
        return found

    top = "\n".join(l for l in lines if l not in jobs)
    for event, body in events.items():
        if not re.search(r"^\s*paths(-ignore)?\s*:", body, re.M) and not re.search(r"changed|paths-filter", text):
            add("unrelated", "-", "on %s it runs whatever the change touched: give it paths, or a job that looks at what changed" % event)
    if tested and not re.search(r"^concurrency\s*:", top, re.M) and not all(block(block(jobs[1:], n, 2)[1:], "concurrency", 4) for n in names):
        add("repeat", "-", "no concurrency group: an older run goes on after a newer push")
    push = events.get("push")
    if push is not None:
        listed = "\n".join(l for l in block(push.split("\n"), "branches", 4) if not l.lstrip().startswith("#"))
        many = re.search(r"\[[^\]]*,", listed) or len(re.findall(r"^\s*-\s", listed, re.M)) > 1
        everywhere = re.search(r"['\"]\*\*?['\"]", listed) or not listed and not re.search(r"^\s*(tags|branches-ignore)\s*:", push, re.M)
        if everywhere or re.search(r"\bmain\b", listed) and (len(events) > 1 or many):
            if not LOOKS_FOR_A_RESULT.search("\n".join(l for l in lines if not l.lstrip().startswith("#"))):
                add("repeat", "-", "it runs for a branch or pull request and again on main: main should use the earlier result "
                                   "(already_tested.py beside this script finds it)")
    for n in names:
        body = block(jobs[1:], n, 2)
        job = "\n".join(body)
        runs = "\n".join(block(body[1:], "runs-on", 4))
        if not public and runs and (GITHUB_MACHINES.search(runs) or "self-hosted" not in runs and "fromJSON(needs" not in runs.replace(" ", "")):
            add("runner", n, "runs on GitHub's machines: %s" % " ".join(runs.split(":", 1)[1].split()))
        for pattern, what in EVERY_RUN:
            if pattern.search(job):
                add("every-run", n, what + " on every run")
        stored = stored_without_limit(body)
        if stored:
            add("storage", n, "%d upload-artifact step(s) without retention-days: GitHub keeps the files 90 days and bills them" % stored)
        if ("pull_request" in events or "pull_request_target" in events) and MAC.search(runs) and "draft" not in job and "draft" not in top:
            add("repeat", n, "builds on a Mac for a pull request that is still a draft")
    return found


def main(argv):
    argv = list(argv)
    known_file = None
    if "--known" in argv:
        i = argv.index("--known")
        if i + 1 >= len(argv):
            print("--known takes a file", file=sys.stderr)
            return 2
        known_file = argv[i + 1]
        del argv[i + 1]
        if "--known" in argv[i + 1:]:
            print("--known is given twice", file=sys.stderr)
            return 2
    args = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--")}
    if flags - {"--public", "--known", "--write-known"} or len(args) > 1:
        print(__doc__, file=sys.stderr)
        return 2
    root = args[0] if args else "."
    folder = os.path.join(root, ".github", "workflows")
    if not os.path.isdir(folder):
        print("there is no folder %s: is this the top of the repository?" % folder, file=sys.stderr)
        return 2
    findings = []
    try:
        for name in sorted(os.listdir(folder)):
            if name.endswith((".yml", ".yaml")):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    for rule, job, what in check(name, f.read(), "--public" in flags):
                        findings.append(("%s %s %s" % (name, rule, job), what))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print("couldn't read the workflows: %s" % e, file=sys.stderr)
        return 2
    if "--write-known" in flags:
        if not known_file:
            print("--write-known needs --known FILE", file=sys.stderr)
            return 2
        try:
            with open(known_file, "w", encoding="utf-8") as f:
                f.write("# Workflow problems that were here when the check arrived (check_workflows.py). Take a line out when it is fixed.\n")
                f.write("".join(sorted({k + "\n" for k, _ in findings})))
        except OSError as e:
            print("couldn't write %s: %s" % (known_file, e), file=sys.stderr)
            return 2
        print("%d known findings written to %s" % (len(findings), known_file))
        return 0
    known = set()
    if known_file:
        try:
            with open(known_file, encoding="utf-8") as f:
                known = {l.strip() for l in f if l.strip() and not l.startswith("#")}
        except OSError as e:
            print("couldn't read %s: %s" % (known_file, e), file=sys.stderr)
            return 2
    new = [(k, w) for k, w in findings if k not in known]
    for k, w in findings:
        print("%s %s: %s" % ("known" if k in known else "NEW  ", k, w))
    gone = sorted(known - {k for k, _ in findings})
    for k in gone:
        print("fixed %s: take it out of %s" % (k, known_file))
    print("%d new, %d known, %d fixed" % (len(new), len(findings) - len(new), len(gone)))
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
