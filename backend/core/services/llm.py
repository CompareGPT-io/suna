"""
LLM API interface for making calls to various language models.

This module provides a unified interface for making API calls to different LLM providers
using LiteLLM with simplified error handling and clean parameter management.
"""

from typing import Union, Dict, Any, Optional, AsyncGenerator, List
import os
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
# Configure LiteLLM
os.environ['LITELLM_LOG'] = 'ERROR'  # Reduce logging to avoid model mapping errors
litellm.set_verbose = False  # Disable verbose logging to prevent cost lookup errors
litellm.modify_params = True
litellm.drop_params = True

# Disable cost tracking for unknown models to prevent mapping errors
litellm.suppress_debug_info = True

# Additional debug logging disabled to prevent model mapping errors
# import logging
# litellm_logger = logging.getLogger("LiteLLM")
# litellm_logger.setLevel(logging.DEBUG)

# Constants
MAX_RETRIES = 3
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
        # {
        #     "model_name": "gpt-5", # Explicit configuration for gpt-5 through openai-compatible
        #     "litellm_params": {
        #         "model": "openai/gpt-5",  # Map to known OpenAI model for cost calculation
        #         "api_key": openai_compatible_api_key or config_openai_key,
        #         "api_base": openai_compatible_api_base or config_openai_base,
        #     },
        # },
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
        }
    ]
    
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
    
    provider_router = Router(
        model_list=model_list,
        retry_after=15,
        fallbacks=fallbacks,
        context_window_fallbacks=context_window_fallbacks,  # Handle context window exceeded errors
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

# Original make_llm_api_call function (commented out for backwards compatibility)
# async def make_llm_api_call(
#     messages: List[Dict[str, Any]],
#     model_name: str,
#     response_format: Optional[Any] = None,
#     temperature: float = 0,
#     max_tokens: Optional[int] = None,
#     tools: Optional[List[Dict[str, Any]]] = None,
#     tool_choice: str = "auto",
#     api_key: Optional[str] = None,
#     api_base: Optional[str] = None,
#     stream: bool = True,  # Always stream for better UX
#     top_p: Optional[float] = None,
#     model_id: Optional[str] = None,
#     headers: Optional[Dict[str, str]] = None,
#     extra_headers: Optional[Dict[str, str]] = None,
# ) -> Union[Dict[str, Any], AsyncGenerator, ModelResponse]:
#     """Make an API call to a language model using LiteLLM."""
#     logger.info(f"Making LLM API call to model: {model_name} with {len(messages)} messages")
#
#     # Prepare parameters using centralized model configuration
#     from core.ai_models import model_manager
#     resolved_model_name = model_manager.resolve_model_id(model_name)
#     # logger.debug(f"Model resolution: '{model_name}' -> '{resolved_model_name}'")
#     api_base = getattr(config, 'COMPAREGPT_API_BASE', 'https://comparegpt.io/api') if config else 'https://comparegpt.io/api'
#     # Only pass headers/extra_headers if they are not None to avoid overriding model config
#     override_params = {
#         "messages": messages,
#         "temperature": temperature,
#         "response_format": response_format,
#         "top_p": top_p,
#         "stream": stream,
#         "api_key": api_key,
#         "api_base": api_base
#     }
#
#     # Only add headers if they are provided (not None)
#     if headers is not None:
#         override_params["headers"] = headers
#     if extra_headers is not None:
#         override_params["extra_headers"] = extra_headers
#
#     params = model_manager.get_litellm_params(resolved_model_name, **override_params)
#
#     # logger.debug(f"Parameters from model_manager.get_litellm_params: {params}")
#
#     if model_id:
#         params["model_id"] = model_id
#
#     if stream:
#         params["stream_options"] = {"include_usage": True}
#
#     # Apply additional configurations that aren't in the model config yet
#     _configure_openai_compatible(params, model_name, api_key, api_base)
#     _add_tools_config(params, tools, tool_choice)
#
#     try:
#         # Log the complete parameters being sent to LiteLLM
#         # logger.debug(f"Calling LiteLLM acompletion for {resolved_model_name}")
#         # logger.debug(f"Complete LiteLLM parameters: {params}")
#
#         # # Save parameters to txt file for debugging
#         # import json
#         # import os
#         # from datetime import datetime
#
#         # debug_dir = "debug_logs"
#         # os.makedirs(debug_dir, exist_ok=True)
#
#         # timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
#         # filename = f"{debug_dir}/llm_params_{timestamp}.txt"
#
#         # with open(filename, 'w') as f:
#         #     f.write(f"Timestamp: {datetime.now().isoformat()}\n")
#         #     f.write(f"Model Name: {model_name}\n")
#         #     f.write(f"Resolved Model Name: {resolved_model_name}\n")
#         #     f.write(f"Parameters:\n{json.dumps(params, indent=2, default=str)}\n")
#
#         # logger.debug(f"LiteLLM parameters saved to: {filename}")
#
#         response = await provider_router.acompletion(**params)
#
#         # For streaming responses, we need to handle errors that occur during iteration
#         if hasattr(response, '__aiter__') and stream:
#             return _wrap_streaming_response(response)
#
#         return response
#
#     except Exception as e:
#         # Use ErrorProcessor to handle the error consistently
#         processed_error = ErrorProcessor.process_llm_error(e, context={"model": model_name})
#         ErrorProcessor.log_error(processed_error)
#         raise LLMError(processed_error.message)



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
) -> Union[Dict[str, Any], AsyncGenerator, ModelResponse]:
    """Make an API call to a language model using LiteLLM.

    This function supports two modes:
    1. Environment variables (default): Uses API keys from .env file
    2. User stored keys: If user_id is provided, uses the user's stored API keys

    Args:
        messages: List of messages for the conversation
        model_name: Name of the LLM model to use
        response_format: Response format specification
        temperature: Temperature for response generation
        max_tokens: Maximum tokens to generate
        tools: List of tools available to the model
        tool_choice: How to choose tools
        api_key: Direct API key (overrides user keys if provided)
        api_base: Direct API base URL (overrides user keys if provided)
        stream: Whether to stream the response
        top_p: Top-p sampling parameter
        model_id: Specific model ID to use
        headers: Additional headers
        extra_headers: Extra headers for the request
        user_id: Optional user ID to use stored API keys instead of env vars

    Returns:
        LLM response (dict, async generator, or ModelResponse)

    Raises:
        LLMError: If API key retrieval or LLM call fails
    """
    # If user_id is provided and no direct api_key, use user's stored keys
    if user_id and not api_key:
        try:
            # Import here to avoid circular imports
            from core.utils.auth_utils import get_user_api_keys

            # Get user's API keys using user_id directly
            user_data = await get_user_api_keys(user_id=user_id)

            if user_data.get("api_key"):
                api_key = user_data.get("api_key")
                # 从.env文件中读取API_BASE配置
                api_base = getattr(config, 'API_BASE', None) if config else None
                # user_api_key="cgpt_fI7uOPx7zHCzpqOznpGJONl0OWaabe3B"
                # user_api_base="https://test.comparegpt.io/api"
                # user_api_key="cgpt_J2BIQbpYm1zt5Po1Z1AjUn9WAL1Moy6R"
                # user_api_base="http://34.58.43.123:9123/api"             
                    

        except Exception as e:
            logger.warning(f"Failed to get user API keys for user {user_id}: {e}. Falling back to environment variables.")

    logger.info(f"Making LLM API call to model: {model_name} with {len(messages)} messages")
    
    # Prepare parameters using centralized model configuration
    from core.ai_models import model_manager
    resolved_model_name = model_manager.resolve_model_id(model_name)
    logger.debug(f"Model resolution: '{model_name}' -> '{resolved_model_name}'")
    # api_base = getattr(config, 'COMPAREGPT_API_BASE', 'https://comparegpt.io/api') if config else 'https://comparegpt.io/api'
    # Only pass headers/extra_headers if they are not None to avoid overriding model config

    context_vars = structlog.contextvars.get_contextvars()      
    user_id = context_vars.get('user_id')
    api_key = await get_user_api_keys(user_id)
   
    logger.debug(f"User {user_id} API key=====================: {api_key}")
    # 从.env文件中读取API_BASE配置
    # api_base = getattr(config, 'COMPAREGPT_API_BASE', None) if config else None
    # api_key="cgpt_fI7uOPx7zHCzpqOznpGJONl0OWaabe3B"
    api_base="https://test.comparegpt.io/api"
    # user_api_key="cgpt_J2BIQbpYm1zt5Po1Z1AjUn9WAL1Moy6R"
    # user_api_base="http://34.58.43.123:9123/api"             

    override_params = {
        "messages": messages,
        "temperature": temperature,
        "response_format": response_format,
        "top_p": top_p,
        "stream": stream,
        "user_id": user_id,
        "api_key": api_key,
        "api_base": api_base
    }
    
    # Only add headers if they are provided (not None)
    if headers is not None:
        override_params["headers"] = headers
    if extra_headers is not None:
        override_params["extra_headers"] = extra_headers
    
    params = model_manager.get_litellm_params(resolved_model_name, **override_params)
    
    logger.debug(f"Parameters from model_manager.get_litellm_params: {params}")
    
    if model_id:
        params["model_id"] = model_id
    
    if stream:
        params["stream_options"] = {"include_usage": True}
    
    # Apply additional configurations that aren't in the model config yet
    _configure_openai_compatible(params, model_name, api_key, api_base)
    _add_tools_config(params, tools, tool_choice)
    
    try:
        # Log the complete parameters being sent to LiteLLM
        logger.debug(f"Calling LiteLLM acompletion for {resolved_model_name}")
        logger.debug(f"Complete LiteLLM parameters: {params}")

        # # Save parameters to txt file for debugging
        import json
        import os
        from datetime import datetime

        debug_dir = "debug_logs"
        os.makedirs(debug_dir, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"{debug_dir}/llm_params_{timestamp}.txt"

        with open(filename, 'w') as f:
            f.write(f"Timestamp: {datetime.now().isoformat()}\n")
            f.write(f"User ID: {user_id}\n")
            f.write(f"API Key: {api_key}\n")
            f.write(f"API Base: {api_base}\n")
            f.write(f"Model Name: {model_name}\n")
            f.write(f"Resolved Model Name: {resolved_model_name}\n")
            f.write(f"Parameters:\n{json.dumps(params, indent=2, default=str)}\n")

        logger.debug(f"LiteLLM parameters saved to: {filename}")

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



# async def make_llm_api_call(
#     messages: List[Dict[str, Any]],
#     model_name: str,
#     response_format: Optional[Any] = None,
#     temperature: float = 0,
#     max_tokens: Optional[int] = None,
#     tools: Optional[List[Dict[str, Any]]] = None,
#     tool_choice: str = "auto",
#     api_key: Optional[str] = None,
#     api_base: Optional[str] = None,
#     stream: bool = True,  # Always stream for better UX
#     top_p: Optional[float] = None,
#     model_id: Optional[str] = None,
#     headers: Optional[Dict[str, str]] = None,
#     extra_headers: Optional[Dict[str, str]] = None,
#     user_id: Optional[str] = None,  # New optional parameter for user API keys
# ) -> Union[Dict[str, Any], AsyncGenerator, ModelResponse]:
#     """Make an API call to a language model using LiteLLM.

#     This function supports two modes:
#     1. Environment variables (default): Uses API keys from .env file
#     2. User stored keys: If user_id is provided, uses the user's stored API keys

#     Args:
#         messages: List of messages for the conversation
#         model_name: Name of the LLM model to use
#         response_format: Response format specification
#         temperature: Temperature for response generation
#         max_tokens: Maximum tokens to generate
#         tools: List of tools available to the model
#         tool_choice: How to choose tools
#         api_key: Direct API key (overrides user keys if provided)
#         api_base: Direct API base URL (overrides user keys if provided)
#         stream: Whether to stream the response
#         top_p: Top-p sampling parameter
#         model_id: Specific model ID to use
#         headers: Additional headers
#         extra_headers: Extra headers for the request
#         user_id: Optional user ID to use stored API keys instead of env vars

#     Returns:
#         LLM response (dict, async generator, or ModelResponse)

#     Raises:
#         LLMError: If API key retrieval or LLM call fails
#     """
#     # If user_id is provided and no direct api_key, use user's stored keys

#     try:            
#         # Get user's API keys using user_id directly      
#         context_vars = structlog.contextvars.get_contextvars()      
#         user_id = context_vars.get('user_id')
#         api_key = await get_user_api_keys(user_id)
#         # api_key = structlog.contextvars.get_contextvars().get('api_key')
#         logger.info(f"User {user_id} API key=====================: {api_key}")
#         # 从.env文件中读取API_BASE配置
#         api_base = getattr(config, 'COMPAREGPT_API_BASE', None) if config else None
#         # user_api_key="cgpt_fI7uOPx7zHCzpqOznpGJONl0OWaabe3B"
#         # user_api_base="https://test.comparegpt.io/api"
#         # user_api_key="cgpt_J2BIQbpYm1zt5Po1Z1AjUn9WAL1Moy6R"
#         # user_api_base="http://34.58.43.123:9123/api"             
                

#     except Exception as e:
#         logger.warning(f"Failed to get user API keys for user {user_id}: {e}. Falling back to environment variables.")

#     logger.info(f"Making LLM API call to model: {model_name} with {len(messages)} messages")
    
#     # Prepare parameters using centralized model configuration
#     from core.ai_models import model_manager
#     resolved_model_name = model_manager.resolve_model_id(model_name)
#     # logger.debug(f"Model resolution: '{model_name}' -> '{resolved_model_name}'")
    
#     # Only pass headers/extra_headers if they are not None to avoid overriding model config
#     override_params = {
#         "messages": messages,
#         "temperature": temperature,
#         "response_format": response_format,
#         "top_p": top_p,
#         "stream": stream,
#         "api_key": api_key,
#         "api_base": api_base
#     }
    
#     # Only add headers if they are provided (not None)
#     if headers is not None:
#         override_params["headers"] = headers
#     if extra_headers is not None:
#         override_params["extra_headers"] = extra_headers
    
#     params = model_manager.get_litellm_params(resolved_model_name, **override_params)
    
#     # logger.debug(f"Parameters from model_manager.get_litellm_params: {params}")
    
#     if model_id:
#         params["model_id"] = model_id
    
#     if stream:
#         params["stream_options"] = {"include_usage": True}
    
#     # Apply additional configurations that aren't in the model config yet
#     _configure_openai_compatible(params, model_name, api_key, api_base)
#     _add_tools_config(params, tools, tool_choice)
    
#     try:
#         # Log the complete parameters being sent to LiteLLM
#         # logger.debug(f"Calling LiteLLM acompletion for {resolved_model_name}")
#         # logger.debug(f"Complete LiteLLM parameters: {params}")
        
#         # # Save parameters to txt file for debugging
#         # import json
#         # import os
#         # from datetime import datetime
        
#         # debug_dir = "debug_logs"
#         # os.makedirs(debug_dir, exist_ok=True)
        
#         # timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
#         # filename = f"{debug_dir}/llm_params_{timestamp}.txt"
        
#         # with open(filename, 'w') as f:
#         #     f.write(f"Timestamp: {datetime.now().isoformat()}\n")
#         #     f.write(f"Model Name: {model_name}\n")
#         #     f.write(f"Resolved Model Name: {resolved_model_name}\n")
#         #     f.write(f"Parameters:\n{json.dumps(params, indent=2, default=str)}\n")
        
#         # logger.debug(f"LiteLLM parameters saved to: {filename}")
        
#         response = await provider_router.acompletion(**params)
        
#         # For streaming responses, we need to handle errors that occur during iteration
#         if hasattr(response, '__aiter__') and stream:
#             return _wrap_streaming_response(response)
        
#         return response
        
#     except Exception as e:
#         # Use ErrorProcessor to handle the error consistently
#         processed_error = ErrorProcessor.process_llm_error(e, context={"model": model_name})
#         ErrorProcessor.log_error(processed_error)
#         raise LLMError(processed_error.message)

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
        model="bedrock/anthropic.claude-sonnet-4-20250115-v1:0",
        messages=[{"role": "user", "content": "Hello! Testing 1M context window."}],
        max_tokens=100,
        extra_headers={
            "anthropic-beta": "context-1m-2025-08-07"  # 👈 Enable 1M context
        }
    )

