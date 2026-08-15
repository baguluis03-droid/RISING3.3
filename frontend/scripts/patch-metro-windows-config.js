#!/usr/bin/env node
'use strict';

/*
 * Metro 0.83.3 can fall back to dynamic import() when loading metro.config.js.
 * On Windows, import('C:\\...') is rejected by Node's ESM loader because the
 * drive letter is parsed as a URL scheme. This idempotent postinstall patch
 * converts the absolute path to a file:// URL only on Windows.
 */
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const targetIndex = process.argv.indexOf('--target');
const target = targetIndex >= 0 && process.argv[targetIndex + 1]
  ? path.resolve(process.argv[targetIndex + 1])
  : path.join(root, 'node_modules', 'metro-config', 'src', 'loadConfig.js');
const checkOnly = process.argv.includes('--check');
const marker = 'RISING_WINDOWS_METRO_FILE_URL_PATCH';
const original = 'const configModule = await import(absolutePath);';
const replacement = `// ${marker}\n        const configImportPath =\n          process.platform === "win32" && path.isAbsolute(absolutePath)\n            ? require("url").pathToFileURL(absolutePath).href\n            : absolutePath;\n        const configModule = await import(configImportPath);`;

if (!fs.existsSync(target)) {
  console.error(`[Rising patch] Metro config loader not found: ${target}`);
  process.exit(1);
}

let source = fs.readFileSync(target, 'utf8');
if (source.includes(marker) && source.includes('pathToFileURL(absolutePath).href')) {
  console.log(`[Rising patch] Metro Windows path compatibility: verified (${path.relative(root, target)})`);
  process.exit(0);
}

if (checkOnly) {
  console.error('[Rising patch] Metro Windows path compatibility patch is missing.');
  process.exit(1);
}

if (!source.includes(original)) {
  console.error('[Rising patch] Metro loader signature is unknown; refusing a blind patch.');
  process.exit(1);
}

source = source.replace(original, replacement);
fs.writeFileSync(target, source, 'utf8');
const verified = fs.readFileSync(target, 'utf8');
if (!verified.includes(marker) || verified.includes(original)) {
  console.error('[Rising patch] Metro Windows path compatibility verification failed.');
  process.exit(1);
}
console.log(`[Rising patch] Metro Windows path compatibility: patched (${path.relative(root, target)})`);
