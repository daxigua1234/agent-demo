"""健康检查路由，供前端联调与运维探针使用。"""

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter()


class HealthResponse(BaseModel):
    """健康检查响应体。"""

    status: str = Field(description="服务状态，正常时为 ok")


@router.get("/health", response_model=HealthResponse, summary="健康检查")
async def health_check() -> HealthResponse:
    """返回服务存活状态。"""
    return HealthResponse(status="ok")
