"""统一响应体，业务接口必须使用 ApiResponse。"""

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

DataT = TypeVar("DataT")


class ApiResponse(BaseModel, Generic[DataT]):
    """统一响应结构：{code, message, data}。"""

    code: int = Field(default=0, description="业务码，0 表示成功")
    message: str = Field(default="ok", description="提示信息")
    data: DataT | None = Field(default=None, description="业务数据")


def success(data: DataT | None = None, message: str = "ok") -> ApiResponse[DataT]:
    """构造成功响应。"""
    return ApiResponse[DataT](code=0, message=message, data=data)
