from fastapi import APIRouter, HTTPException, Request, Response, Depends
from gotrue.types import GenerateInviteOrMagiclinkParams
from pydantic import BaseModel
import jwt
import os
from typing import Optional
from core.utils.db_helpers import get_db_client
from core.utils.logger import logger
from core.services.supabase import DBConnection
import uuid
from datetime import datetime, timedelta
from core.utils.config import config
# from core.services.sso_supabase import get_supabase_admin_client
from supabase import AsyncClient

router = APIRouter()

class SSOTicketRequest(BaseModel):
    ticket: str

class UserInfo(BaseModel):
    userId: str
    email: str
    phone: Optional[str] = None
    api_key: Optional[str] = None
    # 可以根据需要添加其他用户信息字段

async def verify_comparegpt_ticket(ticket: str) -> dict:
    """
    验证来自CompareGPT的JWT ticket
    """
    # 从环境变量获取JWT密钥，默认值为"asdfghjkl;"
    jwt_secret = os.getenv("COMPAREGPT_JWT_SECRET", "vgb0tnl9d58+6n-6h-ea&u^1#s0ccp!794=kbvqacjq75vzps$")
    
    try:
        # 验证JWT token
        payload = jwt.decode(
            ticket, 
            jwt_secret, 
            algorithms=["HS256"],
            audience=["authenticated", "free"]
        )
        
        # 检查token是否过期
        if "exp" in payload:
            current_time = datetime.utcnow().timestamp()
            if payload["exp"] < current_time:
                raise HTTPException(status_code=401, detail="Ticket has expired")
        
        return payload
    except jwt.PyJWTError as e:
        logger.error(f"Failed to verify ticket: {e}")
        raise HTTPException(status_code=401, detail="Invalid ticket")

async def generate_magic_link(admin_client: AsyncClient, supabase_client: AsyncClient, email: str, api_key: str) -> tuple[str, str]:
    """生成魔术链接并验证 OTP，返回有效的 access_token 和 refresh_token。"""
    try:
        # 生成魔术链接
        generate_link_params = GenerateInviteOrMagiclinkParams(
            type="magiclink", 
            email=email
        )
        generated_link_data = await admin_client.auth.admin.generate_link(
            params=generate_link_params
        )
        otp = generated_link_data.properties.email_otp
        verification_type = generated_link_data.properties.verification_type

        if not otp:
            raise Exception("Failed to generate OTP.")

        # 验证 OTP 并获取 session
        session_response = await supabase_client.auth.verify_otp({
            "type": verification_type,
            "email": email,
            "token": otp,
            "user_metadata": {"api_key": api_key}
        })
        
        if not session_response.session:
            raise Exception("Failed to verify OTP.")
        
        return session_response.session.access_token, session_response.session.refresh_token
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating magic link: {e}")

async def find_or_create_user(user_info: dict, supabase_client: AsyncClient) -> tuple[str, str, str]:
    """
    查找或创建用户，不使用临时 email。
    支持：
        - only email
        - only phone
        - both email + phone
        - email/phone 至少一个
    """
    comparegpt_user_id = user_info.get("sub")
    email = user_info.get("email")
    phone = user_info.get("phone")
    api_key = user_info.get("api_key")

    if not email and not phone:
        raise HTTPException(status_code=400, detail="Email and phone cannot both be empty.")
    
    if not email:
        email = f"{''.join(filter(str.isdigit, phone))}@suna.com"

    from core.utils.db_helpers_adm import get_db_client as get_adm_db_client
    admin_client = await get_adm_db_client()

    if not comparegpt_user_id:
        raise HTTPException(status_code=400, detail="comparegpt user id is required")

    try:
        # =========================
        # 1) 查询 comparegpt_user 映射表
        # =========================
        mapping_res = await supabase_client.table("comparegpt_user") \
            .select("user_id") \
            .eq("comparegpt_user_id", comparegpt_user_id) \
            .maybe_single() \
            .execute()

        existing_user_id = mapping_res.data["user_id"] if mapping_res and mapping_res.data else None

        # =========================
        # 2) 用户存在 → 更新
        # =========================
        if existing_user_id:
            u = await admin_client.auth.admin.get_user_by_id(existing_user_id)
            user = u.user

            # 更新 email（如果本地有新 email）
            if email and user.email != email:
                await admin_client.auth.admin.update_user_by_id(user.id, {"email": email})

            # 更新 phone（如果本地有新 phone）
            if phone and user.phone != phone:
                await admin_client.auth.admin.update_user_by_id(user.id, {"phone": phone})

            # 更新 api_key
            if api_key and user.user_metadata.get("api_key") != api_key:
                await admin_client.auth.admin.update_user_by_id(
                    user.id,
                    {"user_metadata": {**user.user_metadata, "api_key": api_key}}
                )

            final_user_id = user.id

        else:
            # =========================
            # 3) 创建用户（email 和 phone 至少一个）
            # =========================
            import uuid
            random_password = str(uuid.uuid4())

            payload = {
                "password": random_password,
                "email_confirm": True,
                "phone_confirm": True,
                "user_metadata": {"api_key": api_key}
            }

            if email:
                payload["email"] = email

            if phone:
                payload["phone"] = phone

            new_user_res = await admin_client.auth.admin.create_user(payload)
            new_user = new_user_res.user
            final_user_id = new_user.id

            # 建立映射
            await supabase_client.table("comparegpt_user") \
                .insert({
                    "comparegpt_user_id": comparegpt_user_id,
                    "user_id": final_user_id
                }).execute()

        # =========================
        # 4) 直接生成 token
        # =========================
        access_token, refresh_token = await generate_magic_link(admin_client=admin_client, supabase_client=supabase_client, email=email, api_key=api_key)

        if not access_token:
            raise HTTPException(status_code=500, detail="Failed to generate tokens")

        return final_user_id, access_token, refresh_token

    except Exception as e:
        logger.error(f"Error in find_or_create_user: {e}")
        raise HTTPException(status_code=500, detail="Failed to process user information.")


@router.post("/verify-token", tags=["sso"])
async def verify_sso_token(
    request: Request, 
    response: Response, 
    ticket_request: SSOTicketRequest,
    # supabase_client: AsyncClient = Depends(get_supabase_admin_client),
    supabase_client: AsyncClient = Depends(get_db_client),
):
    """
    验证来自CompareGPT的SSO ticket，并通过Supabase处理登录状态
    """
    try:
        # 验证ticket
        user_info = await verify_comparegpt_ticket(ticket_request.ticket)
        
        # 查找或创建用户
        suna_user_id, access_token, refresh_token = await find_or_create_user(user_info, supabase_client)

        # 返回用户信息和customToken，用于前端Supabase登录
        return {
            "success": True,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user": {
                "userId": suna_user_id,
                "email": user_info.get("email"),
                "phone": user_info.get("phone"),
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"SSO verification error: {e}")
        raise HTTPException(status_code=500, detail="SSO verification failed")