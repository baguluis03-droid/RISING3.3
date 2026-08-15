// Repo-root ESLint flat config.
//
// The platform lint gate can invoke ESLint from the repository root (/app).
// ESLint v9 needs a discoverable eslint.config.* at the run cwd, otherwise it
// exits with an engine error ("couldn't find an eslint.config file"). The real
// gate lives in frontend/eslint.config.js and runs from the frontend workspace.
// This root config mirrors it for frontend source, but disables the path-alias
// import-resolution rule because the `@/` alias + tsconfig only resolve from
// inside the frontend workspace (not from the repo root).
const path = require('path');

const feModules = path.join(__dirname, 'frontend', 'node_modules');
const expoConfig = require(path.join(feModules, 'eslint-config-expo', 'flat'));
const expoArray = Array.isArray(expoConfig) ? expoConfig : [expoConfig];

module.exports = [
  {
    ignores: [
      '**/node_modules/**',
      'backend/**',
      'tests/**',
      'test_reports/**',
      'memory/**',
      'frontend/scripts/**',
      'frontend/.expo/**',
      'frontend/dist/**',
      'frontend/coverage/**',
      '**/*.config.js',
    ],
  },
  ...expoArray,
  {
    files: [
      'frontend/app/**/*.{js,jsx,ts,tsx}',
      'frontend/src/**/*.{js,jsx,ts,tsx}',
      'frontend/components/**/*.{js,jsx,ts,tsx}',
    ],
    settings: {
      'import/resolver': {
        typescript: { project: path.join(__dirname, 'frontend', 'tsconfig.json') },
      },
    },
    rules: {
      // The `@/` alias resolves only from the frontend workspace; suppress the
      // resolver-dependent rules here so a root invocation matches the frontend
      // gate (which enforces them correctly from inside frontend/).
      'import/no-unresolved': 'off',
      'import/namespace': 'off',
      'import/default': 'off',
      'import/no-named-as-default': 'off',
      'import/no-named-as-default-member': 'off',
      'no-debugger': 'error',
      'no-duplicate-imports': 'error',
    },
  },
];
