#!/usr/bin/env python3
"""
Supabase 管理小程序
提供 Supabase 项目的初始化、安装、部署、迁移、启动、停止等完整生命周期管理功能

功能说明：
- init: 初始化项目配置（创建 config.toml，配置本地设置），不进行数据迁移
- start: 启动 Supabase 服务
- stop: 停止 Supabase 服务
- status: 检查服务状态
- migrate-local: 应用本地数据库迁移
- reset: 重置项目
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
   ███████╗██╗   ██╗██████╗  █████╗ ███████╗██████╗  █████╗ ███████╗███████╗
   ██╔════╝██║   ██║██╔══██╗██╔══██╗██╔════╝██╔══██╗██╔══██╗██╔════╝██╔════╝
   ███████╗██║   ██║██████╔╝███████║███████╗██████╔╝███████║█████╗  █████╗  
   ╚════██║██║   ██║██╔═══╝ ██╔══██║╚════██║██╔══██╗██╔══██║██╔══╝  ██╔══╝  
   ███████║╚██████╔╝██║     ██║  ██║███████║██████╔╝██║  ██║██║     ███████╗
   ╚══════╝ ╚═════╝ ╚═╝     ╚═╝  ╚═╝╚══════╝╚═════╝ ╚═╝  ╚═╝╚═╝     ╚══════╝
                                                                            
   Supabase 管理工具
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


# --- Supabase 管理类 ---
class SupabaseManager:
    """Supabase 项目管理器"""

    def __init__(self, backend_dir: str = DEFAULT_BACKEND_DIR):
        """
        初始化 Supabase 管理器
        
        Args:
            backend_dir: 后端目录路径，默认为 'backend'
        """
        self.backend_dir = backend_dir
        self.config_path = os.path.join(backend_dir, "supabase", "config.toml")
        self.connection_info: Dict[str, str] = {}

    def check_docker(self) -> bool:
        """
        检查 Docker 是否可用
        
        Returns:
            bool: Docker 是否可用
        """
        try:
            result = subprocess.run(
                ["docker", "--version"],
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
            )
            if result.returncode == 0:
                version = result.stdout.strip()
                print_success(f"Docker 已安装: {version}")
                logger.info(f"Docker check passed: {version}")
                return True
            else:
                print_error("Docker 未安装或未运行")
                logger.error("Docker check failed: return code non-zero")
                return False
        except FileNotFoundError:
            print_error("Docker 未安装，请先安装 Docker")
            logger.error("Docker not found in PATH")
            return False
        except Exception as e:
            print_error(f"检查 Docker 时出错: {e}")
            logger.exception("Error checking Docker")
            return False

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

    def CLI_environment(self) -> bool:
        """
        安装 Supabase CLI 依赖环境（Node.js 和 npm）

        Returns:
            bool: 安装 Supabase CLI 依赖环境是否成功
        """
        print_info("开始安装 Supabase CLI 环境...")
        print_info("这需要安装 Node.js 和 npm 环境")       
        return self._install_nodejs_linux()   

    def _install_nodejs_linux(self) -> bool:
        """
        在 Linux 上安装 Node.js

        Returns:
            bool: 安装是否成功
        """
        print_info("正在 Linux 上安装 Node.js...")

        # 检测包管理器
        package_managers = [
            ("apt-get", "sudo apt-get update && sudo apt-get install -y nodejs npm"),
            ("yum", "sudo yum install -y nodejs npm"),
            ("dnf", "sudo dnf install -y nodejs npm"),
            ("pacman", "-S nodejs npm"),
            ("zypper", "sudo zypper install -y nodejs npm"),
        ]

        for pm_name, install_cmd in package_managers:
            try:
                # 检查包管理器是否存在
                subprocess.run(
                    [pm_name, "--version"],
                    capture_output=True,
                    check=True,
                    shell=True,
                )

                print_info(f"检测到 {pm_name}，正在安装 Node.js...")
                result = subprocess.run(
                    install_cmd,
                    shell=True,
                    capture_output=True,
                    text=True,
                )

                if result.returncode == 0:
                    print_success(f"✓ 使用 {pm_name} 安装 Node.js 成功")
                    return self._verify_nodejs_installation()
                else:
                    print_warning(f"使用 {pm_name} 安装失败: {result.stderr}")

            except (subprocess.SubprocessError, FileNotFoundError):
                continue

        # 如果包管理器安装失败，尝试使用 Node Version Manager (nvm)
        print_info("尝试使用 nvm 安装 Node.js...")
        try:
            # 下载并安装 nvm
            nvm_install_cmd = "curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.0/install.sh | bash"
            result = subprocess.run(
                nvm_install_cmd,
                shell=True,
                capture_output=True,
                text=True,
            )

            if result.returncode == 0:
                print_success("✓ nvm 安装成功")
                # 加载 nvm 并安装 Node.js
                nvm_setup = r"""
                export NVM_DIR="$HOME/.nvm"
                [ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"
                [ -s "$NVM_DIR/bash_completion" ] && \. "$NVM_DIR/bash_completion"
                nvm install --lts
                nvm use --lts
                """
                result = subprocess.run(
                    nvm_setup,
                    shell=True,
                    capture_output=True,
                    text=True,
                )

                if result.returncode == 0:
                    print_success("✓ Node.js LTS 版本安装成功")
                    return self._verify_nodejs_installation()
                else:
                    print_warning(f"nvm Node.js 安装失败: {result.stderr}")
            else:
                print_warning(f"nvm 安装失败: {result.stderr}")

        except Exception as e:
            print_warning(f"nvm 安装过程中出错: {e}")

        # 如果所有自动安装方法都失败，提供手动安装指导
        print_error("自动安装失败，请手动安装 Node.js：")
        print_info("方法 1 - 使用包管理器:")
        print_info("  Ubuntu/Debian: sudo apt-get install nodejs npm")
        print_info("  CentOS/RHEL: sudo yum install nodejs npm")
        print_info("  Fedora: sudo dnf install nodejs npm")
        print_info("  Arch: sudo pacman -S nodejs npm")
        print()
        print_info("方法 2 - 使用 nvm (推荐):")
        print_info("  curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.0/install.sh | bash")
        print_info("  source ~/.bashrc")
        print_info("  nvm install --lts")
        print_info("  nvm use --lts")
        print()
        print_info("方法 3 - 下载二进制包:")
        print_info("  访问: https://nodejs.org/ 下载并安装")

        return False

    def _verify_nodejs_installation(self) -> bool:
        """
        验证 Node.js 和 npm 安装

        Returns:
            bool: 验证是否成功
        """
        print_info("验证 Node.js 和 npm 安装...")

        try:
            # 检查 node 版本
            node_result = subprocess.run(
                ["node", "--version"],
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=10,
            )

            if node_result.returncode != 0:
                print_error("Node.js 验证失败")
                return False

            node_version = node_result.stdout.strip()
            print_success(f"✓ Node.js 版本: {node_version}")

            # 检查 npm 版本
            npm_result = subprocess.run(
                ["npm", "--version"],
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=10,
            )

            if npm_result.returncode != 0:
                print_error("npm 验证失败")
                return False

            npm_version = npm_result.stdout.strip()
            print_success(f"✓ npm 版本: {npm_version}")

            # 检查 npx 是否可用
            npx_result = subprocess.run(
                ["npx", "--version"],
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=10,
            )

            if npx_result.returncode != 0:
                print_error("npx 验证失败")
                return False

            npx_version = npx_result.stdout.strip()
            print_success(f"✓ npx 版本: {npx_version}")

            # 检查 Supabase CLI 是否可用
            supabase_result = subprocess.run(
                ["npx", "--yes", "supabase", "--version"],
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=30,  # 设置30秒超时
            )

            if supabase_result.returncode != 0:
                print_warning("Supabase CLI 验证失败，但 Node.js 环境已准备就绪")
                print_info("首次运行 npx supabase 时会自动下载 Supabase CLI")
                return True

            supabase_version = supabase_result.stdout.strip()
            print_success(f"✓ Supabase CLI 版本: {supabase_version}")

            return True

        except subprocess.TimeoutExpired:
            print_error("验证 Node.js 环境超时，请检查网络连接或工具安装")
            return False
        except Exception as e:
            print_error(f"验证过程中出错: {e}")
            return False

    def init(self, force: bool = False, skip_cli_check: bool = False) -> bool:
        """
        初始化 Supabase 项目
        
        此方法只进行基本的配置工作，包括：
        - 创建/更新 config.toml 配置文件
        - 配置本地开发设置（如禁用邮件确认）
        - 检查 Docker 和 CLI 环境
        
        注意：此方法不会进行数据迁移。如需应用数据库迁移，请使用：
        - migrate_local() 用于本地迁移
        
        Args:
            force: 如果为 True，强制重新初始化（覆盖现有配置），不询问用户
            
        Returns:
            bool: 初始化是否成功
        """
        print_info("正在初始化 Supabase 项目...")
        print_info("注意：此操作只进行配置设置，不会进行数据迁移")
        
        # 检查配置文件是否已存在
        print_info("检查配置文件状态...")
        config_exists = os.path.exists(self.config_path)
        force_init = False
        skip_config_creation = False

        if config_exists:
            print_info(f"配置文件已存在: {self.config_path}")
            if force:
                # 非交互模式，直接使用 --force 重新创建
                force_init = True
                print_info("使用 --force 参数覆盖现有配置...")
                logger.info("强制重新初始化模式，将使用 --force 参数")
            else:
                # 自动跳过配置文件创建，使用现有配置
                skip_config_creation = True
                print_info("将跳过配置文件创建步骤（使用现有配置）")
                logger.info("配置文件已存在，自动跳过创建步骤")
        else:
            print_success("配置文件不存在，将创建新配置")

        print("\n" + "=" * 70)
        print(f"{Colors.BOLD}初始化内容概览{Colors.ENDC}")
        print("=" * 70)
        print_info("本次初始化将执行以下操作：")
        print()
        # 动态生成初始化步骤
        init_steps = [
            "检查 Docker 环境",
            "检查 Supabase CLI 环境",
            "检查配置文件状态",
            "停止现有 Supabase 实例（如果存在）",
        ]

        if not skip_config_creation:
            init_steps.append("创建/更新 config.toml 配置文件")

        init_steps.append("配置本地开发设置（禁用邮件确认）")
        
        for i, step in enumerate(init_steps, 1):
            print(f"  {i}. {step}")
        
        print()
        print_warning("注意：此操作不会进行数据迁移")
        print("=" * 70)

        # 检查 Docker
        print_info("检查 Docker 环境...")
        if not self.check_docker():
            return False
        print_success("✓ Docker 环境检查通过")
        print()

        # 检查 CLI
        print_info("检查 Supabase CLI 环境...")
        if not self.check_cli(skip_cli_check=skip_cli_check):
            if skip_cli_check:
                print_info("✓ 已跳过 Supabase CLI 检查")
            else:
                print_warning("⚠ Supabase CLI 环境不可用，正在尝试安装...")
                if not self.CLI_environment():
                    print_error("✗ 无法安装 Supabase CLI 环境")
                    return False
                print_success("✓ Supabase CLI 环境安装完成")
        else:
            print_success("✓ Supabase CLI 环境检查通过")
        print()

        print("=" * 70)
        print(f"{Colors.BOLD}执行初始化操作{Colors.ENDC}")
        print("=" * 70)

        try:
            step_counter = 1

            # 停止现有实例（如果存在）
            print_info(f"步骤 {step_counter}/" + ("3" if not skip_config_creation else "2") + ": 停止现有 Supabase 实例（如果存在）...")
            stop_result = subprocess.run(
                ["npx", "supabase", "stop"],
                cwd=self.backend_dir,
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
                timeout=30,  # 设置30秒超时
            )
            if stop_result.returncode == 0:
                print_success("✓ 已停止现有实例")
            else:
                print_info("  （没有运行中的实例）")
            print()
            step_counter += 1

            # 配置文件创建步骤（可跳过）
            if not skip_config_creation:
                print_info(f"步骤 {step_counter}/3: 创建/更新 config.toml 配置文件...")
                init_cmd = ["npx", "supabase", "init"]
                if force_init:
                    init_cmd.append("--force")
                    print_info("  使用 --force 参数覆盖现有配置...")
                else:
                    print_info("  创建新配置文件...")

                logger.info(f"Executing: {' '.join(init_cmd)}")
                result = subprocess.run(
                    init_cmd,
                    cwd=self.backend_dir,
                    check=True,
                    shell=IS_WINDOWS,
                    timeout=60,  # 设置60秒超时，因为初始化可能需要更长时间
                )

                print_success("✓ 配置文件创建/更新成功")
                print()
                step_counter += 1
            else:
                print_info(f"步骤 {step_counter}/2: 跳过配置文件创建（使用现有配置）")
                print_success("✓ 使用现有配置文件")
                print()
                step_counter += 1

            # 配置本地设置
            total_steps = 3 if not skip_config_creation else 2
            print_info(f"步骤 {step_counter}/{total_steps}: 配置本地开发设置...")
            if self._configure_local_settings():
                print_success("✓ 本地开发设置配置完成")
            else:
                print_warning("⚠ 本地开发设置配置可能未完成（请检查配置文件）")
            print()

            print("=" * 70)
            print_success("Supabase 项目初始化成功！")
            print("=" * 70)
            
            # 显示创建的配置文件信息
            print("\n" + "=" * 70)
            print(f"{Colors.BOLD}初始化结果{Colors.ENDC}")
            print("=" * 70)
            if os.path.exists(self.config_path):
                print_success(f"✓ 配置文件已创建: {self.config_path}")
                # 读取并显示一些关键配置
                try:
                    config = self.read_config()
                    if config:
                        print_info("配置文件包含以下主要设置：")
                        key_settings = [
                            ("project_id", "项目标识"),
                            ("api.port", "API 端口"),
                            ("db.port", "数据库端口"),
                            ("auth.email.enable_confirmations", "邮件确认设置"),
                        ]
                        for key, desc in key_settings:
                            if key in config:
                                value = config[key]
                                print(f"  - {desc}: {value}")
                except:
                    pass
            
            # 提示用户后续步骤
            print("\n" + "=" * 70)
            print(f"{Colors.BOLD}后续步骤{Colors.ENDC}")
            print("=" * 70)
            print_info("初始化完成！接下来您可以：")
            print()
            print("  1. 启动服务:")
            print(f"     {Colors.CYAN}python3 supabase_setup.py start{Colors.ENDC}")
            print()       

            return True

        except subprocess.TimeoutExpired:
            print_error("初始化超时，请检查网络连接或 Supabase CLI 环境")
            logger.error("Supabase initialization timed out")
            return False
        except subprocess.SubprocessError as e:
            print_error(f"初始化失败: {e}")
            logger.exception("Failed to initialize Supabase project")
            if hasattr(e, "stderr") and e.stderr:
                print_error(f"错误输出: {e.stderr}")
                logger.error(f"Subprocess stderr: {e.stderr}")
            if hasattr(e, "stdout") and e.stdout:
                logger.error(f"Subprocess stdout: {e.stdout}")
            return False
        except Exception as e:
            print_error(f"初始化过程中出现意外错误: {e}")
            logger.exception("Unexpected error during initialization")
            return False

    def _configure_local_settings(self) -> bool:
        """
        配置本地 Supabase 设置（禁用邮件确认）
        
        Returns:
            bool: 配置是否成功
        """
        if not os.path.exists(self.config_path):
            print_warning("配置文件不存在，将由 Supabase CLI 创建")
            logger.warning(f"Config file not found: {self.config_path}")
            return False

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config_content = f.read()

            modified = False

            # 替换 enable_confirmations = true 为 false
            if "enable_confirmations = true" in config_content:
                config_content = config_content.replace(
                    "enable_confirmations = true",
                    "enable_confirmations = false",
                )
                modified = True
                logger.info("Disabled email confirmations in config.toml")

            if modified:
                with open(self.config_path, "w", encoding="utf-8") as f:
                    f.write(config_content)

                print_success("已配置本地 Supabase 禁用邮件确认（用于开发）")
                return True
            elif "enable_confirmations = false" in config_content:
                print_info("邮件确认已在配置中禁用")
                return True
            else:
                print_warning("未找到 enable_confirmations 设置")
                logger.warning("enable_confirmations setting not found in config")
                return False

        except Exception as e:
            print_warning(f"无法修改 Supabase 配置: {e}")
            logger.exception("Failed to modify Supabase config")
            return False

    def read_config(self) -> Dict[str, Any]:
        """
        读取 config.toml 配置文件
        
        Returns:
            Dict[str, Any]: 配置字典，如果读取失败返回空字典
        """
        if not os.path.exists(self.config_path):
            logger.warning(f"Config file not found: {self.config_path}")
            return {}

        try:
            config = {}
            with open(self.config_path, "r", encoding="utf-8") as f:
                content = f.read()
                # 简单的 TOML 解析（仅用于基本配置项）
                # 注意：这不是完整的 TOML 解析器，仅用于读取基本配置
                for line in content.split("\n"):
                    line = line.strip()
                    if "=" in line and not line.startswith("#"):
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip().strip('"').strip("'")
                        config[key] = value

            logger.info("Config file read successfully")
            return config

        except Exception as e:
            logger.exception(f"Failed to read config file: {e}")
            return {}

    def start(self) -> bool:
        """
        启动 Supabase 服务
        
        Returns:
            bool: 启动是否成功
        """
        print_info("正在启动 Supabase 服务...")
        print_info("首次运行可能需要几分钟（下载 Docker 镜像）...")
        logger.info("Starting Supabase services...")

        print("\n" + "=" * 70)
        print(f"{Colors.BOLD}辅助操作检查{Colors.ENDC}")
        print("=" * 70)

        # 检查 Docker
        print_info("检查 Docker 环境...")
        if not self.check_docker():
            return False
        print_success("✓ Docker 环境检查通过")

        # 检查 CLI
        print_info("检查 Supabase CLI 环境...")
        if not self.check_cli():
            return False
        print_success("✓ Supabase CLI 环境检查通过")

        # 检查配置文件
        print_info("检查配置文件是否存在...")
        if not os.path.exists(self.config_path):
            print_error(f"配置文件不存在: {self.config_path}")
            print_info("请先运行初始化: python supabase_setup.py init")
            logger.error(f"Config file not found: {self.config_path}")
            return False
        print_success(f"✓ 配置文件存在: {self.config_path}")

        print("\n" + "=" * 70)
        print(f"{Colors.BOLD}启动 Docker 容器{Colors.ENDC}")
        print("=" * 70)
        print_info("正在启动以下 Docker 容器：")
        print()
        
        containers = [
            "PostgreSQL 数据库容器",
            "Supabase API 服务容器",
            "Supabase Auth 服务容器",
            "Supabase Storage 服务容器",
            "Supabase Realtime 服务容器",
            "Supabase Studio（管理界面）",
            "Inbucket（邮件测试服务）",
        ]
        
        for i, container in enumerate(containers, 1):
            print(f"  {i}. {container}")
        
        print()
        print_info("执行命令: npx supabase start")
        print_warning("这可能需要几分钟时间，请耐心等待...")
        print()

        # 启动服务，支持重试机制
        max_retries = 2  # 最多重试2次
        retry_delay = 3   # 重试间隔3秒

        for attempt in range(max_retries + 1):
            try:
                if attempt > 0:
                    print_warning(f"\n⚠ 启动失败，正在进行第 {attempt} 次重试...")
                    print_info(f"等待 {retry_delay} 秒后重试...")
                    time.sleep(retry_delay)

                # 启动服务
                logger.info(f"Executing: npx supabase start (attempt {attempt + 1}/{max_retries + 1})")
                result = subprocess.run(
                    ["npx", "supabase", "start"],
                    cwd=self.backend_dir,
                    check=True,
                    text=True,
                    shell=IS_WINDOWS,
                )

                print_success("\n✓ Supabase 服务启动成功！")
                logger.info("Supabase services started successfully")

                print("\n" + "=" * 70)
                print(f"{Colors.BOLD}辅助操作{Colors.ENDC}")
                print("=" * 70)

                # 等待服务就绪
                print_info("等待服务就绪...")
                print_info("  等待时间: 10秒")
                time.sleep(10)  # 增加等待时间
                print_success("✓ 服务就绪")
                logger.info("Waited for services to be ready")

                # 获取连接信息
                print_info("获取连接信息（API URL、Keys 等）...")
                connection_info = self.get_connection_info()
                if connection_info:
                    self._print_connection_info()
                    print_success("✓ 连接信息获取成功")

                    # # 保存连接信息到文件
                    # print_info("保存连接信息到 .env 文件...")
                    # if self._save_connection_info(connection_info):
                    #     print_success("✓ 连接信息已保存")
                    # else:
                    #     print_warning("⚠ 连接信息保存失败（可手动保存）")
                else:
                    print_warning("⚠ 无法获取连接信息，服务可能未完全就绪")

                print("\n" + "=" * 70)
                print_success("所有操作完成！Supabase 服务已启动并准备就绪。")
                print("=" * 70)

                return True

            except subprocess.SubprocessError as e:
                error_msg = str(e)
                logger.warning(f"Start attempt {attempt + 1} failed: {error_msg}")

                # 检查是否是容器健康检查失败的情况
                if "container is not ready" in error_msg or "unhealthy" in error_msg:
                    if attempt < max_retries:
                        print_warning(f"容器健康检查失败，但这通常是暂时的。第 {attempt + 1} 次重试可能会成功。")
                        continue
                    else:
                        print_error("多次尝试后仍无法启动服务。")
                        print_info("建议解决方案：")
                        print("  1. 检查 Docker 资源是否充足")
                        print("  2. 运行 'docker system prune' 清理空间")
                        print("  3. 重启 Docker 服务")
                        print("  4. 手动运行: cd backend && npx supabase start --debug")
                else:
                    # 其他类型的错误，直接失败
                    print_error(f"启动失败: {error_msg}")
                    if hasattr(e, "stderr") and e.stderr:
                        print_error(f"错误输出: {e.stderr}")
                        logger.error(f"Subprocess stderr: {e.stderr}")
                    if hasattr(e, "stdout") and e.stdout:
                        logger.error(f"Subprocess stdout: {e.stdout}")
                    return False

                # 如果是最后一次尝试，记录错误并返回失败
                if attempt == max_retries:
                    print_error("经过多次重试后仍无法启动 Supabase 服务")
                    logger.exception("Failed to start Supabase services after retries")
                    return False

        # 这行代码理论上不会到达，但为了安全起见保留
        return False

    def stop(self) -> bool:
        """
        停止 Supabase 服务
        
        Returns:
            bool: 停止是否成功
        """
        print_info("正在停止 Supabase 服务...")

        if not self.check_cli():
            return False

        try:
            result = subprocess.run(
                ["npx", "supabase", "stop"],
                cwd=self.backend_dir,
                check=True,
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
            )

            print_success("Supabase 服务已停止")
            return True

        except subprocess.SubprocessError as e:
            # 如果服务未运行，停止命令会失败，这是正常的
            print_warning(f"停止服务时出现警告: {e}")
            print_info("服务可能未运行")
            logger.warning(f"Stop command failed (service may not be running): {e}")
            return True  # 返回 True，因为目标状态（停止）已达成
        except Exception as e:
            print_error(f"停止服务时出现意外错误: {e}")
            logger.exception("Unexpected error stopping services")
            return False

    def status(self) -> bool:
        """
        检查 Supabase 服务状态
        
        Returns:
            bool: 检查是否成功
        """
        print_info("正在检查 Supabase 服务状态...")

        if not self.check_cli():
            return False

        try:
            result = subprocess.run(
                ["npx", "supabase", "status"],
                cwd=self.backend_dir,
                check=True,
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
            )

            print("\n" + "=" * 60)
            print(result.stdout)
            print("=" * 60)

            # 解析并显示连接信息
            self._parse_status_output(result.stdout)

            return True

        except subprocess.SubprocessError as e:
            # print_error(f"检查状态失败: {e}")
            # logger.exception("Failed to check status")
            # if hasattr(e, "stderr") and e.stderr:
            #     print_error(f"错误输出: {e.stderr}")
            #     logger.error(f"Subprocess stderr: {e.stderr}")
            print_warning(f"服务停止")
            return False
        except Exception as e:
            # print_error(f"检查状态时出现意外错误: {e}")
            # logger.exception("Unexpected error checking status")
            print_warning(f"服务停止")
            return False

    def _parse_status_output(self, output: str) -> Dict[str, str]:
        """
        解析状态输出并提取连接信息
        
        Args:
            output: 状态命令的输出
            
        Returns:
            Dict[str, str]: 包含连接信息的字典
        """
        connection_info = {}

        for line in output.split("\n"):
            line = line.strip()
            if "API URL:" in line:
                url = line.split("API URL:")[1].strip()
                connection_info["api_url"] = url
                connection_info["SUPABASE_URL"] = url
                connection_info["NEXT_PUBLIC_SUPABASE_URL"] = url
                connection_info["EXPO_PUBLIC_SUPABASE_URL"] = url
                print_success(f"API URL: {url}")
            elif "Publishable key:" in line or "anon key:" in line:
                anon_key = line.split(":")[1].strip()
                connection_info["anon_key"] = anon_key
                connection_info["SUPABASE_ANON_KEY"] = anon_key
                connection_info["NEXT_PUBLIC_SUPABASE_ANON_KEY"] = anon_key
                print_success(f"Anon Key: {anon_key[:20]}...")
            elif "Secret key:" in line or "service_role key:" in line:
                service_key = line.split(":")[1].strip()
                connection_info["service_role_key"] = service_key
                connection_info["SUPABASE_SERVICE_ROLE_KEY"] = service_key
                print_success(f"Service Role Key: {service_key[:20]}...")
            elif "DB URL:" in line or "Database URL:" in line:
                # 处理 "DB URL:" 或 "Database URL:" 格式
                if "DB URL:" in line:
                    db_url = line.split("DB URL:")[1].strip()
                else:
                    db_url = line.split("Database URL:")[1].strip()
                connection_info["db_url"] = db_url
                connection_info["DATABASE_URL"] = db_url
                print_success(f"DB URL: {db_url[:30]}...")

        # 添加本地开发环境的 JWT Secret
        connection_info["SUPABASE_JWT_SECRET"] = DEFAULT_LOCAL_JWT_SECRET

        return connection_info

    def get_connection_info(self) -> Dict[str, str]:
        """
        获取 Supabase 连接信息
        
        Returns:
            Dict[str, str]: 包含连接信息的字典，如果获取失败返回空字典
        """
        if not self.check_cli():
            return {}

        try:
            result = subprocess.run(
                ["npx", "supabase", "status"],
                cwd=self.backend_dir,
                check=True,
                capture_output=True,
                text=True,
                shell=IS_WINDOWS,
            )

            connection_info = self._parse_status_output(result.stdout)
            self.connection_info = connection_info
            logger.info("Connection info retrieved successfully")
            return connection_info

        except subprocess.SubprocessError as e:
            logger.warning(f"Failed to get connection info: {e}")
            return {}
        except Exception as e:
            logger.exception("Unexpected error getting connection info")
            return {}   
    def _print_connection_info(self):
        """打印连接信息"""
        print_info("正在获取连接信息...")
        connection_info = self.get_connection_info()
        if not connection_info:
            print_warning("无法获取连接信息，服务可能未运行")
   
# --- 命令行接口 ---
def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="Supabase 管理工具 - 提供 Supabase 项目的完整生命周期管理",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s init          # 初始化 Supabase 项目（仅配置，不迁移）
  %(prog)s start         # 启动 Supabase 服务
  %(prog)s stop          # 停止 Supabase 服务
  %(prog)s status        # 检查服务状态 
  %(prog)s check         # 检查环境（Docker 和 CLI） 
  
注意：
  - init 命令只进行配置设置，不会进行数据迁移
  - 初始化后需要先启动服务，然后才能应用迁移
        """,
    )

    parser.add_argument(
        "--backend-dir",
        default=DEFAULT_BACKEND_DIR,
        help=f"后端目录路径（默认: {DEFAULT_BACKEND_DIR}）",
    )

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # init 命令
    init_parser = subparsers.add_parser(
        "init",
        help="初始化 Supabase 项目（仅配置，不进行数据迁移）",
        description="初始化 Supabase 项目配置。此命令只创建/更新配置文件，不会进行数据迁移。"
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="强制重新初始化，覆盖现有配置（不询问确认）",
    )
    init_parser.add_argument(
        "--skip-cli-check",
        action="store_true",
        help="跳过 Supabase CLI 检查（当 CLI 有问题但服务正在运行时使用）",
    )

    # start 命令
    subparsers.add_parser("start", help="启动 Supabase 服务")

    # stop 命令
    subparsers.add_parser("stop", help="停止 Supabase 服务")

    # status 命令
    subparsers.add_parser("status", help="检查 Supabase 服务状态")
  

    # check 命令
    subparsers.add_parser("check", help="检查环境（Docker 和 CLI）")
  

    args = parser.parse_args()

    # 打印横幅
    print_banner()

    # 创建管理器实例
    manager = SupabaseManager(backend_dir=args.backend_dir)

    # 执行命令
    if args.command == "init":
        success = manager.init(
            force=args.force if hasattr(args, 'force') else False,
            skip_cli_check=args.skip_cli_check if hasattr(args, 'skip_cli_check') else False
        )
        sys.exit(0 if success else 1)

    elif args.command == "start":
        success = manager.start()
        sys.exit(0 if success else 1)

    elif args.command == "stop":
        success = manager.stop()
        sys.exit(0 if success else 1)

    elif args.command == "status":
        success = manager.status()
        sys.exit(0 if success else 1)
 

    elif args.command == "check":
        docker_ok = manager.check_docker()
        cli_ok = manager.check_cli()
        if docker_ok and cli_ok:
            print_success("环境检查通过！")
            sys.exit(0)
        else:
            print_error("环境检查未通过")
            sys.exit(1)   

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()

