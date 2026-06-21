"""
重试与熔断机制
提供指数退避重试、错误类型差异化处理、熔断保护等功能
"""
import asyncio
import time
import random
import logging
from typing import Any, Callable, Dict, Optional, Tuple, Type, Union
from functools import wraps
from dataclasses import dataclass, field
from enum import Enum
from collections import deque

logger = logging.getLogger(__name__)


class ErrorCategory(Enum):
    """错误类别 - 用于差异化重试策略"""
    TRANSIENT = "transient"      # 临时性错误：网络波动、限流等 → 重试
    RATE_LIMIT = "rate_limit"    # 限流错误 → 更长时间等待后重试
    TIMEOUT = "timeout"          # 超时错误 → 重试但需要增加超时
    AUTH = "auth"               # 认证错误 → 不重试，需要人工干预
    CONTENT = "content"         # 内容错误（JSON解析失败等）→ 可以重试，调整参数
    INTERNAL = "internal"       # 服务端内部错误 → 可以重试
    FATAL = "fatal"             # 致命错误 → 不重试


@dataclass
class RetryPolicy:
    """重试策略配置"""
    max_attempts: int = 3
    base_delay: float = 1.0       # 基础延迟（秒）
    max_delay: float = 30.0       # 最大延迟（秒）
    jitter: float = 0.5           # 抖动因子（0-1）
    backoff_factor: float = 2.0   # 指数因子
    retry_on_timeout: bool = True

    # 各错误类别的重试配置
    category_config: Dict[ErrorCategory, Dict] = field(default_factory=lambda: {
        ErrorCategory.TRANSIENT: {"max_attempts": 5, "multiplier": 1.0},
        ErrorCategory.RATE_LIMIT: {"max_attempts": 3, "multiplier": 3.0},  # 限流时等更久
        ErrorCategory.TIMEOUT: {"max_attempts": 3, "multiplier": 1.5},
        ErrorCategory.CONTENT: {"max_attempts": 2, "multiplier": 0.5},
        ErrorCategory.INTERNAL: {"max_attempts": 3, "multiplier": 2.0},
        ErrorCategory.AUTH: {"max_attempts": 0, "multiplier": 0},
        ErrorCategory.FATAL: {"max_attempts": 0, "multiplier": 0},
    })

    def get_max_attempts(self, category: ErrorCategory) -> int:
        """获取指定错误类别的最大重试次数"""
        return self.category_config.get(category, {}).get("max_attempts", self.max_attempts)

    def calculate_delay(self, attempt: int, category: ErrorCategory) -> float:
        """
        计算第 N 次重试的延迟时间（带抖动的指数退避）

        公式: delay = base_delay * (backoff_factor ^ attempt) * (1 ± jitter)
        """
        multiplier = self.category_config.get(category, {}).get("multiplier", 1.0)

        # 指数退避
        delay = self.base_delay * (self.backoff_factor ** attempt) * multiplier

        # 添加抖动，避免惊群效应
        jitter_range = delay * self.jitter
        delay = delay + random.uniform(-jitter_range, jitter_range)

        # 确保不超过最大延迟，且不小于 0
        return max(0.1, min(delay, self.max_delay))


class CircuitBreakerState(Enum):
    """熔断器状态"""
    CLOSED = "closed"        # 正常状态：请求通过
    OPEN = "open"            # 熔断状态：快速失败
    HALF_OPEN = "half_open"  # 半开状态：尝试恢复


@dataclass
class CircuitBreakerMetrics:
    """熔断器统计指标"""
    window_size: int = 100  # 统计窗口大小

    def __post_init__(self):
        self.successes: deque = deque(maxlen=self.window_size)
        self.failures: deque = deque(maxlen=self.window_size)
        self.last_state_change: float = time.time()

    def record_success(self) -> None:
        """记录成功"""
        self.successes.append(time.time())

    def record_failure(self) -> None:
        """记录失败"""
        self.failures.append(time.time())

    def get_failure_rate(self, window_seconds: Optional[float] = None) -> float:
        """获取失败率"""
        now = time.time()

        if window_seconds:
            # 只统计指定时间窗口内的
            recent_successes = [t for t in self.successes if now - t < window_seconds]
            recent_failures = [t for t in self.failures if now - t < window_seconds]
        else:
            recent_successes = list(self.successes)
            recent_failures = list(self.failures)

        total = len(recent_successes) + len(recent_failures)
        if total == 0:
            return 0.0

        return len(recent_failures) / total

    def get_total_requests(self) -> int:
        """获取总请求数"""
        return len(self.successes) + len(self.failures)

    def reset(self) -> None:
        """重置统计"""
        self.successes.clear()
        self.failures.clear()
        self.last_state_change = time.time()


class CircuitBreaker:
    """
    熔断器实现

    状态转换:
    1. CLOSED → OPEN: 当失败率超过阈值
    2. OPEN → HALF_OPEN: 熔断超时后，尝试少量请求探测
    3. HALF_OPEN → CLOSED: 探测请求都成功
    4. HALF_OPEN → OPEN: 探测请求有失败
    """

    def __init__(
        self,
        name: str = "default",
        failure_threshold: float = 0.5,  # 失败率阈值
        min_requests: int = 10,          # 最小请求数才开始统计
        open_timeout: float = 30.0,      # 熔断时长（秒）
        half_open_max_calls: int = 5,    # 半开状态最大请求数
        window_seconds: float = 60.0     # 统计窗口（秒）
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.min_requests = min_requests
        self.open_timeout = open_timeout
        self.half_open_max_calls = half_open_max_calls
        self.window_seconds = window_seconds

        self.state = CircuitBreakerState.CLOSED
        self.metrics = CircuitBreakerMetrics(window_size=1000)
        self.half_open_calls = 0

    def _check_state_transition(self) -> None:
        """检查并执行状态转换"""
        now = time.time()

        if self.state == CircuitBreakerState.OPEN:
            # 检查是否过了熔断超时
            if now - self.metrics.last_state_change >= self.open_timeout:
                self.state = CircuitBreakerState.HALF_OPEN
                self.half_open_calls = 0
                logger.warning(f"🔌 熔断器 {self.name}: OPEN → HALF_OPEN，开始探测")

        elif self.state == CircuitBreakerState.CLOSED:
            # 检查是否需要熔断
            if self.metrics.get_total_requests() >= self.min_requests:
                failure_rate = self.metrics.get_failure_rate(self.window_seconds)
                if failure_rate >= self.failure_threshold:
                    self.state = CircuitBreakerState.OPEN
                    self.metrics.last_state_change = now
                    logger.warning(
                        f"🔌 熔断器 {self.name}: CLOSED → OPEN，"
                        f"失败率 {failure_rate:.1%} >= {self.failure_threshold:.1%}"
                    )

        elif self.state == CircuitBreakerState.HALF_OPEN:
            # 半开状态下，如果成功请求达到一定数量，恢复到闭合
            # （失败会在 record_failure 处理）
            pass

    def can_execute(self) -> Tuple[bool, str]:
        """
        检查是否可以执行请求

        Returns:
            (是否可以执行, 原因)
        """
        self._check_state_transition()

        if self.state == CircuitBreakerState.OPEN:
            remaining = self.open_timeout - (time.time() - self.metrics.last_state_change)
            return False, f"熔断器已打开，剩余 {remaining:.1f} 秒"

        if self.state == CircuitBreakerState.HALF_OPEN:
            if self.half_open_calls >= self.half_open_max_calls:
                return False, "半开状态探测请求已达上限"
            # 可以执行，但计数
            self.half_open_calls += 1

        return True, "ok"

    def record_success(self) -> None:
        """记录成功"""
        self.metrics.record_success()

        if self.state == CircuitBreakerState.HALF_OPEN:
            # 半开状态下，如果连续成功足够多，恢复闭合
            # 简化策略：只要在半开期间有足够的成功率就恢复
            failure_rate = self.metrics.get_failure_rate(window_seconds=10)  # 最近 10 秒
            if failure_rate < 0.1 and self.half_open_calls >= 3:
                self.state = CircuitBreakerState.CLOSED
                self.metrics.reset()
                logger.info(f"🔌 熔断器 {self.name}: HALF_OPEN → CLOSED，服务已恢复")

        self._check_state_transition()

    def record_failure(self) -> None:
        """记录失败"""
        self.metrics.record_failure()

        if self.state == CircuitBreakerState.HALF_OPEN:
            # 半开状态下有失败，重新熔断
            self.state = CircuitBreakerState.OPEN
            self.metrics.last_state_change = time.time()
            logger.warning(f"🔌 熔断器 {self.name}: HALF_OPEN → OPEN，探测失败")

        self._check_state_transition()

    def get_status(self) -> Dict[str, Any]:
        """获取熔断器状态"""
        return {
            "name": self.name,
            "state": self.state.value,
            "failure_rate": self.metrics.get_failure_rate(self.window_seconds),
            "total_requests": self.metrics.get_total_requests(),
            "half_open_calls": self.half_open_calls,
            "threshold": self.failure_threshold,
        }


class CircuitBreakerOpen(Exception):
    """熔断器已打开异常"""
    pass


# 全局熔断器注册表
_circuit_breakers: Dict[str, CircuitBreaker] = {}


def get_circuit_breaker(name: str, **kwargs) -> CircuitBreaker:
    """获取或创建熔断器"""
    if name not in _circuit_breakers:
        _circuit_breakers[name] = CircuitBreaker(name, **kwargs)
    return _circuit_breakers[name]


def with_retry(
    policy: Optional[RetryPolicy] = None,
    circuit_breaker: Optional[Union[str, CircuitBreaker]] = None,
    error_classifier: Optional[Callable[[Exception], ErrorCategory]] = None,
    on_retry: Optional[Callable[[int, Exception, float], None]] = None,
):
    """
    重试装饰器 - 支持同步和异步函数

    Args:
        policy: 重试策略配置
        circuit_breaker: 熔断器实例或名称
        error_classifier: 错误分类器，用于决定重试策略
        on_retry: 重试回调函数(attempt, error, delay)

    示例:
        @with_retry(policy=RetryPolicy(max_attempts=3))
        def call_llm():
            ...
    """
    if policy is None:
        policy = RetryPolicy()

    def decorator(func: Callable):
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            # 获取熔断器
            cb = None
            if isinstance(circuit_breaker, str):
                cb = get_circuit_breaker(circuit_breaker)
            elif isinstance(circuit_breaker, CircuitBreaker):
                cb = circuit_breaker

            attempt = 0
            last_error = None

            while True:
                # 检查熔断器
                if cb:
                    can_exec, reason = cb.can_execute()
                    if not can_exec:
                        raise CircuitBreakerOpen(reason)

                try:
                    result = func(*args, **kwargs)

                    if cb:
                        cb.record_success()

                    return result

                except Exception as e:
                    last_error = e

                    # 分类错误
                    if error_classifier:
                        category = error_classifier(e)
                    else:
                        category = _default_error_classifier(e)

                    # 检查是否应该重试
                    max_attempts = policy.get_max_attempts(category)

                    if attempt >= max_attempts:
                        logger.warning(
                            f"⚠️ {func.__name__} 达到最大重试次数 {max_attempts}, "
                            f"错误类别: {category.value}"
                        )
                        if cb:
                            cb.record_failure()
                        raise

                    # 计算延迟
                    delay = policy.calculate_delay(attempt, category)

                    logger.info(
                        f"🔄 {func.__name__} 重试 {attempt + 1}/{max_attempts}, "
                        f"错误: {type(e).__name__}, 等待 {delay:.2f}s"
                    )

                    if on_retry:
                        on_retry(attempt, e, delay)

                    time.sleep(delay)
                    attempt += 1

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            cb = None
            if isinstance(circuit_breaker, str):
                cb = get_circuit_breaker(circuit_breaker)
            elif isinstance(circuit_breaker, CircuitBreaker):
                cb = circuit_breaker

            attempt = 0
            last_error = None

            while True:
                if cb:
                    can_exec, reason = cb.can_execute()
                    if not can_exec:
                        raise CircuitBreakerOpen(reason)

                try:
                    result = await func(*args, **kwargs)

                    if cb:
                        cb.record_success()

                    return result

                except Exception as e:
                    last_error = e

                    if error_classifier:
                        category = error_classifier(e)
                    else:
                        category = _default_error_classifier(e)

                    max_attempts = policy.get_max_attempts(category)

                    if attempt >= max_attempts:
                        logger.warning(
                            f"⚠️ {func.__name__} 达到最大重试次数 {max_attempts}, "
                            f"错误类别: {category.value}"
                        )
                        if cb:
                            cb.record_failure()
                        raise

                    delay = policy.calculate_delay(attempt, category)

                    logger.info(
                        f"🔄 {func.__name__} 重试 {attempt + 1}/{max_attempts}, "
                        f"错误: {type(e).__name__}, 等待 {delay:.2f}s"
                    )

                    if on_retry:
                        on_retry(attempt, e, delay)

                    await asyncio.sleep(delay)
                    attempt += 1

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def _default_error_classifier(error: Exception) -> ErrorCategory:
    """
    默认错误分类器 - 根据常见的 LLM 错误进行分类
    """
    error_str = str(error).lower()
    error_type = type(error).__name__.lower()

    # 限流/速率限制
    if any(kw in error_str for kw in ['rate limit', 'too many requests', '429', 'rate_limit']):
        return ErrorCategory.RATE_LIMIT

    # 超时
    if any(kw in error_str for kw in ['timeout', 'timed out', '504']):
        return ErrorCategory.TIMEOUT

    # 认证错误
    if any(kw in error_str for kw in ['auth', 'unauthorized', '401', 'api key', 'invalid key']):
        return ErrorCategory.AUTH

    # 服务端错误（可能临时）
    if any(kw in error_str for kw in ['500', '502', '503', 'internal error', 'server error']):
        return ErrorCategory.INTERNAL

    # 网络错误
    if any(kw in error_str for kw in ['connection', 'network', 'dns', 'socket']):
        return ErrorCategory.TRANSIENT

    # JSON 解析错误等内容问题
    if any(kw in error_type + error_str for kw in ['json', 'decode', 'parse', 'format']):
        return ErrorCategory.CONTENT

    # 默认按临时错误处理
    return ErrorCategory.TRANSIENT


def llm_error_classifier(error: Exception) -> ErrorCategory:
    """
    LLM 专用错误分类器
    """
    error_str = str(error).lower()

    # OpenAI/LiteLLM 常见错误
    if 'insufficient_quota' in error_str or 'billing' in error_str:
        return ErrorCategory.FATAL

    if 'context_length_exceeded' in error_str or 'max_tokens' in error_str:
        return ErrorCategory.CONTENT

    if 'invalid_request_error' in error_str:
        return ErrorCategory.CONTENT

    return _default_error_classifier(error)


# 预定义的 LLM 重试策略
LLM_RETRY_POLICY = RetryPolicy(
    max_attempts=3,
    base_delay=2.0,
    max_delay=60.0,
    jitter=0.3,
    backoff_factor=2.0,
)


def with_llm_retry(func: Callable) -> Callable:
    """LLM 专用重试装饰器"""
    return with_retry(
        policy=LLM_RETRY_POLICY,
        circuit_breaker="llm_api",
        error_classifier=llm_error_classifier,
    )(func)
