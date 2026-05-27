from pydantic import BaseModel


class PipelineConfig(BaseModel):
    max_retries: int = 2
    backoff_base_seconds: float = 2.0
    upload_cadence_per_week: int = 4


class AgentsConfig(BaseModel):
    llm_url: str = "http://localhost:1234/v1"
    llm_model: str = "gemma-4"
    max_tokens: int = 4096
    # Free VRAM before the GPU-heavy video stage by evicting the LM Studio
    # model via the `lms` CLI. Disable for tests that should not touch `lms`,
    # or when the LLM server runs on a separate machine.
    llm_unload_enabled: bool = True
    llm_unload_timeout_s: float = 10.0


class JudgeConfig(BaseModel):
    """Cloud judge for eval grading. A model STRONGER/DIFFERENT than the local
    generator (no self-judging). Disabled automatically when api_key_env is unset
    so $0-dev stays intact. Default = cheapest capable tier; swap via base_url/model."""
    enabled: bool = True            # master switch; still requires the key to be set
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"      # cheapest capable; configurable
    api_key_env: str = "OPENAI_API_KEY"
    sample_fraction: float = 0.10   # weekly sampling rate (Task 6)
    max_tokens: int = 512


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
    # Item 5: hard cap on fallback trend-search network calls per run.
    max_search_calls: int = 5


class ProductionConfig(BaseModel):
    voice: str = "am_michael"
    speed: float = 1.1
    sfx_path: str = "ytagent/assets/intro_sfx.wav"
    caption_font: str = "C:/Windows/Fonts/arialbd.ttf"
    caption_font_size: int = 72
    caption_y_position: float = 0.58
    hf_token_env: str = "HF_TOKEN"


class Wan2gpConfig(BaseModel):
    """Wan2gp / LTX-2 video generation config (CONF-02, Phase 8).

    When ``enabled=False``, ProductionAgent uses the Pillow fallback regardless of
    ``root_path``. This is the default and keeps $0 dev-mode intact.
    """

    model_config = {"extra": "forbid"}

    enabled: bool = False
    root_path: str = ""
    python_path: str = ""            # ADDED (08-03 subprocess pivot): absolute path
                                     # to the wan2gp conda env python.exe; empty = disabled
    model_type: str = "ltx2_distilled"
    resolution: str = "720x1280"
    video_length: int = 121          # frames; 121 @ 24fps ≈ 5.04s/clip (Shorts pacing)
    num_inference_steps: int = 8
    guidance_scale: float = 3.0
    seed: int = -1
    output_dir: str = ""             # empty = use data/{channel_id}/renders/clips/
    negative_prompt: str = "text, watermark, logo, subtitle, blurry, low quality"
    generation_timeout_s: int = 900  # per-clip budget; ~3x observed ~5min on RTX 5060 Ti
    connect_timeout_s: int = 120     # worker init handshake budget (model load)
    close_timeout_s: int = 15        # graceful close budget before terminate escalates to kill


class AppConfig(BaseModel):
    pipeline: PipelineConfig = PipelineConfig()
    agents: AgentsConfig = AgentsConfig()
    judge: JudgeConfig = JudgeConfig()
    video: VideoConfig = VideoConfig()
    quota: QuotaConfig = QuotaConfig()
    approval: ApprovalConfig = ApprovalConfig()
    default_channel_id: str = "default"
    competitors: CompetitorConfig = CompetitorConfig()
    research: ResearchConfig = ResearchConfig()
    production: ProductionConfig = ProductionConfig()
    wan2gp: Wan2gpConfig = Wan2gpConfig()
