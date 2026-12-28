import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const projectRoot = path.resolve(__dirname, '..');
const tauriModuleDir = path.join(projectRoot, 'src-tauri/modules/app');
const tauriCliEntry = path.join(projectRoot, 'node_modules/@tauri-apps/cli/tauri.js');

const [, , command, ...restArgs] = process.argv;

if (!command) {
  console.error('Usage: node scripts/tauri-runner.mjs <command> [args...]');
  process.exit(1);
}

const childEnv = { ...process.env };
// macOS 27 SDK 会触发 ABWidgetsMac 扩展构建，需要 Xcode 里的 actool；
// 若 xcode-select 指向 CommandLineTools（缺 actool）但本机装了完整 Xcode，自动指定它。
if (
  process.platform === 'darwin' &&
  !childEnv.DEVELOPER_DIR &&
  existsSync('/Applications/Xcode.app/Contents/Developer')
) {
  const actool = spawnSync('xcrun', ['--find', 'actool'], { stdio: 'ignore' });
  if (actool.status !== 0) {
    childEnv.DEVELOPER_DIR = '/Applications/Xcode.app/Contents/Developer';
  }
}

const child = spawn(
  process.execPath,
  [tauriCliEntry, command, ...restArgs],
  {
    cwd: tauriModuleDir,
    stdio: 'inherit',
    env: childEnv,
  }
);

child.on('exit', (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
  } else {
    process.exit(code ?? 0);
  }
});
