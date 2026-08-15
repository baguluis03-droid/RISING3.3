#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const budgetPath = path.join(root, 'type-safety-budget.json');
const failures = [];
const results = [];

const sourceRoots = ['app', 'components', 'src'];
const extensions = new Set(['.ts', '.tsx']);
const files = [];

function walk(dir) {
  if (!fs.existsSync(dir)) return;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const target = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(target);
    else if (extensions.has(path.extname(entry.name))) files.push(target);
  }
}

for (const sourceRoot of sourceRoots) walk(path.join(root, sourceRoot));

const stripCommentsAndStrings = (source) => source
  .replace(/\/\*[\s\S]*?\*\//g, ' ')
  .replace(/(^|[^:])\/\/.*$/gm, '$1 ')
  .replace(/`(?:\\.|[^`])*`/gs, '``')
  .replace(/"(?:\\.|[^"\\])*"/g, '""')
  .replace(/'(?:\\.|[^'\\])*'/g, "''");

const explicitAnyPatterns = [
  /:\s*any\b/g,
  /\bas\s+any\b/g,
  /<\s*any\s*>/g,
  /\bany\s*\[\s*\]/g,
  /\bArray\s*<\s*any\s*>/g,
  /\bRecord\s*<[^>]*,\s*any\s*>/g,
  /\bPromise\s*<\s*any\s*>/g,
];

function countExplicitAny(source) {
  const clean = stripCommentsAndStrings(source);
  return explicitAnyPatterns.reduce((total, pattern) => total + (clean.match(pattern) || []).length, 0);
}

const budgets = fs.existsSync(budgetPath)
  ? JSON.parse(fs.readFileSync(budgetPath, 'utf8'))
  : { version: 1, files: {} };
const fileBudgets = budgets.files || {};
const seen = new Set();

for (const absolute of files) {
  const relative = path.relative(root, absolute).replace(/\\/g, '/');
  const source = fs.readFileSync(absolute, 'utf8');
  const count = countExplicitAny(source);
  const budget = Object.prototype.hasOwnProperty.call(fileBudgets, relative) ? fileBudgets[relative] : 0;
  seen.add(relative);
  results.push({ relative, count, budget });
  if (count > budget) failures.push(`${relative}: ${count} explicit any usage(s), budget ${budget}`);
  for (const directive of ['@ts-ignore', '@ts-nocheck', '@ts-expect-error']) {
    if (source.includes(directive)) failures.push(`${relative}: forbidden TypeScript suppression ${directive}`);
  }
}

for (const relative of Object.keys(fileBudgets)) {
  if (!seen.has(relative)) failures.push(`${relative}: budget entry points to a missing TypeScript file`);
}

const total = results.reduce((sum, item) => sum + item.count, 0);
const totalBudget = results.reduce((sum, item) => sum + item.budget, 0);
for (const item of results.filter((entry) => entry.count || entry.budget).sort((a, b) => b.count - a.count)) {
  console.log(`TYPE_BUDGET ${item.relative}: ${item.count}/${item.budget}`);
}

if (failures.length) {
  for (const failure of failures) console.error(`FAIL ${failure}`);
  console.error(`\nType-safety budget failed: ${failures.length} issue(s).`);
  process.exit(1);
}

console.log(`\nType-safety budget passed: ${total}/${totalBudget} explicit any usages across ${files.length} files.`);
