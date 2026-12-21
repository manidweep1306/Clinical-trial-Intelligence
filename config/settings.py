##############################################################################
# config/settings.py
#
# PURPOSE:
#   Single source of truth for all configuration in MOSAIC.
#   Every environment variable the system needs is defined here,
#   typed, validated, and accessible from one single object.
#
# WHAT PROBLEM DOES THIS SOLVE:
#   Without centralised settings, developers scatter os.getenv() calls
#   across 30 different files. If an env var name changes, you have to
#   hunt it down everywhere. And if a required variable is missing,
#   you only find out when that specific line of code runs —
#   which might be 10 minutes into a complex agent run.
#
#   With Pydantic settings:
#   - All env vars are defined in ONE place
#   - All are TYPED — DB_PORT is validated, not a raw string
#   - All required vars are validated at STARTUP
#   - If GOOGLE_API_KEY is missing, you get a clear error immediately
#     when the app starts — not when the first LLM call fires
#   This is called "fail fast" — better to crash at startup with a
#   clear message than to fail silently in the middle of a run.
#
# HOW TO USE IN ANY FILE:
#   from config.settings import settings
#   print(settings.google_api_key)
#   print(settings.database_url)   ← computed property, built from parts
##############################################################################


from pydantic_settings import BaseSettings, SettingsConfigDict
# BaseSettings : it knows how to read values from environment variables
#                and .env files automatically.
# SettingsConfigDict : how we configure BaseSettings behaviour —
#                      where to find the .env file, encoding, case rules etc.

from pydantic import AliasChoices, Field
# Field : adds metadata to each setting.
#   ...     = the field is REQUIRED — must exist in .env or app crashes at startup
#   default = a fallback value used if the env var is not set in .env


class Settings(BaseSettings):
    """
    All MOSAIC configuration defined in one place only.

    Pydantic reads these values from environment variables automatically.
    Field names here map directly to .env variable names.
    case_sensitive=False means:
      openai_api_key here → OPENAI_API_KEY in .env
      db_host here        → DB_HOST in .env
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        # Tell Pydantic where the .env file is.
        # Path is relative to where the app is started from —
        # always run from the mosaic/ root directory.

        env_file_encoding="utf-8",
        # Standard text encoding for .env files.
        # Ensures special characters in passwords are read correctly.

        case_sensitive=False,
        # OPENAI_API_KEY in .env matches openai_api_key here.
        # .env files are conventionally UPPERCASE.
        # Python attributes are conventionally lowercase.
        # case_sensitive=False bridges that gap automatically.

        extra="ignore",
        # If .env has variables we have not defined here, ignore them.
        # Without this, Pydantic raises an error for unknown fields.
        # "ignore" means: only read what we defined, skip everything else.
    )

    # ── OPENAI ────────────────────────────────────────────────

    openai_api_key: str = Field(
        default="",
        description="Legacy optional OpenAI API key"
    )

    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        # text-embedding-3-large produces 3072-dimensional vectors.
        # Higher quality embeddings than the small model.
        # Use this when embedding quality matters more than cost.
        description="OpenAI model used to generate the vector embeddings"
    )

    openai_chat_model: str = Field(
        default="gpt-4o-mini",
        description="Legacy OpenAI model setting for agent reasoning"
    )

    google_api_key: str = Field(
        default="",
        description="Google AI Studio Gemini API key (single-key fallback)"
    )

    gemini_api_keys: str = Field(
        default="",
        description=(
            "Comma-separated list of Gemini API keys. When set, the router "
            "rotates over this pool. Falls back to GEMINI_API_KEY or "
            "GOOGLE_API_KEY."
        ),
    )

gemini_chat_model: str = Field(default="gemini-3.5-flash-lite")
    # ── GROQ FAILOVER ─────────────────────────────────────────

    groq_api_key: str = Field(
        default="",
        description="Optional Groq API key. Used only when every Gemini key fails."
    )

    groq_model: str = Field(default="llama-3.1-8b-instant")

    # ── API AUTH ──────────────────────────────────────────────

    trialguard_api_token: str = Field(
        default="",
        validation_alias=AliasChoices(
            "TRIALGUARD_API_TOKEN", "MOSAIC_API_TOKEN"
        ),
        description=(
            "Bearer token required on write endpoints when set. "
            "MOSAIC_API_TOKEN is accepted as a legacy fallback."
        ),
    )

    gemini_embedding_model: str = Field(default="gemini-embedding-2-preview")

    # ── LOCAL MODEL ROUTING ──────────────────────────────────

    use_local_workers: bool = True

    # Neuro-symbolic mode. True sends missing_results_agent, timeline_agent
    # and track_record_agent to the deterministic rule engine
    # (agents/symbolic_rules.py, 0 LLM calls). False keeps every agent on an
    # LLM. Set USE_NEURO_SYMBOLIC=false for the mosaic and baseline modes.
    use_neuro_symbolic: bool = True

    ollama_model: str = "qwen3.5:4b"
    ollama_base_url: str = "http://localhost:11434"
    ollama_num_ctx: int = 8192
    ollama_num_gpu: int = 0
    ollama_num_predict: int = 400
    # Cap each local reply. CPU inference on this machine is slow, and
    # the agents only need short tool calls and a compact JSON signal.
    # 0 forces CPU inference. The demo machine's CUDA PTX JIT fails
    # for qwen3.5:4b (ollama returns a 500 CUDA error), so CPU is the
    # only way the local tier runs here. Set OLLAMA_NUM_GPU=999 to
    # use the GPU again on a machine where it works.

    # ── LANGSMITH ─────────────────────────────────────────────

    langsmith_api_key: str = Field(
        default = "",
        # Required — LangSmith tracing must be enabled.
        # Without it we cannot see what agents are reasoning about.
        description="Langsmith API key - Optional"
    )

    langsmith_project: str = Field(
        default="clinical_trial_intelligence",
        # The LangSmith project name — all traces from this system
        # appear under this project in the LangSmith dashboard.
        description="Langsmith project name"
    )

    langsmith_tracing_v2: bool = Field(
        default=False,
        # True = LangSmith tracing is active.
        # Every LLM call, every tool call, every agent run is traced.
        # Set to False in .env to disable tracing (saves LangSmith quota).
        description="Enable langsmith tracing for all the agent runs"
    )

    # ── DATABASE ──────────────────────────────────────────────

    db_host: str = Field(
        ...,
        # Required — the Supabase Postgres host.
        # Local development: the direct database host.
        # Render: the Supabase pooler host from the project settings.
        description="PostgreSQL database host"
    )

    db_port: str = Field(
        default=5432,
        # PostgreSQL standard port.
        # Kept as str to avoid type conflicts when building connection strings.
        # asyncpg accepts both int and str for port.
        description="PostgreSQL port"
    )

    db_name: str = Field(
        default="clinical_trial_db",
        # The name of the database inside the Supabase project.
        description="PostgreSQL database name"
    )

    db_user: str = Field(
        ...,
        # Required — the database user for this application.
        description="PostgreSQL database user"
    )

    db_password: str = Field(
        ...,
        # Required — the database password.
        # Never hardcode this anywhere in the codebase.
        # Always read from the environment: .env locally, the Render dashboard in production.
        description="PostgreSQL database password"
    )

    # ── CLINICALTRIALS.GOV ────────────────────────────────────

    clinical_trials_base_url: str = Field(
        default="https://clinicaltrials.gov/api/v2",
        # The base URL for the ClinicalTrials.gov API version 2.
        # All endpoint calls in clinical_trials_client.py are built
        # from this base URL.
        description="ClinicalTrials.gov API V2 base url"
    )

    clinical_trials_page_size: int = Field(
        default=100,
        # How many studies to request per API page.
        # ClinicalTrials.gov maximum is 1000 but 100 is safer
        # for rate limits and memory — the client paginates automatically.
        description="Number of studies to fetch per API page"
    )

    # ── PUBMED ────────────────────────────────────────────────

    pubmed_base_url: str = Field(
        default="https://eutils.ncbi.nlm.nih.gov/entrez/eutils",
        # The base URL for PubMed's eUtils API.
        # Two endpoints we use:
        #   /esearch.fcgi → search for paper IDs matching a query
        #   /efetch.fcgi  → fetch full paper details by those IDs
        description="Pubmed eutils API base url"
    )

    # ── API SERVER ────────────────────────────────────────────

    api_host: str = Field(
        default="0.0.0.0",
        # 0.0.0.0 means: listen on ALL network interfaces.
        # Required for Render — the container must be reachable
        # from outside, not just from localhost (127.0.0.1).
        description="FAST API Host address"
    )

    api_port: int = Field(
        default=8000,
        # The port FastAPI listens on.
        # Local: http://localhost:8000
        # Render: the port exposed in the Dockerfile
        description="FAST API port"
    )

    api_env: str = Field(
        default="development",
        # "development" or "production"
        # Controls logging verbosity and error detail level.
        description="Environment name : development or production"
    )

    cors_origins: str = Field(
        default=(
            "http://localhost:3000,"
            "https://clinical-trial-intelligence-fronten.vercel.app"
        ),
        # Comma-separated browser origins allowed to call this API.
        # Exact values go to allow_origins. A value with `*` (for example
        # `https://*.vercel.app`) becomes a matching regex. A single `*`
        # allows every origin and turns credentials off, as CORS requires.
        # Keep this list exact: credentials are allowed, so no wildcard
        # origin is used by default.
        description="Comma-separated CORS origins, wildcards allowed"
    )

    # ── COMPUTED PROPERTIES ───────────────────────────────────

    @property
    def database_url(self) -> str:
        """
        Builds the full async PostgreSQL connection string from parts.

        We use asyncpg as the async PostgreSQL driver.
        asyncpg requires the connection string to start with:
        postgresql+asyncpg://

        Returns:
            str: Full connection URL ready for asyncpg.create_pool()
            Example: postgresql+asyncpg://mosaic_user:password@35.232.74.203:5432/clinical_trial_db
        """
        return (
            f"postgresql+asyncpg://"
            f"{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}"
            f"/{self.db_name}"
        )

    @property
    def gemini_key_pool(self) -> list[str]:
        """Return the Gemini keys in rotation order.

        GEMINI_API_KEYS wins when set. Otherwise the single
        GEMINI_API_KEY / GOOGLE_API_KEY value is the whole pool.
        """
        keys = [
            key.strip()
            for key in (self.gemini_api_keys or "").split(",")
            if key.strip()
        ]
        if keys:
            return keys
        single = (self.google_api_key or "").strip()
        return [single] if single else []

    @property
    def database_pool_settings(self) -> dict:
        """Connection arguments for the one shared asyncpg pool."""
        return {
            "host": self.db_host,
            "port": self.db_port,
            "database": self.db_name,
            "user": self.db_user,
            "password": self.db_password,
            "min_size": 1,
            "max_size": 5,
            # Supabase Transaction Mode (PgBouncer) rejects a
            # per-connection statement cache.
            "statement_cache_size": 0,
        }

    @property
    def is_production(self) -> bool:
        """
        Returns True if the app is running in production.
        """
        return self.api_env.lower() == "production"


# ── SINGLETON INSTANCE ────────────────────────────────────────
settings = Settings()
# Create ONE instance when this module is first imported.
# Every other file imports this same instance:
#   from config.settings import settings
#
# .env is read exactly ONCE at startup.
# All fields are validated ONCE at startup.
# If anything required is missing → clear error immediately.

# from config.settings import settings
