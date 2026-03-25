from pydantic import BaseModel


class PipelineConfig(BaseModel):
    max_retries: int = 2
    backoff_base_seconds: float = 2.0
    upload_cadence_per_week: int = 4


class AgentsConfig(BaseModel):
    script_model: str = "claude-opus-4-5"
    default_model: str = "claude-sonnet-4-5"
    max_tokens: int = 4096


class VideoConfig(BaseModel):
    width: int = 1080
    height: int = 1920
    max_duration_seconds: int = 60
    max_narration_words: int = 145


class QuotaConfig(BaseModel):
    daily_limit: int = 10000
    upload_cost: int = 1600


class ApprovalConfig(BaseModel):
    port: int = 5000


class AppConfig(BaseModel):
    pipeline: PipelineConfig = PipelineConfig()
    agents: AgentsConfig = AgentsConfig()
    video: VideoConfig = VideoConfig()
    quota: QuotaConfig = QuotaConfig()
    approval: ApprovalConfig = ApprovalConfig()
    default_channel_id: str = "default"
