"""
矛盾报告生成模块
将矛盾检测结果汇总，生成结构化矛盾报告
"""

from src.reports.contradiction_report import (
    ContradictionReportGenerator,
    ReportConfig,
    generate_report,
    generate_markdown_report,
)

__all__ = [
    "ContradictionReportGenerator",
    "ReportConfig",
    "generate_report",
    "generate_markdown_report",
]
