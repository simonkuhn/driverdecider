/**
 * Driver Decider: tell GitHub to update the site when this sheet changes.
 *
 * Install (once, by the sheet's owner): Extensions > Apps Script, paste this file, save.
 * Project Settings > Script properties > add GITHUB_TOKEN = a fine-grained GitHub token that can only
 * read and write Actions on simonkuhn/driverdecider. Then run setUp once and allow the permissions it asks for.
 * The pings stop when the token ends (30 days after it was made, unless you choose another time): README.md, "When the
 * sheet stops pinging", has a link that fills in the form for a new one.
 *
 * After an edit it waits a minute (so a burst of edits makes one update), then starts the
 * "Update from the Google Sheet" workflow. The sheet also gets a Driver Decider > Update site now menu.
 * Anyone who can edit the sheet can open this script and its properties, so the token must only allow Actions.
 */
const REPO = 'simonkuhn/driverdecider';
const WORKFLOW = 'sheet-sync.yml';

function setUp() {
  for (const t of ScriptApp.getProjectTriggers()) ScriptApp.deleteTrigger(t);
  ScriptApp.newTrigger('onSheetChange').forSpreadsheet(SpreadsheetApp.getActive()).onChange().create();
  ScriptApp.newTrigger('onSheetChange').forSpreadsheet(SpreadsheetApp.getActive()).onEdit().create();
  updateSiteNow();
}

function onOpen() {
  SpreadsheetApp.getUi().createMenu('Driver Decider').addItem('Update site now', 'updateSiteNow').addToUi();
}

// An edit: start the update a minute from now, unless one is already waiting.
function onSheetChange() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(10000)) return;
  try {
    const waiting = ScriptApp.getProjectTriggers().some((t) => t.getHandlerFunction() === 'pingGitHub');
    if (!waiting) ScriptApp.newTrigger('pingGitHub').timeBased().after(60 * 1000).create();
  } finally {
    lock.releaseLock();
  }
}

function updateSiteNow() {
  const ok = pingGitHub();
  SpreadsheetApp.getActive().toast(ok ? 'The site will update in about two minutes.' : 'Could not reach GitHub. Check the GITHUB_TOKEN script property.', 'Driver Decider');
}

function pingGitHub() {
  for (const t of ScriptApp.getProjectTriggers()) if (t.getHandlerFunction() === 'pingGitHub') ScriptApp.deleteTrigger(t);
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) return false;
  const r = UrlFetchApp.fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: 'post',
    contentType: 'application/json',
    headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' },
    payload: JSON.stringify({ ref: 'main' }),
    muteHttpExceptions: true,
  });
  return r.getResponseCode() === 204;
}
