'use strict';

const fs = require('fs');
const crypto = require('crypto');

const RULES_PATH = process.env.CMD_GUARD_RULES || '/opt/install-guard/rules.json';
const deprecated = {
  'expo-av*': { reason: 'expo-av is deprecated', alternate: 'expo-audio / expo-video' },
  'expo-barcode-scanner*': { reason: 'deprecated', alternate: 'expo-camera' },
  'expo-background-fetch*': { reason: 'deprecated', alternate: 'expo-background-task' },
  'expo-file-system/legacy*': { reason: 'deprecated', alternate: 'expo-file-system' },
};

const DEFAULT_LIST = {};
for (const [target, metadata] of Object.entries(deprecated)) {
  DEFAULT_LIST[`npm install ** ${target} **`] = { allowed: false, ...metadata };
  DEFAULT_LIST[`npm i ** ${target} **`] = { allowed: false, ...metadata };
  DEFAULT_LIST[`npx expo install ** ${target} **`] = { allowed: false, ...metadata };
  // Yarn is not the project package manager, but stale/manual commands remain guarded.
  DEFAULT_LIST[`yarn add ** ${target} **`] = { allowed: false, ...metadata };
  DEFAULT_LIST[`yarn expo install ** ${target} **`] = { allowed: false, ...metadata };
}

function isFlatList(parsed) {
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return false;
  const values = Object.values(parsed);
  return values.length > 0 && values.every((value) => value && typeof value === 'object' && typeof value.allowed === 'boolean');
}

function loadRules() {
  try {
    const parsed = JSON.parse(fs.readFileSync(RULES_PATH, 'utf8'));
    if (isFlatList(parsed)) return { list: parsed, source: 'injected' };
  } catch (_error) {
    // Missing or malformed injected rules fall back to the baked safe list.
  }
  return { list: DEFAULT_LIST, source: 'baked' };
}

function maybeLogSource(list, source) {
  if (!process.env.CMD_GUARD_DEBUG) return;
  const sha = crypto.createHash('sha256').update(JSON.stringify(list)).digest('hex').slice(0, 8);
  console.error(`cmd-guard: rules source=${source} sha=${sha}`);
}

module.exports = { loadRules, maybeLogSource };
