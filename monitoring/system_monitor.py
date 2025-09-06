#!/usr/bin/env python3

import asyncio
import json
import logging
import psutil
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from pathlib import Path
import aiohttp
import smtplib
from email.mime.text import MimeText
from email.mime.multipart import MimeMultipart

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class SystemMetrics:
    timestamp: datetime
    cpu_usage: float
    memory_usage: float
    disk_usage: float
    network_io: Dict[str, int]
    active_connections: int
    response_times: Dict[str, float]

@dataclass
class AlertRule:
    metric_name: str
    threshold: float
    comparison: str  # 'greater', 'less', 'equal'
    severity: str    # 'critical', 'warning', 'info'
    message: str

class SystemMonitor:
    def __init__(self, config_path: str = None):
        self.config_path = config_path
        self.metrics_history = []
        self.alerts_sent = {}
        self.monitoring_active = False
        
        self.alert_rules = [
            AlertRule('cpu_usage', 80.0, 'greater', 'warning', 'High CPU usage detected'),
            AlertRule('memory_usage', 90.0, 'greater', 'critical', 'Critical memory usage detected'),
            AlertRule('disk_usage', 85.0, 'greater', 'warning', 'Disk space running low'),
            AlertRule('response_time', 5000.0, 'greater', 'warning', 'Slow API response times detected')
        ]
        
        self.service_endpoints = {
            'api_gateway': 'http://localhost:8000/health',
            'vector_optimizer': 'http://localhost:8001/health',
            'content_enhancer': 'http://localhost:8002/health',
            'search_intelligence': 'http://localhost:8003/health',
            'ai_enhancer': 'http://localhost:8005/health'
        }

    async def collect_system_metrics(self) -> SystemMetrics:
        """Collect comprehensive system metrics"""
        try:
            # CPU and Memory
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            memory_percent = memory.percent
            
            # Disk usage
            disk = psutil.disk_usage('/')
            disk_percent = (disk.used / disk.total) * 100
            
            # Network I/O
            network = psutil.net_io_counters()
            network_io = {
                'bytes_sent': network.bytes_sent,
                'bytes_recv': network.bytes_recv,
                'packets_sent': network.packets_sent,
                'packets_recv': network.packets_recv
            }
            
            # Active connections
            connections = len(psutil.net_connections())
            
            # Service response times
            response_times = await self.measure_service_response_times()
            
            metrics = SystemMetrics(
                timestamp=datetime.now(),
                cpu_usage=cpu_percent,
                memory_usage=memory_percent,
                disk_usage=disk_percent,
                network_io=network_io,
                active_connections=connections,
                response_times=response_times
            )
            
            return metrics
            
        except Exception as e:
            logger.error(f"Failed to collect system metrics: {e}")
            return SystemMetrics(
                timestamp=datetime.now(),
                cpu_usage=0.0,
                memory_usage=0.0,
                disk_usage=0.0,
                network_io={},
                active_connections=0,
                response_times={}
            )

    async def measure_service_response_times(self) -> Dict[str, float]:
        """Measure response times for all services"""
        response_times = {}
        
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            for service_name, endpoint in self.service_endpoints.items():
                try:
                    start_time = time.time()
                    async with session.get(endpoint) as response:
                        end_time = time.time()
                        response_time = (end_time - start_time) * 1000  # Convert to milliseconds
                        response_times[service_name] = response_time
                        
                        if response.status != 200:
                            logger.warning(f"Service {service_name} returned status {response.status}")
                            
                except Exception as e:
                    logger.warning(f"Failed to measure response time for {service_name}: {e}")
                    response_times[service_name] = float('inf')
        
        return response_times

    def check_alert_rules(self, metrics: SystemMetrics) -> List[Dict[str, Any]]:
        """Check all alert rules against current metrics"""
        triggered_alerts = []
        
        metrics_dict = {
            'cpu_usage': metrics.cpu_usage,
            'memory_usage': metrics.memory_usage,
            'disk_usage': metrics.disk_usage,
            'active_connections': metrics.active_connections
        }
        
        # Add response time alerts
        for service, response_time in metrics.response_times.items():
            metrics_dict[f'response_time_{service}'] = response_time
        
        for rule in self.alert_rules:
            metric_value = metrics_dict.get(rule.metric_name)
            if metric_value is None:
                # Check if it's a response time metric
                for key, value in metrics_dict.items():
                    if key.startswith('response_time') and rule.metric_name == 'response_time':
                        metric_value = value
                        break
            
            if metric_value is not None:
                should_alert = False
                
                if rule.comparison == 'greater' and metric_value > rule.threshold:
                    should_alert = True
                elif rule.comparison == 'less' and metric_value < rule.threshold:
                    should_alert = True
                elif rule.comparison == 'equal' and metric_value == rule.threshold:
                    should_alert = True
                
                if should_alert:
                    alert = {
                        'rule': rule.metric_name,
                        'severity': rule.severity,
                        'message': rule.message,
                        'current_value': metric_value,
                        'threshold': rule.threshold,
                        'timestamp': metrics.timestamp.isoformat()
                    }
                    triggered_alerts.append(alert)
        
        return triggered_alerts

    async def send_alert(self, alert: Dict[str, Any]):
        """Send alert notification"""
        alert_key = f"{alert['rule']}_{alert['severity']}"
        
        # Prevent duplicate alerts within 5 minutes
        if alert_key in self.alerts_sent:
            time_diff = datetime.now() - self.alerts_sent[alert_key]
            if time_diff < timedelta(minutes=5):
                return
        
        self.alerts_sent[alert_key] = datetime.now()
        
        # Log alert
        logger.warning(f"ALERT [{alert['severity'].upper()}]: {alert['message']} - "
                      f"Current: {alert['current_value']}, Threshold: {alert['threshold']}")
        
        # Send to monitoring system (placeholder for actual implementation)
        await self.send_to_monitoring_system(alert)

    async def send_to_monitoring_system(self, alert: Dict[str, Any]):
        """Send alert to external monitoring system"""
        # Placeholder for integration with monitoring systems like:
        # - Slack notifications
        # - PagerDuty
        # - Email alerts
        # - Custom webhooks
        
        try:
            # Example: Send to webhook
            webhook_url = "https://hooks.slack.com/services/YOUR/WEBHOOK/URL"
            
            payload = {
                "text": f"🚨 Legal AI System Alert",
                "attachments": [{
                    "color": "danger" if alert['severity'] == 'critical' else "warning",
                    "fields": [
                        {
                            "title": "Alert",
                            "value": alert['message'],
                            "short": False
                        },
                        {
                            "title": "Metric",
                            "value": alert['rule'],
                            "short": True
                        },
                        {
                            "title": "Value",
                            "value": f"{alert['current_value']:.2f}",
                            "short": True
                        },
                        {
                            "title": "Threshold", 
                            "value": f"{alert['threshold']:.2f}",
                            "short": True
                        }
                    ]
                }]
            }
            
            # Uncomment to enable webhook notifications
            # async with aiohttp.ClientSession() as session:
            #     async with session.post(webhook_url, json=payload) as response:
            #         if response.status == 200:
            #             logger.info("Alert sent to monitoring system")
            
        except Exception as e:
            logger.error(f"Failed to send alert to monitoring system: {e}")

    def generate_performance_report(self, hours: int = 24) -> Dict[str, Any]:
        """Generate performance report for the last N hours"""
        cutoff_time = datetime.now() - timedelta(hours=hours)
        recent_metrics = [m for m in self.metrics_history if m.timestamp > cutoff_time]
        
        if not recent_metrics:
            return {"error": "No metrics available for the specified period"}
        
        # Calculate averages
        avg_cpu = sum(m.cpu_usage for m in recent_metrics) / len(recent_metrics)
        avg_memory = sum(m.memory_usage for m in recent_metrics) / len(recent_metrics)
        avg_disk = sum(m.disk_usage for m in recent_metrics) / len(recent_metrics)
        
        # Response time statistics
        response_time_stats = {}
        for service in self.service_endpoints.keys():
            service_times = [m.response_times.get(service, 0) for m in recent_metrics if service in m.response_times]
            if service_times:
                response_time_stats[service] = {
                    'avg': sum(service_times) / len(service_times),
                    'min': min(service_times),
                    'max': max(service_times),
                    'count': len(service_times)
                }
        
        return {
            'report_period': f"Last {hours} hours",
            'metrics_count': len(recent_metrics),
            'system_performance': {
                'avg_cpu_usage': round(avg_cpu, 2),
                'avg_memory_usage': round(avg_memory, 2),
                'avg_disk_usage': round(avg_disk, 2)
            },
            'service_response_times': response_time_stats,
            'peak_usage': {
                'max_cpu': max(m.cpu_usage for m in recent_metrics),
                'max_memory': max(m.memory_usage for m in recent_metrics),
                'max_connections': max(m.active_connections for m in recent_metrics)
            }
        }

    async def start_monitoring(self, interval_seconds: int = 60):
        """Start continuous system monitoring"""
        self.monitoring_active = True
        logger.info(f"Starting system monitoring with {interval_seconds}s interval")
        
        try:
            while self.monitoring_active:
                # Collect metrics
                metrics = await self.collect_system_metrics()
                self.metrics_history.append(metrics)
                
                # Keep only last 24 hours of metrics
                cutoff_time = datetime.now() - timedelta(hours=24)
                self.metrics_history = [m for m in self.metrics_history if m.timestamp > cutoff_time]
                
                # Check alert rules
                alerts = self.check_alert_rules(metrics)
                for alert in alerts:
                    await self.send_alert(alert)
                
                # Log current status
                logger.info(f"System Status - CPU: {metrics.cpu_usage:.1f}%, "
                          f"Memory: {metrics.memory_usage:.1f}%, "
                          f"Disk: {metrics.disk_usage:.1f}%, "
                          f"Connections: {metrics.active_connections}")
                
                # Wait for next interval
                await asyncio.sleep(interval_seconds)
                
        except KeyboardInterrupt:
            logger.info("Monitoring stopped by user")
        except Exception as e:
            logger.error(f"Monitoring error: {e}")
        finally:
            self.monitoring_active = False

    def stop_monitoring(self):
        """Stop system monitoring"""
        self.monitoring_active = False
        logger.info("System monitoring stopped")

    def get_current_status(self) -> Dict[str, Any]:
        """Get current system status"""
        if not self.metrics_history:
            return {"status": "No metrics available"}
        
        latest_metrics = self.metrics_history[-1]
        
        return {
            "status": "active" if self.monitoring_active else "inactive",
            "last_update": latest_metrics.timestamp.isoformat(),
            "current_metrics": {
                "cpu_usage": latest_metrics.cpu_usage,
                "memory_usage": latest_metrics.memory_usage,
                "disk_usage": latest_metrics.disk_usage,
                "active_connections": latest_metrics.active_connections,
                "service_response_times": latest_metrics.response_times
            },
            "metrics_history_count": len(self.metrics_history)
        }

if __name__ == "__main__":
    monitor = SystemMonitor()
    
    try:
        asyncio.run(monitor.start_monitoring(interval_seconds=30))
    except KeyboardInterrupt:
        print("\nShutting down system monitor...")
        monitor.stop_monitoring()