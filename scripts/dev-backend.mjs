import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const rootDir = dirname(dirname(fileURLToPath(import.meta.url)))
const backendDir = join(rootDir, 'backend')
const venvPython =
  process.platform === 'win32'
    ? join(backendDir, '.venv', 'Scripts', 'python.exe')
    : join(backendDir, '.venv', 'bin', 'python')

if (!existsSync(venvPython)) {
  console.error(`未找到虚拟环境解释器：${venvPython}`)
  console.error('请先执行：python -m venv backend/.venv 并安装 backend/requirements.txt')
  process.exit(1)
}

const child = spawn(
  venvPython,
  ['-m', 'uvicorn', 'app.main:app', '--reload', '--host', '127.0.0.1', '--port', '8000'],
  { cwd: backendDir, stdio: 'inherit' },
)

child.on('exit', (code) => process.exit(code ?? 0))
