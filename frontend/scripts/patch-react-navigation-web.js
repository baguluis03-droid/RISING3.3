#!/usr/bin/env node
'use strict';

/*
 * React Native Web 0.21 warns when React Navigation 7 passes pointerEvents as
 * a component prop. This verified, idempotent compatibility patch moves the
 * affected props into style arrays. It fails closed when an installed package
 * is missing or its source is incompatible with both the original and patched
 * signatures, preventing a silent postinstall no-op.
 */
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const results = [];

function patchFile(relativePath, transforms, safePatterns = []) {
  const file = path.join(root, 'node_modules', relativePath);
  if (!fs.existsSync(file)) {
    return { file: relativePath, status: 'missing', detail: 'installed file not found' };
  }

  let text = fs.readFileSync(file, 'utf8');
  let changed = false;
  let recognized = false;

  for (const { from, to } of transforms) {
    if (text.includes(from)) {
      text = text.replaceAll(from, to);
      changed = true;
      recognized = true;
    } else if (text.includes(to)) {
      recognized = true;
    }
  }

  if (changed) fs.writeFileSync(file, text, 'utf8');

  const finalText = changed ? fs.readFileSync(file, 'utf8') : text;
  const oldPatternRemaining = transforms.some(({ from }) => finalText.includes(from));
  const patchedPatternPresent = transforms.some(({ to }) => finalText.includes(to));
  const upstreamSafe = safePatterns.length > 0 && safePatterns.every((pattern) => !pattern.test(finalText));

  if (oldPatternRemaining) {
    return { file: relativePath, status: 'failed', detail: 'deprecated pointerEvents prop remains' };
  }
  if (changed) return { file: relativePath, status: 'patched' };
  if (recognized && patchedPatternPresent) return { file: relativePath, status: 'already-patched' };
  if (upstreamSafe) return { file: relativePath, status: 'upstream-safe' };
  return { file: relativePath, status: 'incompatible', detail: 'source signature not recognized' };
}

results.push(patchFile('@react-navigation/elements/lib/module/ResourceSavingView.js', [
  {
    from: "style: [{\n        display: visible ? 'flex' : 'none'\n      }, styles.container, style],\n      pointerEvents: visible ? 'auto' : 'none',",
    to: "style: [{\n        display: visible ? 'flex' : 'none'\n      }, styles.container, style, { pointerEvents: visible ? 'auto' : 'none' }],",
  },
  {
    from: "style: [styles.container, style]\n    // box-none doesn't seem to work properly on Android\n    ,\n    pointerEvents: visible ? 'auto' : 'none',",
    to: "style: [styles.container, style, { pointerEvents: visible ? 'auto' : 'none' }]\n    // box-none doesn't seem to work properly on Android\n    ,",
  },
  {
    from: "pointerEvents: visible ? 'auto' : 'none',\n      style: visible ? styles.attached : styles.detached,",
    to: "style: [visible ? styles.attached : styles.detached, { pointerEvents: visible ? 'auto' : 'none' }],",
  },
], [/pointerEvents:\s*visible\s*\?\s*['"]auto['"]\s*:\s*['"]none['"]\s*,/]),
);

results.push(patchFile('@react-navigation/elements/lib/module/Screen.js', [
  {
    from: 'pointerEvents: "box-none",\n          onLayout:',
    to: 'onLayout:',
  },
  {
    from: 'style: [styles.header, headerTransparent ? styles.absolute : null],',
    to: 'style: [styles.header, headerTransparent ? styles.absolute : null, { pointerEvents: "box-none" }],',
  },
], [/pointerEvents:\s*["']box-none["']\s*,\s*onLayout:/]),
);

results.push(patchFile('@react-navigation/bottom-tabs/lib/module/views/BottomTabBar.js', [
  {
    from: "], tabBarStyle],\n    pointerEvents: isTabBarHidden ? 'none' : 'auto',",
    to: "], tabBarStyle, { pointerEvents: isTabBarHidden ? 'none' : 'auto' }],",
  },
  {
    from: 'pointerEvents: "none",\n      style: StyleSheet.absoluteFill,',
    to: 'style: [StyleSheet.absoluteFill, { pointerEvents: "none" }],',
  },
], [
  /pointerEvents:\s*isTabBarHidden\s*\?\s*['"]none['"]\s*:\s*['"]auto['"]\s*,/,
  /pointerEvents:\s*["']none["']\s*,\s*style:\s*StyleSheet\.absoluteFill/,
]),
);

const failures = results.filter((row) => ['missing', 'failed', 'incompatible'].includes(row.status));
for (const row of results) {
  const line = `[Rising patch] ${row.file}: ${row.status}${row.detail ? ` (${row.detail})` : ''}`;
  (failures.includes(row) ? console.error : console.log)(line);
}
if (failures.length) {
  console.error(`[Rising patch] React Navigation compatibility verification failed: ${failures.length} file(s).`);
  process.exit(1);
}
console.log('[Rising patch] React Navigation pointerEvents compatibility verified.');
