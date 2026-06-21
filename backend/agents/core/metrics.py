"""
指标收集系统 - 统一收集和管理性能指标
支持 Prometheus 格式输出和实时监控
"""
import time
import json
import logging
from typing import Any, Callable, Dict, Optional, Union
from dataclasses import dataclass, field, asdict
from functools import wraps
from collections import defaultdict
from contextlib import contextmanager
import threading

logger = logging.getLogger(__name__)


@dataclass
class Counter:
    """计数器 - 单调递增的指标"""
    name: str
    help: str = ""
    labels: Dict[str, str] = field(default_factory=dict)
    value: float = 0.0

    def inc(self, amount: float = 1.0) -> None:
        """增加计数"""
        self.value += amount

    def reset(self) -> None:
        """重置计数器"""
        self.value = 0.0

    def get_value(self) -> float:
        return self.value


@dataclass
class Gauge:
    """仪表盘 - 可增可减的瞬时指标"""
    name: str
    help: str = ""
    labels: Dict[str, str] = field(default_factory=dict)
    value: float = 0.0

    def inc(self, amount: float = 1.0) -> None:
        self.value += amount

    def dec(self, amount: float = 1.0) -> None:
        self.value -= amount

    def set(self, value: float) -> None:
        self.value = value

    def get_value(self) -> float:
        return self.value


@dataclass
class Histogram:
    """直方图 - 统计分布"""
    name: str
    help: str = ""
    labels: Dict[str, str] = field(default_factory=dict)
    buckets: list = field(default_factory=lambda: [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0])
    sum: float = 0.0
    count: int = 0
    bucket_counts: Dict[float, int] = field(default_factory=lambda: defaultdict(int))

    def observe(self, value: float) -> None:
        """观察一个值"""
        self.sum += value
        self.count += 1

        # 更新桶计数
        for bucket in self.buckets:
            if value <= bucket:
                self.bucket_counts[bucket] += 1

        # +Inf 桶总是增加
        self.bucket_counts[float('inf')] += 1

    def get_percentile(self, p: float) -> float:
        """估算百分位数（简化实现）"""
        if self.count == 0:
            return 0.0

        target = self.count * p
        cumulative = 0
        for bucket in sorted(self.buckets):
            cumulative += self.bucket_counts.get(bucket, 0)
            if cumulative >= target:
                return bucket

        return self.buckets[-1]

    def get_avg(self) -> float:
        """获取平均值"""
        return self.sum / self.count if self.count > 0 else 0.0


@dataclass
class Timer:
    """计时器 - 用于测量耗时"""
    name: str
    help: str = ""
    labels: Dict[str, str] = field(default_factory=dict)
    histogram: Histogram = field(init=False)

    def __post_init__(self):
        self.histogram = Histogram(
            name=self.name,
            help=self.help,
            labels=self.labels
        )

    @contextmanager
    def time(self, **labels):
        """测量代码块执行时间"""
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed = time.perf_counter() - start
            self.histogram.observe(elapsed)

    def observe(self, duration: float) -> None:
        """记录一个时长"""
        self.histogram.observe(duration)

    def get_avg(self) -> float:
        return self.histogram.get_avg()

    def get_percentile(self, p: float) -> float:
        return self.histogram.get_percentile(p)


class MetricsRegistry:
    """指标注册表 - 管理所有指标"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_initialized'):
            return

        self._initialized = True
        self.counters: Dict[str, Counter] = {}
        self.gauges: Dict[str, Gauge] = {}
        self.histograms: Dict[str, Histogram] = {}
        self.timers: Dict[str, Timer] = {}

        # 自定义标签（如服务名、环境等）
        self.const_labels: Dict[str, str] = {}

    def set_const_label(self, key: str, value: str) -> None:
        """设置全局常量标签"""
        self.const_labels[key] = value

    # ===== Counter 方法 =====
    def counter(self, name: str, help: str = "", **labels) -> Counter:
        """获取或创建计数器"""
        full_name = self._make_full_name(name, labels)
        if full_name not in self.counters:
            self.counters[full_name] = Counter(name=name, help=help, labels=labels)
        return self.counters[full_name]

    def inc(self, name: str, amount: float = 1.0, **labels) -> None:
        """增加计数器"""
        self.counter(name, **labels).inc(amount)

    # ===== Gauge 方法 =====
    def gauge(self, name: str, help: str = "", **labels) -> Gauge:
        """获取或创建仪表盘"""
        full_name = self._make_full_name(name, labels)
        if full_name not in self.gauges:
            self.gauges[full_name] = Gauge(name=name, help=help, labels=labels)
        return self.gauges[full_name]

    def set_gauge(self, name: str, value: float, **labels) -> None:
        """设置仪表盘值"""
        self.gauge(name, **labels).set(value)

    # ===== Histogram 方法 =====
    def histogram(self, name: str, help: str = "", buckets: Optional[list] = None, **labels) -> Histogram:
        """获取或创建直方图"""
        full_name = self._make_full_name(name, labels)
        if full_name not in self.histograms:
            hist = Histogram(name=name, help=help, labels=labels)
            if buckets:
                hist.buckets = buckets
            self.histograms[full_name] = hist
        return self.histograms[full_name]

    def observe(self, name: str, value: float, **labels) -> None:
        """观察一个值"""
        self.histogram(name, **labels).observe(value)

    # ===== Timer 方法 =====
    def timer(self, name: str, help: str = "", **labels) -> Timer:
        """获取或创建计时器"""
        full_name = self._make_full_name(name, labels)
        if full_name not in self.timers:
            self.timers[full_name] = Timer(name=name, help=help, labels=labels)
        return self.timers[full_name]

    @contextmanager
    def timeit(self, name: str, **labels):
        """便捷计时器上下文管理器"""
        timer = self.timer(name, **labels)
        with timer.time():
            yield

    def _make_full_name(self, name: str, labels: Dict) -> str:
        """生成带标签的完整名称"""
        if not labels:
            return name
        label_str = ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
        return f"{name}[{label_str}]"

    def to_prometheus(self) -> str:
        """导出为 Prometheus 格式"""
        lines = []

        # Counters
        for counter in self.counters.values():
            if counter.help:
                lines.append(f"# HELP {counter.name} {counter.help}")
            lines.append(f"# TYPE {counter.name} counter")
            label_str = self._format_labels(counter.labels)
            lines.append(f"{counter.name}{label_str} {counter.value}")

        # Gauges
        for gauge in self.gauges.values():
            if gauge.help:
                lines.append(f"# HELP {gauge.name} {gauge.help}")
            lines.append(f"# TYPE {gauge.name} gauge")
            label_str = self._format_labels(gauge.labels)
            lines.append(f"{gauge.name}{label_str} {gauge.value}")

        # Histograms
        for hist in self.histograms.values():
            if hist.help:
                lines.append(f"# HELP {hist.name} {hist.help}")
            lines.append(f"# TYPE {hist.name} histogram")

            base_labels = hist.labels.copy()

            # Buckets
            for bucket in sorted(hist.buckets + [float('inf')]):
                bucket_labels = base_labels.copy()
                bucket_labels['le'] = str(bucket)
                label_str = self._format_labels(bucket_labels)
                count = hist.bucket_counts.get(bucket, 0)
                lines.append(f"{hist.name}_bucket{label_str} {count}")

            # Sum and count
            sum_label_str = self._format_labels(base_labels)
            lines.append(f"{hist.name}_sum{sum_label_str} {hist.sum}")
            lines.append(f"{hist.name}_count{sum_label_str} {hist.count}")

        return "\n".join(lines)

    def _format_labels(self, labels: Dict) -> str:
        """格式化标签为 Prometheus 格式"""
        all_labels = {**self.const_labels, **labels}
        if not all_labels:
            return ""

        parts = [f'{k}="{v}"' for k, v in sorted(all_labels.items())]
        return f"{{{','.join(parts)}}}"

    def to_dict(self) -> Dict[str, Any]:
        """导出为字典格式（用于 API）"""
        result = {
            "counters": {},
            "gauges": {},
            "histograms": {},
            "timers": {}
        }

        for name, counter in self.counters.items():
            result["counters"][name] = {
                "value": counter.value,
                "help": counter.help,
                "labels": counter.labels
            }

        for name, gauge in self.gauges.items():
            result["gauges"][name] = {
                "value": gauge.value,
                "help": gauge.help,
                "labels": gauge.labels
            }

        for name, hist in self.histograms.items():
            result["histograms"][name] = {
                "count": hist.count,
                "sum": hist.sum,
                "avg": hist.get_avg(),
                "p50": hist.get_percentile(0.5),
                "p95": hist.get_percentile(0.95),
                "p99": hist.get_percentile(0.99),
                "help": hist.help,
                "labels": hist.labels
            }

        for name, timer in self.timers.items():
            result["timers"][name] = {
                "count": timer.histogram.count,
                "avg_ms": round(timer.get_avg() * 1000, 2),
                "p50_ms": round(timer.get_percentile(0.5) * 1000, 2),
                "p95_ms": round(timer.get_percentile(0.95) * 1000, 2),
                "p99_ms": round(timer.get_percentile(0.99) * 1000, 2),
                "help": timer.help,
                "labels": timer.labels
            }

        return result

    def to_json(self, indent: int = 2) -> str:
        """导出为 JSON 格式"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


# 全局指标注册表实例
metrics = MetricsRegistry()


# ===== 装饰器 =====

def timed(name: Optional[str] = None, **labels):
    """
    函数计时装饰器

    示例:
        @timed("llm_call", model="gpt-4")
        def call_llm():
            ...
    """
    def decorator(func: Callable):
        metric_name = name or f"{func.__module__}.{func.__name__}"

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            with metrics.timeit(metric_name, **labels):
                return func(*args, **kwargs)

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            with metrics.timeit(metric_name, **labels):
                return await func(*args, **kwargs)

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def counted(name: Optional[str] = None, **labels):
    """
    函数调用计数装饰器

    示例:
        @counted("api_calls", endpoint="/analyze")
        def analyze():
            ...
    """
    def decorator(func: Callable):
        metric_name = name or f"{func.__module__}.{func.__name__}"

        @wraps(func)
        def wrapper(*args, **kwargs):
            metrics.inc(metric_name, **labels)
            return func(*args, **kwargs)

        return wrapper

    return decorator


# ===== 便捷函数 =====

def record_llm_call(model: str, duration: float, token_count: int = 0):
    """记录 LLM 调用指标"""
    metrics.inc("llm_calls_total", model=model)
    metrics.observe("llm_call_duration_seconds", duration, model=model)
    if token_count > 0:
        metrics.inc("llm_tokens_total", token_count, model=model)


def record_agent_execution(agent_role: str, duration: float, success: bool = True):
    """记录智能体执行指标"""
    metrics.inc("agent_executions_total", role=agent_role, status="success" if success else "error")
    metrics.observe("agent_execution_duration_seconds", duration, role=agent_role)


def record_cache_hit(cache_type: str, hit: bool):
    """记录缓存命中率"""
    metrics.inc(f"{cache_type}_cache_access_total")
    metrics.inc(f"{cache_type}_cache_hits_total" if hit else f"{cache_type}_cache_misses_total")


def get_metrics_summary() -> Dict[str, Any]:
    """获取关键指标摘要"""
    data = metrics.to_dict()

    summary = {
        "llm": {
            "total_calls": sum(c["value"] for c in data["counters"].values() if "llm_calls" in c),
            "avg_duration_ms": 0,
            "total_tokens": sum(c["value"] for c in data["counters"].values() if "llm_tokens" in c),
        },
        "agents": {
            "total_executions": sum(c["value"] for c in data["counters"].values() if "agent_executions" in c),
        },
        "cache": {
            "hit_rates": {}
        }
    }

    # 计算 LLM 平均耗时
    llm_timers = [t for t in data["timers"].values() if "llm" in t.get("labels", {}).values()]
    if llm_timers:
        summary["llm"]["avg_duration_ms"] = sum(t["avg_ms"] for t in llm_timers) / len(llm_timers)

    return summary


def print_metrics_summary():
    """打印指标摘要到日志"""
    summary = get_metrics_summary()
    logger.info("=" * 50)
    logger.info("📊 性能指标摘要:")
    logger.info(f"   LLM 调用次数: {summary['llm']['total_calls']}")
    logger.info(f"   LLM 平均耗时: {summary['llm']['avg_duration_ms']:.1f}ms")
    logger.info(f"   LLM Token 总数: {summary['llm']['total_tokens']}")
    logger.info(f"   智能体执行次数: {summary['agents']['total_executions']}")
    logger.info("=" * 50)
