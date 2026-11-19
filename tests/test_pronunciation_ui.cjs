const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function createApp() {
  const elements = new Map(), requests = [], calls = [];
  function element(selector) {
    if (!elements.has(selector)) {
      const listeners = {};
      elements.set(selector, {
        value: '', textContent: '', innerHTML: '', disabled: false,
        classList: {add() {}, remove() {}, toggle() {}},
        addEventListener(type, handler) {
          listeners[type] = listeners[type] || [];
          listeners[type].push(handler);
        },
        dispatchEvent(event) { for (const handler of listeners[event.type] || []) handler(event); },
        querySelectorAll() { return []; },
      });
    }
    return elements.get(selector);
  }
  const context = vm.createContext({
    document: {querySelector: element, querySelectorAll: () => []},
    Event: class { constructor(type) { this.type = type; } },
    fetch: async (url, options = {}) => {
      calls.push(url);
      let data = [];
      if (url.endsWith('/audio/generate-voicevox')) {
        requests.push(JSON.parse(options.body));
        data = {filename: 'test.wav', credit: 'test'};
      }
      return {ok: true, status: 200, json: async () => data};
    },
    setTimeout: () => 1, clearTimeout() {}, setInterval, clearInterval,
    URL, FormData, confirm: () => true,
  });
  vm.runInContext(fs.readFileSync(path.join('app', 'static', 'app.js'), 'utf8'), context);
  vm.runInContext('activeProject={id:1};voicevoxAvailable=true', context);
  element('#voicevox-style').value = '1';
  element('#voicevox-speed').value = '1.1';
  return {element, requests, calls};
}

test('manual pronunciation is used without changing the script; script changes invalidate it', async () => {
  const {element, requests, calls} = createApp();
  const script = element('#script-content'), candidate = element('#pronunciation-content');
  script.value = '凍雨について。';
  candidate.value = 'とううについて。';
  candidate.dispatchEvent({type: 'input'});
  await element('#generate-voicevox-audio').onclick({currentTarget: element('#generate-voicevox-audio')});
  assert.equal(requests[0].content, 'とううについて。');
  assert.equal(script.value, '凍雨について。');
  assert.equal(calls.some(url => url.includes('/script/pronunciation')), false);

  script.value = '細氷について。';
  script.dispatchEvent({type: 'input'});
  assert.equal(candidate.value, '');
  await element('#generate-voicevox-audio').onclick({currentTarget: element('#generate-voicevox-audio')});
  assert.equal(requests[1].content, '細氷について。');

  candidate.value = 'さいひょうについて。';
  candidate.dispatchEvent({type: 'input'});
  script.value = '別の台本';
  await element('#generate-voicevox-audio').onclick({currentTarget: element('#generate-voicevox-audio')});
  assert.equal(requests.length, 2);
  assert.match(element('#toast').textContent, /台本が変更/);
});

test('importing a script invalidates a manually pasted pronunciation', async () => {
  const {element} = createApp();
  element('#script-content').value = '元の台本';
  element('#pronunciation-content').value = '読み候補';
  element('#pronunciation-content').dispatchEvent({type: 'input'});
  element('#script-json-file').files = [{text: async () => JSON.stringify({content: '新しい台本'})}];
  await element('#script-import-form').onsubmit({preventDefault() {}, target: {reset() {}}});
  assert.equal(element('#script-content').value, '新しい台本');
  assert.equal(element('#pronunciation-content').value, '');
});
