#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '..');
const packagePath = path.join(root, 'package.json');
const lockPath = path.join(root, 'package-lock.json');
const failures = [];

function readJson(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (error) {
    failures.push(`${path.basename(file)} invalido: ${error instanceof Error ? error.message : String(error)}`);
    return {};
  }
}

const pkg = readJson(packagePath);
const lock = readJson(lockPath);
const rootLock = lock.packages?.[''] || {};
const expected = {
  version: '3.0.67',
  preinstall: 'node ./scripts/cmd-guard.js --preinstall',
  postinstall: 'node ./scripts/patch-metro-windows-config.js && node ./scripts/patch-react-navigation-web.js',
  dependencies: {
    expo: '54.0.35',
    'expo-router': '6.0.24',
    '@react-navigation/bottom-tabs': '7.4.1',
    '@react-navigation/native': '7.1.14',
    '@react-navigation/native-stack': '7.3.20',
  },
};

if (pkg.version !== expected.version) failures.push(`package version ${pkg.version}; esperado ${expected.version}`);
const expectedPreinstall = expected.preinstall;
const actualPreinstall = pkg.scripts?.preinstall;
if (!(actualPreinstall === expectedPreinstall)) failures.push('scripts.preinstall divergente');
if (pkg.scripts?.postinstall !== expected.postinstall) failures.push('scripts.postinstall divergente');
if (lock.version !== pkg.version || rootLock.version !== pkg.version) failures.push('package-lock version divergente');
if (JSON.stringify(rootLock.dependencies || {}) !== JSON.stringify(pkg.dependencies || {})) failures.push('dependencias do package-lock nao correspondem ao package.json');
if (JSON.stringify(rootLock.devDependencies || {}) !== JSON.stringify(pkg.devDependencies || {})) failures.push('devDependencies do package-lock nao correspondem ao package.json');
for (const [name, version] of Object.entries(expected.dependencies)) {
  if (pkg.dependencies?.[name] !== version) failures.push(`${name} foi alterado: ${pkg.dependencies?.[name]}`);
  if (lock.packages?.[`node_modules/${name}`]?.version !== version) failures.push(`${name} no lock nao corresponde a ${version}`);
}
const excluded = pkg.expo?.install?.exclude || [];
for (const name of ['expo', '@react-navigation/bottom-tabs', '@react-navigation/native', '@react-navigation/native-stack']) {
  if (!excluded.includes(name)) failures.push(`expo.install.exclude sem ${name}`);
}
if (!fs.existsSync(path.join(root, 'metro.config.js'))) failures.push('metro.config.js ausente');
if (!fs.existsSync(path.join(root, 'scripts', 'patch-metro-windows-config.js'))) failures.push('patch Metro ausente');

if (failures.length) {
  console.error('[ERRO] A base do frontend nao corresponde ao checkpoint F6D2.5 Home Visual Preview.');
  for (const failure of failures) console.error(`- ${failure}`);
  process.exit(1);
}
console.log('Package launcher integrity: PASS | package-lock integrity: PASS');
