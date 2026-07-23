from pydantic import BaseModel, Field


class CompanyPositionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=128)
    department: str = Field(..., min_length=1, max_length=64)
    city: str = Field(..., min_length=1, max_length=32)
    district: str = Field("", max_length=64)
    salary_min: int = Field(..., ge=1, le=1000)
    salary_max: int = Field(..., ge=1, le=1000)
    salary_month: int = Field(12, ge=12, le=16)
    experience: str = Field(..., max_length=32)
    education: str = Field(..., max_length=32)
    gender: str = Field("不限", max_length=16)
    number: int = Field(1, ge=1, le=100, alias="headcount")
    tags: list[str] = Field(default_factory=list)
    description: str = Field(..., min_length=10)
    requirements: str = Field(..., min_length=10)
    status: str = Field("active", description="active|draft")

    model_config = {"populate_by_name": True}


class CompanyPositionUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=128)
    department: str | None = None
    city: str | None = None
    district: str | None = None
    salary_min: int | None = Field(None, ge=1, le=1000)
    salary_max: int | None = Field(None, ge=1, le=1000)
    salary_month: int | None = Field(None, ge=12, le=16)
    experience: str | None = None
    education: str | None = None
    gender: str | None = None
    number: int | None = Field(None, ge=1, le=100, alias="headcount")
    tags: list[str] | None = None
    description: str | None = None
    requirements: str | None = None

    model_config = {"populate_by_name": True}


class CompanyPositionStatusBody(BaseModel):
    status: str = Field(..., description="active|paused|closed")
