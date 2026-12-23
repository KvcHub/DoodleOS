// DoodleOS Passwords in Chromium. The page never chooses which site it is: that's the address Chromium itself
// gives for the tab (sender.url), and the computer only answers for logins saved for exactly that site.
const HOST = 'org.doodleos.passwords';
const ask = msg => new Promise(ok => chrome.runtime.sendNativeMessage(HOST, msg, r => ok(chrome.runtime.lastError ? { error: 'DoodleOS Passwords isn’t reachable.' } : r || {})));
chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (sender.id !== chrome.runtime.id || !sender.tab || sender.frameId !== 0 || !sender.url) return;
  const what = { find: 'find', fill: 'fill', unlock: 'open' }[m.what];
  if (!what) return;
  ask({ what, url: sender.url, id: m.id ? String(m.id) : undefined }).then(reply);
  return true;
});
