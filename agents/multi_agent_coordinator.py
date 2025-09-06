#!/usr/bin/env python3

import asyncio
import json
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional
from pathlib import Path
from dataclasses import dataclass, asdict
import aiohttp
from crewai import Agent, Task, Crew

from .vector_database_optimizer import VectorDatabaseOptimizer
from .legal_content_enhancer import LegalContentEnhancer  
from .search_intelligence_specialist import SearchIntelligenceSpecialist
from .integration_infrastructure_specialist import IntegrationInfrastructureSpecialist
from .legal_ai_enhancement_specialist import LegalAIEnhancementSpecialist

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class AgentStatus:
    agent_name: str
    status: str
    last_activity: datetime
    performance_metrics: Dict[str, Any]
    current_task: Optional[str]

class MultiAgentCoordinator:
    def __init__(self, data_path: str = "/Users/davidluciankarpay/Projects/FactualLM-and-LegalAuthorities/data"):
        self.data_path = Path(data_path)
        self.agents = {}
        self.agent_statuses = {}
        
        self.coordinator_agent = Agent(
            role='Multi-Agent System Coordinator',
            goal='Coordinate and orchestrate all legal AI specialist agents for optimal performance',
            backstory="""You are the master coordinator of a sophisticated legal AI system.
            You orchestrate multiple specialized agents working together to enhance legal research
            and provide comprehensive legal-factual search capabilities. Your expertise includes
            system architecture, agent coordination, and performance optimization.""",
            verbose=True,
            allow_delegation=True
        )
        
        logger.info("Multi-Agent Coordinator initialized")

    async def initialize_agents(self):
        """Initialize all specialist agents"""
        try:
            logger.info("Initializing specialist agents...")
            
            self.agents = {
                'vector_optimizer': VectorDatabaseOptimizer(str(self.data_path)),
                'content_enhancer': LegalContentEnhancer(str(self.data_path)),
                'search_intelligence': SearchIntelligenceSpecialist(str(self.data_path)),
                'infrastructure': IntegrationInfrastructureSpecialist(str(self.data_path)),
                'ai_enhancer': LegalAIEnhancementSpecialist(str(self.data_path))
            }
            
            for agent_name, agent in self.agents.items():
                self.agent_statuses[agent_name] = AgentStatus(
                    agent_name=agent_name,
                    status='initialized',
                    last_activity=datetime.now(),
                    performance_metrics={},
                    current_task=None
                )
            
            logger.info(f"Successfully initialized {len(self.agents)} specialist agents")
            
        except Exception as e:
            logger.error(f"Failed to initialize agents: {e}")
            raise

    async def deploy_all_systems(self) -> Dict[str, Any]:
        """Deploy all agent systems in coordinated sequence"""
        deployment_results = {}
        
        deployment_tasks = [
            Task(
                description="Coordinate deployment of Vector Database Optimizer with performance targets",
                agent=self.coordinator_agent,
                expected_output="Vector database system optimized for sub-50ms searches with >95% relevance"
            ),
            Task(
                description="Coordinate deployment of Legal Content Enhancer with Florida law focus",
                agent=self.coordinator_agent,
                expected_output="Content enhancement system with Florida court integration and citation networks"
            ),
            Task(
                description="Coordinate deployment of Search Intelligence Specialist with NLU capabilities",
                agent=self.coordinator_agent,
                expected_output="Intelligent search system with legal NLU and contextual ranking"
            ),
            Task(
                description="Coordinate deployment of Integration Infrastructure with unified API",
                agent=self.coordinator_agent,
                expected_output="Unified API gateway with service discovery and load balancing"
            ),
            Task(
                description="Coordinate deployment of Legal AI Enhancement with semantic clustering",
                agent=self.coordinator_agent,
                expected_output="AI enhancement system with semantic clustering and legal reasoning"
            )
        ]
        
        crew = Crew(
            agents=[self.coordinator_agent],
            tasks=deployment_tasks,
            verbose=True
        )
        
        try:
            logger.info("Starting coordinated agent deployment...")
            
            # Deploy agents in optimal sequence
            deployment_sequence = [
                ('vector_optimizer', 'optimize_vector_database'),
                ('content_enhancer', 'enhance_content_processing'), 
                ('search_intelligence', 'enhance_search_intelligence'),
                ('infrastructure', 'deploy_infrastructure'),
                ('ai_enhancer', 'enhance_legal_ai_capabilities')
            ]
            
            for agent_name, method_name in deployment_sequence:
                if agent_name in self.agents:
                    logger.info(f"Deploying {agent_name}...")
                    
                    self.agent_statuses[agent_name].status = 'deploying'
                    self.agent_statuses[agent_name].current_task = method_name
                    self.agent_statuses[agent_name].last_activity = datetime.now()
                    
                    try:
                        agent_instance = self.agents[agent_name]
                        deploy_method = getattr(agent_instance, method_name)
                        result = await deploy_method()
                        
                        deployment_results[agent_name] = result
                        self.agent_statuses[agent_name].status = 'deployed'
                        self.agent_statuses[agent_name].current_task = None
                        
                        logger.info(f"Successfully deployed {agent_name}")
                        
                    except Exception as e:
                        logger.error(f"Failed to deploy {agent_name}: {e}")
                        self.agent_statuses[agent_name].status = 'failed'
                        deployment_results[agent_name] = {'error': str(e)}
            
            crew_result = crew.kickoff()
            
            return {
                'status': 'deployed',
                'coordinator_result': str(crew_result),
                'agent_deployments': deployment_results,
                'system_health': await self.get_system_health(),
                'deployment_summary': {
                    'total_agents': len(self.agents),
                    'successful_deployments': len([r for r in deployment_results.values() if 'error' not in r]),
                    'failed_deployments': len([r for r in deployment_results.values() if 'error' in r])
                }
            }
            
        except Exception as e:
            logger.error(f"Coordinated deployment failed: {e}")
            return {
                'status': 'failed',
                'error': str(e),
                'agent_statuses': {name: asdict(status) for name, status in self.agent_statuses.items()}
            }

    async def monitor_agents(self) -> Dict[str, Any]:
        """Monitor all agent health and performance"""
        monitoring_results = {}
        
        for agent_name, agent in self.agents.items():
            try:
                if hasattr(agent, 'get_status'):
                    status = agent.get_status()
                    monitoring_results[agent_name] = status
                    
                    self.agent_statuses[agent_name].performance_metrics = status.get('metrics', {})
                    self.agent_statuses[agent_name].last_activity = datetime.now()
                    
            except Exception as e:
                logger.warning(f"Failed to get status from {agent_name}: {e}")
                monitoring_results[agent_name] = {'error': str(e)}
                self.agent_statuses[agent_name].status = 'unhealthy'
        
        return {
            'monitoring_timestamp': datetime.now().isoformat(),
            'agent_statuses': monitoring_results,
            'system_overview': {
                'total_agents': len(self.agents),
                'healthy_agents': len([s for s in monitoring_results.values() if 'error' not in s]),
                'unhealthy_agents': len([s for s in monitoring_results.values() if 'error' in s])
            }
        }

    async def get_system_health(self) -> Dict[str, Any]:
        """Get comprehensive system health status"""
        health_status = {}
        
        for agent_name in self.agents.keys():
            agent_status = self.agent_statuses.get(agent_name)
            if agent_status:
                health_status[agent_name] = {
                    'status': agent_status.status,
                    'last_activity': agent_status.last_activity.isoformat(),
                    'current_task': agent_status.current_task,
                    'uptime': (datetime.now() - agent_status.last_activity).total_seconds()
                }
        
        overall_health = 'healthy' if all(
            status['status'] in ['deployed', 'running'] 
            for status in health_status.values()
        ) else 'degraded'
        
        return {
            'overall_status': overall_health,
            'agent_health': health_status,
            'system_metrics': {
                'total_agents': len(self.agents),
                'active_agents': len([s for s in health_status.values() if s['status'] == 'running']),
                'deployed_agents': len([s for s in health_status.values() if s['status'] == 'deployed'])
            }
        }

    async def coordinate_search(self, query: str, search_type: str = "comprehensive") -> Dict[str, Any]:
        """Coordinate search across all relevant agents"""
        search_results = {}
        
        try:
            # Route to appropriate agents based on search type
            if search_type in ['legal', 'comprehensive']:
                # Use search intelligence for legal queries
                if 'search_intelligence' in self.agents:
                    search_results['legal_search'] = await self.agents['search_intelligence'].search_engine.search(query)
                
                # Enhance with AI analysis
                if 'ai_enhancer' in self.agents:
                    search_results['ai_enhancement'] = "AI enhancement coordinated"
            
            if search_type in ['factual', 'comprehensive']:
                # Coordinate factual investigation (placeholder for FactualLM integration)
                search_results['factual_search'] = "Factual search coordinated"
            
            # Use infrastructure agent for unified response
            if 'infrastructure' in self.agents:
                unified_response = await self.agents['infrastructure'].orchestrator.process_unified_search({
                    'query': query,
                    'search_type': search_type
                })
                search_results['unified_response'] = unified_response
            
            return {
                'query': query,
                'search_type': search_type,
                'results': search_results,
                'coordination_status': 'successful'
            }
            
        except Exception as e:
            logger.error(f"Coordinated search failed: {e}")
            return {
                'query': query,
                'search_type': search_type,
                'coordination_status': 'failed',
                'error': str(e)
            }

    async def run_all_agents(self):
        """Main entry point to run all agents"""
        try:
            logger.info("Starting Multi-Agent Legal AI System...")
            
            await self.initialize_agents()
            
            deployment_result = await self.deploy_all_systems()
            logger.info(f"Deployment completed with status: {deployment_result['status']}")
            
            # Start monitoring loop
            while True:
                monitoring_result = await self.monitor_agents()
                logger.info(f"System monitoring: {monitoring_result['system_overview']}")
                
                await asyncio.sleep(60)  # Monitor every minute
                
        except KeyboardInterrupt:
            logger.info("Shutting down Multi-Agent System...")
        except Exception as e:
            logger.error(f"Multi-Agent System error: {e}")
            raise

if __name__ == "__main__":
    coordinator = MultiAgentCoordinator()
    asyncio.run(coordinator.run_all_agents())