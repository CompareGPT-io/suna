#!/usr/bin/env python3
"""
数据库迁移执行器

执行backend/supabase/migrations目录中的SQL迁移脚本。

功能：
- 从.env文件读取数据库连接配置
- 按时间戳顺序执行迁移脚本
- 跟踪迁移执行历史，避免重复执行
- 提供详细的执行日志和错误处理

使用方法：
python migration_runner.py [options]

选项：
--dry-run    仅显示将要执行的迁移，不实际执行
--force      强制重新执行已完成的迁移
--list       列出所有迁移文件及其状态
--env-file   指定环境配置文件路径（默认：backend/.env）
--migrations-dir  指定迁移文件目录路径（默认：backend/supabase/migrations）
"""

import os
import sys
import re
import argparse
import logging
import psycopg2
from psycopg2 import sql
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from datetime import datetime

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


class MigrationRunner:
    """数据库迁移执行器"""

    def __init__(self, env_file: str = None, migrations_dir: str = None):
        """
        初始化迁移执行器

        Args:
            env_file: 环境配置文件路径
            migrations_dir: 迁移文件目录路径
        """
        self.env_file = env_file or "backend/.env"
        self.migrations_dir = Path("backend/supabase/mg2")
        self.db_config = {}
        self.migrations_table = "schema_migrations"

    def load_env_file(self, filepath: str) -> bool:
        """加载.env文件到环境变量"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    if '=' in line:
                        key, value = line.split('=', 1)
                        key = key.strip()
                        value = value.strip().strip('"').strip("'")
                        os.environ[key] = value
            return True
        except Exception as e:
            logger.error(f"加载.env文件失败 {filepath}: {e}")
            return False

    def load_env_config(self) -> bool:
        """加载环境配置"""
        try:
            # 尝试加载环境配置文件
            if os.path.exists(self.env_file):
                if self.load_env_file(self.env_file):
                    logger.info(f"已加载环境配置文件: {self.env_file}")
                else:
                    return False
            else:
                logger.warning(f"环境配置文件不存在: {self.env_file}")
                return False

            # 从环境变量构建数据库连接配置
            # 对于本地Supabase，默认使用本地PostgreSQL
            env_mode = os.getenv("ENV_MODE", "local")

            if env_mode == "local":
                # 本地开发环境
                self.db_config = {
                    'host': os.getenv('DB_HOST', '127.0.0.1'),
                    'port': int(os.getenv('DB_PORT', '9322')),
                    'database': os.getenv('DB_NAME', 'postgres'),
                    'user': os.getenv('DB_USER', 'postgres'),
                    'password': os.getenv('DB_PASSWORD', 'postgres'),
                }
            else:
                # 生产/云环境 - 需要DATABASE_URL
                database_url = os.getenv('DATABASE_URL')
                if not database_url:
                    logger.error("生产环境需要设置DATABASE_URL环境变量")
                    return False

                # 解析DATABASE_URL
                import urllib.parse
                parsed = urllib.parse.urlparse(database_url)
                self.db_config = {
                    'host': parsed.hostname,
                    'port': parsed.port or 9322,
                    'database': parsed.path.lstrip('/'),
                    'user': parsed.username,
                    'password': parsed.password,
                }

            # 验证配置
            required_keys = ['host', 'port', 'database', 'user', 'password']
            missing_keys = [key for key in required_keys if not self.db_config.get(key)]
            if missing_keys:
                logger.error(f"缺少必要的数据库配置: {', '.join(missing_keys)}")
                return False

            logger.info("数据库配置加载成功")
            return True

        except Exception as e:
            logger.error(f"加载环境配置失败: {e}")
            return False

    def get_database_connection(self):
        """获取数据库连接"""
        try:
            conn = psycopg2.connect(**self.db_config)
            conn.autocommit = False  # 手动控制事务
            logger.info("数据库连接成功")
            return conn
        except psycopg2.Error as e:
            logger.error(f"数据库连接失败: {e}")
            return None

    def ensure_migrations_table(self, conn) -> bool:
        """确保迁移历史表存在"""
        try:
            with conn.cursor() as cursor:
                cursor.execute(f"""
                    CREATE TABLE IF NOT EXISTS {self.migrations_table} (
                        version VARCHAR(255) PRIMARY KEY,
                        name VARCHAR(255) NOT NULL,
                        executed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                        checksum VARCHAR(255)
                    );
                """)
                conn.commit()
                logger.info("迁移历史表检查/创建成功")
                return True
        except psycopg2.Error as e:
            logger.error(f"创建迁移历史表失败: {e}")
            return False

    def get_migration_files(self) -> List[Tuple[str, str]]:
        """获取所有迁移文件，按时间戳排序"""
        if not self.migrations_dir.exists():
            logger.error(f"迁移目录不存在: {self.migrations_dir}")
            return []

        migration_pattern = re.compile(r'^(\d{14})_(.+)\.sql$')
        migrations = []

        for file_path in self.migrations_dir.glob("*.sql"):
            match = migration_pattern.match(file_path.name)
            if match:
                version = match.group(1)
                name = match.group(2)
                migrations.append((version, name, file_path))

        # 按版本号排序
        migrations.sort(key=lambda x: x[0])
        return [(version, name, path) for version, name, path in migrations]

    def get_executed_migrations(self, conn) -> Dict[str, Dict]:
        """获取已执行的迁移"""
        try:
            with conn.cursor() as cursor:
                # 先检查表是否存在
                cursor.execute("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_name = %s
                    );
                """, (self.migrations_table,))

                if not cursor.fetchone()[0]:
                    logger.debug("迁移历史表不存在，返回空结果")
                    return {}

                cursor.execute(f"""
                    SELECT version, name, executed_at, checksum
                    FROM {self.migrations_table}
                    ORDER BY version;
                """)
                results = cursor.fetchall()

                executed = {}
                for row in results:
                    executed[row[0]] = {
                        'name': row[1],
                        'executed_at': row[2],
                        'checksum': row[3]
                    }
                return executed
        except psycopg2.Error as e:
            logger.error(f"获取已执行迁移失败: {e}")
            return {}

    def calculate_checksum(self, file_path: Path) -> str:
        """计算文件校验和"""
        import hashlib
        with open(file_path, 'rb') as f:
            return hashlib.md5(f.read()).hexdigest()

    def execute_migration(self, conn, version: str, name: str, file_path: Path, dry_run: bool = False) -> bool:
        """执行单个迁移"""
        try:
            # 读取SQL内容
            with open(file_path, 'r', encoding='utf-8') as f:
                sql_content = f.read()

            if dry_run:
                logger.info(f"[DRY RUN] 将执行迁移: {version}_{name}")
                return True

            # 开始事务
            with conn.cursor() as cursor:
                # 执行SQL
                cursor.execute(sql_content)

                # 记录到迁移历史表
                checksum = self.calculate_checksum(file_path)
                cursor.execute(f"""
                    INSERT INTO {self.migrations_table} (version, name, checksum)
                    VALUES (%s, %s, %s)
                """, (version, name, checksum))

            # 提交事务
            conn.commit()
            logger.info(f"✅ 迁移执行成功: {version}_{name}")
            return True

        except psycopg2.Error as e:
            conn.rollback()
            logger.error(f"❌ 迁移执行失败 {version}_{name}: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ 迁移文件读取失败 {version}_{name}: {e}")
            return False

    def list_migrations(self, conn):
        """列出所有迁移及其状态"""
        migrations = self.get_migration_files()
        executed = self.get_executed_migrations(conn)

        print("\n📋 迁移文件列表:")
        print("=" * 100)
        print(f"{'版本':<20} {'名称':<40} {'状态':<10} {'执行时间'}")
        print("=" * 100)

        for version, name, path in migrations:
            status = "✅ 已执行" if version in executed else "⏳ 待执行"
            executed_at = ""
            if version in executed:
                executed_at = executed[version]['executed_at'].strftime('%Y-%m-%d %H:%M:%S')
            print(f"{version:<20} {name:<40} {status:<10} {executed_at}")

        print(f"\n总计: {len(migrations)} 个迁移文件，{len(executed)} 个已执行")

    def run_migrations(self, dry_run: bool = False, force: bool = False) -> bool:
        """运行所有待执行的迁移"""
        # 加载配置
        if not self.load_env_config():
            return False

        # 获取数据库连接
        conn = self.get_database_connection()
        if not conn:
            return False

        try:
            # 确保迁移历史表存在
            if not self.ensure_migrations_table(conn):
                return False

            # 获取迁移文件和已执行的迁移
            migrations = self.get_migration_files()
            executed = self.get_executed_migrations(conn)

            if not migrations:
                logger.info("没有找到迁移文件")
                return True

            # 筛选需要执行的迁移
            to_execute = []
            for version, name, path in migrations:
                if version not in executed or force:
                    to_execute.append((version, name, path))
                elif version in executed:
                    # 校验文件是否被修改
                    current_checksum = self.calculate_checksum(path)
                    stored_checksum = executed[version].get('checksum')
                    if stored_checksum and current_checksum != stored_checksum:
                        logger.warning(f"⚠️  迁移文件已修改: {version}_{name}")

            if not to_execute:
                logger.info("所有迁移都已执行完毕")
                return True

            # 执行迁移
            logger.info(f"发现 {len(to_execute)} 个待执行的迁移")
            success_count = 0

            for version, name, path in to_execute:
                if self.execute_migration(conn, version, name, path, dry_run):
                    success_count += 1
                else:
                    if not dry_run:
                        logger.error("迁移执行失败，停止执行后续迁移")
                        return False

            logger.info(f"迁移执行完成: {success_count}/{len(to_execute)} 成功")
            return True

        finally:
            conn.close()

    def run_list_command(self):
        """执行list命令"""
        if not self.load_env_config():
            return False

        conn = self.get_database_connection()
        if not conn:
            return False

        try:
            self.list_migrations(conn)
            return True
        finally:
            conn.close()


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="数据库迁移执行器")
    parser.add_argument('--dry-run', action='store_true', help='仅显示将要执行的迁移，不实际执行')
    parser.add_argument('--force', action='store_true', help='强制重新执行已完成的迁移')
    parser.add_argument('--list', action='store_true', help='列出所有迁移文件及其状态')
    parser.add_argument('--env-file', default='backend/.env', help='环境配置文件路径')
    parser.add_argument('--migrations-dir', default='backend/supabase/migrations', help='迁移文件目录路径')

    args = parser.parse_args()

    # 创建迁移执行器
    runner = MigrationRunner(
        env_file=args.env_file,
        migrations_dir=args.migrations_dir
    )

    # 执行相应命令
    if args.list:
        success = runner.run_list_command()
    else:
        success = runner.run_migrations(dry_run=args.dry_run, force=args.force)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
