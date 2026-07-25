from pydantic import BaseModel, Field, model_validator


class PredictionRequest(BaseModel):
    age: int = Field(ge=14, le=100)
    gender: str = Field(pattern="^(woman|man)$")
    partner_age: int = Field(ge=14, le=100)
    relationship_years: float = Field(ge=0, le=80)
    relationship_quality: int = Field(ge=1, le=5)
    married: bool
    cohabiting: bool
    parental_approval: bool
    education_years: int = Field(ge=0, le=25)
    partner_education_years: int = Field(ge=0, le=25)
    income_level: int = Field(ge=1, le=19)
    children: int = Field(ge=0, le=12)
    met_online: bool
    safety_concern: bool = False
    physical_violence: bool = False
    gratitude: int = Field(default=5, ge=1, le=10)
    dialogue: int = Field(default=5, ge=1, le=10)
    phone_free_time: int = Field(default=5, ge=1, le=10)
    shared_leisure: int = Field(default=5, ge=1, le=10)
    own_engagement: int = Field(default=7, ge=1, le=10)
    perceived_partner_engagement: int = Field(default=7, ge=1, le=10)
    trust_reliability: int = Field(default=3, ge=1, le=5)
    conflict_repair: int = Field(default=3, ge=1, le=5)
    shared_goals: int = Field(default=3, ge=1, le=5)
    emotional_support: int = Field(default=3, ge=1, le=5)
    boundaries: int = Field(default=3, ge=1, le=5)

    @model_validator(mode="after")
    def compatible_age_mode(self):
        if (self.age < 18) != (self.partner_age < 18):
            raise ValueError("Нельзя создать пару из несовершеннолетнего и совершеннолетнего")
        return self


class InviteCreateRequest(BaseModel):
    owner_name: str = Field(default="Партнёр", max_length=40)
    answers: PredictionRequest


class InviteResponseRequest(BaseModel):
    answers: PredictionRequest
