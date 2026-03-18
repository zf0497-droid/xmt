#!/usr/bin/env python3
"""测试性能监控功能"""

import asyncio
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.performance_monitor_service import get_performance_monitor


async def test_performance_monitor():
    """测试性能监控服务"""
    print("=" * 60)
    print("性能监控服务测试")
    print("=" * 60)

    monitor = get_performance_monitor()

    # 测试 1: 记录 API 调用
    print("\n[测试 1] 记录 API 调用...")
    monitor.record_api_call(
        endpoint="test_endpoint",
        method="GET",
        duration_ms=150.5,
        success=True,
        metadata={"test": "data"}
    )
    print("✓ API 调用记录成功")

    # 测试 2: 记录任务执行
    print("\n[测试 2] 记录任务执行...")
    monitor.record_task_execution(
        task_name="test_task",
        duration_ms=2500.0,
        success=True,
        items_processed=10,
        metadata={"batch_size": 10}
    )
    print("✓ 任务执行记录成功")

    # 测试 3: 记录队列统计
    print("\n[测试 3] 记录队列统计...")
    monitor.record_queue_stats(
        queue_name="arq:queue",
        queue_length=25,
        pending_jobs=20,
        active_jobs=5
    )
    print("✓ 队列统计记录成功")

    # 测试 4: 记录博主检查
    print("\n[测试 4] 记录博主检查...")
    monitor.record_author_check(
        author_sec_uid="MS4wLjABAAAAtest",
        author_nickname="测试博主",
        check_interval_minutes=30,
        lifecycle_stage="new",
        videos_found=10,
        new_videos=2,
        api_calls_made=3,
        duration_ms=3500.0,
        success=True
    )
    print("✓ 博主检查记录成功")

    # 测试 5: 获取摘要
    print("\n[测试 5] 获取性能摘要...")
    summary = monitor.get_summary()
    print(f"✓ 摘要获取成功:")
    print(f"  - API 调用端点数: {summary['api_calls']['total_endpoints']}")
    print(f"  - 任务执行记录数: {summary['task_executions']['total_records']}")
    print(f"  - 队列统计记录数: {summary['queue_stats']['total_records']}")
    print(f"  - 博主检查记录数: {summary['author_checks']['total_records']}")

    # 测试 6: 检查数据文件
    print("\n[测试 6] 检查数据文件...")
    data_dir = Path("data/performance_metrics")
    if data_dir.exists():
        files = list(data_dir.glob("*.jsonl"))
        print(f"✓ 数据目录存在，包含 {len(files)} 个文件:")
        for f in files:
            size = f.stat().st_size
            print(f"  - {f.name} ({size} bytes)")
    else:
        print("⚠ 数据目录不存在（将在首次持久化时创建）")

    print("\n" + "=" * 60)
    print("测试完成！性能监控服务运行正常。")
    print("=" * 60)
    print("\n提示:")
    print("1. 性能数据将自动保存到 data/performance_metrics/ 目录")
    print("2. 每 100 次 API 调用会自动持久化一次")
    print("3. 可通过 API 端点查看统计: GET /api/performance/metrics/summary")
    print("4. 建议运行 7 天后生成性能基线报告")


if __name__ == "__main__":
    asyncio.run(test_performance_monitor())
