#!/usr/bin/env python3
"""
Performance Optimizations for Legal AI System

Implements caching, batching, and optimization strategies:
- Query result caching with TTL
- Embedding caching for repeated queries
- Connection pooling for external APIs
- Request batching and rate limiting
- Background precomputation
- Memory-efficient document loading
"""

import asyncio
import hashlib
import json
import logging
import pickle
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable, Tuple, Set
import weakref
from collections import OrderedDict

# Configure logging
logger = logging.getLogger(__name__)

@dataclass
class CacheEntry:
    """Cache entry with metadata."""
    data: Any
    created_at: datetime
    accessed_at: datetime
    access_count: int
    ttl: int  # Time to live in seconds
    size: int  # Approximate size in bytes
    
    def is_expired(self) -> bool:
        """Check if cache entry is expired."""
        return (datetime.now() - self.created_at).total_seconds() > self.ttl
    
    def touch(self):
        """Update access time and count."""
        self.accessed_at = datetime.now()
        self.access_count += 1

class LRUCache:
    """Least Recently Used cache with TTL support."""
    
    def __init__(self, max_size: int = 1000, default_ttl: int = 3600):
        self.max_size = max_size
        self.default_ttl = default_ttl
        self.cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self.total_size = 0
        
    def _calculate_size(self, data: Any) -> int:
        """Estimate size of data in bytes."""
        try:
            if isinstance(data, str):
                return len(data.encode('utf-8'))
            elif isinstance(data, (list, dict)):
                return len(json.dumps(data, default=str).encode('utf-8'))
            else:
                return len(pickle.dumps(data))
        except:
            return 1024  # Default estimate
    
    def get(self, key: str) -> Optional[Any]:
        """Get item from cache."""
        if key not in self.cache:
            return None
        
        entry = self.cache[key]
        
        # Check if expired
        if entry.is_expired():
            del self.cache[key]
            self.total_size -= entry.size
            return None
        
        # Move to end (most recently used)
        entry.touch()
        self.cache.move_to_end(key)
        
        return entry.data
    
    def put(self, key: str, data: Any, ttl: Optional[int] = None) -> None:
        """Put item in cache."""
        ttl = ttl or self.default_ttl
        size = self._calculate_size(data)
        
        # Remove existing entry if present
        if key in self.cache:
            self.total_size -= self.cache[key].size
            del self.cache[key]
        
        # Create new entry
        entry = CacheEntry(
            data=data,
            created_at=datetime.now(),
            accessed_at=datetime.now(),
            access_count=1,
            ttl=ttl,
            size=size
        )
        
        # Evict entries if necessary
        while len(self.cache) >= self.max_size or (self.total_size + size > self.max_size * 1024):  # 1KB per entry average
            if not self.cache:
                break
            oldest_key, oldest_entry = self.cache.popitem(last=False)
            self.total_size -= oldest_entry.size
            logger.debug(f"Evicted cache entry: {oldest_key}")
        
        # Add new entry
        self.cache[key] = entry
        self.total_size += size
        
        logger.debug(f"Cached entry: {key} (size: {size} bytes)")
    
    def clear_expired(self) -> int:
        """Clear expired entries and return count cleared."""
        expired_keys = [
            key for key, entry in self.cache.items() 
            if entry.is_expired()
        ]
        
        for key in expired_keys:
            entry = self.cache[key]
            self.total_size -= entry.size
            del self.cache[key]
        
        return len(expired_keys)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            "size": len(self.cache),
            "max_size": self.max_size,
            "total_memory": self.total_size,
            "hit_rate": self._calculate_hit_rate(),
            "expired_entries": sum(1 for entry in self.cache.values() if entry.is_expired())
        }
    
    def _calculate_hit_rate(self) -> float:
        """Calculate cache hit rate."""
        if not hasattr(self, '_hits'):
            self._hits = 0
        if not hasattr(self, '_misses'):
            self._misses = 0
        
        total = self._hits + self._misses
        return self._hits / total if total > 0 else 0.0

class QueryCache:
    """Specialized cache for search queries and results."""
    
    def __init__(self, max_size: int = 500, default_ttl: int = 1800):  # 30 minutes
        self.cache = LRUCache(max_size, default_ttl)
    
    def _query_key(self, query: str, search_types: List[str], max_results: int) -> str:
        """Generate cache key for query."""
        key_data = {
            "query": query.lower().strip(),
            "search_types": sorted(search_types) if search_types else [],
            "max_results": max_results
        }
        key_string = json.dumps(key_data, sort_keys=True)
        return hashlib.md5(key_string.encode()).hexdigest()
    
    def get_search_results(self, query: str, search_types: List[str], max_results: int) -> Optional[List[Dict]]:
        """Get cached search results."""
        key = self._query_key(query, search_types, max_results)
        return self.cache.get(key)
    
    def cache_search_results(self, query: str, search_types: List[str], max_results: int, 
                           results: List[Dict], ttl: Optional[int] = None) -> None:
        """Cache search results."""
        key = self._query_key(query, search_types, max_results)
        self.cache.put(key, results, ttl)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return self.cache.get_stats()

class EmbeddingCache:
    """Cache for embeddings to avoid recomputation."""
    
    def __init__(self, cache_dir: Path = Path("cache"), max_size_gb: float = 1.0):
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(exist_ok=True, parents=True)
        self.max_size_gb = max_size_gb
        self.index_file = cache_dir / "embedding_index.json"
        self.index = self._load_index()
    
    def _load_index(self) -> Dict[str, Dict]:
        """Load embedding cache index."""
        if self.index_file.exists():
            with open(self.index_file, 'r') as f:
                return json.load(f)
        return {}
    
    def _save_index(self):
        """Save embedding cache index."""
        with open(self.index_file, 'w') as f:
            json.dump(self.index, f, indent=2)
    
    def _text_key(self, text: str, model: str) -> str:
        """Generate cache key for text embedding."""
        text_hash = hashlib.sha256(f"{text}:{model}".encode()).hexdigest()
        return text_hash[:16]  # First 16 chars for filename
    
    def get_embedding(self, text: str, model: str) -> Optional[List[float]]:
        """Get cached embedding."""
        key = self._text_key(text, model)
        
        if key in self.index:
            cache_file = self.cache_dir / f"{key}.pkl"
            if cache_file.exists():
                try:
                    with open(cache_file, 'rb') as f:
                        embedding = pickle.load(f)
                    
                    # Update access time
                    self.index[key]["last_accessed"] = datetime.now().isoformat()
                    self._save_index()
                    
                    return embedding
                except Exception as e:
                    logger.error(f"Error loading cached embedding: {e}")
                    # Remove corrupted entry
                    if key in self.index:
                        del self.index[key]
                        self._save_index()
        
        return None
    
    def cache_embedding(self, text: str, model: str, embedding: List[float]) -> None:
        """Cache embedding."""
        key = self._text_key(text, model)
        cache_file = self.cache_dir / f"{key}.pkl"
        
        try:
            with open(cache_file, 'wb') as f:
                pickle.dump(embedding, f)
            
            # Update index
            self.index[key] = {
                "text_length": len(text),
                "model": model,
                "created_at": datetime.now().isoformat(),
                "last_accessed": datetime.now().isoformat(),
                "file_size": cache_file.stat().st_size
            }
            
            self._save_index()
            self._cleanup_if_needed()
            
            logger.debug(f"Cached embedding for text of length {len(text)}")
            
        except Exception as e:
            logger.error(f"Error caching embedding: {e}")
    
    def _cleanup_if_needed(self):
        """Clean up old cache entries if size limit exceeded."""
        total_size = sum(entry.get("file_size", 0) for entry in self.index.values())
        max_size_bytes = self.max_size_gb * 1024 * 1024 * 1024
        
        if total_size > max_size_bytes:
            # Sort by last accessed time
            sorted_entries = sorted(
                self.index.items(),
                key=lambda x: x[1].get("last_accessed", "")
            )
            
            # Remove oldest entries
            removed_size = 0
            for key, entry in sorted_entries:
                if total_size - removed_size <= max_size_bytes * 0.8:  # Leave 20% buffer
                    break
                
                cache_file = self.cache_dir / f"{key}.pkl"
                if cache_file.exists():
                    removed_size += cache_file.stat().st_size
                    cache_file.unlink()
                
                del self.index[key]
            
            self._save_index()
            logger.info(f"Cleaned up embedding cache: removed {removed_size} bytes")

class RateLimiter:
    """Rate limiter for API calls."""
    
    def __init__(self, max_calls: int, time_window: int):
        self.max_calls = max_calls
        self.time_window = time_window
        self.calls: List[float] = []
    
    def can_proceed(self) -> bool:
        """Check if request can proceed."""
        now = time.time()
        
        # Remove old calls outside time window
        self.calls = [call_time for call_time in self.calls if now - call_time < self.time_window]
        
        return len(self.calls) < self.max_calls
    
    def record_call(self):
        """Record a new API call."""
        self.calls.append(time.time())
    
    async def wait_if_needed(self):
        """Wait if rate limit would be exceeded."""
        while not self.can_proceed():
            await asyncio.sleep(0.1)
        self.record_call()

class BatchProcessor:
    """Batch processor for efficient operations."""
    
    def __init__(self, batch_size: int = 10, max_wait_time: float = 1.0):
        self.batch_size = batch_size
        self.max_wait_time = max_wait_time
        self.pending_items: List[Tuple[Any, asyncio.Future]] = []
        self.last_process_time = time.time()
    
    async def add_item(self, item: Any) -> Any:
        """Add item to batch and return result."""
        future = asyncio.Future()
        self.pending_items.append((item, future))
        
        # Trigger processing if batch is full or max wait time exceeded
        if (len(self.pending_items) >= self.batch_size or 
            time.time() - self.last_process_time >= self.max_wait_time):
            asyncio.create_task(self._process_batch())
        
        return await future
    
    async def _process_batch(self):
        """Process current batch."""
        if not self.pending_items:
            return
        
        batch = self.pending_items[:]
        self.pending_items.clear()
        self.last_process_time = time.time()
        
        # Process batch (override in subclasses)
        results = await self._process_items([item for item, _ in batch])
        
        # Resolve futures
        for (_, future), result in zip(batch, results):
            if not future.done():
                future.set_result(result)
    
    async def _process_items(self, items: List[Any]) -> List[Any]:
        """Process batch of items (override in subclasses)."""
        return items

class PerformanceMonitor:
    """Monitor system performance and provide optimization suggestions."""
    
    def __init__(self):
        self.metrics: Dict[str, List[float]] = {}
        self.start_times: Dict[str, float] = {}
    
    def start_timer(self, operation: str) -> str:
        """Start timing an operation."""
        timer_id = f"{operation}_{time.time()}"
        self.start_times[timer_id] = time.time()
        return timer_id
    
    def end_timer(self, timer_id: str) -> float:
        """End timing and record duration."""
        if timer_id not in self.start_times:
            return 0.0
        
        duration = time.time() - self.start_times[timer_id]
        del self.start_times[timer_id]
        
        # Extract operation name
        operation = timer_id.rsplit('_', 1)[0]
        
        if operation not in self.metrics:
            self.metrics[operation] = []
        
        self.metrics[operation].append(duration)
        
        # Keep only recent metrics
        if len(self.metrics[operation]) > 1000:
            self.metrics[operation] = self.metrics[operation][-500:]
        
        return duration
    
    def get_stats(self) -> Dict[str, Dict[str, float]]:
        """Get performance statistics."""
        stats = {}
        
        for operation, durations in self.metrics.items():
            if durations:
                stats[operation] = {
                    "count": len(durations),
                    "avg": sum(durations) / len(durations),
                    "min": min(durations),
                    "max": max(durations),
                    "recent_avg": sum(durations[-10:]) / min(len(durations), 10)
                }
        
        return stats
    
    def get_optimization_suggestions(self) -> List[str]:
        """Get performance optimization suggestions."""
        suggestions = []
        stats = self.get_stats()
        
        for operation, metrics in stats.items():
            if metrics["avg"] > 5.0:  # Slow operations
                suggestions.append(f"Consider caching for '{operation}' (avg: {metrics['avg']:.2f}s)")
            
            if metrics["max"] > metrics["avg"] * 3:  # High variance
                suggestions.append(f"'{operation}' has high latency variance - consider rate limiting")
        
        return suggestions

def cache_result(ttl: int = 3600, key_func: Optional[Callable] = None):
    """Decorator for caching function results."""
    def decorator(func: Callable) -> Callable:
        cache = LRUCache(max_size=100, default_ttl=ttl)
        
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            # Generate cache key
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                key_parts = [str(arg) for arg in args] + [f"{k}={v}" for k, v in kwargs.items()]
                cache_key = hashlib.md5(":".join(key_parts).encode()).hexdigest()
            
            # Try to get from cache
            result = cache.get(cache_key)
            if result is not None:
                return result
            
            # Execute function and cache result
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                result = func(*args, **kwargs)
            
            cache.put(cache_key, result, ttl)
            return result
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            # Generate cache key
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                key_parts = [str(arg) for arg in args] + [f"{k}={v}" for k, v in kwargs.items()]
                cache_key = hashlib.md5(":".join(key_parts).encode()).hexdigest()
            
            # Try to get from cache
            result = cache.get(cache_key)
            if result is not None:
                return result
            
            # Execute function and cache result
            result = func(*args, **kwargs)
            cache.put(cache_key, result, ttl)
            return result
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator

# Global instances
query_cache = QueryCache()
embedding_cache = EmbeddingCache()
performance_monitor = PerformanceMonitor()

# Cleanup task
async def cleanup_caches():
    """Periodic cleanup of caches."""
    while True:
        try:
            # Clean expired query cache entries
            expired_count = query_cache.cache.clear_expired()
            if expired_count > 0:
                logger.info(f"Cleaned up {expired_count} expired query cache entries")
            
            # Clean up embedding cache if needed
            embedding_cache._cleanup_if_needed()
            
            # Wait 5 minutes before next cleanup
            await asyncio.sleep(300)
            
        except Exception as e:
            logger.error(f"Error during cache cleanup: {e}")
            await asyncio.sleep(60)  # Wait 1 minute before retrying

# Start cleanup task when module is imported
asyncio.create_task(cleanup_caches())