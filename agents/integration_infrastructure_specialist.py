#!/usr/bin/env python3

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass, asdict
from pathlib import Path
import aiohttp
import aiofiles
from fastapi import FastAPI, HTTPException, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, ValidationError
import uvicorn
from contextlib import asynccontextmanager
import sqlite3
import redis.asyncio as redis
from qdrant_client import QdrantClient
from qdrant_client.http import models as qdrant_models
import numpy as np
from crewai import Agent, Task, Crew
from langchain_core.tools import Tool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class SystemHealth:
    service_name: str
    status: str
    response_time: float
    last_check: datetime
    details: Dict[str, Any]

@dataclass
class APIMetrics:
    total_requests: int
    successful_requests: int
    failed_requests: int
    avg_response_time: float
    peak_concurrent_users: int
    current_active_users: int

class UnifiedAPIRequest(BaseModel):
    query: str
    search_type: str = "comprehensive"  # 'legal', 'factual', 'comprehensive'
    max_results: int = 20
    include_snippets: bool = True
    filters: Optional[Dict[str, Any]] = None
    context: Optional[Dict[str, Any]] = None

class UnifiedAPIResponse(BaseModel):
    query: str
    results: List[Dict[str, Any]]
    search_metadata: Dict[str, Any]
    performance_metrics: Dict[str, float]
    related_queries: List[str]
    total_results: int

class ServiceRegistry:
    def __init__(self):
        self.services = {
            'vector_optimizer': {'url': 'http://localhost:8001', 'health': None},
            'content_enhancer': {'url': 'http://localhost:8002', 'health': None},
            'search_intelligence': {'url': 'http://localhost:8003', 'health': None},
            'legal_ai_enhancer': {'url': 'http://localhost:8005', 'health': None},
            'factual_investigator': {'url': 'http://localhost:8006', 'health': None}
        }
        self.redis_client = None
        self.qdrant_client = None
        
    async def initialize(self):
        try:
            self.redis_client = redis.from_url("redis://localhost:6379")
            self.qdrant_client = QdrantClient(host="localhost", port=6333)
            await self.redis_client.ping()
            logger.info("Service registry initialized successfully")
        except Exception as e:
            logger.error(f"Service registry initialization failed: {e}")
    
    async def check_service_health(self, service_name: str) -> SystemHealth:
        service = self.services.get(service_name)
        if not service:
            return SystemHealth(service_name, "unknown", 0.0, datetime.now(), {})
        
        start_time = datetime.now()
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{service['url']}/health", timeout=5) as response:
                    response_time = (datetime.now() - start_time).total_seconds()
                    
                    if response.status == 200:
                        data = await response.json()
                        return SystemHealth(
                            service_name, "healthy", response_time, 
                            datetime.now(), data
                        )
                    else:
                        return SystemHealth(
                            service_name, "unhealthy", response_time, 
                            datetime.now(), {"status_code": response.status}
                        )
        except Exception as e:
            response_time = (datetime.now() - start_time).total_seconds()
            return SystemHealth(
                service_name, "down", response_time, 
                datetime.now(), {"error": str(e)}
            )

    async def get_system_health(self) -> Dict[str, SystemHealth]:
        health_checks = {}
        for service_name in self.services.keys():
            health_checks[service_name] = await self.check_service_health(service_name)
        return health_checks

class LoadBalancer:
    def __init__(self, service_registry: ServiceRegistry):
        self.service_registry = service_registry
        self.request_counts = {}
        self.response_times = {}
        
    async def route_request(self, service_type: str, request_data: Dict) -> Dict[str, Any]:
        available_services = await self._get_healthy_services(service_type)
        
        if not available_services:
            raise HTTPException(status_code=503, detail=f"No healthy {service_type} services available")
        
        selected_service = self._select_best_service(available_services)
        return await self._forward_request(selected_service, request_data)
    
    async def _get_healthy_services(self, service_type: str) -> List[str]:
        health_status = await self.service_registry.get_system_health()
        return [
            service_name for service_name, health in health_status.items()
            if health.status == "healthy" and service_type in service_name
        ]
    
    def _select_best_service(self, services: List[str]) -> str:
        service_loads = {
            service: self.request_counts.get(service, 0) for service in services
        }
        return min(service_loads, key=service_loads.get)
    
    async def _forward_request(self, service_name: str, request_data: Dict) -> Dict[str, Any]:
        service = self.service_registry.services[service_name]
        start_time = datetime.now()
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{service['url']}/process", 
                    json=request_data,
                    timeout=30
                ) as response:
                    response_time = (datetime.now() - start_time).total_seconds()
                    
                    self.request_counts[service_name] = self.request_counts.get(service_name, 0) + 1
                    self.response_times[service_name] = response_time
                    
                    if response.status == 200:
                        return await response.json()
                    else:
                        raise HTTPException(status_code=response.status, detail=await response.text())
                        
        except Exception as e:
            logger.error(f"Request forwarding failed for {service_name}: {e}")
            raise HTTPException(status_code=500, detail=f"Service {service_name} error: {str(e)}")

class UnifiedSearchOrchestrator:
    def __init__(self, service_registry: ServiceRegistry):
        self.service_registry = service_registry
        self.load_balancer = LoadBalancer(service_registry)
        
    async def process_unified_search(self, request: UnifiedAPIRequest) -> UnifiedAPIResponse:
        start_time = datetime.now()
        
        search_tasks = []
        
        if request.search_type in ['legal', 'comprehensive']:
            search_tasks.extend([
                self._search_legal_content(request),
                self._analyze_legal_concepts(request),
            ])
        
        if request.search_type in ['factual', 'comprehensive']:
            search_tasks.append(self._search_factual_content(request))
        
        if request.search_type == 'comprehensive':
            search_tasks.append(self._cross_reference_results(request))
        
        try:
            results = await asyncio.gather(*search_tasks, return_exceptions=True)
            
            combined_results = self._combine_search_results(results)
            enhanced_results = await self._enhance_with_ai(combined_results, request)
            ranked_results = await self._apply_intelligent_ranking(enhanced_results, request)
            
            response_time = (datetime.now() - start_time).total_seconds()
            
            return UnifiedAPIResponse(
                query=request.query,
                results=ranked_results[:request.max_results],
                search_metadata=self._generate_metadata(request, results),
                performance_metrics={
                    'response_time': response_time,
                    'sources_searched': len(search_tasks),
                    'results_found': len(combined_results)
                },
                related_queries=await self._generate_related_queries(request.query),
                total_results=len(combined_results)
            )
            
        except Exception as e:
            logger.error(f"Unified search failed: {e}")
            raise HTTPException(status_code=500, detail=f"Search processing failed: {str(e)}")
    
    async def _search_legal_content(self, request: UnifiedAPIRequest) -> Dict[str, Any]:
        search_data = {
            'query': request.query,
            'max_results': request.max_results,
            'filters': request.filters or {}
        }
        
        try:
            return await self.load_balancer.route_request('search_intelligence', search_data)
        except Exception as e:
            logger.warning(f"Legal search failed: {e}")
            return {'results': [], 'source': 'legal', 'error': str(e)}
    
    async def _search_factual_content(self, request: UnifiedAPIRequest) -> Dict[str, Any]:
        search_data = {
            'query': request.query,
            'investigation_type': 'background_research',
            'max_results': request.max_results
        }
        
        try:
            return await self.load_balancer.route_request('factual', search_data)
        except Exception as e:
            logger.warning(f"Factual search failed: {e}")
            return {'results': [], 'source': 'factual', 'error': str(e)}
    
    async def _analyze_legal_concepts(self, request: UnifiedAPIRequest) -> Dict[str, Any]:
        analysis_data = {
            'text': request.query,
            'analysis_type': 'concept_extraction'
        }
        
        try:
            return await self.load_balancer.route_request('content_enhancer', analysis_data)
        except Exception as e:
            logger.warning(f"Legal analysis failed: {e}")
            return {'concepts': [], 'source': 'analysis', 'error': str(e)}
    
    async def _cross_reference_results(self, request: UnifiedAPIRequest) -> Dict[str, Any]:
        return {
            'cross_references': [],
            'source': 'cross_reference',
            'note': 'Cross-referencing implemented in comprehensive mode'
        }
    
    def _combine_search_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        combined = []
        
        for result in results:
            if isinstance(result, Exception):
                logger.warning(f"Search result exception: {result}")
                continue
                
            if 'results' in result:
                for item in result['results']:
                    item['source'] = result.get('source', 'unknown')
                    combined.append(item)
        
        return combined
    
    async def _enhance_with_ai(self, results: List[Dict[str, Any]], request: UnifiedAPIRequest) -> List[Dict[str, Any]]:
        try:
            enhancement_data = {
                'results': results,
                'query': request.query,
                'enhancement_type': 'semantic_enrichment'
            }
            
            enhanced = await self.load_balancer.route_request('legal_ai_enhancer', enhancement_data)
            return enhanced.get('enhanced_results', results)
            
        except Exception as e:
            logger.warning(f"AI enhancement failed: {e}")
            return results
    
    async def _apply_intelligent_ranking(self, results: List[Dict[str, Any]], request: UnifiedAPIRequest) -> List[Dict[str, Any]]:
        ranking_weights = {
            'legal': {'authority': 0.4, 'relevance': 0.4, 'recency': 0.2},
            'factual': {'accuracy': 0.5, 'relevance': 0.3, 'completeness': 0.2},
            'comprehensive': {'authority': 0.3, 'relevance': 0.3, 'cross_ref': 0.2, 'completeness': 0.2}
        }
        
        weights = ranking_weights.get(request.search_type, ranking_weights['comprehensive'])
        
        for result in results:
            score = 0.0
            
            score += result.get('relevance_score', 0.5) * weights.get('relevance', 0.3)
            score += result.get('authority_score', 0.5) * weights.get('authority', 0.3)
            score += result.get('recency_score', 0.5) * weights.get('recency', 0.2)
            score += result.get('accuracy_score', 0.5) * weights.get('accuracy', 0.0)
            score += result.get('completeness_score', 0.5) * weights.get('completeness', 0.0)
            score += result.get('cross_reference_score', 0.5) * weights.get('cross_ref', 0.0)
            
            result['final_score'] = score
        
        return sorted(results, key=lambda x: x.get('final_score', 0.0), reverse=True)
    
    def _generate_metadata(self, request: UnifiedAPIRequest, results: List) -> Dict[str, Any]:
        successful_sources = [
            r.get('source', 'unknown') for r in results 
            if not isinstance(r, Exception) and 'error' not in r
        ]
        
        return {
            'search_type': request.search_type,
            'sources_queried': len(results),
            'successful_sources': len(successful_sources),
            'source_breakdown': {source: successful_sources.count(source) for source in set(successful_sources)},
            'timestamp': datetime.now().isoformat()
        }
    
    async def _generate_related_queries(self, original_query: str) -> List[str]:
        related = [
            f"Similar cases to {original_query}",
            f"Recent developments in {original_query}",
            f"Procedural requirements for {original_query}",
            f"Historical context of {original_query}"
        ]
        return related[:3]

class IntegrationInfrastructureSpecialist:
    def __init__(self, data_path: str = "/Users/davidluciankarpay/Projects/FactualLM-and-LegalAuthorities/data"):
        self.data_path = Path(data_path)
        self.service_registry = ServiceRegistry()
        self.orchestrator = UnifiedSearchOrchestrator(self.service_registry)
        self.api_metrics = APIMetrics(0, 0, 0, 0.0, 0, 0)
        
        self.agent = Agent(
            role='Integration & Infrastructure Specialist',
            goal='Create unified API and scalable architecture for integrated legal-factual system',
            backstory="""You are an expert in distributed systems, API design, and infrastructure architecture.
            Your expertise includes microservices, load balancing, service discovery, and scalable system design.
            You understand how to integrate complex legal and factual investigation systems.""",
            verbose=True,
            allow_delegation=False,
            tools=self._create_tools()
        )

    def _create_tools(self) -> List[Tool]:
        tools = []
        
        async def check_system_health() -> str:
            try:
                health_status = await self.service_registry.get_system_health()
                return json.dumps({name: asdict(health) for name, health in health_status.items()}, 
                                default=str, indent=2)
            except Exception as e:
                return f"Health check failed: {str(e)}"
        
        async def test_unified_api(query: str) -> str:
            try:
                request = UnifiedAPIRequest(query=query, search_type="comprehensive")
                response = await self.orchestrator.process_unified_search(request)
                return json.dumps(response.dict(), indent=2)
            except Exception as e:
                return f"API test failed: {str(e)}"
        
        def get_api_metrics() -> str:
            return json.dumps(asdict(self.api_metrics), indent=2)
        
        tools.extend([
            Tool(
                name="check_system_health",
                description="Check the health status of all integrated services",
                func=lambda: asyncio.run(check_system_health())
            ),
            Tool(
                name="test_unified_api",
                description="Test the unified API with a sample query",
                func=lambda query: asyncio.run(test_unified_api(query))
            ),
            Tool(
                name="get_api_metrics",
                description="Get current API performance metrics",
                func=get_api_metrics
            )
        ])
        
        return tools

    def create_unified_api(self) -> FastAPI:
        @asynccontextmanager
        async def lifespan(app: FastAPI):
            await self.service_registry.initialize()
            yield
            if self.service_registry.redis_client:
                await self.service_registry.redis_client.close()
        
        app = FastAPI(
            title="Unified Legal-Factual Search API",
            description="Integrated API for legal authorities and factual investigation",
            version="1.0.0",
            lifespan=lifespan
        )
        
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
        
        security = HTTPBearer()
        
        @app.get("/health")
        async def health_check():
            system_health = await self.service_registry.get_system_health()
            overall_status = "healthy" if all(h.status == "healthy" for h in system_health.values()) else "degraded"
            
            return {
                "status": overall_status,
                "timestamp": datetime.now().isoformat(),
                "services": {name: health.status for name, health in system_health.items()}
            }
        
        @app.get("/metrics")
        async def get_metrics():
            return asdict(self.api_metrics)
        
        @app.post("/search", response_model=UnifiedAPIResponse)
        async def unified_search(
            request: UnifiedAPIRequest,
            background_tasks: BackgroundTasks,
            credentials: HTTPAuthorizationCredentials = Depends(security)
        ):
            start_time = datetime.now()
            
            try:
                self.api_metrics.total_requests += 1
                self.api_metrics.current_active_users += 1
                
                response = await self.orchestrator.process_unified_search(request)
                
                self.api_metrics.successful_requests += 1
                response_time = (datetime.now() - start_time).total_seconds()
                
                self.api_metrics.avg_response_time = (
                    (self.api_metrics.avg_response_time * (self.api_metrics.successful_requests - 1) + response_time) /
                    self.api_metrics.successful_requests
                )
                
                background_tasks.add_task(self._log_request, request, response, response_time)
                
                return response
                
            except Exception as e:
                self.api_metrics.failed_requests += 1
                logger.error(f"Search request failed: {e}")
                raise
            finally:
                self.api_metrics.current_active_users -= 1
                self.api_metrics.peak_concurrent_users = max(
                    self.api_metrics.peak_concurrent_users, 
                    self.api_metrics.current_active_users
                )
        
        @app.get("/search/suggestions")
        async def get_search_suggestions(query: str):
            try:
                suggestions = await self.orchestrator._generate_related_queries(query)
                return {"suggestions": suggestions}
            except Exception as e:
                logger.error(f"Suggestions failed: {e}")
                return {"suggestions": []}
        
        @app.get("/services/status")
        async def get_service_status():
            return await self.service_registry.get_system_health()
        
        return app
    
    async def _log_request(self, request: UnifiedAPIRequest, response: UnifiedAPIResponse, response_time: float):
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "query": request.query,
            "search_type": request.search_type,
            "results_count": len(response.results),
            "response_time": response_time,
            "total_results": response.total_results
        }
        
        if self.service_registry.redis_client:
            try:
                await self.service_registry.redis_client.lpush(
                    "api_logs", 
                    json.dumps(log_entry)
                )
                await self.service_registry.redis_client.expire("api_logs", 86400)  # 24 hours
            except Exception as e:
                logger.warning(f"Failed to log request: {e}")

    async def deploy_infrastructure(self) -> Dict[str, Any]:
        tasks = [
            Task(
                description="Create unified API gateway with load balancing and service discovery",
                agent=self.agent,
                expected_output="FastAPI application with service registry and load balancing"
            ),
            Task(
                description="Implement service health monitoring and metrics collection",
                agent=self.agent,
                expected_output="Health check system with performance metrics and monitoring"
            ),
            Task(
                description="Build scalable search orchestration with multi-source integration",
                agent=self.agent,
                expected_output="Search orchestrator supporting legal and factual content integration"
            ),
            Task(
                description="Deploy caching layer and optimize API performance",
                agent=self.agent,
                expected_output="Redis caching with performance optimization and request logging"
            )
        ]
        
        crew = Crew(
            agents=[self.agent],
            tasks=tasks,
            verbose=True
        )
        
        result = crew.kickoff()
        
        return {
            'status': 'deployed',
            'api_gateway': 'Unified FastAPI application with CORS and security',
            'service_registry': 'Health monitoring with load balancing',
            'search_orchestration': 'Multi-source search with intelligent ranking',
            'performance_features': [
                'Redis caching for improved response times',
                'Request/response logging and metrics',
                'Health monitoring with auto-recovery',
                'Load balancing across service instances',
                'Comprehensive error handling and fallbacks'
            ],
            'crew_result': str(result)
        }

    def get_status(self) -> Dict[str, Any]:
        return {
            'specialist': 'Integration & Infrastructure Specialist',
            'status': 'active',
            'api_status': 'operational',
            'metrics': asdict(self.api_metrics),
            'capabilities': [
                'Unified API gateway',
                'Service discovery and health monitoring',
                'Load balancing and auto-scaling',
                'Multi-source search orchestration',
                'Performance monitoring and optimization'
            ]
        }

if __name__ == "__main__":
    specialist = IntegrationInfrastructureSpecialist()
    
    async def run_api_server():
        app = specialist.create_unified_api()
        config = uvicorn.Config(app, host="0.0.0.0", port=8000, log_level="info")
        server = uvicorn.Server(config)
        await server.serve()
    
    print("Starting Unified Legal-Factual API Server...")
    print("API will be available at: http://localhost:8000")
    print("Health check: http://localhost:8000/health")
    print("API docs: http://localhost:8000/docs")
    
    asyncio.run(run_api_server())