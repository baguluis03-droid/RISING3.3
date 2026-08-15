#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const root = path.resolve(__dirname, '..');
const projectRoot = path.resolve(root, '..');
const frontendIgnore = path.join(root, '.gitignore');
const rootIgnore = path.join(projectRoot, '.gitignore');
const npm = process.platform === 'win32' ? 'npm.cmd' : 'npm';

function read(file) {
  return fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : '';
}

function includesExpoRule(text) {
  return /(^|\r?\n)\s*\/?\.expo\/\s*(\r?\n|$)/.test(text);
}

function archiveIgnorePolicyIsValid() {
  const frontendRule = includesExpoRule(read(frontendIgnore));
  const rootText = read(rootIgnore);
  const rootRule = includesExpoRule(rootText)
    || /(^|\r?\n)\s*frontend\/\.expo\/\s*(\r?\n|$)/.test(rootText);
  return frontendRule && rootRule;
}

function runDoctor() {
  if (process.env.RISING_EXPO_DOCTOR_MOCK_OUTPUT !== undefined) {
    const output = String(process.env.RISING_EXPO_DOCTOR_MOCK_OUTPUT || '');
    const status = Number(process.env.RISING_EXPO_DOCTOR_MOCK_EXIT || 0);
    return { status, stdout: output, stderr: '' };
  }
  return spawnSync(npm, ['exec', '--', 'expo-doctor'], {
    cwd: root,
    env: { ...process.env, CI: '1' },
    encoding: 'utf8',
    stdio: 'pipe',
    shell: process.platform === 'win32',
  });
}

function onlyArchiveGitFalsePositive(output) {
  const normalized = String(output || '');
  const knownIssue = /\.expo directory is not ignored by Git/i.test(normalized)
    || /The \.expo directory is not ignored by Git/i.test(normalized);
  const failedMatch = normalized.match(/(?:^|\n)\s*(\d+)\s+check(?:s)?\s+failed\b/i);
  const failedCount = failedMatch ? Number(failedMatch[1]) : null;
  return knownIssue && failedCount === 1;
}

if (!archiveIgnorePolicyIsValid()) {
  console.error('[FAIL] Expo local state is not excluded by both project ignore policies.');
  process.exitCode = 1;
} else {
  const result = runDoctor();
  const stdout = String(result.stdout || '');
  const stderr = String(result.stderr || '');
  if (stdout) process.stdout.write(stdout);
  if (stderr) process.stderr.write(stderr);

  const status = Number.isInteger(result.status) ? result.status : 1;
  if (status === 0) {
    process.exitCode = 0;
  } else if (onlyArchiveGitFalsePositive(`${stdout}\n${stderr}`)) {
    console.log('[PASS] Expo Doctor archive exception: .expo is statically ignored in both package policies; no Git executable is required for an extracted ZIP.');
    process.exitCode = 0;
  } else {
    console.error('[FAIL] Expo Doctor reported a real issue. No failure was suppressed.');
    process.exitCode = status || 1;
  }
}
