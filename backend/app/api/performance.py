"""性能监控 API 端点"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
import json
from pathlib import Path

from app.services.performance_monitor_service import get_performance_monitor

router = APIRouter()


@router.get("/metrics/summary")
async def get_performance_summary() -> Dict[str, Any]:
    """获取性能指标摘要"""
    monitor = get_performance_monitor()
    return monitor.get_summary()


@router.get("/metrics/report")
async def generate_performance_report(days: int = 7) -> Dict[str, Any]:
    """生成性能基线报告

    Args:
        days: 分析最近 N 天的数据
    """
    monitor = get_performance_monitor()

    try:
        report = monitor.generate_report(days=days)
        return {
            "success": True,
            "report": report,
            "generated_at": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"生成报告失败: {str(e)}")


@router.get("/metrics/api-calls")
async def get_api_call_stats(
    endpoint: Optional[str] = None,
    hours: int = 24
) -> Dict[str, Any]:
    """获取 API 调用统计

    Args:
        endpoint: 特定端点名称（可选）
        hours: 统计最近 N 小时的数据
    """
    monitor = get_performance_monitor()
    data_dir = Path("data/performance_metrics")

    if not data_dir.exists():
        return {
            "success": False,
            "message": "暂无性能数据"
        }

    # 读取最近的 API 调用数据
    cutoff_time = datetime.now() - timedelta(hours=hours)
    api_calls = []

    for file in sorted(data_dir.glob("api_calls_*.jsonl"), reverse=True):
        if len(api_calls) > 10000:  # 限制读取数量
            break

        with open(file, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line)
                    record_time = datetime.fromisoformat(record["timestamp"])

                    if record_time < cutoff_time:
                        continue

                    if endpoint and record["endpoint"] != endpoint:
                        continue

                    api_calls.append(record)
                except Exception:
                    continue

    # 统计分析
    if not api_calls:
        return {
            "success": True,
            "total_calls": 0,
            "endpoints": {}
        }

    # 按端点分组统计
    endpoint_stats = {}
    for call in api_calls:
        ep = call["endpoint"]
        if ep not in endpoint_stats:
            endpoint_stats[ep] = {
                "total_calls": 0,
                "success_count": 0,
                "fail_count": 0,
                "durations": []
            }

        endpoint_stats[ep]["total_calls"] += 1
        if call["success"]:
            endpoint_stats[ep]["success_count"] += 1
        else:
            endpoint_stats[ep]["fail_count"] += 1
        endpoint_stats[ep]["durations"].append(call["duration_ms"])

    # 计算统计指标
    for ep, stats in endpoint_stats.items():
        durations = sorted(stats["durations"])
        n = len(durations)

        stats["success_rate"] = round(stats["success_count"] / stats["total_calls"] * 100, 2)
        stats["avg_duration_ms"] = round(sum(durations) / n, 2)
        stats["p50_duration_ms"] = durations[n // 2]
        stats["p95_duration_ms"] = durations[int(n * 0.95)]
        stats["p99_duration_ms"] = durations[int(n * 0.99)]
        stats["min_duration_ms"] = durations[0]
        stats["max_duration_ms"] = durations[-1]

        del stats["durations"]  # 删除原始数据

    return {
        "success": True,
        "total_calls": len(api_calls),
        "time_range_hours": hours,
        "endpoints": endpoint_stats
    }


@router.get("/metrics/tasks")
async def get_task_execution_stats(hours: int = 24) -> Dict[str, Any]:
    """获取任务执行统计"""
    data_dir = Path("data/performance_metrics")

    if not data_dir.exists():
        return {
            "success": False,
            "message": "暂无性能数据"
        }

    cutoff_time = datetime.now() - timedelta(hours=hours)
    task_executions = []

    for file in sorted(data_dir.glob("task_executions_*.jsonl"), reverse=True):
        if len(task_executions) > 5000:
            break

        with open(file, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line)
                    record_time = datetime.fromisoformat(record["timestamp"])

                    if record_time < cutoff_time:
                        continue

                    task_executions.append(record)
                except Exception:
                    continue

    if not task_executions:
        return {
            "success": True,
            "total_executions": 0,
            "tasks": {}
        }

    # 按任务名称分组统计
    task_stats = {}
    for execution in task_executions:
        task_name = execution["task_name"]
        if task_name not in task_stats:
            task_stats[task_name] = {
                "total_executions": 0,
                "success_count": 0,
                "fail_count": 0,
                "total_items_processed": 0,
                "durations": []
            }

        task_stats[task_name]["total_executions"] += 1
        if execution["success"]:
            task_stats[task_name]["success_count"] += 1
        else:
            task_stats[task_name]["fail_count"] += 1
        task_stats[task_name]["total_items_processed"] += execution.get("items_processed", 0)
        task_stats[task_name]["durations"].append(execution["duration_ms"])

    # 计算统计指标
    for task_name, stats in task_stats.items():
        durations = sorted(stats["durations"])
        n = len(durations)

        stats["success_rate"] = round(stats["success_count"] / stats["total_executions"] * 100, 2)
        stats["avg_duration_ms"] = round(sum(durations) / n, 2)
        stats["p95_duration_ms"] = durations[int(n * 0.95)] if n > 0 else 0

        del stats["durations"]

    return {
        "success": True,
        "total_executions": len(task_executions),
        "time_range_hours": hours,
        "tasks": task_stats
    }


@router.get("/metrics/authors")
async def get_author_check_stats(hours: int = 24) -> Dict[str, Any]:
    """获取博主检查统计"""
    data_dir = Path("data/performance_metrics")

    if not data_dir.exists():
        return {
            "success": False,
            "message": "暂无性能数据"
        }

    cutoff_time = datetime.now() - timedelta(hours=hours)
    author_checks = []

    for file in sorted(data_dir.glob("author_checks_*.jsonl"), reverse=True):
        if len(author_checks) > 5000:
            break

        with open(file, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line)
                    record_time = datetime.fromisoformat(record["timestamp"])

                    if record_time < cutoff_time:
                        continue

                    author_checks.append(record)
                except Exception:
                    continue

    if not author_checks:
        return {
            "success": True,
            "total_checks": 0,
            "lifecycle_distribution": {}
        }

    # 生命周期分布统计
    lifecycle_stats = {}
    for check in author_checks:
        stage = check["lifecycle_stage"]
        if stage not in lifecycle_stats:
            lifecycle_stats[stage] = {
                "count": 0,
                "success_count": 0,
                "total_new_videos": 0,
                "avg_interval_minutes": 0,
                "intervals": []
            }

        lifecycle_stats[stage]["count"] += 1
        if check["success"]:
            lifecycle_stats[stage]["success_count"] += 1
        lifecycle_stats[stage]["total_new_videos"] += check.get("new_videos", 0)
        lifecycle_stats[stage]["intervals"].append(check["check_interval_minutes"])

    # 计算平均值
    for stage, stats in lifecycle_stats.items():
        stats["avg_interval_minutes"] = round(sum(stats["intervals"]) / len(stats["intervals"]), 2)
        stats["success_rate"] = round(stats["success_count"] / stats["count"] * 100, 2)
        del stats["intervals"]

    return {
        "success": True,
        "total_checks": len(author_checks),
        "time_range_hours": hours,
        "lifecycle_distribution": lifecycle_stats
    }


@router.post("/metrics/flush")
async def flush_metrics() -> Dict[str, Any]:
    """手动触发指标持久化"""
    monitor = get_performance_monitor()
    monitor.flush_all()

    return {
        "success": True,
        "message": "性能指标已持久化"
    }
