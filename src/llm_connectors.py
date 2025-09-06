#!/usr/bin/env python3
"""
LLM Integration Connectors for Legal AI System

Provides connectors for various Legal Language Models:
- SaulLM (legal-focused model)
- OpenAI GPT-4/GPT-4-turbo
- Anthropic Claude
- Generic OpenAI-compatible APIs
- Hugging Face models

Each connector implements a common interface for:
- RAG-enhanced legal queries
- Legal reasoning with meta-prompts
- Fine-tuning data preparation
- Structured legal analysis
"""

import asyncio
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Optional, Any, AsyncGenerator, Union
from pathlib import Path
import httpx
import time

# Configure logging
logger = logging.getLogger(__name__)

@dataclass
class LLMResponse:
    """Standardized LLM response format."""
    content: str
    model: str
    usage: Dict[str, int]
    confidence: Optional[float] = None
    reasoning_steps: Optional[List[str]] = None
    citations: Optional[List[str]] = None
    metadata: Dict[str, Any] = None

@dataclass
class LegalQuery:
    """Structured legal query with RAG context."""
    query: str
    context_documents: List[Dict[str, Any]]
    legal_framework: List[str]
    query_type: str
    meta_instructions: str
    expected_format: str

class BaseLLMConnector(ABC):
    """Abstract base class for LLM connectors."""
    
    def __init__(self, api_key: str = None, model_name: str = None, base_url: str = None):
        self.api_key = api_key
        self.model_name = model_name
        self.base_url = base_url
        self.client = None
        
    @abstractmethod
    async def generate_response(self, legal_query: LegalQuery, **kwargs) -> LLMResponse:
        """Generate response to legal query with RAG context."""
        pass
    
    @abstractmethod
    async def stream_response(self, legal_query: LegalQuery, **kwargs) -> AsyncGenerator[str, None]:
        """Stream response to legal query."""
        pass
    
    def format_legal_prompt(self, legal_query: LegalQuery) -> str:
        """Format legal query into appropriate prompt for the model."""
        
        prompt_parts = [
            legal_query.meta_instructions,
            "",
            f"**Legal Question**: {legal_query.query}",
            "",
            "**Available Legal Authority**:",
        ]
        
        # Add context documents
        for i, doc in enumerate(legal_query.context_documents, 1):
            prompt_parts.append(f"{i}. **{doc.get('title', 'Untitled Document')}** ({doc.get('type', 'unknown')})")
            content = doc.get('content', '')[:1500]  # Limit content length
            prompt_parts.append(f"   {content}...")
            prompt_parts.append("")
        
        # Add legal framework
        if legal_query.legal_framework:
            prompt_parts.append("**Legal Framework**:")
            for framework in legal_query.legal_framework:
                prompt_parts.append(f"- {framework}")
            prompt_parts.append("")
        
        # Add expected format
        prompt_parts.append(legal_query.expected_format)
        
        return "\n".join(prompt_parts)

class OpenAIConnector(BaseLLMConnector):
    """Connector for OpenAI GPT models."""
    
    def __init__(self, api_key: str, model_name: str = "gpt-4-turbo-preview"):
        super().__init__(api_key, model_name)
        self.base_url = "https://api.openai.com/v1"
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
    
    async def generate_response(self, legal_query: LegalQuery, **kwargs) -> LLMResponse:
        """Generate response using OpenAI API."""
        
        prompt = self.format_legal_prompt(legal_query)
        
        payload = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "system", 
                    "content": "You are an expert Florida legal analyst. Provide accurate, well-reasoned legal analysis based on the provided context."
                },
                {"role": "user", "content": prompt}
            ],
            "max_tokens": kwargs.get("max_tokens", 2000),
            "temperature": kwargs.get("temperature", 0.1),
            "top_p": kwargs.get("top_p", 0.9)
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self.headers,
                    json=payload
                )
                response.raise_for_status()
                
                result = response.json()
                message = result["choices"][0]["message"]["content"]
                usage = result["usage"]
                
                return LLMResponse(
                    content=message,
                    model=self.model_name,
                    usage=usage,
                    metadata={"query_type": legal_query.query_type}
                )
                
            except Exception as e:
                logger.error(f"OpenAI API error: {e}")
                raise
    
    async def stream_response(self, legal_query: LegalQuery, **kwargs) -> AsyncGenerator[str, None]:
        """Stream response using OpenAI API."""
        
        prompt = self.format_legal_prompt(legal_query)
        
        payload = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "system",
                    "content": "You are an expert Florida legal analyst. Provide accurate, well-reasoned legal analysis."
                },
                {"role": "user", "content": prompt}
            ],
            "max_tokens": kwargs.get("max_tokens", 2000),
            "temperature": kwargs.get("temperature", 0.1),
            "stream": True
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers=self.headers,
                    json=payload
                ) as response:
                    response.raise_for_status()
                    
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data = line[6:]
                            if data.strip() == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data)
                                if "choices" in chunk and chunk["choices"]:
                                    delta = chunk["choices"][0].get("delta", {})
                                    if "content" in delta:
                                        yield delta["content"]
                            except json.JSONDecodeError:
                                continue
                                
            except Exception as e:
                logger.error(f"OpenAI streaming error: {e}")
                raise

class AnthropicConnector(BaseLLMConnector):
    """Connector for Anthropic Claude models."""
    
    def __init__(self, api_key: str, model_name: str = "claude-3-5-sonnet-20241022"):
        super().__init__(api_key, model_name)
        self.base_url = "https://api.anthropic.com/v1"
        self.headers = {
            "x-api-key": api_key,
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01"
        }
    
    async def generate_response(self, legal_query: LegalQuery, **kwargs) -> LLMResponse:
        """Generate response using Anthropic API."""
        
        prompt = self.format_legal_prompt(legal_query)
        
        payload = {
            "model": self.model_name,
            "max_tokens": kwargs.get("max_tokens", 2000),
            "temperature": kwargs.get("temperature", 0.1),
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "system": "You are an expert Florida legal analyst specializing in criminal law, procedure, and jury instructions. Provide accurate, well-reasoned legal analysis based strictly on the provided legal context."
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/messages",
                    headers=self.headers,
                    json=payload
                )
                response.raise_for_status()
                
                result = response.json()
                message = result["content"][0]["text"]
                usage = result["usage"]
                
                return LLMResponse(
                    content=message,
                    model=self.model_name,
                    usage=usage,
                    metadata={"query_type": legal_query.query_type}
                )
                
            except Exception as e:
                logger.error(f"Anthropic API error: {e}")
                raise
    
    async def stream_response(self, legal_query: LegalQuery, **kwargs) -> AsyncGenerator[str, None]:
        """Stream response using Anthropic API."""
        
        prompt = self.format_legal_prompt(legal_query)
        
        payload = {
            "model": self.model_name,
            "max_tokens": kwargs.get("max_tokens", 2000),
            "temperature": kwargs.get("temperature", 0.1),
            "messages": [{"role": "user", "content": prompt}],
            "system": "You are an expert Florida legal analyst. Provide accurate analysis based on the provided context.",
            "stream": True
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/messages",
                    headers=self.headers,
                    json=payload
                ) as response:
                    response.raise_for_status()
                    
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data = line[6:]
                            try:
                                chunk = json.loads(data)
                                if chunk.get("type") == "content_block_delta":
                                    delta = chunk.get("delta", {})
                                    if "text" in delta:
                                        yield delta["text"]
                            except json.JSONDecodeError:
                                continue
                                
            except Exception as e:
                logger.error(f"Anthropic streaming error: {e}")
                raise

class SaulLMConnector(BaseLLMConnector):
    """Connector for SaulLM (legal-focused language model)."""
    
    def __init__(self, base_url: str = "http://localhost:8000", model_name: str = "saul-7b-instruct-v1"):
        super().__init__(model_name=model_name, base_url=base_url)
        self.headers = {"Content-Type": "application/json"}
    
    async def generate_response(self, legal_query: LegalQuery, **kwargs) -> LLMResponse:
        """Generate response using SaulLM API."""
        
        # SaulLM uses legal-specific prompting
        legal_prompt = self._format_saul_prompt(legal_query)
        
        payload = {
            "model": self.model_name,
            "prompt": legal_prompt,
            "max_tokens": kwargs.get("max_tokens", 2000),
            "temperature": kwargs.get("temperature", 0.1),
            "top_p": kwargs.get("top_p", 0.9),
            "stop": ["</analysis>", "Human:", "Assistant:"]
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/v1/completions",
                    headers=self.headers,
                    json=payload
                )
                response.raise_for_status()
                
                result = response.json()
                message = result["choices"][0]["text"]
                usage = result.get("usage", {"total_tokens": 0})
                
                # Extract citations and reasoning if present
                citations = self._extract_citations(message)
                reasoning_steps = self._extract_reasoning(message)
                
                return LLMResponse(
                    content=message,
                    model=self.model_name,
                    usage=usage,
                    citations=citations,
                    reasoning_steps=reasoning_steps,
                    metadata={"query_type": legal_query.query_type, "legal_model": True}
                )
                
            except Exception as e:
                logger.error(f"SaulLM API error: {e}")
                raise
    
    async def stream_response(self, legal_query: LegalQuery, **kwargs) -> AsyncGenerator[str, None]:
        """Stream response using SaulLM API."""
        
        legal_prompt = self._format_saul_prompt(legal_query)
        
        payload = {
            "model": self.model_name,
            "prompt": legal_prompt,
            "max_tokens": kwargs.get("max_tokens", 2000),
            "temperature": kwargs.get("temperature", 0.1),
            "stream": True
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/v1/completions",
                    headers=self.headers,
                    json=payload
                ) as response:
                    response.raise_for_status()
                    
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data = line[6:]
                            if data.strip() == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data)
                                if "choices" in chunk and chunk["choices"]:
                                    text = chunk["choices"][0].get("text", "")
                                    if text:
                                        yield text
                            except json.JSONDecodeError:
                                continue
                                
            except Exception as e:
                logger.error(f"SaulLM streaming error: {e}")
                raise
    
    def _format_saul_prompt(self, legal_query: LegalQuery) -> str:
        """Format prompt specifically for SaulLM legal reasoning."""
        
        prompt_parts = [
            "<legal_analysis>",
            f"**Query**: {legal_query.query}",
            f"**Query Type**: {legal_query.query_type}",
            "",
            "**Legal Context**:",
        ]
        
        # Add legal framework with emphasis
        for framework in legal_query.legal_framework:
            prompt_parts.append(f"- {framework}")
        
        prompt_parts.append("")
        prompt_parts.append("**Supporting Documents**:")
        
        # Add context documents with legal citation format
        for i, doc in enumerate(legal_query.context_documents, 1):
            doc_type = doc.get('type', 'document')
            title = doc.get('title', 'Untitled')
            content = doc.get('content', '')[:1200]  # Shorter for legal focus
            
            prompt_parts.append(f"{i}. **[{doc_type.upper()}]** {title}")
            prompt_parts.append(f"   Content: {content}...")
            prompt_parts.append("")
        
        prompt_parts.extend([
            legal_query.meta_instructions,
            "",
            "**Analysis**: Provide step-by-step legal reasoning based on the above authority.",
            ""
        ])
        
        return "\n".join(prompt_parts)
    
    def _extract_citations(self, response: str) -> List[str]:
        """Extract legal citations from SaulLM response."""
        citations = []
        
        # Pattern for Florida statutes
        statute_pattern = r'(?:Florida Statute|F\.S\.)\s*§?\s*(\d+\.\d+)'
        citations.extend(re.findall(statute_pattern, response))
        
        # Pattern for rules
        rule_pattern = r'(?:Rule|Fla\. R\. Crim\. P\.)\s*(\d+\.\d+)'
        citations.extend(re.findall(rule_pattern, response))
        
        # Pattern for jury instructions
        instruction_pattern = r'(?:Instruction|Standard Jury Instruction)\s*(\d+\.\d+)'
        citations.extend(re.findall(instruction_pattern, response))
        
        return list(set(citations))  # Remove duplicates
    
    def _extract_reasoning(self, response: str) -> List[str]:
        """Extract reasoning steps from structured SaulLM response."""
        reasoning_steps = []
        
        # Look for numbered steps or bullet points
        step_patterns = [
            r'^\d+\.\s+(.+)$',  # Numbered steps
            r'^[-*]\s+(.+)$',   # Bullet points
            r'^Step \d+:\s+(.+)$'  # "Step N:" format
        ]
        
        lines = response.split('\n')
        for line in lines:
            line = line.strip()
            for pattern in step_patterns:
                match = re.match(pattern, line)
                if match:
                    reasoning_steps.append(match.group(1))
                    break
        
        return reasoning_steps

class LLMManager:
    """Manager class for multiple LLM connectors."""
    
    def __init__(self):
        self.connectors: Dict[str, BaseLLMConnector] = {}
    
    def add_connector(self, name: str, connector: BaseLLMConnector):
        """Add an LLM connector."""
        self.connectors[name] = connector
        logger.info(f"Added LLM connector: {name}")
    
    def get_connector(self, name: str) -> Optional[BaseLLMConnector]:
        """Get an LLM connector by name."""
        return self.connectors.get(name)
    
    def list_connectors(self) -> List[str]:
        """List available LLM connectors."""
        return list(self.connectors.keys())
    
    async def generate_response(self, connector_name: str, legal_query: LegalQuery, **kwargs) -> LLMResponse:
        """Generate response using specified connector."""
        connector = self.get_connector(connector_name)
        if not connector:
            raise ValueError(f"Connector '{connector_name}' not found")
        
        return await connector.generate_response(legal_query, **kwargs)
    
    async def compare_responses(self, legal_query: LegalQuery, connector_names: List[str], **kwargs) -> Dict[str, LLMResponse]:
        """Generate responses from multiple connectors for comparison."""
        tasks = []
        
        for name in connector_names:
            if name in self.connectors:
                task = self.generate_response(name, legal_query, **kwargs)
                tasks.append((name, task))
        
        results = {}
        for name, task in tasks:
            try:
                response = await task
                results[name] = response
            except Exception as e:
                logger.error(f"Error with connector {name}: {e}")
                results[name] = None
        
        return results

# Factory functions for easy connector creation
def create_openai_connector(api_key: str, model: str = "gpt-4-turbo-preview") -> OpenAIConnector:
    """Create OpenAI connector."""
    return OpenAIConnector(api_key, model)

def create_anthropic_connector(api_key: str, model: str = "claude-3-5-sonnet-20241022") -> AnthropicConnector:
    """Create Anthropic connector."""
    return AnthropicConnector(api_key, model)

def create_saul_connector(base_url: str = "http://localhost:8000") -> SaulLMConnector:
    """Create SaulLM connector."""
    return SaulLMConnector(base_url)

def create_llm_manager_with_defaults(openai_key: str = None, anthropic_key: str = None, saul_url: str = None) -> LLMManager:
    """Create LLM manager with default connectors."""
    manager = LLMManager()
    
    if openai_key:
        manager.add_connector("gpt-4", create_openai_connector(openai_key, "gpt-4-turbo-preview"))
        manager.add_connector("gpt-4o", create_openai_connector(openai_key, "gpt-4o"))
    
    if anthropic_key:
        manager.add_connector("claude-3-5-sonnet", create_anthropic_connector(anthropic_key))
    
    if saul_url:
        manager.add_connector("saul-7b", create_saul_connector(saul_url))
    
    return manager