"""
LLM API interface for making calls to various language models.

This module provides a unified interface for making API calls to different LLM providers
using LiteLLM with simplified error handling and clean parameter management.
"""

from typing import Union, Dict, Any, Optional, AsyncGenerator, List
import os
import json
import asyncio
import litellm
from litellm.router import Router
from litellm.files.main import ModelResponse
from fastapi import HTTPException
from core.utils.logger import logger
from core.utils.config import config
from core.agentpress.error_processor import ErrorProcessor
import structlog
from fastapi import HTTPException
from pathlib import Path
from datetime import datetime, timezone

# Configure LiteLLM
os.environ['LITELLM_LOG'] = 'ERROR'  # Reduce logging to avoid model mapping errors
litellm.set_verbose = False  # Disable verbose logging to prevent cost lookup errors
litellm.modify_params = True
litellm.drop_params = True

# CRITICAL: Disable all LiteLLM internal retries to prevent infinite loops on 400 errors
# We handle retries at our own layer (auto-continue) with proper error checking
litellm.num_retries = 0

# Disable cost tracking for unknown models to prevent mapping errors
litellm.suppress_debug_info = True

# Additional debug logging disabled to prevent model mapping errors
# import logging
# litellm_logger = logging.getLogger("LiteLLM")
# litellm_logger.setLevel(logging.DEBUG)
provider_router = None


class LLMError(Exception):
    """Exception for LLM-related errors."""
    pass

def setup_api_keys() -> None:
    """Set up API keys from environment variables."""
    if not config:
        logger.warning("Config not loaded - skipping API key setup")
        return
        
    providers = [
        "OPENAI",
        "ANTHROPIC",
        "GROQ",
        "OPENROUTER",
        "XAI",
        "MORPH",
        "GEMINI",
        "OPENAI_COMPATIBLE",
    ]
    
    for provider in providers:
        try:
            key = getattr(config, f"{provider}_API_KEY", None)
            if key:
                # logger.debug(f"API key set for provider: {provider}")
                pass
            else:
                logger.debug(f"No API key found for provider: {provider} (this is normal if not using this provider)")
        except AttributeError as e:
            logger.debug(f"Could not access {provider}_API_KEY: {e}")

    # Set up OpenRouter API base if not already set
    if hasattr(config, 'OPENROUTER_API_KEY') and hasattr(config, 'OPENROUTER_API_BASE'):
        if config.OPENROUTER_API_KEY and config.OPENROUTER_API_BASE:
            os.environ["OPENROUTER_API_BASE"] = config.OPENROUTER_API_BASE
            # logger.debug(f"Set OPENROUTER_API_BASE to {config.OPENROUTER_API_BASE}")

    # Set up AWS Bedrock bearer token authentication
    if hasattr(config, 'AWS_BEARER_TOKEN_BEDROCK'):
        bedrock_token = config.AWS_BEARER_TOKEN_BEDROCK
        if bedrock_token:
            os.environ["AWS_BEARER_TOKEN_BEDROCK"] = bedrock_token
            logger.debug("AWS Bedrock bearer token configured")
        else:
            logger.debug("AWS_BEARER_TOKEN_BEDROCK not configured - Bedrock models will not be available")

def setup_provider_router(openai_compatible_api_key: str = None, openai_compatible_api_base: str = None):
    global provider_router
    
    # Get config values safely
    config_openai_key = getattr(config, 'OPENAI_COMPATIBLE_API_KEY', None) if config else None
    config_openai_base = getattr(config, 'OPENAI_COMPATIBLE_API_BASE', None) if config else None
    
    model_list = [
        {
            "model_name": "openai-compatible/*", # support OpenAI-Compatible LLM provider
            "litellm_params": {
                "model": "openai/*",
                "api_key": openai_compatible_api_key or config_openai_key,
                "api_base": openai_compatible_api_base or config_openai_base,
            },
        },       
        {
            "model_name": "*", # supported LLM provider by LiteLLM
            "litellm_params": {
                "model": "*",
            },
        },
    ]
    
    fallbacks = [
        # MAP-tagged Haiku 4.5 (default) -> Sonnet 4 -> Sonnet 4.5
        {
            "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/heol2zyy5v48": [
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/tyj1ks3nj9qf",
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/few7z4l830xh",
            ]
        },
        # MAP-tagged Sonnet 4.5 -> Sonnet 4 -> Haiku 4.5
        {
            "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/few7z4l830xh": [
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/tyj1ks3nj9qf",
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/heol2zyy5v48",
            ]
        },
        # MAP-tagged Sonnet 4 -> Haiku 4.5
        {
            "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/tyj1ks3nj9qf": [
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/heol2zyy5v48",
            ]
        },
        # GPT-5 fallback to models that support more tools (like Bedrock models)
        # This handles cases where GPT-5 hits OpenAI's 128-tool limit
        {
            "gpt-5": [
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/few7z4l830xh",  # Sonnet 4.5
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/tyj1ks3nj9qf",  # Sonnet 4
                "grok-4",  # Grok 4 supports more tools
            ]
        }
    ]
    

    
    # Context window fallbacks: When context window is exceeded, fallback to models with larger context windows
    # Order: Smaller context models -> Larger context models
    # Note: All Bedrock models here have 1M context, but this allows LiteLLM to handle the error gracefully
    context_window_fallbacks = [
        # Haiku 4.5 (200k) -> Sonnet 4 (1M) -> Sonnet 4.5 (1M)
        {
            "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/heol2zyy5v48": [
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/tyj1ks3nj9qf",
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/few7z4l830xh",
            ]
        },
        # Sonnet 4.5 (1M) -> Sonnet 4 (1M) - both have same context, but allows retry
        {
            "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/few7z4l830xh": [
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/tyj1ks3nj9qf",
            ]
        },
        # Sonnet 4 (1M) -> Sonnet 4.5 (1M) - both have same context, but allows retry
        {
            "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/tyj1ks3nj9qf": [
                "bedrock/converse/arn:aws:bedrock:us-west-2:935064898258:application-inference-profile/few7z4l830xh",
            ]
        }
    ]
    
    # Configure Router with specific retry settings:
    # - num_retries=0: Disable router-level retries - we handle errors at our layer
    # - fallbacks: ONLY for rate limits and overloaded errors, NOT for 400 errors
    # - context_window_fallbacks: Automatically fallback to models with larger context windows when context is exceeded
    # CRITICAL: 400 Bad Request errors must NOT retry or fallback - they're permanent failures
    # EXCEPTION: ContextWindowExceededError is a special case where fallback to larger context models is appropriate
    provider_router = Router(
        model_list=model_list,
        num_retries=0,  # CRITICAL: Disable all router-level retries to prevent infinite loops
        fallbacks=fallbacks,
        context_window_fallbacks=context_window_fallbacks,  # Handle context window exceeded errors
        # Only use fallbacks for rate limits (429) and server errors (5xx), NOT client errors (4xx)
        # context_window_fallbacks are separate and only triggered by context length issues
    )
    
    # logger.info(f"Configured LiteLLM Router with {len(fallbacks)} Bedrock-only fallback rules")

def _configure_openai_compatible(params: Dict[str, Any], model_name: str, api_key: Optional[str], api_base: Optional[str]) -> None:
    """Configure OpenAI-compatible provider setup."""
    if not model_name.startswith("openai-compatible/"):
        return
    
    # Get config values safely
    config_openai_key = getattr(config, 'OPENAI_COMPATIBLE_API_KEY', None) if config else None
    config_openai_base = getattr(config, 'OPENAI_COMPATIBLE_API_BASE', None) if config else None
    
    # Check if have required config either from parameters or environment
    if (not api_key and not config_openai_key) or (
        not api_base and not config_openai_base
    ):
        raise LLMError(
            "OPENAI_COMPATIBLE_API_KEY and OPENAI_COMPATIBLE_API_BASE is required for openai-compatible models. If just updated the environment variables, wait a few minutes or restart the service to ensure they are loaded."
        )
    
    setup_provider_router(api_key, api_base)
    logger.debug(f"Configured OpenAI-compatible provider with custom API base")

def _add_tools_config(params: Dict[str, Any], tools: Optional[List[Dict[str, Any]]], tool_choice: str) -> None:
    """Add tools configuration to parameters."""
    if tools is None:
        return

    # CRITICAL: OpenAI API limits tools array to maximum 128 items
    # Check if we're using an OpenAI model and limit tools accordingly
    model_name = params.get('model', '').lower()
    is_openai_model = any(provider in model_name for provider in ['gpt-', 'openai', 'chatgpt'])

    if is_openai_model and len(tools) > 128:
        logger.warning(f"⚠️ OpenAI model {model_name} detected with {len(tools)} tools - limiting to 128 (OpenAI API limit)")
        # Keep only the first 128 tools to stay within OpenAI's limits
        limited_tools = tools[:128]
        logger.info(f"🔧 Limited tools from {len(tools)} to {len(limited_tools)} for OpenAI compatibility")
        tools = limited_tools

    params.update({
        "tools": tools,
        "tool_choice": tool_choice
    })
    # logger.debug(f"Added {len(tools)} tools to API parameters")


async def get_user_api_keys(user_id: str = None) -> str:
    """
    通过 user_id 从数据库中获取用户的 API key

    Args:
        user_id: 用户ID

    Returns:
        包含 user_id 和 api_key 的字典

    Raises:
        HTTPException: 当 user_id 为空或查询失败时
    """
    try:
        if not user_id:
            raise HTTPException(
                status_code=400,
                detail="user_id is required"
            )

        # 从数据库查询用户的 api_key
        from core.services.supabase import DBConnection
        from core.utils.db_helpers_adm import get_db_client as get_adm_db_client

        # 使用 admin 客户端查询用户信息
        admin_client = await get_adm_db_client()

        try:
            # 查询用户
            user_response = await admin_client.auth.admin.get_user_by_id(user_id)
            user = user_response.user

            if not user:
                raise HTTPException(
                    status_code=404,
                    detail="User not found"
                )

            # 从 user_metadata 中获取 api_key
            api_key = user.user_metadata.get("api_key") if user.user_metadata else None
            return api_key

        except Exception as db_error:
            logger.error(f"Database error getting user API key: {db_error}")
            raise HTTPException(
                status_code=500,
                detail="Failed to retrieve API key from database"
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user API keys: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve user API keys"
        )

async def make_llm_api_call(
    messages: List[Dict[str, Any]],
    model_name: str,
    response_format: Optional[Any] = None,
    temperature: float = 0,
    max_tokens: Optional[int] = None,
    tools: Optional[List[Dict[str, Any]]] = None,
    tool_choice: str = "auto",
    api_key: Optional[str] = None,
    api_base: Optional[str] = None,
    stream: bool = True,  # Always stream for better UX
    top_p: Optional[float] = None,
    model_id: Optional[str] = None,
    headers: Optional[Dict[str, str]] = None,
    extra_headers: Optional[Dict[str, str]] = None,
    user_id: Optional[str] = None,  # New optional parameter for user API keys
    stop: Optional[List[str]] = None,
) -> Union[Dict[str, Any], AsyncGenerator, ModelResponse]:
    """Make an API call to a language model using LiteLLM.
    
    Args:
        messages: List of message dictionaries
        model_name: Name of the model to use
        response_format: Optional response format specification
        temperature: Temperature for sampling (0-1)
        max_tokens: Maximum tokens to generate
        tools: Optional list of tool definitions
        tool_choice: Tool choice strategy ("auto", "required", "none")
        api_key: Optional API key override
        api_base: Optional API base URL override
        stream: Whether to stream the response
        top_p: Optional top_p for sampling
        model_id: Optional model ID for tracking
        headers: Optional headers to send with request
        extra_headers: Optional extra headers to send with request
        stop: Optional list of stop sequences
    """
    logger.info(f"Making LLM API call to model: {model_name} with {len(messages)} messages")

    # Prepare parameters using centralized model configuration
    from core.ai_models import model_manager
    resolved_model_name = model_manager.resolve_model_id(model_name)
    logger.debug(f"Model resolution: '{model_name}' -> '{resolved_model_name}'")

    # If user_id is provided and no direct api_key, use user's stored keys
    # Priority: use parameter user_id first, then fallback to context_vars
    if not user_id:
        context_vars = structlog.contextvars.get_contextvars()
        user_id = context_vars.get('user_id')
    logger.debug(f"User {user_id} user_id=====================: {user_id}")
    api_key = await get_user_api_keys(user_id)
   
    logger.debug(f"User {user_id} API key=====================: {api_key}")
    # 从.env文件中读取API_BASE配置
    api_base = getattr(config, 'OPENAI_COMPATIBLE_API_BASE', None) if config else None
    # # api_key="cgpt_fI7uOPx7zHCzpqOznpGJONl0OWaabe3B"
    # api_key="cgpt_MHfdAz57C2abICQGHjab7X2huyT6fSRM"
    # api_base="https://test.comparegpt.io/api"
    # user_api_key="cgpt_J2BIQbpYm1zt5Po1Z1AjUn9WAL1Moy6R"
    # user_api_base="http://34.58.43.123:9123/api"    
    #          
    # Only pass headers/extra_headers if they are not None to avoid overriding model config
    override_params = {
        "messages": messages,
        "temperature": temperature,
        "response_format": response_format,
        "top_p": top_p,
        "stream": stream,
        "user_id": user_id,
        "api_key": api_key,
        "api_base": api_base,
        "stop": stop
    }
    
    # Only add headers if they are provided (not None)
    if headers is not None:
        override_params["headers"] = headers
    if extra_headers is not None:
        override_params["extra_headers"] = extra_headers
   
    params = model_manager.get_litellm_params(resolved_model_name, **override_params)
    
    # Ensure stop sequences are in final params
    if stop is not None:
        params["stop"] = stop
        logger.info(f"🛑 Stop sequences configured: {stop}")
    else:
        params.pop("stop", None)
    
    if model_id:
        params["model_id"] = model_id
    
    if stream:
        params["stream_options"] = {"include_usage": True}
    
    # Apply additional configurations
    _configure_openai_compatible(params, model_name, api_key, api_base)
    _add_tools_config(params, tools, tool_choice)
    
    # Final safeguard: Re-apply stop sequences
    if stop is not None:
        params["stop"] = stop
    
    try:
        # Save debug input if enabled via config
        if config and config.DEBUG_SAVE_LLM_IO:
            try:
                debug_dir = Path("debug_streams")
                debug_dir.mkdir(exist_ok=True)
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
                debug_file = debug_dir / f"input_{timestamp}.json"
        
                # Save the exact params going to LiteLLM
                debug_data = {
                    "timestamp": timestamp,
                    "model": params.get("model"),
                    "api_key": params.get("api_key"),
                    "api_base": params.get("api_base"),
                    "user_id": params.get("user_id"),
                    "messages": params.get("messages"),
                    "temperature": params.get("temperature"),
                    "max_tokens": params.get("max_tokens"),
                    "stop": params.get("stop"),
                    "stream": params.get("stream"),
                    "tools": params.get("tools"),
                    "tool_choice": params.get("tool_choice"),
                }
                
                with open(debug_file, 'w', encoding='utf-8') as f:
                    json.dump(debug_data, f, indent=2, ensure_ascii=False)
                    
                logger.info(f"📁 Saved LLM input to: {debug_file}")
            except Exception as e:
                logger.warning(f"⚠️ Error saving debug input: {e}")
        
        response = await provider_router.acompletion(**params)

        # For streaming responses, we need to handle errors that occur during iteration
        if hasattr(response, '__aiter__') and stream:
            return _wrap_streaming_response(response)

        return response

    except Exception as e:
        # Use ErrorProcessor to handle the error consistently
        processed_error = ErrorProcessor.process_llm_error(e, context={"model": model_name})
        ErrorProcessor.log_error(processed_error)
        raise LLMError(processed_error.message)

async def _wrap_streaming_response(response) -> AsyncGenerator:
    """Wrap streaming response to handle errors during iteration."""
    try:
        async for chunk in response:
            yield chunk
    except Exception as e:
        # Convert streaming errors to processed errors
        processed_error = ErrorProcessor.process_llm_error(e)
        ErrorProcessor.log_error(processed_error)
        raise LLMError(processed_error.message)

setup_api_keys()
setup_provider_router()


if __name__ == "__main__":
    from litellm import completion
    import os

    setup_api_keys()

    response = completion(
        model="grok-4",
        messages=[{"role": "user", "content": "Hello! Testing LLM response."}],
        max_tokens=200,
        # extra_headers={
        #     "anthropic-beta": "context-1m-2025-08-07"  # 👈 Enable 1M context
        # }
    )

    print("Response received:")
    print(f"Model: {response.model}")
    print(f"Content: {response.choices[0].message.content}")
    print(f"Finish reason: {response.choices[0].finish_reason}")
    print(f"Usage: {response.usage}")

