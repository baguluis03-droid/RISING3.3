from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_android_prebuild_runner_uses_node_entrypoint_instead_of_windows_cmd():
    source = read("frontend/scripts/verify-android-prebuild.js")
    assert "process.execPath" in source
    assert "node_modules', 'expo', 'bin', 'cli'" in source
    assert "spawnSync(expoBin" not in source
    assert "result.error" in source
    assert "Unable to start Expo prebuild" in source


def test_android_prebuild_runner_accepts_a_valid_generated_android_tree(tmp_path: Path):
    frontend = tmp_path / "frontend"
    scripts = frontend / "scripts"
    expo_bin = frontend / "node_modules" / "expo" / "bin"
    scripts.mkdir(parents=True)
    expo_bin.mkdir(parents=True)

    shutil.copy2(ROOT / "frontend" / "scripts" / "verify-android-prebuild.js", scripts / "verify-android-prebuild.js")
    (frontend / "app.json").write_text('{"expo":{"name":"QA","slug":"qa"}}', encoding="utf-8")
    (expo_bin / "cli").write_text(
        """
'use strict';
const fs = require('fs');
const path = require('path');
for (const item of [
  'android/gradlew',
  'android/settings.gradle',
  'android/app/build.gradle',
  'android/app/src/main/AndroidManifest.xml',
]) {
  const target = path.resolve(process.cwd(), item);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.writeFileSync(target, 'qa');
}
""".strip(),
        encoding="utf-8",
    )

    result = subprocess.run(
        ["node", str(scripts / "verify-android-prebuild.js")],
        cwd=frontend,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Android prebuild verification passed." in result.stdout


def test_android_prebuild_cleanup_retries_windows_locks_without_failing_a_valid_prebuild():
    source = read("frontend/scripts/verify-android-prebuild.js")
    assert "maxRetries: 12" in source
    assert "retryDelay: 250" in source
    assert "EBUSY" in source
    assert "EPERM" in source
    assert "ENOTEMPTY" in source
    assert "Android prebuild passed, but Windows kept the temporary directory locked" in source
    assert "cleanupTempDirectory();" in source
