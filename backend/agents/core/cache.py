"""
智能缓存系统 - 多层级 LRU 缓存
支持内存缓存 + 磁盘持久化，用于 LLM 响应、计算结果等
"""
import json
import hashlib
import time
import os
from typing import Any, Dict, Optional, Callable
from functools import wraps
from dataclasses import dataclass, asdict
from pathlib import Path

import logging

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """缓存条目"""
    key: str
    value: Any
    timestamp: float
    ttl: float  # 秒，0 表示永不过期
    hits: int = 0
    size_bytes: int = 0

    def is_expired(self) -> bool:
        """检查是否过期"""
        if self.ttl <= 0:
            return False
        return time.time() - self.timestamp > self.ttl

    def age(self) -> float:
        """获取条目年龄（秒）"""
        return time.time() - self.timestamp


class LRUCache:
    """
    内存 LRU 缓存实现
    使用 OrderedDict 维护访问顺序
    """

    def __init__(self, max_size: int = 1000, default_ttl: float = 3600):
        """
        初始化 LRU 缓存

        Args:
            max_size: 最大缓存条目数
            default_ttl: 默认过期时间（秒）
        """
        self.max_size = max_size
        self.default_ttl = default_ttl
        self._cache: Dict[str, CacheEntry] = {}
        self._access_order: list = []  # 维护访问顺序，尾部是最近访问的

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        if key not in self._cache:
            return None

        entry = self._cache[key]

        # 检查过期
        if entry.is_expired():
            self._delete(key)
            return None

        # 更新访问顺序和命中计数
        self._touch(key)
        entry.hits += 1
        return entry.value

    def put(self, key: str, value: Any, ttl: Optional[float] = None) -> None:
        """
        存入缓存

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒），None 使用默认值
        """
        if key in self._cache:
            # 更新现有条目
            entry = self._cache[key]
            entry.value = value
            entry.timestamp = time.time()
            entry.ttl = ttl if ttl is not None else self.default_ttl
            self._touch(key)
        else:
            # 新建条目，检查容量
            if len(self._cache) >= self.max_size:
                self._evict()

            # 估算值大小
            size_bytes = self._estimate_size(value)
            self._cache[key] = CacheEntry(
                key=key,
                value=value,
                timestamp=time.time(),
                ttl=ttl if ttl is not None else self.default_ttl,
                size_bytes=size_bytes
            )
            self._access_order.append(key)

    def _touch(self, key: str) -> None:
        """更新访问顺序"""
        if key in self._access_order:
            self._access_order.remove(key)
        self._access_order.append(key)

    def _delete(self, key: str) -> None:
        """删除条目"""
        if key in self._cache:
            del self._cache[key]
        if key in self._access_order:
            self._access_order.remove(key)

    def _evict(self) -> None:
        """淘汰最久未使用的条目"""
        if self._access_order:
            oldest_key = self._access_order[0]
            self._delete(oldest_key)
            logger.debug(f"🧹 缓存淘汰: {oldest_key}")

    def _estimate_size(self, value: Any) -> int:
        """估算值的字节大小"""
        try:
            return len(json.dumps(value, ensure_ascii=False))
        except:
            return len(str(value))

    def clear(self) -> None:
        """清空缓存"""
        self._cache.clear()
        self._access_order.clear()

    def stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        total_hits = sum(e.hits for e in self._cache.values())
        total_size = sum(e.size_bytes for e in self._cache.values())
        expired_count = sum(1 for e in self._cache.values() if e.is_expired())

        return {
            "total_entries": len(self._cache),
            "max_size": self.max_size,
            "total_hits": total_hits,
            "total_size_bytes": total_size,
            "expired_count": expired_count,
            "hit_rate": total_hits / (total_hits + len(self._cache)) if self._cache else 0
        }


class DiskCache:
    """
    磁盘缓存 - 持久化缓存到文件系统
    用于需要长期保存的缓存项
    """

    def __init__(self, cache_dir: str, max_size_mb: int = 100):
        """
        初始化磁盘缓存

        Args:
            cache_dir: 缓存目录
            max_size_mb: 最大缓存大小（MB）
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_size_bytes = max_size_mb * 1024 * 1024
        self._index: Dict[str, Dict] = {}  # 内存索引

        # 加载现有索引
        self._load_index()

    def _load_index(self) -> None:
        """从磁盘加载索引"""
        index_file = self.cache_dir / "_index.json"
        if index_file.exists():
            try:
                with open(index_file, 'r', encoding='utf-8') as f:
                    self._index = json.load(f)
            except:
                self._index = {}

    def _save_index(self) -> None:
        """保存索引到磁盘"""
        index_file = self.cache_dir / "_index.json"
        with open(index_file, 'w', encoding='utf-8') as f:
            json.dump(self._index, f, ensure_ascii=False, indent=2)

    def _get_filepath(self, key: str) -> Path:
        """获取缓存键对应的文件路径"""
        # 使用 hash 避免特殊字符问题
        hashed = hashlib.md5(key.encode()).hexdigest()
        return self.cache_dir / f"{hashed}.json"

    def get(self, key: str) -> Optional[Any]:
        """从磁盘读取缓存"""
        if key not in self._index:
            return None

        meta = self._index[key]

        # 检查过期
        if meta.get('ttl', 0) > 0:
            if time.time() - meta['timestamp'] > meta['ttl']:
                self._delete(key)
                return None

        filepath = self._get_filepath(key)
        if not filepath.exists():
            self._delete(key)
            return None

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            # 更新命中计数
            meta['hits'] = meta.get('hits', 0) + 1
            self._save_index()
            return data.get('value')
        except Exception as e:
            logger.warning(f"读取缓存失败 {key}: {e}")
            self._delete(key)
            return None

    def put(self, key: str, value: Any, ttl: float = 86400) -> None:
        """写入缓存到磁盘"""
        # 检查总大小
        self._check_size_limit()

        filepath = self._get_filepath(key)

        try:
            data = {
                'key': key,
                'value': value,
                'timestamp': time.time()
            }

            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)

            # 更新索引
            size_bytes = filepath.stat().st_size
            self._index[key] = {
                'timestamp': time.time(),
                'ttl': ttl,
                'hits': 0,
                'size_bytes': size_bytes
            }
            self._save_index()

        except Exception as e:
            logger.warning(f"写入缓存失败 {key}: {e}")

    def _delete(self, key: str) -> None:
        """删除缓存条目"""
        if key in self._index:
            filepath = self._get_filepath(key)
            if filepath.exists():
                filepath.unlink()
            del self._index[key]
            self._save_index()

    def _check_size_limit(self) -> None:
        """检查并强制大小限制"""
        total_size = sum(meta.get('size_bytes', 0) for meta in self._index.values())

        if total_size > self.max_size_bytes:
            # 按访问时间排序，删除最老的
            sorted_keys = sorted(
                self._index.keys(),
                key=lambda k: (self._index[k]['timestamp'], -self._index[k].get('hits', 0))
            )

            for key in sorted_keys:
                if total_size <= self.max_size_bytes * 0.8:  # 留出 20% 余量
                    break
                size = self._index[key].get('size_bytes', 0)
                self._delete(key)
                total_size -= size

    def clear(self) -> None:
        """清空所有磁盘缓存"""
        for key in list(self._index.keys()):
            self._delete(key)

    def stats(self) -> Dict[str, Any]:
        """获取磁盘缓存统计"""
        total_size = sum(meta.get('size_bytes', 0) for meta in self._index.values())
        total_hits = sum(meta.get('hits', 0) for meta in self._index.values())

        return {
            "entries": len(self._index),
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / 1024 / 1024, 2),
            "total_hits": total_hits,
            "max_size_mb": self.max_size_bytes / 1024 / 1024
        }


class TieredCache:
    """
    多层级缓存：内存 -> 磁盘
    先查内存，命中直接返回；未命中查磁盘，查到后回写到内存
    """

    def __init__(
        self,
        memory_size: int = 1000,
        memory_ttl: float = 3600,
        disk_dir: Optional[str] = None,
        disk_size_mb: int = 100,
        disk_ttl: float = 86400
    ):
        """
        初始化多层缓存

        Args:
            memory_size: 内存缓存大小（条目数）
            memory_ttl: 内存缓存默认 TTL（秒）
            disk_dir: 磁盘缓存目录，None 表示禁用磁盘缓存
            disk_size_mb: 磁盘缓存最大大小（MB）
            disk_ttl: 磁盘缓存默认 TTL（秒）
        """
        self.memory_cache = LRUCache(memory_size, memory_ttl)
        self.disk_cache = DiskCache(disk_dir, disk_size_mb) if disk_dir else None
        self.disk_ttl = disk_ttl

        # 统计
        self.hit_counts = {'memory': 0, 'disk': 0, 'miss': 0}

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        # 1. 查内存缓存
        value = self.memory_cache.get(key)
        if value is not None:
            self.hit_counts['memory'] += 1
            logger.debug(f"⚡ 内存缓存命中: {key[:50]}...")
            return value

        # 2. 查磁盘缓存
        if self.disk_cache:
            value = self.disk_cache.get(key)
            if value is not None:
                self.hit_counts['disk'] += 1
                logger.debug(f"💾 磁盘缓存命中: {key[:50]}...")
                # 回写到内存缓存
                self.memory_cache.put(key, value)
                return value

        self.hit_counts['miss'] += 1
        return None

    def put(self, key: str, value: Any, ttl: Optional[float] = None, persist: bool = False) -> None:
        """
        存入缓存

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒）
            persist: 是否持久化到磁盘（仅当启用磁盘缓存时有效）
        """
        self.memory_cache.put(key, value, ttl)

        if persist and self.disk_cache:
            self.disk_cache.put(key, value, ttl or self.disk_ttl)

    def invalidate(self, key: str) -> None:
        """使缓存失效"""
        self.memory_cache._delete(key)
        if self.disk_cache:
            self.disk_cache._delete(key)

    def clear(self) -> None:
        """清空所有缓存"""
        self.memory_cache.clear()
        if self.disk_cache:
            self.disk_cache.clear()

    def stats(self) -> Dict[str, Any]:
        """获取完整统计"""
        total = sum(self.hit_counts.values())
        hit_rate = (self.hit_counts['memory'] + self.hit_counts['disk']) / total if total > 0 else 0

        stats = {
            "hit_counts": self.hit_counts,
            "hit_rate": round(hit_rate, 4),
            "memory_cache": self.memory_cache.stats()
        }

        if self.disk_cache:
            stats["disk_cache"] = self.disk_cache.stats()

        return stats


# 全局缓存实例
_llm_cache: Optional[TieredCache] = None
_sql_cache: Optional[TieredCache] = None


def get_llm_cache() -> TieredCache:
    """获取 LLM 缓存单例"""
    global _llm_cache
    if _llm_cache is None:
        from config import settings
        cache_dir = os.path.join(settings.CACHE_DIR, "llm") if hasattr(settings, 'CACHE_DIR') else None
        _llm_cache = TieredCache(
            memory_size=500,
            memory_ttl=3600,  # 1 小时
            disk_dir=cache_dir,
            disk_size_mb=500,
            disk_ttl=86400 * 7  # 7 天
        )
    return _llm_cache


def get_sql_cache() -> TieredCache:
    """获取 SQL 查询缓存单例"""
    global _sql_cache
    if _sql_cache is None:
        from config import settings
        cache_dir = os.path.join(settings.CACHE_DIR, "sql") if hasattr(settings, 'CACHE_DIR') else None
        _sql_cache = TieredCache(
            memory_size=200,
            memory_ttl=1800,  # 30 分钟
            disk_dir=cache_dir,
            disk_size_mb=200,
            disk_ttl=86400  # 1 天
        )
    return _sql_cache


def cache_key(*args, **kwargs) -> str:
    """
    生成缓存键
    将任意参数序列化为稳定的 hash 字符串
    """
    key_parts = [str(a) for a in args]
    key_parts.extend([f"{k}={v}" for k, v in sorted(kwargs.items())])
    key_str = "|".join(key_parts)
    return hashlib.md5(key_str.encode()).hexdigest()


def cached(cache_instance: TieredCache, ttl: Optional[float] = None, persist: bool = False):
    """
    缓存装饰器

    Args:
        cache_instance: 缓存实例
        ttl: 过期时间
        persist: 是否持久化到磁盘
    """
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            key = f"{func.__module__}.{func.__name__}:{cache_key(*args, **kwargs)}"

            # 查缓存
            cached_result = cache_instance.get(key)
            if cached_result is not None:
                return cached_result

            # 执行函数
            result = func(*args, **kwargs)

            # 存入缓存
            cache_instance.put(key, result, ttl, persist)

            return result

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            key = f"{func.__module__}.{func.__name__}:{cache_key(*args, **kwargs)}"

            cached_result = cache_instance.get(key)
            if cached_result is not None:
                return cached_result

            result = await func(*args, **kwargs)
            cache_instance.put(key, result, ttl, persist)

            return result

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return wrapper

    return decorator
