module.exports = {
  apps: [
    // ... 你已有的其他应用配置 (例如 fe, auth 等) ...
    {
      namespace: 'suna',
      name: 'suna-fe', // 给你的 Python 应用起个名字
      cwd: 'frontend', // 🗂️ 设置工作目录为 qa 文件夹的路径。请根据你的实际目录结构调整路径，确保 PM2 能在此目录下启动你的应用。
      script: 'npm',
      args: 'run start -- -H 0.0.0.0 -p 9105',
      exec_mode: 'fork', // 对于 Python 应用，通常使用 fork 模式
      instances: 1, // 实例数量。如果你的应用是无状态的，并且希望利用多核CPU，可以尝试设置为 'max' 并使用 cluster 模式，但 Python 对多线程的支持有限，通常建议先使用 1 个实例。
      autorestart: true, // 🔄 应用崩溃时自动重启
      watch: false, // 是否监听文件变化重启。生产环境建议设为 false，开发时可以考虑开启。
      env: {
      },
      // 可选：日志文件路径
      error_file: './logs/fe-err.log',
      out_file: './logs/fe-out.log',
      log_date_format: 'YYYY-MM-DD HH:mm:ss'
    },

    {
      namespace: 'suna',
      name: 'suna-api', // 给你的 Python 应用起个名字
      cwd: 'backend', // 🗂️   设置工作目录为 qa 文件夹的路径。请根据你的实际目录结构调整路径，确保 PM2 能在此目录下启动你的应用。
      script: 'uv',
      args: 'run api.py',
      exec_mode: 'fork', // 对于 Python 应用，通常使用 fork 模式
      instances: 1, // 实例数量。如果你的应用是无状态的，并且希望利用多核CPU，可以尝试设置为 'max' 并使用 cluster 模式，但 Python 对多线程的支持有限，通常建议先使用 1 个实例。
      autorestart: true, // 🔄 应用崩溃时自动重启
      watch: false, // 是否监听文件变化重启。生产环境建议设为 false，开发时可以考虑开启。
      env: {
      },
      // 可选：日志文件路径
      error_file: './logs/api-err.log',
      out_file: './logs/api-out.log',
      log_date_format: 'YYYY-MM-DD HH:mm:ss'
    },

    {
      namespace: 'suna',
      name: 'suna-agent', // 给你的 Python 应用起个名字
      cwd: 'backend', // 🗂️   设置工作目录为 qa 文件夹的路径。请根据你的实际目录结构调整路径，确保 PM2 能在此目录下启动你的应用。
      script: 'uv',
      args: 'run dramatiq --processes 1 --threads 2 run_agent_background',
      exec_mode: 'fork', // 对于 Python 应用，通常使用 fork 模式
      instances: 1, // 实例数量。如果你的应用是无状态的，并且希望利用多核CPU，可以尝试设置为 'max' 并使用 cluster 模式，但 Python 对多线程的支持有限，通常建议先使用 1 个实例。
      autorestart: true, // 🔄 应用崩溃时自动重启
      watch: false, // 是否监听文件变化重启。生产环境建议设为 false，开发时可以考虑开启。
      env: {
      },
      // 可选：日志文件路径
      error_file: './logs/agent-err.log',
      out_file: './logs/agent-out.log',
      log_date_format: 'YYYY-MM-DD HH:mm:ss'
    }
  ]
};
