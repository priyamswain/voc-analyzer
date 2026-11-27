"""Request bodies (validated by FastAPI / pydantic; shown in the /docs Swagger UI)."""
from typing import List, Optional

from pydantic import BaseModel, Field


class TextIn(BaseModel):
    text: str = Field(..., description="Reviews, one per line")


class AnalyzeRequest(BaseModel):
    dataset_id: str
    text_col: str = Field(..., description="Column containing the review text")
    rating_col: Optional[str] = None
    date_col: Optional[str] = None
    product_col: Optional[str] = None
    title_col: Optional[str] = None
    domain: str = Field("electronics", description="Industry preset: electronics | apparel | food_delivery | general")
    custom_aspects: str = Field("", description="Extra aspects, one per line: 'Aspect: kw1, kw2'")
    n_topics: int = Field(6, ge=2, le=15)
    max_rating: float = Field(5.0, gt=1, le=10)
    products: Optional[List[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    brand_name: str = "Our Product"
    recent_days: int = Field(30, ge=7, le=180)


class ScoreIn(BaseModel):
    text: str
    domain: str = "general"
    custom_aspects: str = ""
    rating: Optional[float] = None
    max_rating: float = 5.0
