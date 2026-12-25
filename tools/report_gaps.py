"""Keep the "Missing data on the site" GitHub issue in step with data/gaps.json.

    GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python3 tools/report_gaps.py [import-error.txt]

- Opens the issue (assigned to the repository owner) when something is missing, and closes it when nothing is.
- Adds a comment, which GitHub emails about, only when new gaps appear, the sheet could not be used or its pings
  stopped (ping_check.py); otherwise it only updates the issue text, so a sheet that stays the same sends nothing.
"""
import json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
import ping_check

TITLE = 'Missing data on the site'
API = 'https://api.github.com/repos/' + os.environ.get('GITHUB_REPOSITORY', '')
MARK = '<!-- gaps:'


def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN'], 'Accept': 'application/vnd.github+json',
                 'Content-Type': 'application/json', 'User-Agent': 'driverdecider-sheet-sync'})
    with urllib.request.urlopen(req) as r:
        t = r.read()
        return json.loads(t) if t else None


def line(g):
    where = f' ({g["tab"]} tab, row {g["row"]})' if 'tab' in g else f' (row {g["row"]})' if 'row' in g else f' (card {g["card"]})' if 'card' in g else ''
    return f'- **{g["car"]}**{where}: {g["what"]}'


def main():
    err = ''
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]): err = open(sys.argv[1]).read().strip()
    gaps = json.load(open('data/gaps.json')) if os.path.exists('data/gaps.json') else []
    keys = sorted({line(g) for g in gaps})
    slow = ping_check.warning()
    issue = next((i for i in call('GET', '/issues?state=open&per_page=100&creator=github-actions%5Bbot%5D')
                  if i['title'] == TITLE and 'pull_request' not in i), None)
    old = {'keys': [], 'err': ''}
    if issue and MARK in (issue.get('body') or ''):
        try: old = json.loads(issue['body'].split(MARK, 1)[1].split(' -->', 1)[0])
        except ValueError: pass
    if not keys and not err and not slow:
        if issue:
            again = ' The sheet pings the site again, so edits go live within minutes.' if old.get('slow') else ''
            call('POST', f'/issues/{issue["number"]}/comments', {'body': 'Nothing is missing any more.' + again})
            call('PATCH', f'/issues/{issue["number"]}', {'state': 'closed'})
        return
    body = ''
    if err:
        body += f'> [!WARNING]\n> **The latest change to the sheet is not on the site.** {err}\n> The site keeps its last good version until the sheet is fixed.\n\n'
    if slow: body += f'> [!WARNING]\n> {slow}\n\n'
    if keys:
        body += 'These cells are empty in the Google Sheet, or these rows and cards could not go on the site. Fill them in the sheet; ' \
                f'the site picks them up {"with its daily check" if slow else "within a few minutes"}.\n\n' + '\n'.join(keys) + '\n'
    body += f'\n{MARK}{json.dumps({"keys": keys, "err": err, "slow": bool(slow)})} -->\n'
    new = [k for k in keys if k not in old['keys']]
    if not issue:
        owner = os.environ['GITHUB_REPOSITORY'].split('/')[0]
        call('POST', '/issues', {'title': TITLE, 'body': body, 'assignees': [owner]})
        return
    if body != issue.get('body'):
        call('PATCH', f'/issues/{issue["number"]}', {'body': body})
    note = []
    if err and err != old.get('err'): note.append(f'The latest change to the sheet is not on the site: {err}')
    if slow and not old.get('slow'): note.append(slow)
    if new: note.append('Newly missing:\n' + '\n'.join(new))
    if note: call('POST', f'/issues/{issue["number"]}/comments', {'body': '\n\n'.join(note)})


if __name__ == '__main__':
    main()
