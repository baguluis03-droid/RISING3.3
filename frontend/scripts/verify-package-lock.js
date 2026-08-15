#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const pkg = JSON.parse(fs.readFileSync(path.join(root, 'package.json'), 'utf8'));
const lock = JSON.parse(fs.readFileSync(path.join(root, 'package-lock.json'), 'utf8'));
const failures = [];
const passes = [];

function pass(label) { passes.push(label); }
function fail(label) { failures.push(label); }
function check(condition, label, detail = '') {
  (condition ? pass : fail)(`${label}${detail ? ` — ${detail}` : ''}`);
}

const rootLock = lock.packages?.[''];
check(lock.lockfileVersion === 3, 'lockfileVersion 3', String(lock.lockfileVersion));
check(pkg.name === lock.name && pkg.name === rootLock?.name, 'package name aligned', `${pkg.name} / ${lock.name} / ${rootLock?.name}`);
check(pkg.version === lock.version && pkg.version === rootLock?.version, 'package version aligned', `${pkg.version} / ${lock.version} / ${rootLock?.version}`);
check(JSON.stringify(pkg.dependencies || {}) === JSON.stringify(rootLock?.dependencies || {}), 'root dependencies aligned');
check(JSON.stringify(pkg.devDependencies || {}) === JSON.stringify(rootLock?.devDependencies || {}), 'root devDependencies aligned');
check(JSON.stringify(pkg.scripts || {}) === JSON.stringify(rootLock?.scripts || {}), 'root scripts aligned');
check(JSON.stringify(pkg.engines || {}) === JSON.stringify(rootLock?.engines || {}), 'root engines aligned');

const tarballVersionPattern = /-(\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?)\.tgz(?:\?.*)?$/;
for (const [packagePath, meta] of Object.entries(lock.packages || {})) {
  if (!packagePath || !meta || typeof meta !== 'object') continue;
  const version = String(meta.version || '');
  const resolved = String(meta.resolved || '');
  if (/applied-caas|artifactory|localhost|127\.0\.0\.1/i.test(resolved)) {
    fail(`non-portable registry URL — ${packagePath} -> ${resolved}`);
  }
  const match = tarballVersionPattern.exec(resolved);
  if (version && match && match[1] !== version) {
    fail(`version/tarball mismatch — ${packagePath}: ${version} vs ${match[1]}`);
  }
}

function isExactSemver(value) {
  return /^\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?$/.test(String(value || ''));
}

function packageNameFromPath(packagePath) {
  return packagePath.split('node_modules/').filter(Boolean).pop();
}

function candidatePaths(parentPath, dependencyName) {
  const candidates = [];
  let current = parentPath;
  while (current) {
    candidates.push(`${current}/node_modules/${dependencyName}`);
    const marker = current.lastIndexOf('/node_modules/');
    if (marker < 0) break;
    current = current.slice(0, marker);
  }
  candidates.push(`node_modules/${dependencyName}`);
  return [...new Set(candidates)];
}

for (const [packagePath, meta] of Object.entries(lock.packages || {})) {
  if (!meta || typeof meta !== 'object') continue;
  const dependencies = meta.dependencies || {};
  for (const [dependencyName, wanted] of Object.entries(dependencies)) {
    if (!isExactSemver(wanted)) continue;
    const resolvedPath = candidatePaths(packagePath, dependencyName)
      .find((candidate) => lock.packages?.[candidate]);
    const installed = resolvedPath ? lock.packages[resolvedPath]?.version : undefined;
    if (!resolvedPath || installed !== wanted) {
      fail(`exact dependency unresolved — ${packageNameFromPath(packagePath) || '<root>'} requires ${dependencyName}@${wanted}; found ${installed || 'missing'}`);
    }
  }
}

const direct = { ...(pkg.dependencies || {}), ...(pkg.devDependencies || {}) };
for (const [name, wanted] of Object.entries(direct)) {
  const meta = lock.packages?.[`node_modules/${name}`];
  check(Boolean(meta), `direct package present ${name}`);
  if (isExactSemver(wanted)) {
    check(meta?.version === wanted, `direct exact version ${name}`, `${meta?.version || 'missing'} expected ${wanted}`);
  }
}

if (failures.length) {
  for (const item of failures) console.error(`FAIL ${item}`);
  console.error(`\nPackage-lock verification failed: ${failures.length} issue(s).`);
  process.exit(1);
}
for (const item of passes) console.log(`PASS ${item}`);
console.log(`\nPackage-lock verification passed: ${passes.length} checks across ${Object.keys(lock.packages || {}).length} entries.`);
