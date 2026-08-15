#!/usr/bin/env node
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const root = path.resolve(__dirname, '..');
const expoCli = path.join(root, 'node_modules', 'expo', 'bin', 'cli');
if (!fs.existsSync(expoCli)) {
  console.error(`Expo CLI entrypoint not found: ${expoCli}. Run npm ci before prebuild verification.`);
  process.exit(1);
}

const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'rising-prebuild-'));
const ignored = new Set(['node_modules', 'dist', '.expo', 'android', 'ios']);

function cleanupTempDirectory() {
  const nodeModulesLink = path.join(temp, 'node_modules');
  try {
    if (fs.existsSync(nodeModulesLink)) fs.unlinkSync(nodeModulesLink);
  } catch (error) {
    // A Windows junction can briefly remain busy after Expo exits. The full
    // directory cleanup below retries transient filesystem locks.
  }

  try {
    fs.rmSync(temp, {
      recursive: true,
      force: true,
      maxRetries: 12,
      retryDelay: 250,
    });
  } catch (error) {
    const code = error && typeof error === 'object' ? error.code : undefined;
    if (['EBUSY', 'EPERM', 'ENOTEMPTY'].includes(code)) {
      console.warn(`Android prebuild passed, but Windows kept the temporary directory locked: ${temp} (${code}).`);
      return;
    }
    throw error;
  }
}

function copyTree(source, target) {
  fs.mkdirSync(target, { recursive: true });
  for (const entry of fs.readdirSync(source, { withFileTypes: true })) {
    if (ignored.has(entry.name)) continue;
    const from = path.join(source, entry.name);
    const to = path.join(target, entry.name);
    if (entry.isDirectory()) copyTree(from, to);
    else if (entry.isFile()) fs.copyFileSync(from, to);
  }
}

try {
  copyTree(root, temp);
  fs.symlinkSync(path.join(root, 'node_modules'), path.join(temp, 'node_modules'), process.platform === 'win32' ? 'junction' : 'dir');
  // Invoke Expo through the current Node executable instead of spawning expo.cmd.
  // Windows cannot reliably execute .cmd files through spawnSync without a shell.
  const result = spawnSync(process.execPath, [expoCli, 'prebuild', '--platform', 'android', '--no-install', '--clean'], {
    cwd: temp,
    stdio: 'inherit',
    env: { ...process.env, CI: '1' },
  });
  if (result.error) {
    console.error(`Unable to start Expo prebuild: ${result.error.message}`);
    process.exit(1);
  }
  if (result.status !== 0) {
    console.error(`Expo Android prebuild exited with code ${String(result.status)}.`);
    process.exit(Number.isInteger(result.status) && result.status > 0 ? result.status : 1);
  }
  const required = [
    'android/gradlew',
    'android/settings.gradle',
    'android/app/build.gradle',
    'android/app/src/main/AndroidManifest.xml',
  ];
  const missing = required.filter((item) => !fs.existsSync(path.join(temp, item)));
  if (missing.length) {
    console.error(`Android prebuild incomplete: ${missing.join(', ')}`);
    process.exit(1);
  }
  console.log('Android prebuild verification passed.');
} finally {
  cleanupTempDirectory();
}
