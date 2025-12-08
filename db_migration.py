#!/usr/bin/env python3
"""
suna数据管理和环境配置小程序
提供 suna项目的迁移、重置、环境配置等管理功能

功能说明：
- migrate-local: 应用本地数据库迁移
- reset: 重置项目
- env-config: 配置环境文件（frontend/.env.local、backend/.env 等）
"""

import os
import sys
import platform
import subprocess
import re
import argparse
import logging
import time
import json
import secrets
import base64
from typing import Optional, Dict, Any
from pathlib import Path


# --- 常量定义 ---
IS_WINDOWS = platform.system() == "Windows"
DEFAULT_BACKEND_DIR = "backend"
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_BACKEND_DIR, "supabase", "config.toml")
DEFAULT_LOCAL_JWT_SECRET = "your-super-secret-jwt-token-with-at-least-32-characters-long"

# --- 日志配置 ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('supabase_setup.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# --- ANSI 颜色定义 ---
class Colors:
    HEADER = "\033[95m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    ENDC = "\033[0m"
    BOLD = "\033[1m"
    UNDERLINE = "\033[4m"


# --- UI 辅助函数 ---
def print_banner():
    """打印程序横幅"""
    print(
        f"""
{Colors.BLUE}{Colors.BOLD}
   ███████╗██╗   ██╗███╗   ██╗ █████╗
   ██╔════╝██║   ██║████╗  ██║██╔══██╗
   ███████╗██║   ██║██╔██╗ ██║███████║
   ╚════██║██║   ██║██║╚██╗██║██╔══██║
   ███████║╚██████╔╝██║ ╚████║██║  ██║
   ╚══════╝ ╚═════╝ ╚═╝  ╚═══╝╚═╝  ╚═╝

   suna 数据迁移和环境配置工具
{Colors.ENDC}
"""
    )


def print_info(message: str):
    """打印信息消息"""
    print(f"{Colors.CYAN}ℹ️  {message}{Colors.ENDC}")


def print_success(message: str):
    """打印成功消息"""
    print(f"{Colors.GREEN}✅  {message}{Colors.ENDC}")


def print_warning(message: str):
    """打印警告消息"""
    print(f"{Colors.YELLOW}⚠️  {message}{Colors.ENDC}")


def print_error(message: str):
    """打印错误消息"""
    print(f"{Colors.RED}❌  {message}{Colors.ENDC}")


# --- 环境文件配置函数 ---
def parse_env_file(filepath):
    """解析 .env 文件并返回键值对字典"""
    env_vars = {}
    if not os.path.exists(filepath):
        return env_vars

    try:
        with open(filepath, "r") as f:
            for line in f:
                line = line.strip()
                # 跳过空行和注释
                if not line or line.startswith("#"):
                    continue
                # 处理 key=value 对
                if "=" in line:
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip()
                    # 移除引号（如果存在）
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        value = value[1:-1]
                    env_vars[key] = value
    except Exception as e:
        print_warning(f"无法解析 {filepath}: {e}")

    return env_vars


def load_existing_env_vars():
    """从 .env 文件加载现有环境变量"""
    backend_env = parse_env_file(os.path.join("backend", ".env"))
    frontend_env = parse_env_file(os.path.join("frontend", ".env.local"))

    # 按类别组织变量
    existing_vars = {
        "supabase": {
            "SUPABASE_URL": backend_env.get("SUPABASE_URL", ""),
            "NEXT_PUBLIC_SUPABASE_URL": frontend_env.get("NEXT_PUBLIC_SUPABASE_URL", ""),
            "EXPO_PUBLIC_SUPABASE_URL": backend_env.get("EXPO_PUBLIC_SUPABASE_URL", ""),
            "SUPABASE_ANON_KEY": backend_env.get("SUPABASE_ANON_KEY", ""),
            "SUPABASE_SERVICE_ROLE_KEY": backend_env.get(
                "SUPABASE_SERVICE_ROLE_KEY", ""
            ),
            "SUPABASE_JWT_SECRET": backend_env.get("SUPABASE_JWT_SECRET", ""),
        },
        "daytona": {
            "DAYTONA_API_KEY": backend_env.get("DAYTONA_API_KEY", ""),
            "DAYTONA_SERVER_URL": backend_env.get("DAYTONA_SERVER_URL", ""),
            "DAYTONA_TARGET": backend_env.get("DAYTONA_TARGET", ""),
        },
        "llm": {
            "OPENAI_API_KEY": backend_env.get("OPENAI_API_KEY", ""),
            "ANTHROPIC_API_KEY": backend_env.get("ANTHROPIC_API_KEY", ""),
            "GROQ_API_KEY": backend_env.get("GROQ_API_KEY", ""),
            "OPENROUTER_API_KEY": backend_env.get("OPENROUTER_API_KEY", ""),
            "XAI_API_KEY": backend_env.get("XAI_API_KEY", ""),
            "MORPH_API_KEY": backend_env.get("MORPH_API_KEY", ""),
            "GEMINI_API_KEY": backend_env.get("GEMINI_API_KEY", ""),
            "OPENAI_COMPATIBLE_API_KEY": backend_env.get("OPENAI_COMPATIBLE_API_KEY", ""),
            "OPENAI_COMPATIBLE_API_BASE": backend_env.get("OPENAI_COMPATIBLE_API_BASE", ""),
            "AWS_BEARER_TOKEN_BEDROCK": backend_env.get("AWS_BEARER_TOKEN_BEDROCK", ""),
        },
        "search": {
            "TAVILY_API_KEY": backend_env.get("TAVILY_API_KEY", ""),
            "FIRECRAWL_API_KEY": backend_env.get("FIRECRAWL_API_KEY", ""),
            "FIRECRAWL_URL": backend_env.get("FIRECRAWL_URL", ""),
            "SERPER_API_KEY": backend_env.get("SERPER_API_KEY", ""),
            "EXA_API_KEY": backend_env.get("EXA_API_KEY", ""),
            "SEMANTIC_SCHOLAR_API_KEY": backend_env.get("SEMANTIC_SCHOLAR_API_KEY", ""),
        },
        "rapidapi": {
            "RAPID_API_KEY": backend_env.get("RAPID_API_KEY", ""),
        },
        "cron": {
            # 无需密钥，确保在 Supabase 中启用 pg_cron 和 pg_net
        },
        "webhook": {
            "WEBHOOK_BASE_URL": backend_env.get("WEBHOOK_BASE_URL", ""),
            "TRIGGER_WEBHOOK_SECRET": backend_env.get("TRIGGER_WEBHOOK_SECRET", ""),
        },
        "mcp": {
            "MCP_CREDENTIAL_ENCRYPTION_KEY": backend_env.get(
                "MCP_CREDENTIAL_ENCRYPTION_KEY", ""
            ),
        },
        "composio": {
            "COMPOSIO_API_KEY": backend_env.get("COMPOSIO_API_KEY", ""),
            "COMPOSIO_WEBHOOK_SECRET": backend_env.get("COMPOSIO_WEBHOOK_SECRET", ""),
        },
        "kortix": {
            "KORTIX_ADMIN_API_KEY": backend_env.get("KORTIX_ADMIN_API_KEY", ""),
        },
        "vapi": {
            "VAPI_PRIVATE_KEY": backend_env.get("VAPI_PRIVATE_KEY", ""),
            "VAPI_PHONE_NUMBER_ID": backend_env.get("VAPI_PHONE_NUMBER_ID", ""),
            "VAPI_SERVER_URL": backend_env.get("VAPI_SERVER_URL", ""),
        },
        "stripe": {
            "STRIPE_SECRET_KEY": backend_env.get("STRIPE_SECRET_KEY", ""),
            "STRIPE_WEBHOOK_SECRET": backend_env.get("STRIPE_WEBHOOK_SECRET", ""),
        },
        "langfuse": {
            "LANGFUSE_PUBLIC_KEY": backend_env.get("LANGFUSE_PUBLIC_KEY", ""),
            "LANGFUSE_SECRET_KEY": backend_env.get("LANGFUSE_SECRET_KEY", ""),
            "LANGFUSE_HOST": backend_env.get("LANGFUSE_HOST", ""),
        },
        "monitoring": {
            "SENTRY_DSN": backend_env.get("SENTRY_DSN", ""),
            "FREESTYLE_API_KEY": backend_env.get("FREESTYLE_API_KEY", ""),
            "CLOUDFLARE_API_TOKEN": backend_env.get("CLOUDFLARE_API_TOKEN", ""),
        },
        "storage": {
        },
        "email": {
        },
        "frontend": {
            "NEXT_PUBLIC_SUPABASE_URL": frontend_env.get(
                "NEXT_PUBLIC_SUPABASE_URL", ""
            ),
            "NEXT_PUBLIC_SUPABASE_ANON_KEY": frontend_env.get(
                "NEXT_PUBLIC_SUPABASE_ANON_KEY", ""
            ),
            "NEXT_PUBLIC_BACKEND_URL": frontend_env.get("NEXT_PUBLIC_BACKEND_URL", ""),
            "NEXT_PUBLIC_URL": frontend_env.get("NEXT_PUBLIC_URL", ""),
            "NEXT_PUBLIC_ENV_MODE": frontend_env.get("NEXT_PUBLIC_ENV_MODE", ""),
            "NEXT_PUBLIC_POSTHOG_KEY": frontend_env.get("NEXT_PUBLIC_POSTHOG_KEY", ""),
            "NEXT_PUBLIC_SENTRY_DSN": frontend_env.get("NEXT_PUBLIC_SENTRY_DSN", ""),
            "NEXT_PUBLIC_TOLT_REFERRAL_ID": frontend_env.get("NEXT_PUBLIC_TOLT_REFERRAL_ID", ""),
            "NEXT_PUBLIC_PHONE_NUMBER_MANDATORY": frontend_env.get("NEXT_PUBLIC_PHONE_NUMBER_MANDATORY", ""),
            "NEXT_PUBLIC_APP_URL": frontend_env.get("NEXT_PUBLIC_APP_URL", ""),
        },
    }

    return existing_vars


def generate_encryption_key():
    """为 MCP 凭据生成安全的 base64 编码加密密钥"""
    # 生成 32 个随机字节（256 位）
    key_bytes = secrets.token_bytes(32)
    # 编码为 base64
    return base64.b64encode(key_bytes).decode("utf-8")


def get_supabase_connection_info():
    """从运行中的 Supabase 服务获取连接信息

    Returns:
        dict: 包含 Supabase 连接信息的字典
    """
    connection_info = {
        "SUPABASE_URL": "",
        "SUPABASE_ANON_KEY": "",
        "SUPABASE_SERVICE_ROLE_KEY": "",
        "SUPABASE_JWT_SECRET": "",
        "EXPO_PUBLIC_SUPABASE_URL": "",
        "NEXT_PUBLIC_SUPABASE_URL": "",
        "NEXT_PUBLIC_SUPABASE_ANON_KEY": "",
    }

    try:
        # 首先检查 Supabase 服务状态
        print_info("检查 Supabase 服务状态...")
        status_result = subprocess.run(
            ["npx", "supabase", "status"],
            cwd="backend",
            capture_output=True,
            text=True,
            shell=IS_WINDOWS,
            timeout=30
        )

        if status_result.returncode == 0:
            print_success("✓ Supabase 服务正在运行")

            # 从输出中解析服务信息
            status_lines = status_result.stdout.split('\n')
            for line in status_lines:
                line = line.strip()
                if 'API URL:' in line:
                    # 提取 API URL，例如：http://127.0.0.1:54321
                    api_url = line.split('API URL:')[1].strip()
                    connection_info["SUPABASE_URL"] = api_url
                    connection_info["NEXT_PUBLIC_SUPABASE_URL"] = api_url
                    connection_info["EXPO_PUBLIC_SUPABASE_URL"] = api_url.replace('127.0.0.1', 'localhost')
                    print_success(f"✓ 获取到 API URL: {api_url}")

        else:
            print_warning("⚠ Supabase 服务可能未运行，将使用默认配置")
            # 使用默认的本地开发配置
            connection_info["SUPABASE_URL"] = "http://127.0.0.1:54321"
            connection_info["NEXT_PUBLIC_SUPABASE_URL"] = "http://127.0.0.1:54321"
            connection_info["EXPO_PUBLIC_SUPABASE_URL"] = "http://localhost:54321"

    except (subprocess.SubprocessError, subprocess.TimeoutExpired) as e:
        print_warning(f"检查 Supabase 服务状态时出错: {e}")
        # 使用默认配置
        connection_info["SUPABASE_URL"] = "http://127.0.0.1:54321"
        connection_info["NEXT_PUBLIC_SUPABASE_URL"] = "http://127.0.0.1:54321"
        connection_info["EXPO_PUBLIC_SUPABASE_URL"] = "http://localhost:54321"

    # 尝试获取密钥信息
    try:
        # 检查是否有密钥文件或环境变量
        keys_result = subprocess.run(
            ["npx", "supabase", "status", "--output", "json"],
            cwd="backend",
            capture_output=True,
            text=True,
            shell=IS_WINDOWS,
            timeout=30
        )

        if keys_result.returncode == 0:
            try:
                import json
                status_data = json.loads(keys_result.stdout)

                # 从 JSON 输出中提取密钥（注意大小写）
                if 'ANON_KEY' in status_data:
                    connection_info["SUPABASE_ANON_KEY"] = status_data['ANON_KEY']
                    connection_info["NEXT_PUBLIC_SUPABASE_ANON_KEY"] = status_data['ANON_KEY']
                    print_success("✓ 获取到匿名密钥")

                if 'SERVICE_ROLE_KEY' in status_data:
                    connection_info["SUPABASE_SERVICE_ROLE_KEY"] = status_data['SERVICE_ROLE_KEY']
                    print_success("✓ 获取到服务角色密钥")

                if 'JWT_SECRET' in status_data:
                    connection_info["SUPABASE_JWT_SECRET"] = status_data['JWT_SECRET']
                    print_success("✓ 获取到 JWT 密钥")

            except json.JSONDecodeError:
                print_warning("无法解析 Supabase 状态 JSON 输出")
        else:
            print_warning("无法获取 Supabase 密钥信息")

    except Exception as e:
        print_warning(f"获取 Supabase 密钥时出错: {e}")

    # 如果仍然没有密钥，尝试从现有配置文件中获取
    if not connection_info["SUPABASE_ANON_KEY"]:
        existing_vars = load_existing_env_vars()
        supabase_vars = existing_vars.get("supabase", {})

        connection_info["SUPABASE_ANON_KEY"] = supabase_vars.get("SUPABASE_ANON_KEY", "")
        connection_info["SUPABASE_SERVICE_ROLE_KEY"] = supabase_vars.get("SUPABASE_SERVICE_ROLE_KEY", "")
        connection_info["SUPABASE_JWT_SECRET"] = supabase_vars.get("SUPABASE_JWT_SECRET", "")
        connection_info["NEXT_PUBLIC_SUPABASE_ANON_KEY"] = supabase_vars.get("SUPABASE_ANON_KEY", "")

        if connection_info["SUPABASE_ANON_KEY"]:
            print_info("使用现有配置文件中的 Supabase 密钥")

    return connection_info


# --- Supabase 管理类 ---
class SunaManager:
    """suna项目管理器"""

    def __init__(self, backend_dir: str = DEFAULT_BACKEND_DIR):
        """初始化 SunaManager

        Args:
            backend_dir (str): 后端目录路径
        """
        self.backend_dir = backend_dir

    def check_cli(self, skip_cli_check: bool = False) -> bool:
        """
        检查 Supabase CLI 依赖环境是否可用

        Args:
            skip_cli_check: 如果为 True，跳过 CLI 检查，直接返回 True

        Returns:
            bool: CLI 依赖环境是否可用
        """
        if skip_cli_check:
            print_info("跳过 Supabase CLI 检查")
            logger.info("Skipping Supabase CLI check as requested")
            return True

        try:
            # 首先检查是否已全局安装 supabase CLI
            try:
                result = subprocess.run(
                    ["supabase", "--version"],
                    capture_output=True,
                    text=True,
                    shell=IS_WINDOWS,
                    timeout=10
                )
                if result.returncode == 0:
                    version = result.stdout.strip()
                    print_success(f"Supabase CLI 可用: {version}")
                    logger.info(f"Supabase CLI check passed: {version}")
                    return True
            except (subprocess.TimeoutExpired, FileNotFoundError):
                pass  # 继续检查 npx 方式

            # 如果全局安装不可用，尝试 npx 方式（但设置较短超时）
            print_info("检查 Supabase CLI (npx)...")
            result = subprocess.run(
                ["npx", "--yes", "supabase", "--version"],
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=15,  # 缩短超时时间
            )
            if result.returncode == 0:
                version = result.stdout.strip()
                print_success(f"Supabase CLI 可用: {version}")
                logger.info(f"Supabase CLI check passed: {version}")
                return True
            else:
                print_warning("Supabase CLI 检查失败，但服务可能仍在运行")
                print_info("建议: 使用 --skip-cli-check 参数跳过此检查")
                logger.warning(f"Supabase CLI check failed: {result.stderr}")
                return False
        except subprocess.TimeoutExpired:
            print_warning("Supabase CLI 检查超时，但服务可能仍在运行")
            print_info("建议: 使用 --skip-cli-check 参数跳过此检查")
            logger.warning("Supabase CLI check timed out")
            return False
        except FileNotFoundError:
            print_error("Node.js/npm 未安装，请先安装 Node.js")
            logger.error("Node.js/npm not found in PATH")
            return False
        except Exception as e:
            print_warning(f"检查 Supabase CLI 时出错: {e}")
            print_info("建议: 使用 --skip-cli-check 参数跳过此检查")
            logger.warning(f"Error checking Supabase CLI: {e}")
            return False
    def _fix_database_permissions(self) -> bool:
        """
        修复数据库权限问题

        Returns:
            bool: 权限修复是否成功
        """
        print_info("正在尝试修复数据库权限...")

        # 获取数据库连接信息
        connection_info = self.get_connection_info()
        if not connection_info:
            print_error("无法获取数据库连接信息")
            return False

        db_url = connection_info.get("db_url") or connection_info.get("DATABASE_URL")
        if not db_url:
            print_error("无法获取数据库 URL")
            return False

        try:
            import psycopg2
        except ImportError:
            print_warning("psycopg2 未安装，无法自动修复权限")
            print_info("请手动安装: pip install psycopg2-binary")
            return False

        try:
            # 连接数据库
            conn = psycopg2.connect(db_url)
            conn.autocommit = True
            cursor = conn.cursor()

            print_info("检查数据库权限...")

            # 检查当前用户
            cursor.execute("SELECT current_user;")
            current_user = cursor.fetchone()[0]
            print_info(f"当前数据库用户: {current_user}")

            # 如果不是 postgres 用户，尝试切换到 postgres
            if current_user != 'postgres':
                print_info("尝试切换到 postgres 用户...")

                # 关闭当前连接
                cursor.close()
                conn.close()

                # 以 postgres 用户重新连接
                postgres_url = db_url.replace('postgres=postgres', 'postgres=postgres').replace('user=postgres', 'user=postgres')
                try:
                    conn = psycopg2.connect(postgres_url)
                    conn.autocommit = True
                    cursor = conn.cursor()

                    cursor.execute("SELECT current_user;")
                    new_user = cursor.fetchone()[0]
                    print_success(f"成功切换到用户: {new_user}")
                except Exception as e:
                    print_warning(f"无法切换到 postgres 用户: {e}")
                    return False

            # 修复 auth schema 权限
            print_info("修复 auth schema 权限...")

            # 给当前用户授予 auth schema 的所有权限
            try:
                cursor.execute("GRANT ALL ON SCHEMA auth TO postgres;")
                cursor.execute("GRANT ALL ON ALL TABLES IN SCHEMA auth TO postgres;")
                cursor.execute("GRANT ALL ON ALL SEQUENCES IN SCHEMA auth TO postgres;")
                cursor.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA auth GRANT ALL ON TABLES TO postgres;")
                cursor.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA auth GRANT ALL ON SEQUENCES TO postgres;")
                print_success("✓ 已修复 auth schema 权限")
            except Exception as e:
                print_warning(f"修复 auth schema 权限时出现警告: {e}")

            # 确保 auth.users 表的所有权
            try:
                cursor.execute("ALTER TABLE auth.users OWNER TO postgres;")
                print_success("✓ 已修复 auth.users 表所有权")
            except Exception as e:
                print_warning(f"修复 auth.users 表所有权时出现警告: {e}")

            # 提交更改
            conn.commit()
            cursor.close()
            conn.close()

            print_success("数据库权限修复完成")
            return True

        except Exception as e:
            print_error(f"修复数据库权限时出错: {e}")
            logger.exception("Failed to fix database permissions")
            return False

    def _auto_recovery_procedure(self) -> bool:
        """
        执行自动恢复流程

        Returns:
            bool: 恢复是否成功
        """
        print_info("执行自动恢复流程...")
        print_info("这将按顺序执行以下步骤：")
        print("  1. 确保 Supabase 服务正在运行")
        print("  2. 重启 Supabase 服务（带重试和诊断）")
        print("  3. 执行权限修复")

        success = True

        # 步骤 1: 确保 Supabase 服务正在运行
        print("\n" + "-" * 50)
        print_info("步骤 1/3: 检查 Supabase 服务状态...")

        try:
            status_result = subprocess.run(
                ["npx", "supabase", "status"],
                cwd=self.backend_dir,
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=30
            )

            if status_result.returncode == 0:
                print_success("✓ Supabase 服务正在运行")
            else:
                print_warning("⚠ Supabase 服务未运行或状态异常")
                success = False
        except (subprocess.SubprocessError, subprocess.TimeoutExpired) as e:
            print_warning(f"检查服务状态时出错: {e}")
            success = False

        # 步骤 2: 重启 Supabase 服务
        print("\n" + "-" * 50)
        print_info("步骤 2/3: 重启 Supabase 服务...")

        try:
            # 先停止服务
            print_info("停止现有服务...")
            stop_result = subprocess.run(
                ["npx", "supabase", "stop"],
                cwd=self.backend_dir,
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=60
            )

            if stop_result.returncode == 0:
                print_success("✓ 服务停止成功")
            else:
                print_warning("⚠ 停止服务时出现警告（可能服务未运行）")

            # 等待一下
            print_info("等待 3 秒...")
            time.sleep(3)

            # 重新启动服务
            print_info("重新启动服务...")
            start_result = subprocess.run(
                ["npx", "supabase", "start"],
                cwd=self.backend_dir,
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=300  # 5分钟超时
            )

            if start_result.returncode == 0:
                # 等待服务就绪
                print_info("等待服务就绪...")
                time.sleep(10)

                # 验证服务是否真的启动成功
                print_info("验证服务状态...")
                status_result = subprocess.run(
                    ["npx", "supabase", "status"],
                    cwd=self.backend_dir,
                    capture_output=True,
                    text=True,
                    shell=IS_WINDOWS,
                    timeout=30
                )

                if status_result.returncode == 0:
                    print_success("✓ Supabase 服务重启成功")
                else:
                    print_error("✗ Supabase 服务重启失败 - 状态检查不通过")
                    print_error(f"状态检查错误: {status_result.stderr}")

                    # 尝试诊断容器问题
                    print_info("尝试诊断容器问题...")
                    self._diagnose_container_issues()

                    success = False
            else:
                print_error("✗ Supabase 服务重启失败")
                print_error(f"错误输出: {start_result.stderr}")
                success = False

        except (subprocess.SubprocessError, subprocess.TimeoutExpired) as e:
            print_error(f"重启服务时出错: {e}")
            success = False

        # 步骤 3: 执行权限修复
        print("\n" + "-" * 50)
        print_info("步骤 3/3: 执行权限修复...")

        if not self._fix_database_permissions():
            print_error("✗ 权限修复失败")
            success = False
        else:
            print_success("✓ 权限修复完成")

        print("\n" + "-" * 50)
        if success:
            print_success("自动恢复流程完成！")
            return True
        else:
            print_error("自动恢复流程失败")
            return False

    def _diagnose_container_issues(self) -> None:
        """
        诊断容器问题并提供修复建议
        """
        print_info("检查最近的容器日志...")

        try:
            # 检查最近停止的容器
            result = subprocess.run(
                ["docker", "ps", "-a", "--filter", "name=supabase", "--format", "{{.Names}}|{{.Status}}"],
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=30
            )

            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                for line in lines:
                    if line.strip():
                        name, status = line.split('|', 1)
                        print_info(f"容器 {name}: {status}")

                        # 如果容器不健康，查看日志
                        if "unhealthy" in status or "exited" in status:
                            print_info(f"查看 {name} 的日志...")
                            log_result = subprocess.run(
                                ["docker", "logs", "--tail", "20", name],
                                capture_output=True,
                                text=True,
                                shell=IS_WINDOWS,
                                timeout=30
                            )
                            if log_result.returncode == 0:
                                logs = log_result.stdout.strip()
                                if logs:
                                    print_info("最近的日志:")
                                    for log_line in logs.split('\n')[-5:]:  # 只显示最后5行
                                        print(f"  {log_line}")
                                else:
                                    print_info("无日志输出")
        except (subprocess.SubprocessError, subprocess.TimeoutExpired) as e:
            print_warning(f"诊断容器问题时出错: {e}")

        # 提供修复建议
        print("\n" + "=" * 50)
        print_info("容器问题诊断完成")
        print_info("常见修复方法:")
        print("  1. 检查系统资源是否充足 (CPU/内存)")
        print("  2. 清理 Docker: docker system prune -a")
        print("  3. 重启 Docker 服务")
        print("  4. 检查端口冲突 (9321-9329)")
        print("  5. 尝试手动启动: npx supabase start --debug")
        print("=" * 50)

   


    def migrate_local(self) -> bool:
        """
        应用本地数据库迁移
        
        Returns:
            bool: 迁移是否成功
        """
        print_info("正在应用本地数据库迁移...")
        
        print("\n" + "=" * 70)
        print(f"{Colors.BOLD}本地迁移工作概览{Colors.ENDC}")
        print("=" * 70)
        print_info("本次迁移将执行以下操作：")
        print()
        migration_steps = [
            "检查 Supabase CLI 环境",
            "检查 Supabase 服务运行状态",
            "检查迁移文件",
            "重置数据库（删除现有数据）",
            "应用所有迁移文件（按时间顺序）",
            "执行种子数据（如果存在）",
        ]
        
        for i, step in enumerate(migration_steps, 1):
            print(f"  {i}. {step}")
        
        print()
        print_warning("注意：db reset 会删除所有现有数据并重新创建数据库架构")
        print("=" * 70)

        print("\n" + "=" * 70)
        print(f"{Colors.BOLD}环境检查{Colors.ENDC}")
        print("=" * 70)

        # 检查 CLI
        print_info("步骤 1/4: 检查 Supabase CLI 环境...")
        if not self.check_cli():
            return False
        print_success("✓ Supabase CLI 环境检查通过")
        print()

        # 检查服务是否运行
        print_info("步骤 2/4: 检查 Supabase 服务运行状态...")
        try:
            status_result = subprocess.run(
                ["npx", "supabase", "status"],
                cwd=self.backend_dir,
                check=True,
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
            )
            print_success("✓ Supabase 服务正在运行")
            logger.info("Supabase services are running")
        except subprocess.SubprocessError:
            print_error("✗ Supabase 服务未运行")
            print_info("请先启动服务: python3 supabase_setup.py start")
            logger.error("Supabase services are not running")
            return False
        print()

        # 检查迁移文件
        print_info("步骤 3/4: 检查迁移文件...")
        migrations_dir = os.path.join(self.backend_dir, "supabase", "migrations")
        migration_files = []
        
        if os.path.exists(migrations_dir):
            migration_files = sorted([
                f for f in os.listdir(migrations_dir)
                if f.endswith('.sql') and os.path.isfile(os.path.join(migrations_dir, f))
            ])
            
            if migration_files:
                print_success(f"✓ 找到 {len(migration_files)} 个迁移文件")
                print_info("迁移文件列表（按时间顺序）：")
                for i, migration_file in enumerate(migration_files[:10], 1):  # 只显示前10个
                    print(f"  {i}. {migration_file}")
                if len(migration_files) > 10:
                    print(f"  ... 还有 {len(migration_files) - 10} 个迁移文件")
            else:
                print_warning("⚠ 未找到迁移文件")
                print_info("  迁移目录: " + migrations_dir)
        else:
            print_warning(f"⚠ 迁移目录不存在: {migrations_dir}")
        
        print()

        # 检查种子文件
        seed_file = os.path.join(self.backend_dir, "supabase", "seed.sql")
        seed_exists = os.path.exists(seed_file)
        if seed_exists:
            print_info(f"✓ 找到种子文件: seed.sql")
        else:
            print_info("  （未找到种子文件）")
        print()

        # 用户确认
        print("=" * 70)
        print(f"{Colors.BOLD}迁移确认{Colors.ENDC}")
        print("=" * 70)
        print_warning("重要提示：")
        print("  - 这将重置数据库，删除所有现有数据")
        print("  - 数据库架构将根据迁移文件重新创建")
        if seed_exists:
            print("  - 将执行种子文件填充初始数据")
        print()
        response = input("确认继续执行迁移？(y/N): ")
        if response.lower() != "y":
            print_info("已取消迁移")
            return False
        print()

        print("=" * 70)
        print(f"{Colors.BOLD}执行迁移操作{Colors.ENDC}")
        print("=" * 70)

        try:
            # 执行迁移
            print_info("步骤 4/4: 执行数据库重置和迁移...")
            print_info("执行命令: npx supabase db reset")
            print_info("此操作包括：")
            print("  1. 删除现有数据库")
            print("  2. 创建新数据库")
            print(f"  3. 应用 {len(migration_files)} 个迁移文件")
            if seed_exists:
                print("  4. 执行种子文件")
            print()
            print_warning("这可能需要几分钟时间，请耐心等待...")
            print()

            # 首先尝试正常执行 db reset
            logger.info("Executing: npx supabase db reset")
            try:
                result = subprocess.run(
                    ["npx", "supabase", "db", "reset"],
                    cwd=self.backend_dir,
                    check=True,
                    capture_output=True,
                    text=True,
                    shell=IS_WINDOWS,
                )
            except subprocess.SubprocessError as e:
                error_msg = str(e.stderr or e.stdout or "")
                logger.warning(f"Initial db reset failed: {error_msg}")

                # 检查是否是权限问题
                if "must be owner of" in error_msg or "SQLSTATE 42501" in error_msg:
                    print_warning("检测到数据库权限问题，正在尝试修复...")
                    print_info("这通常是 auth schema 权限问题，尝试以 postgres 用户身份重新执行")

                    # 尝试修复权限问题
                    if self._fix_database_permissions():
                        print_info("权限修复完成，重新尝试数据库重置...")

                        # 再次尝试 db reset
                        try:
                            result = subprocess.run(
                                ["npx", "supabase", "db", "reset"],
                                cwd=self.backend_dir,
                                check=True,
                                capture_output=True,
                                text=True,
                                shell=IS_WINDOWS,
                            )
                            print_success("✓ 权限修复后数据库重置成功")
                        except subprocess.SubprocessError as retry_e:
                            print_error("即使修复权限后仍失败")
                            # 权限修复后仍失败，尝试自动恢复流程
                            if self._auto_recovery_procedure():
                                print_info("自动恢复完成，重试数据库重置...")
                                try:
                                    result = subprocess.run(
                                        ["npx", "supabase", "db", "reset"],
                                        cwd=self.backend_dir,
                                        check=True,
                                        capture_output=True,
                                        text=True,
                                        shell=IS_WINDOWS,
                                    )
                                    print_success("✓ 自动恢复后数据库重置成功")
                                except subprocess.SubprocessError as final_e:
                                    print_error("自动恢复后仍失败")
                                    raise final_e
                            else:
                                raise retry_e
                    else:
                        print_error("无法自动修复数据库权限")
                        # 权限修复失败，尝试自动恢复流程
                        if self._auto_recovery_procedure():
                            print_info("自动恢复完成，重试数据库重置...")
                            try:
                                result = subprocess.run(
                                    ["npx", "supabase", "db", "reset"],
                                    cwd=self.backend_dir,
                                    check=True,
                                    capture_output=True,
                                    text=True,
                                    shell=IS_WINDOWS,
                                )
                                print_success("✓ 自动恢复后数据库重置成功")
                            except subprocess.SubprocessError as recovery_e:
                                print_error("自动恢复后仍失败")
                                raise recovery_e
                        else:
                            raise e
                else:
                    # 不是权限问题，直接抛出异常
                    raise e

            print()
            print("=" * 70)
            print_success("✓ 所有迁移已成功应用！")
            print_success("✓ 本地 Supabase 数据库已就绪！")
            print("=" * 70)

            # 显示迁移结果摘要
            print("\n" + "=" * 70)
            print(f"{Colors.BOLD}迁移结果摘要{Colors.ENDC}")
            print("=" * 70)
            print_success(f"✓ 已应用 {len(migration_files)} 个迁移文件")
            if seed_exists:
                print_success("✓ 已执行种子文件")
            print_success("✓ 数据库架构已创建")
            print_success("✓ 数据库已准备就绪，可以开始使用")
            print()
            print_info("注意：对于本地 Supabase，'basejump' schema 已在 config.toml 中暴露")
            print("=" * 70)

            return True

        except subprocess.SubprocessError as e:
            print()
            print("=" * 70)
            print_error("✗ 迁移失败")
            print("=" * 70)
            print_error(f"错误信息: {e}")
            logger.exception("Failed to apply local migrations")
            if hasattr(e, "stderr") and e.stderr:
                print_error(f"错误输出: {e.stderr}")
                logger.error(f"Subprocess stderr: {e.stderr}")
            if hasattr(e, "stdout") and e.stdout:
                logger.error(f"Subprocess stdout: {e.stdout}")
            print()
            print_error("所有自动恢复尝试均已失败")
            print_info("请手动检查以下问题：")
            print("  1. 检查 Docker 服务是否正常运行")
            print("  2. 检查系统资源是否充足")
            print("  3. 尝试清理 Docker 容器和镜像")
            print("  4. 手动运行: cd backend && npx supabase db reset --debug")
            return False
        except Exception as e:
            print()
            print("=" * 70)
            print_error("✗ 迁移过程中出现意外错误")
            print("=" * 70)
            print_error(f"错误信息: {e}")
            logger.exception("Unexpected error during migration")
            return False


    def reset(self) -> bool:
        """
        重置 Supabase 项目（停止并清理）
        
        Returns:
            bool: 重置是否成功
        """
        print_warning("这将停止并清理 Supabase 项目")
        response = input("确认继续？(y/N): ")
        if response.lower() != "y":
            print_info("已取消重置")
            return False

        if not self.check_cli():
            return False

        try:
            # 停止服务
            # print_info("正在停止服务...")
            # subprocess.run(
            #     ["npx", "supabase", "stop"],
            #     cwd=self.backend_dir,
            #     capture_output=True,
            #     shell=IS_WINDOWS,
            # )

            # 清理数据（如果支持）
            print_info("正在清理数据...")
            subprocess.run(
                ["npx", "supabase", "db", "reset"],
                cwd=self.backend_dir,
                capture_output=True,
                shell=IS_WINDOWS,
            )

            print_success("Supabase 项目已重置")
            return True

        except subprocess.SubprocessError as e:
            print_warning(f"重置过程中出现警告: {e}")
            logger.warning(f"Reset command warning: {e}")
            return True
        except Exception as e:
            print_error(f"重置过程中出现意外错误: {e}")
            logger.exception("Unexpected error during reset")
            return False

    def env_config(self, setup_method="manual") -> bool:
        """
        配置环境文件（frontend/.env.local、backend/.env 等）

        Args:
            setup_method (str): 设置方法，"docker" 或 "manual"（默认: "manual"）

        Returns:
            bool: 配置是否成功
        """
        print_info(f"正在为 '{setup_method}' 设置配置环境文件...")

        # 检查必要目录
        required_dirs = ["backend", "frontend", "apps/mobile"]
        for directory in required_dirs:
            if not os.path.isdir(directory):
                print_error(f"未找到 '{directory}' 目录。请确保在 Suna 项目根目录中运行。")
                return False

        try:
            # 获取 Supabase 连接信息
            print_info("获取 Supabase 连接信息...")
            supabase_info = get_supabase_connection_info()

            # 加载现有环境变量
            env_vars = load_existing_env_vars()

            # 更新 Supabase 配置信息
            env_vars["supabase"].update({
                "SUPABASE_URL": supabase_info["SUPABASE_URL"],
                "NEXT_PUBLIC_SUPABASE_URL": supabase_info["NEXT_PUBLIC_SUPABASE_URL"],
                "EXPO_PUBLIC_SUPABASE_URL": supabase_info["EXPO_PUBLIC_SUPABASE_URL"],
                "SUPABASE_ANON_KEY": supabase_info["SUPABASE_ANON_KEY"],
                "SUPABASE_SERVICE_ROLE_KEY": supabase_info["SUPABASE_SERVICE_ROLE_KEY"],
                "SUPABASE_JWT_SECRET": supabase_info["SUPABASE_JWT_SECRET"],
            })

            # 同时更新 frontend 配置
            env_vars["frontend"].update({
                "NEXT_PUBLIC_SUPABASE_URL": supabase_info["NEXT_PUBLIC_SUPABASE_URL"],
                "NEXT_PUBLIC_SUPABASE_ANON_KEY": supabase_info["NEXT_PUBLIC_SUPABASE_ANON_KEY"],
                "NEXT_PUBLIC_ENV_MODE": "local",
                "NEXT_PUBLIC_BACKEND_URL": "http://localhost:9106/api",
                "NEXT_PUBLIC_URL": "http://localhost:9105",
            })

            # --- 后端 .env ---
            redis_host = "localhost"  # Redis 主机始终使用 localhost

            # 如果不存在则生成 ENCRYPTION_KEY
            encryption_key = env_vars["mcp"].get("MCP_CREDENTIAL_ENCRYPTION_KEY")
            if not encryption_key:
                encryption_key = generate_encryption_key()
                env_vars["mcp"]["MCP_CREDENTIAL_ENCRYPTION_KEY"] = encryption_key

            backend_env = {
                "ENV_MODE": "local",
                # 后端 Supabase 变量 - 使用获取到的实际配置
                "SUPABASE_URL": env_vars["supabase"].get("SUPABASE_URL", ""),
                "SUPABASE_ANON_KEY": env_vars["supabase"].get("SUPABASE_ANON_KEY", ""),
                "SUPABASE_SERVICE_ROLE_KEY": env_vars["supabase"].get("SUPABASE_SERVICE_ROLE_KEY", ""),
                "SUPABASE_JWT_SECRET": env_vars["supabase"].get("SUPABASE_JWT_SECRET", ""),
                "REDIS_HOST": redis_host,
                "REDIS_PORT": "6380",
                "REDIS_PASSWORD": "",
                "REDIS_SSL": "false",
                **env_vars["llm"],
                **env_vars["search"],
                **env_vars["rapidapi"],
                **env_vars.get("cron", {}),
                **env_vars["webhook"],
                **env_vars["mcp"],
                **env_vars["composio"],
                **env_vars["daytona"],
                **env_vars["kortix"],
                **env_vars.get("vapi", {}),
                **env_vars.get("stripe", {}),
                **env_vars.get("langfuse", {}),
                **env_vars.get("monitoring", {}),
                **env_vars.get("storage", {}),
                **env_vars.get("email", {}),
                "ENCRYPTION_KEY": encryption_key,
                "NEXT_PUBLIC_URL": "http://localhost:9105",
            }

            backend_env_content = f"# 由 Suna 安装脚本为 '{setup_method}' 设置生成\n\n"
            for key, value in backend_env.items():
                backend_env_content += f"{key}={value or ''}\n"

            with open(os.path.join("backend", ".env"), "w") as f:
                f.write(backend_env_content)
            print_success("已创建 backend/.env 文件并包含 ENCRYPTION_KEY。")

            # --- 前端 .env.local ---
            # 使用获取到的 Supabase 配置
            backend_url = "http://localhost:9106/api"

            frontend_env = {
                "NEXT_PUBLIC_ENV_MODE": env_vars["frontend"].get("NEXT_PUBLIC_ENV_MODE", "local"),
                "NEXT_PUBLIC_SUPABASE_URL": env_vars["supabase"].get("NEXT_PUBLIC_SUPABASE_URL", ""),
                "NEXT_PUBLIC_SUPABASE_ANON_KEY": env_vars["supabase"].get("SUPABASE_ANON_KEY", ""),
                "NEXT_PUBLIC_BACKEND_URL": env_vars["frontend"].get("NEXT_PUBLIC_BACKEND_URL", "http://localhost:9106/api"),
                "NEXT_PUBLIC_URL": env_vars["frontend"].get("NEXT_PUBLIC_URL", "http://localhost:9105"),
                "PORT": "9105",
                "KORTIX_ADMIN_API_KEY": env_vars["kortix"]["KORTIX_ADMIN_API_KEY"],
                **{k: v for k, v in env_vars.get("frontend", {}).items()
                   if k not in ["NEXT_PUBLIC_ENV_MODE", "NEXT_PUBLIC_SUPABASE_URL",
                               "NEXT_PUBLIC_SUPABASE_ANON_KEY", "NEXT_PUBLIC_BACKEND_URL", "NEXT_PUBLIC_URL"]},
            }

            frontend_env_content = "# 由 Suna 安装脚本生成\n\n"
            for key, value in frontend_env.items():
                frontend_env_content += f"{key}={value or ''}\n"

            with open(os.path.join("frontend", ".env.local"), "w") as f:
                f.write(frontend_env_content)
            print_success("已创建 frontend/.env.local 文件。")

            # --- 移动应用 .env ---
            # 移动应用将从设备访问，因此应使用 localhost（不是 Docker 主机）
            # 用户需要根据网络设置更新此配置
            mobile_env = {
                "EXPO_PUBLIC_ENV_MODE": "local",  # production, staging, 或 local
                "EXPO_PUBLIC_SUPABASE_URL": env_vars["supabase"].get("EXPO_PUBLIC_SUPABASE_URL", ""),
                "EXPO_PUBLIC_SUPABASE_ANON_KEY": env_vars["supabase"].get("SUPABASE_ANON_KEY", ""),
                "EXPO_PUBLIC_BACKEND_URL": "http://localhost:9106/api",
                "EXPO_PUBLIC_URL": "http://localhost:9105",
            }

            mobile_env_content = "# 由 Suna 安装脚本生成\n\n"
            for key, value in mobile_env.items():
                mobile_env_content += f"{key}={value or ''}\n"

            with open(os.path.join("apps", "mobile", ".env"), "w") as f:
                f.write(mobile_env_content)
            print_success("已创建 apps/mobile/.env 文件。")

            print()
            print_success("环境文件配置成功！")
            print_info("现在可以运行 Suna 服务了。")
            return True

        except Exception as e:
            print_error(f"配置环境文件时出现错误: {e}")
            logger.exception("Error during environment configuration")
            return False


# --- 命令行接口 ---
def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="Suna 数据前移和环境配置工具 - 提供 suna项目的迁移、重置、环境配置等管理功能",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s migrate    # 应用本地数据库迁移
  %(prog)s reset            # 重置项目
  %(prog)s env      # 配置环境文件


        """,
    )

    parser.add_argument(
        "--backend-dir",
        default=DEFAULT_BACKEND_DIR,
        help=f"后端目录路径（默认: {DEFAULT_BACKEND_DIR}）",
    )

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # migrate-local 命令
    subparsers.add_parser("migrate", help="应用本地数据库迁移")

    # reset 命令
    subparsers.add_parser("reset", help="重置 Supabase 项目")

    # env-config 命令
    env_parser = subparsers.add_parser("env", help="配置环境文件")
    env_parser.add_argument(
        "setup_method",
        nargs="?",
        choices=["manual", "docker"],
        default="manual",
        help="设置方法：manual（默认）或 docker",
    )
 

    args = parser.parse_args()

    # 打印横幅
    print_banner()

    # 创建管理器实例
    manager = SunaManager(backend_dir=args.backend_dir)

    # 执行命令

    if args.command == "migrate":
        success = manager.migrate_local()
        sys.exit(0 if success else 1)

    elif args.command == "reset":
        success = manager.reset()
        sys.exit(0 if success else 1)

    elif args.command == "env":
        success = manager.env_config(setup_method=getattr(args, 'setup_method', 'manual'))
        sys.exit(0 if success else 1)


    

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()

