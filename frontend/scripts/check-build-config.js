#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '..');
const failures = [];
const passes = [];
const readJson = (name) => JSON.parse(fs.readFileSync(path.join(root, name), 'utf8'));
const check = (ok, label, detail = '') => {
  (ok ? passes : failures).push(`${label}${detail ? ` — ${detail}` : ''}`);
};

const pkg = readJson('package.json');
const lock = readJson('package-lock.json');
const app = readJson('app.json');
const npmrc = fs.readFileSync(path.join(root, '.npmrc'), 'utf8');
const tsconfig = readJson('tsconfig.json');
const eslintText = fs.readFileSync(path.join(root, 'eslint.config.js'), 'utf8');
const expo = app.expo || {};
const rootLock = lock.packages && lock.packages[''];
const gitignoreText = fs.readFileSync(path.resolve(root, '../.gitignore'), 'utf8');

function pngDimensions(filePath) {
  const data = fs.readFileSync(filePath);
  const signature = data.subarray(0, 8).toString('hex');
  if (signature !== '89504e470d0a1a0a' || data.length < 24) return null;
  return { width: data.readUInt32BE(16), height: data.readUInt32BE(20) };
}
function validExpoColor(value) {
  return /^#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?$/.test(String(value || ''));
}

check(pkg.version === expo.version && pkg.version === lock.version && pkg.version === rootLock?.version,
  'Version alignment', `${pkg.version} / ${expo.version} / ${lock.version}`);
check(pkg.version === '3.0.67', 'F6D3.2 application version', pkg.version);
check(pkg.packageManager === 'npm@10.9.2', 'Package manager pin', pkg.packageManager);
check(pkg.engines?.node === '>=20.19.0 <23' && pkg.engines?.npm === '>=10 <11', 'Node/npm engine range');
check(expo.ios?.buildNumber === '67' && expo.android?.versionCode === 67, 'Mobile build numbers', `iOS ${expo.ios?.buildNumber}; Android ${expo.android?.versionCode}`);
check(expo.name === 'Rising Star: Music Mogul', 'Application name', String(expo.name));
check(expo.slug === 'rising-star-music-mogul', 'Expo slug', String(expo.slug));
check(expo.scheme === 'risingstar', 'Deep-link scheme', String(expo.scheme));
check(npmrc.includes('legacy-peer-deps=false'), 'Strict peer dependency install');

for (const script of [
  'typecheck', 'lint:ci', 'expo:check', 'config:check', 'verify:lockfile',
  'type-safety:budget', 'doctor', 'export:web', 'export:android',
  'prebuild:android:check', 'qa:quality', 'qa:build', 'ci',
]) {
  check(Boolean(pkg.scripts?.[script]), `Script ${script}`);
}
check(pkg.scripts?.qa_build !== true, 'No fake boolean build script');
check(pkg.scripts?.doctor === 'node ./scripts/run-expo-doctor.js', 'Archive-safe Expo Doctor wrapper');

check(pkg.scripts?.postinstall === 'node ./scripts/patch-metro-windows-config.js && node ./scripts/patch-react-navigation-web.js',
  'Postinstall applies Windows Metro and React Navigation patches');
const excludedVersions = pkg.expo?.install?.exclude || [];
for (const dependency of ['expo', '@react-navigation/bottom-tabs', '@react-navigation/native', '@react-navigation/native-stack']) {
  check(excludedVersions.includes(dependency), `Pinned Expo validation exclusion ${dependency}`);
}
check(pkg.scripts?.['qa:build']?.includes('export:web') && pkg.scripts?.['qa:build']?.includes('export:android') && pkg.scripts?.['qa:build']?.includes('prebuild:android:check'),
  'Real build artifacts included in qa:build');

const compiler = tsconfig.compilerOptions || {};
for (const key of ['strict', 'noEmit', 'noUnusedLocals', 'noUnusedParameters', 'forceConsistentCasingInFileNames', 'noFallthroughCasesInSwitch', 'skipLibCheck']) {
  check(compiler[key] === true, `TypeScript ${key}`);
}
for (const ignored of ['.expo/**', 'dist/**', 'coverage/**', 'test_reports/**']) {
  check(eslintText.includes(`'${ignored}'`), `ESLint ignore ${ignored}`);
}
for (const rule of ['no-debugger', 'no-duplicate-imports', '@typescript-eslint/no-unused-vars', '@typescript-eslint/no-explicit-any']) {
  check(eslintText.includes(`'${rule}'`), `ESLint rule ${rule}`);
}

for (const required of [
  'scripts/verify-package-lock.js',
  'scripts/patch-metro-windows-config.js',
  'scripts/verify-launcher-package.js',
  'scripts/check-type-safety-budget.js',
  'scripts/verify-android-prebuild.js',
  'scripts/run-expo-doctor.js',
  'type-safety-budget.json',
  'src/contracts/index.ts',
  'src/contracts/common.ts',
  'src/contracts/canonical.ts',
  'src/contracts/artists.ts',
  'src/contracts/releases.ts',
  'src/contracts/events.ts',
  'src/contracts/streamify.ts',
  'src/contracts/billbowl.ts',
  'src/contracts/messages.ts',
  'src/contracts/runtime.ts',
]) {
  check(fs.existsSync(path.join(root, required)), `Required hotfix file ${required}`);
}

check(fs.existsSync(path.resolve(root, '../dev_tools/local_qa/scripts/local_qa_delivery_bundle.py')),
  'Consolidated QA delivery bundler');

const envText = fs.existsSync(path.join(root, '.env')) ? fs.readFileSync(path.join(root, '.env'), 'utf8') : '';
check(!/https?:\/\/(?:10\.|127\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)/.test(envText), 'No hardcoded private backend URL in .env');

const assetPaths = [expo.icon, expo.android?.adaptiveIcon?.foregroundImage, expo.web?.favicon];
for (const plugin of expo.plugins || []) {
  if (Array.isArray(plugin) && plugin[0] === 'expo-splash-screen') assetPaths.push(plugin[1]?.image);
}
for (const asset of assetPaths.filter(Boolean)) {
  const local = path.resolve(root, asset);
  check(fs.existsSync(local), `Asset ${asset}`);
}
for (const asset of [expo.icon, expo.android?.adaptiveIcon?.foregroundImage].filter(Boolean)) {
  const local = path.resolve(root, asset);
  const dimensions = fs.existsSync(local) ? pngDimensions(local) : null;
  check(Boolean(dimensions), `PNG signature ${asset}`);
  check(Boolean(dimensions && dimensions.width === dimensions.height), `Square app icon ${asset}`, dimensions ? `${dimensions.width}x${dimensions.height}` : 'invalid');
  check(Boolean(dimensions && dimensions.width >= 512), `App icon minimum size ${asset}`, dimensions ? `${dimensions.width}px` : 'invalid');
}
check(validExpoColor(expo.android?.adaptiveIcon?.backgroundColor), 'Adaptive icon background color', String(expo.android?.adaptiveIcon?.backgroundColor));
check(validExpoColor(expo.androidStatusBar?.backgroundColor), 'Android status bar background color', String(expo.androidStatusBar?.backgroundColor));
check(gitignoreText.includes('.expo/') && gitignoreText.includes('frontend/.expo/'), 'Root gitignore excludes Expo local state');

const direct = { ...(pkg.dependencies || {}), ...(pkg.devDependencies || {}) };
for (const [name, wanted] of Object.entries(direct)) {
  check(rootLock?.dependencies?.[name] === wanted || rootLock?.devDependencies?.[name] === wanted,
    `Lock root ${name}`, String(wanted));
  const installed = lock.packages?.[`node_modules/${name}`]?.version;
  const exact = String(wanted).replace(/^[~^]/, '');
  check(Boolean(installed), `Lock package ${name}`);
  if (!String(wanted).startsWith('~') && !String(wanted).startsWith('^')) {
    check(installed === exact, `Exact lock ${name}`, `${installed || 'missing'} expected ${exact}`);
  }
}

const navNative = lock.packages?.['node_modules/@react-navigation/native']?.version;
const navNativeParts = String(navNative || '').split('.').map((part) => Number(part));
const navNativeCompatible = navNativeParts.length === 3
  && navNativeParts[0] === 7
  && (navNativeParts[1] > 1 || (navNativeParts[1] === 1 && navNativeParts[2] >= 8));
check(navNativeCompatible, 'React Navigation native peer baseline', String(navNative));
check(!Object.keys(lock.packages || {}).some((key) => /node_modules\/@react-navigation\/[^/]+\/node_modules\/@react-navigation\/elements$/.test(key)),
  'No nested @react-navigation/elements duplicates');

const sourceRoots = ['app', 'components', 'src'];
const sourceFiles = [];
const walk = (dir) => {
  if (!fs.existsSync(dir)) return;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const target = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(target);
    else if (/\.(ts|tsx)$/.test(entry.name)) sourceFiles.push(target);
  }
};
sourceRoots.forEach((dir) => walk(path.join(root, dir)));

const resolveLocal = (from, spec) => {
  const base = spec.startsWith('@/') ? path.join(root, spec.slice(2)) : path.resolve(path.dirname(from), spec);
  const candidates = [
    base,
    ...['.ts', '.tsx', '.web.ts', '.web.tsx', '.native.ts', '.native.tsx', '.ios.ts', '.ios.tsx', '.android.ts', '.android.tsx', '.js', '.jsx'].map((ext) => base + ext),
    ...['index.ts', 'index.tsx', 'index.web.ts', 'index.web.tsx', 'index.native.ts', 'index.native.tsx'].map((name) => path.join(base, name)),
  ];
  return candidates.some((candidate) => fs.existsSync(candidate));
};
const importPattern = /(?:from\s+|import\s*\()\s*['"]([^'"]+)['"]/g;
for (const file of sourceFiles) {
  const text = fs.readFileSync(file, 'utf8');
  let match;
  while ((match = importPattern.exec(text))) {
    const spec = match[1];
    if ((spec.startsWith('.') || spec.startsWith('@/')) && !resolveLocal(file, spec)) {
      failures.push(`Unresolved local import — ${path.relative(root, file)} -> ${spec}`);
    }
  }
  for (const directive of ['@ts-ignore', '@ts-nocheck', '@ts-expect-error']) {
    check(!text.includes(directive), `No ${directive} ${path.relative(root, file)}`);
  }
}
check(failures.every((item) => !item.startsWith('Unresolved local import')), 'Local import resolution', `${sourceFiles.length} TypeScript files`);

for (const item of passes) console.log(`PASS ${item}`);
if (failures.length) {
  for (const item of failures) console.error(`FAIL ${item}`);
  console.error(`\nBuild config gate failed: ${failures.length} issue(s).`);
  process.exit(1);
}
console.log(`\nBuild config gate passed: ${passes.length} checks.`);
