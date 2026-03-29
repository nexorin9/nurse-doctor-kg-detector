"""
命令行界面主程序
支持一键扫描护理记录、医嘱、医疗诊断数据，检测矛盾并生成报告
"""

# 添加项目根目录到 Python 路径（必须在其他导入之前）
import sys  # noqa: E402
from pathlib import Path  # noqa: E402
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))  # noqa: E402

import argparse  # noqa: E402
import os  # noqa: E402
from typing import Optional, List  # noqa: E402

from src.normalizers.nursing_normalizer import load_nursing_records_from_file, NursingNormalizer  # noqa: E402
from src.normalizers.order_normalizer import load_orders_from_file, OrderNormalizer  # noqa: E402
from src.normalizers.diagnosis_normalizer import load_diagnoses_from_file, DiagnosisNormalizer  # noqa: E402
from src.rules.contradiction_rules import ContradictionRuleEngine  # noqa: E402
from src.reports.contradiction_report import ContradictionReportGenerator  # noqa: E402
from src.visualize.graph_printer import print_visualization, VisualizeConfig  # noqa: E402


def create_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        prog="nurse-doctor-kg-detector",
        description="医护记录一致性知识图谱检测器 - 检测护理诊断与医嘱之间的矛盾",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 检测矛盾并输出 JSON 报告
  python -m src.cli.main -n data/nursing.csv -o data/orders.csv -d data/diagnoses.csv -f json -o output.json

  # 仅演示模式（不调用 LLM）
  python -m src.cli.main -n data/nursing.csv -o data/orders.csv --dry-run

  # 详细输出模式
  python -m src.cli.main -n data/nursing.csv -o data/orders.csv -d data/diagnoses.csv --verbose

  # 显示可视化图表（矛盾关系图、统计柱状图、风险热力图）
  python -m src.cli.main -n data/nursing.csv -o data/orders.csv -d data/diagnoses.csv --visualize
        """
    )

    # 必需参数：输入文件
    input_group = parser.add_argument_group("输入文件（至少需要护理记录和医嘱）")
    input_group.add_argument(
        "-n", "--nursing",
        required=False,
        help="护理记录文件路径（CSV/Excel）"
    )
    input_group.add_argument(
        "-o", "--orders",
        required=False,
        help="医嘱文件路径（CSV/Excel）"
    )
    input_group.add_argument(
        "-d", "--diagnoses",
        required=False,
        help="医疗诊断文件路径（CSV/Excel，可选）"
    )

    # 输出配置
    output_group = parser.add_argument_group("输出配置")
    output_group.add_argument(
        "-f", "--format",
        choices=["json", "markdown", "md"],
        default="markdown",
        help="输出报告格式（默认：markdown）"
    )
    output_group.add_argument(
        "--output", "-out",
        type=str,
        default=None,
        help="输出文件路径（默认输出到标准输出）"
    )
    output_group.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="显示详细信息（包括每条矛盾的详细描述）"
    )
    output_group.add_argument(
        "--visualize", "--graph",
        action="store_true",
        help="显示文字版可视化图表（矛盾关系图、统计柱状图、风险热力图）"
    )

    # API 配置
    api_group = parser.add_argument_group("API 配置（可选）")
    api_group.add_argument(
        "--dry-run",
        action="store_true",
        help="演示模式，仅使用规则引擎检测，不调用 LLM"
    )
    api_group.add_argument(
        "--api-provider",
        choices=["openai", "anthropic"],
        default="anthropic",
        help="LLM API 提供商（默认：anthropic）"
    )
    api_group.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="API 密钥（也可以通过环境变量 ANTHROPIC_API_KEY 或 OPENAI_API_KEY 设置）"
    )

    # 风险等级过滤
    filter_group = parser.add_argument_group("过滤配置")
    filter_group.add_argument(
        "--min-risk",
        choices=["critical", "high", "medium", "low", "info"],
        default="info",
        help="最低风险等级过滤（默认：info，显示所有）"
    )
    filter_group.add_argument(
        "--max-items",
        type=int,
        default=100,
        help="每个 section 最大条目数（默认：100）"
    )

    # 其他选项
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 0.1.0"
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="规则配置文件路径（YAML）"
    )

    return parser


def print_banner():
    """打印横幅"""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║     医护记录一致性知识图谱检测器  v0.1.0                      ║
║     检测护理诊断 → 医疗诊断 → 医嘱用药 三层矛盾              ║
╚══════════════════════════════════════════════════════════════╝
    """
    print(banner)


def print_step(step: str, message: str, done: bool = False):
    """打印进度步骤"""
    prefix = "[✓]" if done else f"[{step}]"
    print(f"  {prefix} {message}")


def print_progress(current: int, total: int, message: str = ""):
    """打印进度条"""
    bar_length = 40
    filled = int(bar_length * current / total) if total > 0 else 0
    bar = "█" * filled + "░" * (bar_length - filled)
    percent = int(100 * current / total) if total > 0 else 0

    prefix = "\r  "
    if current < total:
        print(f"{prefix}[{bar}] {percent}% {message}", end="", flush=True)
    else:
        print(f"{prefix}[{bar}] 100% {message} 完成！")
    sys.stdout.flush()


def load_data_files(
    nursing_path: Optional[str],
    orders_path: Optional[str],
    diagnoses_path: Optional[str],
    verbose: bool = False
) -> tuple:
    """
    加载数据文件

    Returns:
        (nursing_diagnoses, medical_orders, medical_diagnoses)
    """
    nursing_normalizer = NursingNormalizer()
    order_normalizer = OrderNormalizer()
    diagnosis_normalizer = DiagnosisNormalizer()

    nursing_diagnoses = []
    medical_orders = []
    medical_diagnoses = []

    # 加载护理记录
    if nursing_path:
        print_step("1", f"加载护理记录: {nursing_path}")
        try:
            nursing_diagnoses = load_nursing_records_from_file(nursing_path, nursing_normalizer)
            print_step("1", f"加载护理记录: {nursing_path}", done=True)
            if verbose:
                print(f"        → 共 {len(nursing_diagnoses)} 条护理诊断记录")
        except FileNotFoundError:
            print(f"  [✗] 错误: 文件不存在: {nursing_path}")
            raise
        except Exception as e:
            print(f"  [✗] 错误: 加载护理记录失败: {e}")
            raise

    # 加载医嘱
    if orders_path:
        print_step("2", f"加载医嘱数据: {orders_path}")
        try:
            medical_orders = load_orders_from_file(orders_path, order_normalizer)
            print_step("2", f"加载医嘱数据: {orders_path}", done=True)
            if verbose:
                print(f"        → 共 {len(medical_orders)} 条医嘱记录")
        except FileNotFoundError:
            print(f"  [✗] 错误: 文件不存在: {orders_path}")
            raise
        except Exception as e:
            print(f"  [✗] 错误: 加载医嘱数据失败: {e}")
            raise

    # 加载诊断
    if diagnoses_path:
        print_step("3", f"加载医疗诊断: {diagnoses_path}")
        try:
            medical_diagnoses = load_diagnoses_from_file(diagnoses_path, diagnosis_normalizer)
            print_step("3", f"加载医疗诊断: {diagnoses_path}", done=True)
            if verbose:
                print(f"        → 共 {len(medical_diagnoses)} 条诊断记录")
        except FileNotFoundError:
            print(f"  [✗] 错误: 文件不存在: {diagnoses_path}")
            raise
        except Exception as e:
            print(f"  [✗] 错误: 加载医疗诊断失败: {e}")
            raise

    return nursing_diagnoses, medical_orders, medical_diagnoses


def detect_contradictions(
    nursing_diagnoses: List,
    medical_orders: List,
    medical_diagnoses: List,
    config_path: Optional[str] = None,
    verbose: bool = False
) -> List:
    """使用规则引擎检测矛盾"""
    print_step("4", "初始化矛盾检测规则引擎")

    if config_path and Path(config_path).exists():
        rule_engine = ContradictionRuleEngine(Path(config_path))
    else:
        rule_engine = ContradictionRuleEngine()

    rule_stats = rule_engine.get_statistics()
    if verbose:
        print(f"        → 已加载 {rule_stats['enabled_rules']} 条检测规则")

    print_step("4", "初始化矛盾检测规则引擎", done=True)
    print_step("5", "执行矛盾检测...")

    contradictions = rule_engine.detect_contradictions(
        nursing_diagnoses,
        medical_orders,
        medical_diagnoses if medical_diagnoses else None
    )

    print_step("5", "执行矛盾检测完成", done=True)
    if verbose:
        print(f"        → 检测到 {len(contradictions)} 个矛盾事件")

    return contradictions


def generate_and_output_report(
    contradictions: List,
    output_format: str,
    output_path: Optional[str],
    verbose: bool,
    min_risk: str,
    max_items: int,
    visualize: bool = False,
):
    """生成并输出报告"""
    from src.models.contradiction import RiskLevel

    # 映射风险等级字符串到枚举
    risk_map = {
        "critical": RiskLevel.CRITICAL,
        "high": RiskLevel.HIGH,
        "medium": RiskLevel.MEDIUM,
        "low": RiskLevel.LOW,
        "info": RiskLevel.INFO
    }
    min_risk_level = risk_map.get(min_risk, RiskLevel.INFO)

    # 配置报告生成器
    from src.reports.contradiction_report import ReportConfig
    config = ReportConfig(
        include_llm_unchecked=True,
        include_verified=True,
        include_info=True,
        min_risk_level=min_risk_level,
        max_items_per_section=max_items
    )

    generator = ContradictionReportGenerator(config)
    report = generator.generate(contradictions)

    # 如果启用可视化，先打印可视化图表
    if visualize:
        print_step("7", "生成可视化图表")
        viz_config = VisualizeConfig(
            max_patients_shown=20,
            max_contradictions_per_patient=5,
            bar_width=40,
            show_details=verbose,
        )
        viz_output = print_visualization(
            report,
            config=viz_config,
            use_emoji=True,
            use_unicode=True,
        )
        print(viz_output)
        print_step("7", "生成可视化图表", done=True)
        print()

    if output_format in ("markdown", "md"):
        content = generator.to_markdown(report, verbose=verbose)
    else:
        content = generator.to_json(report)

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"\n  [✓] 报告已保存到: {output_path}")
    else:
        print("\n" + "=" * 70)
        print(content)
        print("=" * 70)

    return report


def main():
    """主函数"""
    # 打印横幅
    print_banner()

    parser = create_parser()
    args = parser.parse_args()

    # 检查必需参数
    if not args.nursing and not args.orders:
        parser.error("至少需要提供护理记录文件（-n）或医嘱文件（--orders）")

    # 处理 API 密钥
    if args.api_key:
        os.environ[f"{args.api_provider.upper()}_API_KEY"] = args.api_key

    # Dry-run 模式提示
    if args.dry_run:
        print("  [!] 运行在演示模式（dry-run），不会调用 LLM API")
        print()

    try:
        # 步骤 0: 打印配置信息
        print("  正在初始化扫描任务...")
        print("  ─────────────────────────────────────────")
        if args.nursing:
            print(f"  护理记录: {args.nursing}")
        if args.orders:
            print(f"  医嘱数据: {args.orders}")
        if args.diagnoses:
            print(f"  医疗诊断: {args.diagnoses}")
        print(f"  输出格式: {args.format}")
        if args.output:
            print(f"  输出文件: {args.output}")
        print("  ─────────────────────────────────────────")
        print()

        # 步骤 1-3: 加载数据文件
        print("  [步骤 1-3] 加载数据文件...")
        nursing_diagnoses, medical_orders, medical_diagnoses = load_data_files(
            args.nursing,
            args.orders,
            args.diagnoses,
            args.verbose
        )
        print()

        # 步骤 4-5: 检测矛盾
        print("  [步骤 4-5] 检测矛盾...")
        contradictions = detect_contradictions(
            nursing_diagnoses,
            medical_orders,
            medical_diagnoses,
            args.config,
            args.verbose
        )
        print()

        # 步骤 6-7: 生成报告（可选可视化）
        print("  [步骤 6] 生成矛盾检测报告...")
        report = generate_and_output_report(
            contradictions,
            args.format,
            args.output,
            args.verbose,
            args.min_risk,
            args.max_items,
            args.visualize,
        )
        print()

        # 打印统计摘要
        print("  ═══════════════════════════════════════════════════")
        print("  扫描完成！统计摘要：")
        print(f"    受检患者数: {report.total_patients}")
        print(f"    矛盾事件总数: {report.total_contradictions}")
        if report.summary_by_risk:
            for level, count in report.summary_by_risk.items():
                if count > 0:
                    print(f"      - {level.upper()}: {count}")
        print("  ═══════════════════════════════════════════════════")
        print()

        return 0

    except KeyboardInterrupt:
        print("\n\n  [!] 用户中断操作")
        return 130
    except FileNotFoundError as e:
        print(f"\n  [✗] 文件未找到: {e}")
        return 1
    except ValueError as e:
        print(f"\n  [✗] 数据格式错误: {e}")
        return 1
    except Exception as e:
        print(f"\n  [✗] 发生错误: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())