// 引入 dotenv 配置，读取 .env.local 文件
require('dotenv').config({ path: '.env' });

// 引入 execSync 用于执行命令
const { execSync } = require('child_process');

// 从 .env.local 中获取 HOST 和 PORT 环境变量
const host = process.env.HOST || '0.0.0.0';  // 默认是 localhost
const port = process.env.PORT || '9105';  // 默认是 3000

// 获取命令行参数来决定是开发模式还是生产模式
const args = process.argv.slice(2); // 获取传递的命令行参数

// 判断是 dev 模式还是 start 模式
if (args[0] === 'start') {
  // 生产模式
  console.log(`启动生产模式：next start -H ${host} -p ${port}`);
  execSync(
    `npx next start -H ${host} -p ${port}`,
    { stdio: 'inherit' }
  );
} else if (args[0] === 'dev') {
  // 开发模式
  console.log(`启动开发模式：next dev -H ${host} -p ${port}`);
  execSync(
    `npx next dev --turbopack -H ${host} -p ${port}`,
    { stdio: 'inherit' }
  );
} else {
  console.log('请指定参数: dev 或 start');
  process.exit(1); // 如果没有传递参数，则退出程序
}

