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


class CompetitorConfig(BaseModel):
    channels: list[str] = []


class ResearchConfig(BaseModel):
    time_window_days: int = 30
    top_n: int = 10
    cpm_keywords: list[str] = []
    dedup_window_days: int = 90
    dedup_overlap_threshold: float = 0.60
    pytrends_timeout_s: int = 10


class ProductionConfig(BaseModel):
    voice: str = "am_michael"
    speed: float = 1.1
    sfx_path: str = "ytagent/assets/intro_sfx.wav"
    caption_font: str = "C:/Windows/Fonts/arialbd.ttf"
    caption_font_size: int = 72
    caption_y_position: float = 0.65
    hf_token_env: str = "HF_TOKEN"


class AppConfig(BaseModel):
    pipeline: PipelineConfig = PipelineConfig()
    agents: AgentsConfig = AgentsConfig()
    video: VideoConfig = VideoConfig()
    quota: QuotaConfig = QuotaConfig()
    approval: ApprovalConfig = ApprovalConfig()
    default_channel_id: str = "default"
    competitors: CompetitorConfig = CompetitorConfig()
    research: ResearchConfig = ResearchConfig()
    production: ProductionConfig = ProductionConfig()
