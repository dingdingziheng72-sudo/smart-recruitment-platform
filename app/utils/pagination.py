"""
分页工具类
提供统一的分页查询功能，用于 Service 层
"""
import asyncio
from typing import Generic, TypeVar, List, Optional, Callable, Awaitable, Any
from pydantic import BaseModel, Field, field_validator

# 定义泛型类型变量
T = TypeVar('T')


class PageParams(BaseModel):
    """分页请求参数"""
    page: int = Field(default=1, ge=1, description="页码，从1开始")
    page_size: int = Field(default=10, ge=1, le=100, description="每页数量，最大100")

    @field_validator('page')
    @classmethod
    def validate_page(cls, v: int) -> int:
        """验证页码"""
        if v < 1:
            raise ValueError("页码必须大于0")
        return v

    @field_validator('page_size')
    @classmethod
    def validate_page_size(cls, v: int) -> int:
        """验证每页数量"""
        if v < 1:
            raise ValueError("每页数量必须大于0")
        if v > 100:
            raise ValueError("每页数量不能超过100")
        return v

    @property
    def skip(self) -> int:
        """计算跳过的记录数"""
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        """获取每页数量"""
        return self.page_size


class PageResult(BaseModel, Generic[T]):
    """分页结果"""
    items: List[T] = Field(description="当前页的数据列表")
    total: int = Field(description="总记录数")
    page: int = Field(description="当前页码")
    page_size: int = Field(description="每页数量")
    total_pages: int = Field(description="总页数")
    has_next: bool = Field(description="是否有下一页")
    has_prev: bool = Field(description="是否有上一页")

    @classmethod
    def create(
            cls,
            items: List[T],
            total: int,
            page: int,
            page_size: int
    ) -> "PageResult[T]":
        """
        创建分页结果

        Args:
            items: 当前页的数据列表
            total: 总记录数
            page: 当前页码
            page_size: 每页数量

        Returns:
            PageResult: 分页结果对象
        """
        total_pages = (total + page_size - 1) // page_size if total > 0 else 0
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1
        )


class Paginator:
    """分页工具类"""

    @staticmethod
    async def paginate(
            query_func: Callable[[int, int], Awaitable[List[T]]],
            count_func: Callable[[], Awaitable[int]],
            page_params: PageParams,
            **kwargs
    ) -> PageResult[T]:
        """
        执行分页查询

        Args:
            query_func: 查询函数，接收 skip 和 limit 参数，返回数据列表
            count_func: 计数函数，返回总记录数
            page_params: 分页参数
            **kwargs: 传递给查询函数的额外参数

        Returns:
            PageResult: 分页结果对象

        Example:
            >>> from app.utils.pagination import Paginator, PageParams
            >>>
            >>> async def get_items(skip: int, limit: int):
            ...     return await Item.all().offset(skip).limit(limit)
            ...
            >>> async def count_items():
            ...     return await Item.all().count()
            ...
            >>> page_params = PageParams(page=1, page_size=10)
            >>> result = await Paginator.paginate(get_items, count_items, page_params)
        """
        # 并行执行查询和计数
        items, total = await asyncio.gather(
            query_func(page_params.skip, page_params.limit, **kwargs),
            count_func(**kwargs)
        )

        return PageResult.create(
            items=items,
            total=total,
            page=page_params.page,
            page_size=page_params.page_size
        )

    @staticmethod
    async def paginate_with_query(
            query,
            page_params: PageParams,
            order_by: Optional[str] = None
    ) -> PageResult[T]:
        """
        使用 Tortoise ORM QuerySet 进行分页查询

        Args:
            query: Tortoise ORM QuerySet 对象
            page_params: 分页参数
            order_by: 排序字段，如 "-id" 表示按 id 降序

        Returns:
            PageResult: 分页结果对象

        Example:
            >>> from app.utils.pagination import Paginator, PageParams
            >>> from app.models import Passenger
            >>>
            >>> page_params = PageParams(page=1, page_size=10)
            >>> query = Passenger.all()
            >>> result = await Paginator.paginate_with_query(query, page_params, order_by="-id")
        """
        # 构建查询
        if order_by:
            query = query.order_by(order_by)

        # 并行执行查询和计数
        items, total = await asyncio.gather(
            query.offset(page_params.skip).limit(page_params.limit),
            query.count()
        )

        return PageResult.create(
            items=list(items),
            total=total,
            page=page_params.page,
            page_size=page_params.page_size
        )
