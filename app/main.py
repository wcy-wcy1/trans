from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time
from typing import TypedDict
from urllib import error, request
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

try:
    import chromadb
except ImportError:
    chromadb = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    from langgraph.graph import END, START, StateGraph
except ImportError:
    END = None
    START = None
    StateGraph = None


if load_dotenv is not None:
    load_dotenv()

APP_NAME = "week1-fastapi-service"
STATIC_DIR = Path(__file__).parent / "static"
UPLOAD_DIR = Path("storage/uploads")
LOG_DIR = Path("storage/logs")
REQUEST_LOG_PATH = LOG_DIR / "requests.jsonl"
CHROMA_DIR = Path("storage/chroma")
CHROMA_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "week1_documents").strip()
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf"}
TEXT_PREVIEW_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf"}
MAX_PREVIEW_CHARS = 1000
DEFAULT_CHUNK_SIZE = 500
DEFAULT_CHUNK_OVERLAP = 80
TOY_EMBEDDING_MODEL = "local-hash-embedding-demo"
TOY_EMBEDDING_DIMENSION = 16
MAX_EMBEDDING_TEXT_PREVIEW_CHARS = 120
DEFAULT_TOP_K = 3
DEFAULT_EVAL_MIN_SCORE = 0.2
QWEN_DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
QWEN_DEFAULT_MODEL = "qwen2.5-7b-instruct"
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "stub").strip().lower()
LLM_API_BASE_URL = os.getenv("LLM_API_BASE_URL", "").strip().rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
if LLM_PROVIDER == "qwen":
    LLM_API_BASE_URL = LLM_API_BASE_URL or QWEN_DEFAULT_BASE_URL
    LLM_MODEL = LLM_MODEL or QWEN_DEFAULT_MODEL
else:
    LLM_MODEL = LLM_MODEL or "week1-rag-stub"
LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
ALLOWED_LLM_PROVIDERS = {"stub", "openai-compatible", "qwen"}
APP_API_KEY = os.getenv("APP_API_KEY", "").strip()
PROTECTED_PATH_PREFIXES = (
    "/chat",
    "/rag-chat",
    "/rag-evaluate",
    "/upload",
    "/ingest",
    "/jd",
    "/resume",
    "/match",
    "/gap-plan",
    "/agent",
)
RATE_LIMIT_ENABLED = os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "60"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
SERVICE_STARTED_AT = datetime.now(timezone.utc)
REQUEST_COUNT = 0
TOTAL_REQUEST_DURATION_SECONDS = 0.0
LAST_REQUEST_METHOD: str | None = None
LAST_REQUEST_PATH: str | None = None
LAST_RESPONSE_STATUS_CODE: int | None = None
LAST_REQUEST_DURATION_SECONDS: float | None = None
RATE_LIMIT_BUCKETS: dict[str, list[float]] = {}
CHROMA_CLIENT = None
AGENT_GRAPH = None
UPLOAD_MANIFEST_PATH = Path("storage/upload_manifest.json")
SEARCH_KEYWORD_HINTS = (
    "rag",
    "agent",
    "langgraph",
    "fastapi",
    "chroma",
    "qdrant",
    "embedding",
    "embeddings",
    "prompt",
    "api",
    "docker",
    "mcp",
    "skill",
    "fine-tuning",
    "finetune",
    "微调",
    "知识库",
    "检索",
    "召回",
    "重排",
    "向量",
    "向量库",
    "向量数据库",
    "切分",
    "切块",
    "入库",
    "问答",
    "链路",
    "步骤",
    "简历",
    "岗位",
    "技能",
    "匹配",
    "计划",
    "智能体",
    "工具调用",
    "工作流",
)

JD_SKILL_TAXONOMY = {
    "backend_engineering": {
        "Python": ["python"],
        "Java": ["java", "spring boot", "springboot"],
        "TypeScript": ["typescript", "ts"],
        "Go": ["go", "golang"],
        "FastAPI": ["fastapi"],
        "Flask": ["flask"],
        "Node.js": ["node.js", "nodejs"],
        "REST API": ["rest api", "http api", "接口开发", "后端接口"],
        "Docker": ["docker", "docker compose", "容器化"],
        "Linux": ["linux"],
        "Redis": ["redis"],
        "PostgreSQL": ["postgresql", "postgres"],
        "MySQL": ["mysql"],
        "Message Queue": ["消息队列", "mq", "rabbitmq", "kafka"],
    },
    "rag_knowledge_base": {
        "RAG": ["rag", "检索增强", "知识库问答"],
        "Embedding": ["embedding", "embeddings", "向量化", "向量表示"],
        "Vector Database": ["向量数据库", "vector database", "vector db"],
        "Chroma": ["chroma", "chromadb"],
        "Qdrant": ["qdrant"],
        "Milvus": ["milvus"],
        "Elasticsearch": ["elasticsearch", "es", "混合检索", "hybrid search"],
        "Chunking": ["chunk", "chunking", "切块", "文档切分"],
        "Retrieval": ["retrieval", "召回", "检索"],
        "Reranking": ["rerank", "reranking", "重排"],
        "Citation Grounding": ["引用", "溯源", "grounding", "资料来源"],
    },
    "agent_workflow": {
        "Agent": ["agent", "智能体"],
        "Tool Calling": ["tool calling", "工具调用"],
        "Function Calling": ["function calling", "函数调用"],
        "LangGraph": ["langgraph"],
        "LangChain": ["langchain"],
        "LlamaIndex": ["llamaindex", "llama-index"],
        "Workflow": ["workflow", "工作流", "流程编排"],
        "Memory": ["memory", "记忆"],
        "Multi-Agent": ["multi-agent", "multi agent", "多智能体"],
        "Human-in-the-loop": ["human-in-the-loop", "人工确认", "人在回路"],
    },
    "prompt_model_api": {
        "Prompt Engineering": ["prompt", "提示词", "prompt engineering"],
        "Prompt Template": ["prompt template", "提示词模板", "模板管理"],
        "OpenAI-compatible API": ["openai-compatible", "openai 兼容", "chat completions"],
        "Ollama": ["ollama"],
        "LiteLLM": ["litellm"],
        "Model API": ["模型 api", "大模型 api", "llm api"],
        "Streaming Response": ["streaming", "流式", "sse"],
        "Token Cost Tracking": ["token", "成本", "计费"],
    },
    "evaluation_observability": {
        "RAG Evaluation": ["rag evaluation", "rag 评测", "检索评测"],
        "Promptfoo": ["promptfoo"],
        "DeepEval": ["deepeval"],
        "Ragas": ["ragas"],
        "Langfuse": ["langfuse"],
        "Faithfulness": ["faithfulness", "忠实度"],
        "Answer Relevance": ["answer relevance", "答案相关性"],
        "Tracing": ["trace", "tracing", "链路追踪"],
        "Metrics": ["metrics", "指标", "监控"],
        "Latency Optimization": ["latency", "延迟", "性能优化"],
    },
    "business_landing": {
        "Enterprise Knowledge Base": ["企业知识库", "知识库"],
        "Intelligent Customer Service": ["智能客服", "客服"],
        "JD Resume Matching": ["jd", "resume matching", "简历匹配", "岗位匹配"],
        "Workflow Automation": ["workflow automation", "流程自动化", "办公自动化"],
        "Report Generation": ["报告生成", "报表生成"],
        "Content Generation": ["内容生成", "文案生成"],
    },
}

app = FastAPI(
    title="Week 1 FastAPI Service",
    description="Minimal backend foundation for later RAG and Agent projects.",
    version="0.1.0",
)
app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=True), name="ui")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str | None = Field(default=None, max_length=120)


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    model: str
    message_length: int
    created_at: str


class ReadyCheck(BaseModel):
    name: str
    passed: bool
    detail: str


class ReadyResponse(BaseModel):
    status: str
    service: str
    checks: list[ReadyCheck]
    timestamp: str


class MetricsResponse(BaseModel):
    service: str
    uptime_seconds: float
    request_count: int
    average_duration_ms: float
    last_request_method: str | None
    last_request_path: str | None
    last_response_status_code: int | None
    last_request_duration_ms: float | None
    timestamp: str


class RequestLogEntry(BaseModel):
    request_id: str
    method: str
    path: str
    status_code: int
    duration_ms: float
    timestamp: str


class RecentLogsResponse(BaseModel):
    count: int
    logs: list[RequestLogEntry]


class RateLimitStatusResponse(BaseModel):
    enabled: bool
    requests: int
    window_seconds: int
    protected_paths: list[str]
    tracked_clients: int
    timestamp: str


class RagChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    filename: str = Field(..., min_length=1, max_length=260)
    session_id: str | None = Field(default=None, max_length=120)
    top_k: int = Field(default=DEFAULT_TOP_K, ge=1, le=10)
    chunk_size: int = Field(default=DEFAULT_CHUNK_SIZE, ge=100, le=2000)
    overlap: int = Field(default=DEFAULT_CHUNK_OVERLAP, ge=0, le=500)
    use_vector_store: bool = True


class RagEvaluateRequest(RagChatRequest):
    min_score: float = Field(default=DEFAULT_EVAL_MIN_SCORE, ge=0.0, le=1.0)


class UploadedFileInfo(BaseModel):
    saved_filename: str
    original_filename: str | None = None
    display_name: str
    extension: str
    size_bytes: int
    modified_at: str


class UploadListResponse(BaseModel):
    count: int
    files: list[UploadedFileInfo]


class UploadPreviewResponse(BaseModel):
    saved_filename: str
    size_bytes: int
    preview: str
    truncated: bool


class DocumentChunk(BaseModel):
    index: int
    text: str
    char_start: int
    char_end: int
    length: int


class UploadChunksResponse(BaseModel):
    saved_filename: str
    chunk_size: int
    overlap: int
    chunk_count: int
    chunks: list[DocumentChunk]


class ChunkEmbedding(BaseModel):
    chunk_index: int
    text_preview: str
    vector: list[float]


class UploadEmbeddingsResponse(BaseModel):
    saved_filename: str
    chunk_size: int
    overlap: int
    embedding_model: str
    embedding_dimension: int
    chunk_count: int
    embeddings: list[ChunkEmbedding]


class SearchResult(BaseModel):
    rank: int
    chunk_index: int
    score: float
    embedding_score: float
    keyword_overlap: int
    matched_keywords: list[str] = Field(default_factory=list)
    relevance: str
    score_note: str
    text: str
    char_start: int
    char_end: int


class UploadSearchResponse(BaseModel):
    saved_filename: str
    query: str
    top_k: int
    chunk_size: int
    overlap: int
    embedding_model: str
    chunk_count: int
    results: list[SearchResult]


class VectorSearchResponse(BaseModel):
    saved_filename: str
    query: str
    top_k: int
    vector_store: str
    collection: str
    embedding_model: str
    result_count: int
    results: list[SearchResult]


class IngestResponse(BaseModel):
    saved_filename: str
    vector_store: str
    collection: str
    chunk_size: int
    overlap: int
    chunk_count: int
    ingested_ids: list[str]


class VectorCollectionInfo(BaseModel):
    name: str
    count: int


class CollectionsResponse(BaseModel):
    vector_store: str
    storage_path: str
    collections: list[VectorCollectionInfo]


class JDAnalyzeRequest(BaseModel):
    jd_text: str | None = Field(default=None, max_length=20000)
    filename: str | None = Field(default=None, max_length=260)
    max_keywords: int = Field(default=20, ge=5, le=50)


class SkillMatch(BaseModel):
    name: str
    category: str
    matched_terms: list[str]
    count: int


class JDAnalyzeResponse(BaseModel):
    source_type: str
    filename: str | None
    extractor: str = "rule"
    text_length: int
    skill_count: int
    skills: list[SkillMatch]
    skills_by_category: dict[str, list[str]]
    responsibilities: list[str]
    requirements: list[str]
    keywords: list[str]
    summary: str
    created_at: str


class ResumeAnalyzeRequest(BaseModel):
    resume_text: str | None = Field(default=None, max_length=20000)
    filename: str | None = Field(default=None, max_length=260)
    max_keywords: int = Field(default=20, ge=5, le=50)


class ResumeProject(BaseModel):
    title: str
    description: str
    matched_skills: list[str]


class ResumeAnalyzeResponse(BaseModel):
    source_type: str
    filename: str | None
    extractor: str = "rule"
    text_length: int
    skill_count: int
    skills: list[SkillMatch]
    skills_by_category: dict[str, list[str]]
    projects: list[ResumeProject]
    experiences: list[str]
    keywords: list[str]
    summary: str
    created_at: str


class MatchRequest(BaseModel):
    jd_text: str | None = Field(default=None, max_length=20000)
    jd_filename: str | None = Field(default=None, max_length=260)
    resume_text: str | None = Field(default=None, max_length=20000)
    resume_filename: str | None = Field(default=None, max_length=260)
    max_keywords: int = Field(default=20, ge=5, le=50)


class CategoryMatch(BaseModel):
    category: str
    required_skills: list[str]
    matched_skills: list[str]
    missing_skills: list[str]
    coverage: float


class MatchResponse(BaseModel):
    overall_score: float
    level: str
    required_skill_count: int
    matched_skill_count: int
    missing_skill_count: int
    extra_skill_count: int
    matched_skills: list[str]
    missing_skills: list[str]
    extra_skills: list[str]
    category_matches: list[CategoryMatch]
    recommendation: str
    jd_analysis: JDAnalyzeResponse
    resume_analysis: ResumeAnalyzeResponse
    created_at: str


class GapPlanRequest(MatchRequest):
    weeks: int = Field(default=4, ge=1, le=12)


class SkillGapPlan(BaseModel):
    category: str
    priority: int
    missing_skills: list[str]
    reason: str


class WeeklyPlanItem(BaseModel):
    week: int
    focus: str
    target_skills: list[str]
    tasks: list[str]
    deliverables: list[str]


class GapPlanResponse(BaseModel):
    match_score: float
    match_level: str
    missing_skill_count: int
    plan_extractor: str = "rule"
    priority_gaps: list[SkillGapPlan]
    weekly_plan: list[WeeklyPlanItem]
    resume_actions: list[str]
    project_actions: list[str]
    match: MatchResponse
    created_at: str


class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, max_length=120)
    jd_text: str | None = Field(default=None, max_length=20000)
    jd_filename: str | None = Field(default=None, max_length=260)
    resume_text: str | None = Field(default=None, max_length=20000)
    resume_filename: str | None = Field(default=None, max_length=260)
    filename: str | None = Field(default=None, max_length=260)
    weeks: int = Field(default=4, ge=1, le=12)
    max_keywords: int = Field(default=20, ge=5, le=50)
    top_k: int = Field(default=DEFAULT_TOP_K, ge=1, le=10)


class AgentToolCall(BaseModel):
    name: str
    reason: str
    status: str
    summary: str


class AgentChatResponse(BaseModel):
    reply: str
    session_id: str
    framework: str
    workflow: list[str]
    tool_calls: list[AgentToolCall]
    match_score: float | None
    missing_skills: list[str]
    weekly_plan: list[WeeklyPlanItem]
    jd_analysis: JDAnalyzeResponse | None = None
    resume_analysis: ResumeAnalyzeResponse | None = None
    match: MatchResponse | None = None
    gap_plan: GapPlanResponse | None = None
    rag_chat: RagChatResponse | None = None
    created_at: str


class AgentWorkflowState(TypedDict, total=False):
    message: str
    session_id: str
    jd_text: str | None
    jd_filename: str | None
    resume_text: str | None
    resume_filename: str | None
    filename: str | None
    weeks: int
    max_keywords: int
    top_k: int
    tool_calls: list[dict[str, str]]
    jd_analysis: JDAnalyzeResponse
    resume_analysis: ResumeAnalyzeResponse
    match: MatchResponse
    gap_plan: GapPlanResponse
    rag_chat: RagChatResponse
    reply: str


class RagChatResponse(BaseModel):
    reply: str
    session_id: str
    model: str
    llm_provider: str
    retrieval_backend: str
    filename: str
    query: str
    rag_prompt: str
    sources: list[SearchResult]
    created_at: str


class EvalCheck(BaseModel):
    name: str
    passed: bool
    detail: str


class RagEvaluateResponse(BaseModel):
    passed: bool
    filename: str
    query: str
    source_count: int
    top_score: float
    prompt_length: int
    reply_length: int
    checks: list[EvalCheck]
    rag_chat: RagChatResponse


def record_request_metric(
    method: str,
    path: str,
    status_code: int,
    duration_seconds: float,
) -> None:
    global REQUEST_COUNT
    global TOTAL_REQUEST_DURATION_SECONDS
    global LAST_REQUEST_METHOD
    global LAST_REQUEST_PATH
    global LAST_RESPONSE_STATUS_CODE
    global LAST_REQUEST_DURATION_SECONDS

    REQUEST_COUNT += 1
    TOTAL_REQUEST_DURATION_SECONDS += duration_seconds
    LAST_REQUEST_METHOD = method
    LAST_REQUEST_PATH = path
    LAST_RESPONSE_STATUS_CODE = status_code
    LAST_REQUEST_DURATION_SECONDS = duration_seconds


def write_request_log(entry: RequestLogEntry) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with REQUEST_LOG_PATH.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(entry.model_dump(), ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_recent_request_logs(limit: int) -> list[RequestLogEntry]:
    if not REQUEST_LOG_PATH.is_file():
        return []

    lines = REQUEST_LOG_PATH.read_text(encoding="utf-8").splitlines()
    entries: list[RequestLogEntry] = []
    for line in lines[-limit:]:
        try:
            entries.append(RequestLogEntry(**json.loads(line)))
        except (json.JSONDecodeError, TypeError, ValueError):
            continue

    return entries


def protected_path_matches(path: str) -> bool:
    return any(
        path == prefix or path.startswith(f"{prefix}/")
        for prefix in PROTECTED_PATH_PREFIXES
    )


def api_key_auth_required(path: str) -> bool:
    return bool(APP_API_KEY) and protected_path_matches(path)


def api_key_is_valid(request_info: Request) -> bool:
    return request_info.headers.get("X-API-Key") == APP_API_KEY


def rate_limit_required(path: str) -> bool:
    return RATE_LIMIT_ENABLED and protected_path_matches(path)


def build_rate_limit_key(request_info: Request) -> str:
    api_key = request_info.headers.get("X-API-Key")
    if api_key:
        key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]
        return f"api-key:{key_hash}"

    client_host = request_info.client.host if request_info.client else "unknown"
    return f"ip:{client_host}"


def check_rate_limit(request_info: Request) -> tuple[bool, int, int]:
    now = time.time()
    key = build_rate_limit_key(request_info)
    window_start = now - RATE_LIMIT_WINDOW_SECONDS
    timestamps = [
        timestamp
        for timestamp in RATE_LIMIT_BUCKETS.get(key, [])
        if timestamp >= window_start
    ]

    if len(timestamps) >= RATE_LIMIT_REQUESTS:
        RATE_LIMIT_BUCKETS[key] = timestamps
        retry_after = max(1, int(RATE_LIMIT_WINDOW_SECONDS - (now - timestamps[0])))
        return False, 0, retry_after

    timestamps.append(now)
    RATE_LIMIT_BUCKETS[key] = timestamps
    remaining = max(0, RATE_LIMIT_REQUESTS - len(timestamps))
    return True, remaining, 0


def load_upload_manifest() -> dict[str, dict[str, str]]:
    if not UPLOAD_MANIFEST_PATH.is_file():
        return {}

    try:
        data = json.loads(UPLOAD_MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    if not isinstance(data, dict):
        return {}

    return {
        str(saved_name): metadata
        for saved_name, metadata in data.items()
        if isinstance(metadata, dict)
    }


def save_upload_manifest(manifest: dict[str, dict[str, str]]) -> None:
    UPLOAD_MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    UPLOAD_MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def update_upload_manifest(
    saved_filename: str,
    original_filename: str,
    content_type: str | None,
    size_bytes: int,
) -> None:
    manifest = load_upload_manifest()
    manifest[saved_filename] = {
        "original_filename": original_filename,
        "content_type": content_type or "",
        "size_bytes": str(size_bytes),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    save_upload_manifest(manifest)


def build_uploaded_file_info(path: Path) -> UploadedFileInfo:
    stat = path.stat()
    metadata = load_upload_manifest().get(path.name, {})
    original_filename = metadata.get("original_filename") or None
    return UploadedFileInfo(
        saved_filename=path.name,
        original_filename=original_filename,
        display_name=original_filename or path.name,
        extension=path.suffix.lower(),
        size_bytes=stat.st_size,
        modified_at=datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
    )


def get_upload_path(filename: str) -> Path:
    if not filename or Path(filename).name != filename:
        raise HTTPException(status_code=400, detail="invalid filename")

    path = UPLOAD_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="uploaded file not found")

    return path


def read_text_upload(path: Path) -> str:
    extension = path.suffix.lower()

    if extension not in TEXT_PREVIEW_EXTENSIONS:
        allowed = ", ".join(sorted(TEXT_PREVIEW_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"text reading only supports: {allowed}",
        )

    if extension == ".pdf":
        if PdfReader is None:
            raise HTTPException(
                status_code=500,
                detail="PDF text extraction requires pypdf. Run: python -m pip install -r requirements.txt",
            )

        reader = PdfReader(str(path))
        page_texts = []
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                page_texts.append(f"[page {page_number}]\n{text.strip()}")

        extracted = "\n\n".join(page_texts).strip()
        if not extracted:
            raise HTTPException(status_code=400, detail="PDF has no extractable text")
        return extracted

    raw = path.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gbk", errors="replace")


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[DocumentChunk]:
    if overlap >= chunk_size:
        raise HTTPException(status_code=400, detail="overlap must be smaller than chunk_size")

    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    chunks: list[DocumentChunk] = []
    start = 0

    while start < len(normalized):
        end = min(start + chunk_size, len(normalized))
        piece = normalized[start:end].strip()

        if piece:
            chunks.append(
                DocumentChunk(
                    index=len(chunks),
                    text=piece,
                    char_start=start,
                    char_end=end,
                    length=len(piece),
                )
            )

        if end == len(normalized):
            break

        start = end - overlap

    return chunks


def build_toy_embedding(text: str) -> list[float]:
    vector = [0.0] * TOY_EMBEDDING_DIMENSION

    for char in text.lower():
        if char.isspace():
            continue

        digest = hashlib.sha256(char.encode("utf-8")).hexdigest()
        bucket = int(digest[:8], 16) % TOY_EMBEDDING_DIMENSION
        vector[bucket] += 1.0

    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector

    return [round(value / norm, 6) for value in vector]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))

    if left_norm == 0 or right_norm == 0:
        return 0.0

    score = sum(left_value * right_value for left_value, right_value in zip(left, right))
    return round(score / (left_norm * right_norm), 6)


def unique_preserve_order(values: list[str]) -> list[str]:
    seen = set()
    unique_values = []
    for value in values:
        normalized = value.strip()
        lookup_key = normalized.lower()
        if not normalized or lookup_key in seen:
            continue
        seen.add(lookup_key)
        unique_values.append(normalized)
    return unique_values


def extract_search_keywords(query: str) -> list[str]:
    candidates = []
    normalized_query = query.lower()

    for hint in SEARCH_KEYWORD_HINTS:
        if count_term_mentions(normalized_query, hint) > 0:
            candidates.append(hint)

    for category in JD_SKILL_TAXONOMY.values():
        for skill_name, aliases in category.items():
            if count_term_mentions(normalized_query, skill_name) > 0:
                candidates.append(skill_name)
            for alias in aliases:
                if count_term_mentions(normalized_query, alias) > 0:
                    candidates.append(alias)

    english_tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9+#.\-]{1,}", query)
    english_stopwords = {
        "what",
        "which",
        "this",
        "that",
        "about",
        "with",
        "have",
        "does",
        "include",
    }
    candidates.extend(
        token
        for token in english_tokens
        if token.lower() not in english_stopwords
    )

    return unique_preserve_order(candidates)


def build_relevance_result(
    *,
    rank: int,
    chunk: DocumentChunk,
    query: str,
    embedding_score: float,
) -> SearchResult:
    query_keywords = extract_search_keywords(query)
    matched_keywords = [
        keyword
        for keyword in query_keywords
        if count_term_mentions(chunk.text, keyword) > 0
    ]
    keyword_overlap = len(matched_keywords)

    if keyword_overlap >= 2:
        relevance = "high"
        score = min(1.0, embedding_score * 0.75 + 0.25)
        score_note = "关键词命中充分，相关性较高。"
    elif keyword_overlap == 1:
        relevance = "medium"
        score = min(0.82, embedding_score * 0.7 + 0.16)
        score_note = f"命中关键词：{matched_keywords[0]}。"
    else:
        relevance = "low"
        score = min(0.35, embedding_score * 0.45)
        score_note = "关键词未命中；教学版 embedding 可能因为字符分布相似给出虚高分。"

    return SearchResult(
        rank=rank,
        chunk_index=chunk.index,
        score=round(score, 6),
        embedding_score=round(embedding_score, 6),
        keyword_overlap=keyword_overlap,
        matched_keywords=matched_keywords,
        relevance=relevance,
        score_note=score_note,
        text=chunk.text,
        char_start=chunk.char_start,
        char_end=chunk.char_end,
    )


def search_text_chunks(
    text: str,
    query: str,
    top_k: int,
    chunk_size: int,
    overlap: int,
) -> tuple[list[SearchResult], int]:
    chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)
    query_vector = build_toy_embedding(query)

    scored_chunks = [
        (
            cosine_similarity(query_vector, build_toy_embedding(chunk.text)),
            chunk,
        )
        for chunk in chunks
    ]
    enriched_results = [
        build_relevance_result(
            rank=0,
            chunk=chunk,
            query=query,
            embedding_score=embedding_score,
        )
        for embedding_score, chunk in scored_chunks
    ]
    enriched_results.sort(key=lambda item: item.score, reverse=True)

    results = enriched_results[:top_k]
    for index, result in enumerate(results):
        result.rank = index + 1

    return results, len(chunks)


def get_chroma_client():
    global CHROMA_CLIENT

    if chromadb is None:
        raise HTTPException(
            status_code=500,
            detail="chromadb is not installed. Run: python -m pip install -r requirements.txt",
        )

    if not CHROMA_COLLECTION_NAME:
        raise HTTPException(status_code=500, detail="CHROMA_COLLECTION_NAME cannot be blank")

    if CHROMA_CLIENT is None:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        CHROMA_CLIENT = chromadb.PersistentClient(path=str(CHROMA_DIR))

    return CHROMA_CLIENT


def get_chroma_collection():
    client = get_chroma_client()
    return client.get_or_create_collection(
        name=CHROMA_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def build_chunk_id(filename: str, chunk: DocumentChunk) -> str:
    raw_id = f"{filename}:{chunk.index}:{chunk.char_start}:{chunk.char_end}:{chunk.text}"
    digest = hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:16]
    return f"{Path(filename).stem[:24]}-{chunk.index}-{digest}"


def ingest_upload_to_chroma(filename: str, chunk_size: int, overlap: int) -> IngestResponse:
    path = get_upload_path(filename)
    text = read_text_upload(path)
    chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)

    if not chunks:
        raise HTTPException(status_code=400, detail="uploaded file has no text chunks to ingest")

    collection = get_chroma_collection()
    # Re-ingest replaces one file's old chunks to avoid stale retrieval results.
    collection.delete(where={"filename": path.name})

    ids = [build_chunk_id(path.name, chunk) for chunk in chunks]
    documents = [chunk.text for chunk in chunks]
    embeddings = [build_toy_embedding(chunk.text) for chunk in chunks]
    metadatas = [
        {
            "filename": path.name,
            "chunk_index": chunk.index,
            "char_start": chunk.char_start,
            "char_end": chunk.char_end,
            "length": chunk.length,
            "chunk_size": chunk_size,
            "overlap": overlap,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        for chunk in chunks
    ]

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )

    return IngestResponse(
        saved_filename=path.name,
        vector_store="chroma",
        collection=CHROMA_COLLECTION_NAME,
        chunk_size=chunk_size,
        overlap=overlap,
        chunk_count=len(chunks),
        ingested_ids=ids,
    )


def search_chroma_upload(filename: str, query: str, top_k: int) -> tuple[list[SearchResult], int]:
    collection = get_chroma_collection()
    raw_results = collection.query(
        query_embeddings=[build_toy_embedding(query)],
        n_results=max(top_k * 4, top_k),
        where={"filename": filename},
        include=["documents", "metadatas", "distances"],
    )

    ids = raw_results.get("ids", [[]])[0]
    documents = raw_results.get("documents", [[]])[0]
    metadatas = raw_results.get("metadatas", [[]])[0]
    distances = raw_results.get("distances", [[]])[0]
    results: list[SearchResult] = []

    for index, _item_id in enumerate(ids):
        metadata = metadatas[index] or {}
        distance = float(distances[index]) if index < len(distances) else 1.0
        embedding_score = round(max(0.0, 1.0 - distance), 6)
        chunk = DocumentChunk(
            index=int(metadata.get("chunk_index", index)),
            text=documents[index],
            char_start=int(metadata.get("char_start", 0)),
            char_end=int(metadata.get("char_end", 0)),
            length=int(metadata.get("length", len(documents[index]))),
        )
        results.append(
            build_relevance_result(
                rank=0,
                chunk=chunk,
                query=query,
                embedding_score=embedding_score,
            )
        )

    results.sort(key=lambda item: item.score, reverse=True)
    results = results[:top_k]
    for index, result in enumerate(results):
        result.rank = index + 1

    return results, collection.count()


def build_vector_search_response(filename: str, query: str, top_k: int) -> VectorSearchResponse:
    path = get_upload_path(filename)
    normalized_query = query.strip()

    if not normalized_query:
        raise HTTPException(status_code=400, detail="query cannot be blank")

    results, _collection_count = search_chroma_upload(
        filename=path.name,
        query=normalized_query,
        top_k=top_k,
    )

    return VectorSearchResponse(
        saved_filename=path.name,
        query=normalized_query,
        top_k=top_k,
        vector_store="chroma",
        collection=CHROMA_COLLECTION_NAME,
        embedding_model=TOY_EMBEDDING_MODEL,
        result_count=len(results),
        results=results,
    )


def contains_chinese(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in text)


def count_term_mentions(text: str, term: str) -> int:
    if contains_chinese(term):
        return text.count(term)

    pattern = r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])"
    return len(re.findall(pattern, text.lower()))


def normalize_jd_line(line: str) -> str:
    return line.strip().strip("-*•·0123456789.、)） \t")


def extract_jd_lines(text: str, markers: tuple[str, ...], limit: int = 8) -> list[str]:
    lines = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = normalize_jd_line(raw_line)
        if len(line) < 6:
            continue
        if any(marker in line.lower() for marker in markers):
            lines.append(line)

    deduped = list(dict.fromkeys(lines))
    return deduped[:limit]


def read_jd_source(payload: JDAnalyzeRequest) -> tuple[str, str, str | None]:
    if payload.jd_text and payload.jd_text.strip():
        return payload.jd_text.strip(), "inline_text", None

    if payload.filename and payload.filename.strip():
        path = get_upload_path(payload.filename.strip())
        return read_text_upload(path).strip(), "uploaded_file", path.name

    raise HTTPException(status_code=400, detail="provide either jd_text or filename")


def analyze_skills_from_text(text: str) -> list[SkillMatch]:
    matches: list[SkillMatch] = []

    for category, skills in JD_SKILL_TAXONOMY.items():
        for skill_name, aliases in skills.items():
            matched_terms = []
            mention_count = 0

            for alias in aliases:
                count = count_term_mentions(text, alias)
                if count > 0:
                    matched_terms.append(alias)
                    mention_count += count

            if matched_terms:
                matches.append(
                    SkillMatch(
                        name=skill_name,
                        category=category,
                        matched_terms=matched_terms,
                        count=mention_count,
                    )
                )

    matches.sort(key=lambda item: (item.count, item.name), reverse=True)
    return matches


def group_skills_by_category(skills: list[SkillMatch]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for skill in skills:
        grouped.setdefault(skill.category, []).append(skill.name)
    return grouped


def build_jd_keywords(skills: list[SkillMatch], max_keywords: int) -> list[str]:
    keywords = []
    for skill in skills:
        keywords.append(skill.name)
        keywords.extend(skill.matched_terms)

    return list(dict.fromkeys(keywords))[:max_keywords]


def build_jd_summary(skills_by_category: dict[str, list[str]]) -> str:
    if not skills_by_category:
        return "这份 JD 暂未命中内置的大模型应用技能词典，建议补充更完整的岗位职责和任职要求。"

    category_names = {
        "backend_engineering": "后端工程",
        "rag_knowledge_base": "RAG/知识库",
        "agent_workflow": "Agent/工作流",
        "prompt_model_api": "Prompt/模型 API",
        "evaluation_observability": "评测/可观测性",
        "business_landing": "业务落地",
    }
    ranked_categories = sorted(
        skills_by_category.items(),
        key=lambda item: len(item[1]),
        reverse=True,
    )
    top_categories = [
        f"{category_names.get(category, category)}({len(skill_names)}项)"
        for category, skill_names in ranked_categories[:3]
    ]

    return "这份 JD 重点集中在：" + "、".join(top_categories) + "。"


def llm_analysis_enabled() -> bool:
    return (
        LLM_PROVIDER in {"openai-compatible", "qwen"}
        and bool(LLM_API_BASE_URL)
        and bool(LLM_API_KEY)
    )


def skill_catalog_for_prompt() -> dict[str, list[str]]:
    return {
        category: list(skills.keys())
        for category, skills in JD_SKILL_TAXONOMY.items()
    }


def parse_llm_json_object(reply: str) -> dict:
    text = reply.strip()
    fenced_match = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL)
    if fenced_match:
        text = fenced_match.group(1).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        data = json.loads(text[start : end + 1])

    if not isinstance(data, dict):
        raise ValueError("LLM JSON response must be an object")

    return data


def call_llm_json(prompt: str, system_prompt: str) -> dict | None:
    if not llm_analysis_enabled():
        return None

    try:
        reply, _model = call_openai_compatible_messages(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
        )
        return parse_llm_json_object(reply)
    except (HTTPException, ValueError, json.JSONDecodeError):
        return None


def normalize_skill_category(category: str | None) -> str | None:
    if not category:
        return None

    normalized = category.strip().lower().replace("-", "_").replace(" ", "_")
    if normalized in JD_SKILL_TAXONOMY:
        return normalized

    aliases = {
        "backend_engineering": ("后端", "后端工程", "工程化", "fastapi", "api"),
        "rag_knowledge_base": ("rag", "知识库", "向量库", "检索", "embedding"),
        "agent_workflow": ("agent", "智能体", "工作流", "langgraph", "tool"),
        "prompt_model_api": ("prompt", "模型", "llm", "api调用", "大模型"),
        "evaluation_observability": ("评测", "观测", "监控", "日志", "metrics"),
        "business_landing": ("业务", "落地", "场景", "产品", "应用"),
    }
    for category_key, names in aliases.items():
        if any(name in category.lower() for name in names):
            return category_key

    return None


def canonicalize_skill_name(raw_name: str, raw_category: str | None = None) -> tuple[str, str]:
    cleaned = re.sub(r"\s+", " ", raw_name.strip()).strip(" ,，。；;")
    if not cleaned:
        return "", normalize_skill_category(raw_category) or "llm_extracted"

    lowered = cleaned.lower()
    for category, skills in JD_SKILL_TAXONOMY.items():
        for skill_name, aliases in skills.items():
            if lowered == skill_name.lower() or lowered in {alias.lower() for alias in aliases}:
                return skill_name, category

    for category, skills in JD_SKILL_TAXONOMY.items():
        for skill_name, aliases in skills.items():
            if skill_name.lower() in lowered:
                return skill_name, category
            for alias in aliases:
                if not contains_chinese(alias) and len(alias) >= 3 and alias.lower() in lowered:
                    return skill_name, category

    return cleaned[:80], normalize_skill_category(raw_category) or "llm_extracted"


def build_skill_matches_from_llm(raw_skills: object, source_text: str) -> list[SkillMatch]:
    if not isinstance(raw_skills, list):
        return []

    matches_by_name: dict[str, SkillMatch] = {}
    for raw_item in raw_skills:
        if isinstance(raw_item, str):
            raw_name = raw_item
            raw_category = None
            evidence = raw_item
        elif isinstance(raw_item, dict):
            raw_name = str(raw_item.get("name") or raw_item.get("skill") or "").strip()
            raw_category = str(raw_item.get("category") or "").strip()
            evidence = str(raw_item.get("evidence") or raw_item.get("matched_term") or raw_name).strip()
        else:
            continue

        name, category = canonicalize_skill_name(raw_name, raw_category)
        if not name:
            continue

        matched_terms = [term for term in [evidence, raw_name] if term]
        matched_terms = list(dict.fromkeys(matched_terms))[:5]
        count = max(
            1,
            count_term_mentions(source_text, name),
            max((count_term_mentions(source_text, term) for term in matched_terms), default=0),
        )
        existing = matches_by_name.get(name)
        if existing:
            existing.matched_terms = list(dict.fromkeys([*existing.matched_terms, *matched_terms]))[:5]
            existing.count += count
            continue

        matches_by_name[name] = SkillMatch(
            name=name,
            category=category,
            matched_terms=matched_terms,
            count=count,
        )

    matches = list(matches_by_name.values())
    matches.sort(key=lambda item: (item.count, item.name), reverse=True)
    return matches


def coerce_text_list(value: object, limit: int = 8, max_length: int = 220) -> list[str]:
    if not isinstance(value, list):
        return []

    items = []
    for item in value:
        text = str(item).strip()
        if not text:
            continue
        items.append(text[:max_length])
        if len(items) >= limit:
            break

    return list(dict.fromkeys(items))


def llm_jd_prompt(text: str) -> str:
    return (
        "请把下面的岗位 JD 抽取成严格 JSON，不要输出 Markdown。\n"
        "JSON 字段：\n"
        "{\n"
        '  "skills": [{"name": "技能名", "category": "分类key", "evidence": "来自JD的原文证据"}],\n'
        '  "responsibilities": ["岗位职责"],\n'
        '  "requirements": ["任职要求"],\n'
        '  "keywords": ["关键词"],\n'
        '  "summary": "一句话总结岗位重点"\n'
        "}\n\n"
        "分类 key 只能优先使用这些：\n"
        f"{json.dumps(skill_catalog_for_prompt(), ensure_ascii=False)}\n\n"
        "如果技能不在清单里，也可以保留真实技能名，但 category 仍尽量归到最接近的分类 key。\n\n"
        f"JD 原文：\n{text[:12000]}"
    )


def build_jd_analyze_response_from_llm_data(
    data: dict,
    text: str,
    source_type: str,
    filename: str | None,
    max_keywords: int,
    extractor: str,
) -> JDAnalyzeResponse | None:
    skills = build_skill_matches_from_llm(data.get("skills"), text)
    if not skills:
        return None

    skills_by_category = group_skills_by_category(skills)
    responsibilities = coerce_text_list(data.get("responsibilities")) or extract_jd_lines(
        text,
        markers=("负责", "职责", "工作内容", "开发", "设计", "建设", "落地", "优化"),
    )
    requirements = coerce_text_list(data.get("requirements")) or extract_jd_lines(
        text,
        markers=("要求", "熟悉", "掌握", "具备", "经验", "优先", "能力"),
    )
    keywords = coerce_text_list(data.get("keywords"), limit=max_keywords, max_length=60)
    keywords = keywords or build_jd_keywords(skills, max_keywords)
    summary = str(data.get("summary") or "").strip() or build_jd_summary(skills_by_category)

    return JDAnalyzeResponse(
        source_type=source_type,
        filename=filename,
        extractor=extractor,
        text_length=len(text),
        skill_count=len(skills),
        skills=skills,
        skills_by_category=skills_by_category,
        responsibilities=responsibilities,
        requirements=requirements,
        keywords=keywords[:max_keywords],
        summary=summary[:300],
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def build_llm_jd_analyze_response(
    text: str,
    source_type: str,
    filename: str | None,
    max_keywords: int,
) -> JDAnalyzeResponse | None:
    data = call_llm_json(
        prompt=llm_jd_prompt(text),
        system_prompt="你是一个招聘 JD 结构化抽取助手，只返回合法 JSON。",
    )
    if not data:
        return None

    return build_jd_analyze_response_from_llm_data(
        data=data,
        text=text,
        source_type=source_type,
        filename=filename,
        max_keywords=max_keywords,
        extractor="llm",
    )


def build_rule_jd_analyze_response(
    text: str,
    source_type: str,
    filename: str | None,
    max_keywords: int,
    extractor: str,
) -> JDAnalyzeResponse:
    skills = analyze_skills_from_text(text)
    skills_by_category = group_skills_by_category(skills)
    responsibilities = extract_jd_lines(
        text,
        markers=("负责", "职责", "工作内容", "开发", "设计", "建设", "落地", "优化"),
    )
    requirements = extract_jd_lines(
        text,
        markers=("要求", "熟悉", "掌握", "具备", "经验", "优先", "能力"),
    )
    keywords = build_jd_keywords(skills, max_keywords)
    summary = build_jd_summary(skills_by_category)

    return JDAnalyzeResponse(
        source_type=source_type,
        filename=filename,
        extractor=extractor,
        text_length=len(text),
        skill_count=len(skills),
        skills=skills,
        skills_by_category=skills_by_category,
        responsibilities=responsibilities,
        requirements=requirements,
        keywords=keywords[:max_keywords],
        summary=summary[:300],
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def build_jd_analyze_response_from_source(
    text: str,
    source_type: str,
    filename: str | None,
    max_keywords: int,
) -> JDAnalyzeResponse:
    llm_response = build_llm_jd_analyze_response(
        text=text,
        source_type=source_type,
        filename=filename,
        max_keywords=max_keywords,
    )
    if llm_response:
        return llm_response

    return build_rule_jd_analyze_response(
        text=text,
        source_type=source_type,
        filename=filename,
        max_keywords=max_keywords,
        extractor="rule_fallback" if llm_analysis_enabled() else "rule",
    )


def build_jd_analyze_response(payload: JDAnalyzeRequest) -> JDAnalyzeResponse:
    text, source_type, filename = read_jd_source(payload)
    if not text:
        raise HTTPException(status_code=400, detail="JD text cannot be blank")

    return build_jd_analyze_response_from_source(
        text=text,
        source_type=source_type,
        filename=filename,
        max_keywords=payload.max_keywords,
    )


def read_resume_source(payload: ResumeAnalyzeRequest) -> tuple[str, str, str | None]:
    if payload.resume_text and payload.resume_text.strip():
        return payload.resume_text.strip(), "inline_text", None

    if payload.filename and payload.filename.strip():
        path = get_upload_path(payload.filename.strip())
        return read_text_upload(path).strip(), "uploaded_file", path.name

    raise HTTPException(status_code=400, detail="provide either resume_text or filename")


def extract_resume_experiences(text: str, limit: int = 8) -> list[str]:
    markers = (
        "负责",
        "实现",
        "开发",
        "设计",
        "优化",
        "部署",
        "搭建",
        "评测",
        "built",
        "implemented",
        "developed",
        "designed",
        "deployed",
        "optimized",
    )
    return extract_jd_lines(text, markers=markers, limit=limit)


def build_project_title(line: str, index: int) -> str:
    separators = ("：", ":", "-", "—")
    for separator in separators:
        if separator in line:
            title = line.split(separator, 1)[0].strip()
            if 3 <= len(title) <= 80:
                return title

    return f"Project {index + 1}"


def extract_resume_projects(text: str, limit: int = 8) -> list[ResumeProject]:
    project_markers = (
        "项目",
        "project",
        "系统",
        "平台",
        "助手",
        "agent",
        "rag",
        "knowledge base",
        "知识库",
        "简历匹配",
    )
    projects: list[ResumeProject] = []

    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = normalize_jd_line(raw_line)
        if len(line) < 8:
            continue
        lowered = line.lower()
        if not any(marker in lowered for marker in project_markers):
            continue

        matched_skills = [
            skill.name
            for skill in analyze_skills_from_text(line)[:8]
        ]
        projects.append(
            ResumeProject(
                title=build_project_title(line, len(projects)),
                description=line,
                matched_skills=matched_skills,
            )
        )
        if len(projects) >= limit:
            break

    return projects


def build_resume_summary(
    skills_by_category: dict[str, list[str]],
    projects: list[ResumeProject],
) -> str:
    if not skills_by_category and not projects:
        return "这份简历暂未命中内置的大模型应用技能词典，建议补充项目经历、技术栈和量化结果。"

    category_names = {
        "backend_engineering": "后端工程",
        "rag_knowledge_base": "RAG/知识库",
        "agent_workflow": "Agent/工作流",
        "prompt_model_api": "Prompt/模型 API",
        "evaluation_observability": "评测/可观测性",
        "business_landing": "业务落地",
    }
    ranked_categories = sorted(
        skills_by_category.items(),
        key=lambda item: len(item[1]),
        reverse=True,
    )
    top_categories = [
        f"{category_names.get(category, category)}({len(skill_names)}项)"
        for category, skill_names in ranked_categories[:3]
    ]
    project_text = f"识别到 {len(projects)} 条项目线索"

    if not top_categories:
        return project_text + "，但技能关键词较少，建议补充技术栈。"

    return "这份简历重点体现了：" + "、".join(top_categories) + f"；{project_text}。"


def llm_resume_prompt(text: str) -> str:
    return (
        "请把下面的简历抽取成严格 JSON，不要输出 Markdown。\n"
        "JSON 字段：\n"
        "{\n"
        '  "skills": [{"name": "技能名", "category": "分类key", "evidence": "来自简历的原文证据"}],\n'
        '  "projects": [{"title": "项目名", "description": "项目描述", "matched_skills": ["技能名"]}],\n'
        '  "experiences": ["关键经历"],\n'
        '  "keywords": ["关键词"],\n'
        '  "summary": "一句话总结简历优势"\n'
        "}\n\n"
        "分类 key 只能优先使用这些：\n"
        f"{json.dumps(skill_catalog_for_prompt(), ensure_ascii=False)}\n\n"
        "要求：只抽取简历里能找到证据的内容，不要编造项目、技能、年限或成果。\n\n"
        f"简历原文：\n{text[:12000]}"
    )


def build_resume_projects_from_llm(raw_projects: object, source_text: str) -> list[ResumeProject]:
    if not isinstance(raw_projects, list):
        return []

    projects: list[ResumeProject] = []
    for index, raw_project in enumerate(raw_projects):
        if isinstance(raw_project, str):
            title = build_project_title(raw_project, index)
            description = raw_project
            raw_matched_skills: object = []
        elif isinstance(raw_project, dict):
            title = str(raw_project.get("title") or "").strip() or f"Project {index + 1}"
            description = str(raw_project.get("description") or raw_project.get("summary") or "").strip()
            raw_matched_skills = raw_project.get("matched_skills") or raw_project.get("skills") or []
        else:
            continue

        if not description:
            continue

        matched_skills = []
        if isinstance(raw_matched_skills, list):
            for raw_skill in raw_matched_skills:
                skill_name, _category = canonicalize_skill_name(str(raw_skill), None)
                if skill_name:
                    matched_skills.append(skill_name)

        if not matched_skills:
            matched_skills = [skill.name for skill in analyze_skills_from_text(description)[:8]]

        projects.append(
            ResumeProject(
                title=title[:80],
                description=description[:260],
                matched_skills=list(dict.fromkeys(matched_skills))[:8],
            )
        )
        if len(projects) >= 8:
            break

    return projects


def build_resume_analyze_response_from_llm_data(
    data: dict,
    text: str,
    source_type: str,
    filename: str | None,
    max_keywords: int,
    extractor: str,
) -> ResumeAnalyzeResponse | None:
    skills = build_skill_matches_from_llm(data.get("skills"), text)
    if not skills:
        return None

    skills_by_category = group_skills_by_category(skills)
    projects = build_resume_projects_from_llm(data.get("projects"), text) or extract_resume_projects(text)
    experiences = coerce_text_list(data.get("experiences")) or extract_resume_experiences(text)
    keywords = coerce_text_list(data.get("keywords"), limit=max_keywords, max_length=60)
    keywords = keywords or build_jd_keywords(skills, max_keywords)
    summary = str(data.get("summary") or "").strip() or build_resume_summary(skills_by_category, projects)

    return ResumeAnalyzeResponse(
        source_type=source_type,
        filename=filename,
        extractor=extractor,
        text_length=len(text),
        skill_count=len(skills),
        skills=skills,
        skills_by_category=skills_by_category,
        projects=projects,
        experiences=experiences,
        keywords=keywords[:max_keywords],
        summary=summary[:300],
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def build_llm_resume_analyze_response(
    text: str,
    source_type: str,
    filename: str | None,
    max_keywords: int,
) -> ResumeAnalyzeResponse | None:
    data = call_llm_json(
        prompt=llm_resume_prompt(text),
        system_prompt="你是一个简历结构化抽取助手，只返回合法 JSON。",
    )
    if not data:
        return None

    return build_resume_analyze_response_from_llm_data(
        data=data,
        text=text,
        source_type=source_type,
        filename=filename,
        max_keywords=max_keywords,
        extractor="llm",
    )


def build_rule_resume_analyze_response(
    text: str,
    source_type: str,
    filename: str | None,
    max_keywords: int,
    extractor: str,
) -> ResumeAnalyzeResponse:
    skills = analyze_skills_from_text(text)
    skills_by_category = group_skills_by_category(skills)
    projects = extract_resume_projects(text)
    experiences = extract_resume_experiences(text)

    return ResumeAnalyzeResponse(
        source_type=source_type,
        filename=filename,
        extractor=extractor,
        text_length=len(text),
        skill_count=len(skills),
        skills=skills,
        skills_by_category=skills_by_category,
        projects=projects,
        experiences=experiences,
        keywords=build_jd_keywords(skills, max_keywords),
        summary=build_resume_summary(skills_by_category, projects),
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def build_resume_analyze_response_from_source(
    text: str,
    source_type: str,
    filename: str | None,
    max_keywords: int,
) -> ResumeAnalyzeResponse:
    llm_response = build_llm_resume_analyze_response(
        text=text,
        source_type=source_type,
        filename=filename,
        max_keywords=max_keywords,
    )
    if llm_response:
        return llm_response

    return build_rule_resume_analyze_response(
        text=text,
        source_type=source_type,
        filename=filename,
        max_keywords=max_keywords,
        extractor="rule_fallback" if llm_analysis_enabled() else "rule",
    )


def build_resume_analyze_response(payload: ResumeAnalyzeRequest) -> ResumeAnalyzeResponse:
    text, source_type, filename = read_resume_source(payload)
    if not text:
        raise HTTPException(status_code=400, detail="resume text cannot be blank")

    return build_resume_analyze_response_from_source(
        text=text,
        source_type=source_type,
        filename=filename,
        max_keywords=payload.max_keywords,
    )


def llm_combined_jd_resume_prompt(jd_text: str, resume_text: str) -> str:
    schema = {
        "jd": {
            "skills": [{"name": "技能名", "category": "分类key", "evidence": "来自JD的原文证据"}],
            "responsibilities": ["岗位职责"],
            "requirements": ["任职要求"],
            "keywords": ["关键词"],
            "summary": "一句话总结岗位重点",
        },
        "resume": {
            "skills": [{"name": "技能名", "category": "分类key", "evidence": "来自简历的原文证据"}],
            "projects": [{"title": "项目名", "description": "项目描述", "matched_skills": ["技能名"]}],
            "experiences": ["关键经历"],
            "keywords": ["关键词"],
            "summary": "一句话总结简历优势",
        },
    }
    return (
        "请同时分析岗位 JD 和候选人简历，抽取成严格 JSON，不要输出 Markdown。\n"
        "必须只返回一个 JSON object，结构如下：\n"
        f"{json.dumps(schema, ensure_ascii=False, indent=2)}\n\n"
        "分类 key 只能优先使用这些：\n"
        f"{json.dumps(skill_catalog_for_prompt(), ensure_ascii=False)}\n\n"
        "要求：\n"
        "1. JD 只抽取岗位要求，不要混入简历内容。\n"
        "2. 简历只抽取候选人真实经历，不要编造没有证据的技能、年限或成果。\n"
        "3. 技能 category 尽量归到给定分类 key。\n\n"
        f"岗位 JD：\n{jd_text[:9000]}\n\n"
        f"候选人简历：\n{resume_text[:9000]}"
    )


def build_llm_combined_analyze_responses(
    jd_text: str,
    jd_source_type: str,
    jd_filename: str | None,
    resume_text: str,
    resume_source_type: str,
    resume_filename: str | None,
    max_keywords: int,
) -> tuple[JDAnalyzeResponse, ResumeAnalyzeResponse] | None:
    data = call_llm_json(
        prompt=llm_combined_jd_resume_prompt(jd_text, resume_text),
        system_prompt="你是一个 JD 和简历联合结构化抽取助手，只返回合法 JSON。",
    )
    if not data:
        return None

    jd_data = data.get("jd")
    resume_data = data.get("resume")
    if not isinstance(jd_data, dict) or not isinstance(resume_data, dict):
        return None

    jd_analysis = build_jd_analyze_response_from_llm_data(
        data=jd_data,
        text=jd_text,
        source_type=jd_source_type,
        filename=jd_filename,
        max_keywords=max_keywords,
        extractor="llm_combined",
    )
    resume_analysis = build_resume_analyze_response_from_llm_data(
        data=resume_data,
        text=resume_text,
        source_type=resume_source_type,
        filename=resume_filename,
        max_keywords=max_keywords,
        extractor="llm_combined",
    )
    if not jd_analysis or not resume_analysis:
        return None

    return jd_analysis, resume_analysis


def build_combined_or_separate_analyses(
    jd_text: str,
    jd_source_type: str,
    jd_filename: str | None,
    resume_text: str,
    resume_source_type: str,
    resume_filename: str | None,
    max_keywords: int,
) -> tuple[JDAnalyzeResponse, ResumeAnalyzeResponse]:
    combined = build_llm_combined_analyze_responses(
        jd_text=jd_text,
        jd_source_type=jd_source_type,
        jd_filename=jd_filename,
        resume_text=resume_text,
        resume_source_type=resume_source_type,
        resume_filename=resume_filename,
        max_keywords=max_keywords,
    )
    if combined:
        return combined

    return (
        build_jd_analyze_response_from_source(
            text=jd_text,
            source_type=jd_source_type,
            filename=jd_filename,
            max_keywords=max_keywords,
        ),
        build_resume_analyze_response_from_source(
            text=resume_text,
            source_type=resume_source_type,
            filename=resume_filename,
            max_keywords=max_keywords,
        ),
    )


def unique_skill_names(skills: list[SkillMatch]) -> set[str]:
    return {skill.name for skill in skills}


def sorted_skill_list(skills: set[str]) -> list[str]:
    return sorted(skills, key=lambda value: value.lower())


def build_category_matches(
    jd_analysis: JDAnalyzeResponse,
    resume_analysis: ResumeAnalyzeResponse,
) -> list[CategoryMatch]:
    matches: list[CategoryMatch] = []

    for category, required_skill_names in jd_analysis.skills_by_category.items():
        required = set(required_skill_names)
        resume_skills = set(resume_analysis.skills_by_category.get(category, []))
        matched = required & resume_skills
        missing = required - resume_skills
        coverage = round(len(matched) / len(required) * 100, 2) if required else 0.0
        matches.append(
            CategoryMatch(
                category=category,
                required_skills=sorted_skill_list(required),
                matched_skills=sorted_skill_list(matched),
                missing_skills=sorted_skill_list(missing),
                coverage=coverage,
            )
        )

    matches.sort(key=lambda item: item.coverage)
    return matches


def build_match_level(score: float) -> str:
    if score >= 80:
        return "strong_match"
    if score >= 50:
        return "partial_match"
    if score >= 25:
        return "weak_match"
    return "large_gap"


def build_match_recommendation(score: float, missing_skills: list[str]) -> str:
    if score >= 80:
        return "匹配度较高，可以优先补充项目量化结果、评测指标和部署说明。"

    if not missing_skills:
        return "暂未发现明确技能缺口，建议补充项目背景、技术选型和业务结果。"

    top_missing = "、".join(missing_skills[:5])
    if score >= 50:
        return f"已有一定基础，建议优先补齐这些技能：{top_missing}。"

    return f"当前差距较明显，建议先围绕这些技能做项目练习：{top_missing}。"


def build_match_response_from_analyses(
    jd_analysis: JDAnalyzeResponse,
    resume_analysis: ResumeAnalyzeResponse,
) -> MatchResponse:
    required_skills = unique_skill_names(jd_analysis.skills)
    resume_skills = unique_skill_names(resume_analysis.skills)
    matched_skills = required_skills & resume_skills
    missing_skills = required_skills - resume_skills
    extra_skills = resume_skills - required_skills
    overall_score = (
        round(len(matched_skills) / len(required_skills) * 100, 2)
        if required_skills
        else 0.0
    )
    missing_skill_names = sorted_skill_list(missing_skills)

    return MatchResponse(
        overall_score=overall_score,
        level=build_match_level(overall_score),
        required_skill_count=len(required_skills),
        matched_skill_count=len(matched_skills),
        missing_skill_count=len(missing_skills),
        extra_skill_count=len(extra_skills),
        matched_skills=sorted_skill_list(matched_skills),
        missing_skills=missing_skill_names,
        extra_skills=sorted_skill_list(extra_skills),
        category_matches=build_category_matches(jd_analysis, resume_analysis),
        recommendation=build_match_recommendation(overall_score, missing_skill_names),
        jd_analysis=jd_analysis,
        resume_analysis=resume_analysis,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def build_match_response(payload: MatchRequest) -> MatchResponse:
    jd_text, jd_source_type, jd_filename = read_jd_source(
        JDAnalyzeRequest(
            jd_text=payload.jd_text,
            filename=payload.jd_filename,
            max_keywords=payload.max_keywords,
        )
    )
    resume_text, resume_source_type, resume_filename = read_resume_source(
        ResumeAnalyzeRequest(
            resume_text=payload.resume_text,
            filename=payload.resume_filename,
            max_keywords=payload.max_keywords,
        )
    )
    if not jd_text:
        raise HTTPException(status_code=400, detail="JD text cannot be blank")
    if not resume_text:
        raise HTTPException(status_code=400, detail="resume text cannot be blank")

    jd_analysis, resume_analysis = build_combined_or_separate_analyses(
        jd_text=jd_text,
        jd_source_type=jd_source_type,
        jd_filename=jd_filename,
        resume_text=resume_text,
        resume_source_type=resume_source_type,
        resume_filename=resume_filename,
        max_keywords=payload.max_keywords,
    )

    return build_match_response_from_analyses(jd_analysis, resume_analysis)


def category_display_name(category: str) -> str:
    names = {
        "backend_engineering": "后端工程",
        "rag_knowledge_base": "RAG/知识库",
        "agent_workflow": "Agent/工作流",
        "prompt_model_api": "Prompt/模型 API",
        "evaluation_observability": "评测/可观测性",
        "business_landing": "业务落地",
        "llm_extracted": "大模型抽取技能",
    }
    return names.get(category, category)


def category_priority(category: str) -> int:
    order = {
        "rag_knowledge_base": 1,
        "agent_workflow": 2,
        "evaluation_observability": 3,
        "prompt_model_api": 4,
        "backend_engineering": 5,
        "business_landing": 6,
    }
    return order.get(category, 99)


def build_gap_reason(category: str, missing_skills: list[str]) -> str:
    display_name = category_display_name(category)
    skill_text = "、".join(missing_skills[:5])
    return f"{display_name} 缺口会影响岗位匹配度，建议优先补齐：{skill_text}。"


def build_priority_gaps(match_response: MatchResponse) -> list[SkillGapPlan]:
    gaps = []
    for item in match_response.category_matches:
        if not item.missing_skills:
            continue
        priority = category_priority(item.category)
        gaps.append(
            SkillGapPlan(
                category=item.category,
                priority=priority,
                missing_skills=item.missing_skills,
                reason=build_gap_reason(item.category, item.missing_skills),
            )
        )

    gaps.sort(key=lambda item: (item.priority, item.category))
    return gaps


def task_templates_for_category(category: str, skills: list[str]) -> tuple[list[str], list[str]]:
    skill_text = "、".join(skills[:5]) if skills else "当前缺失技能"
    templates = {
        "rag_knowledge_base": (
            [
                f"补齐 {skill_text} 的基本概念，理解文档切分、embedding、向量库检索和重排。",
                "在当前 FastAPI 服务中完善上传、入库、检索、RAG 回答的 README 说明。",
                "准备 5 条测试问题，记录检索命中的 chunk 和回答质量。",
            ],
            [
                "一份 RAG 流程说明文档",
                "一组可复现实验问题和检索结果",
                "README 中新增 RAG 架构说明",
            ],
        ),
        "agent_workflow": (
            [
                f"学习 {skill_text}，理解工具调用、状态流转和多步骤任务拆解。",
                "把 JD 分析、简历分析、匹配度计算设计成 Agent 可调用工具。",
                "画出 Agent 从用户问题到工具调用再到最终回答的流程。",
            ],
            [
                "Agent 工具清单",
                "一张 Agent 工作流图",
                "一个 /agent/chat 接口设计草稿",
            ],
        ),
        "evaluation_observability": (
            [
                f"学习 {skill_text}，理解 RAG/Agent 评测、trace、延迟和命中率。",
                "给当前项目准备最小评测集，覆盖 JD 分析、简历分析和 RAG 问答。",
                "在 README 里记录一次评测结果和失败案例。",
            ],
            [
                "最小评测集",
                "评测结果表",
                "失败案例和改进记录",
            ],
        ),
        "prompt_model_api": (
            [
                f"学习 {skill_text}，理解 prompt 模板、模型 API、流式输出和成本控制。",
                "把规则版分析接口的输出格式整理成可替换 LLM 的 prompt 模板。",
                "准备 openai-compatible provider 的配置说明。",
            ],
            [
                "Prompt 模板草稿",
                "模型 provider 配置说明",
                "一次模型调用链路说明",
            ],
        ),
        "backend_engineering": (
            [
                f"补齐 {skill_text}，重点理解 API 设计、Docker、本地存储、鉴权和限流。",
                "完善 smoke test，保证核心接口一键验证。",
                "检查 README 的本地运行、Docker 运行和接口示例是否完整。",
            ],
            [
                "完整 smoke test 输出",
                "Docker/本地运行说明",
                "接口清单和错误处理说明",
            ],
        ),
        "business_landing": (
            [
                f"围绕 {skill_text} 梳理业务场景，说明这个项目解决什么问题。",
                "准备一段面试讲法：岗位要求、简历差距、学习计划如何自动生成。",
                "把功能整理成可演示流程。",
            ],
            [
                "业务场景说明",
                "演示脚本",
                "简历项目描述草稿",
            ],
        ),
    }
    return templates.get(
        category,
        (
            [f"学习并补齐 {skill_text}。", "把学习结果沉淀到当前项目。"],
            ["学习笔记", "项目改进记录"],
        ),
    )


def extended_week_templates() -> list[tuple[str, list[str], list[str], list[str]]]:
    return [
        (
            "真实 LLM 接入",
            ["Model API", "Prompt Template", "OpenAI-compatible API"],
            [
                "把当前 stub provider 替换为可配置的 openai-compatible provider。",
                "为 JD 分析、简历分析和匹配报告分别设计结构化 prompt。",
                "记录一次真实模型调用的请求参数、返回结构、失败处理和成本风险。",
            ],
            [
                "LLM provider 配置说明",
                "结构化 prompt 模板",
                "一次真实模型调用截图或日志",
            ],
        ),
        (
            "JD/简历解析增强",
            ["JD Resume Matching", "Prompt Engineering", "Pydantic"],
            [
                "把 JD、简历解析结果统一成 Pydantic schema，明确技能、项目、经验和证据字段。",
                "增加抽取证据字段，说明每个技能来自 JD 或简历的哪一句话。",
                "准备 3 份不同岗位 JD 和 3 份简历样例，观察匹配结果是否稳定。",
            ],
            [
                "结构化抽取 schema",
                "技能证据展示",
                "多样例匹配记录",
            ],
        ),
        (
            "RAG 检索质量优化",
            ["Chunking", "Retrieval", "Reranking", "Citation Grounding"],
            [
                "对比不同 chunk_size 和 overlap 对召回结果的影响。",
                "给检索结果增加关键词命中、相关性标签和低相关提醒。",
                "补充引用来源展示，避免回答脱离资料。",
            ],
            [
                "RAG 参数对比表",
                "低相关检索案例",
                "带引用的 RAG 回答展示",
            ],
        ),
        (
            "LangGraph 状态流编排",
            ["LangGraph", "Tool Calling", "Workflow"],
            [
                "把 JD 分析、简历分析、匹配计算、学习计划生成拆成清晰节点。",
                "为每个节点记录输入、输出和失败处理。",
                "画出 Agent 状态流图，能解释为什么用 LangGraph 而不是普通函数串联。",
            ],
            [
                "Agent 工作流图",
                "节点输入输出说明",
                "工具调用链路截图",
            ],
        ),
        (
            "评测集建设",
            ["RAG Evaluation", "Answer Relevance", "Faithfulness"],
            [
                "设计最小评测集，覆盖 JD 技能抽取、简历技能抽取、匹配分和 RAG 问答。",
                "定义通过标准，例如是否命中关键技能、是否给出缺失项、是否引用资料。",
                "记录失败样例，并说明下一步如何修正。",
            ],
            [
                "评测数据集",
                "评测通过标准",
                "失败样例分析",
            ],
        ),
        (
            "可观测性和稳定性",
            ["Metrics", "Tracing", "Latency Optimization"],
            [
                "完善 /metrics、/logs/recent、request_id 和耗时统计说明。",
                "给关键接口记录成功率、平均耗时和最近错误。",
                "整理一次接口异常排查过程，说明如何定位问题。",
            ],
            [
                "监控指标截图",
                "请求日志样例",
                "问题排查记录",
            ],
        ),
        (
            "接口安全和成本控制",
            ["API Key", "Rate Limit", "Token Cost Tracking"],
            [
                "检查上传、模型调用和入库接口是否受 API Key 保护。",
                "验证限流命中后的状态码、响应头和前端提示。",
                "设计模型调用成本字段，为后续 token 统计预留结构。",
            ],
            [
                "鉴权验证记录",
                "限流验证记录",
                "成本控制设计说明",
            ],
        ),
        (
            "部署和复现",
            ["Docker", "REST API", "Smoke Test"],
            [
                "补齐 Docker Compose、本地启动和环境变量说明。",
                "让 smoke test 覆盖上传、预览、匹配、Agent 和 RAG 基础链路。",
                "整理从零启动项目的复现步骤，保证面试官能看懂。",
            ],
            [
                "Docker/本地运行说明",
                "smoke test 输出",
                "复现手册",
            ],
        ),
        (
            "前端演示产品化",
            ["Business Landing", "Workflow Automation", "Report Generation"],
            [
                "优化页面主流程，让 JD 上传、简历上传、匹配报告和 Agent 调用在一屏内完成。",
                "准备一段 2 分钟演示脚本，按业务问题、技术方案、结果输出讲解。",
                "保存关键截图，覆盖上传前、匹配后和 Agent 运行后状态。",
            ],
            [
                "面试演示页面",
                "2 分钟演示脚本",
                "项目截图材料",
            ],
        ),
        (
            "简历项目包装",
            ["Resume Matching", "Business Landing"],
            [
                "把项目经历改写成背景、过程、结果三段。",
                "只保留自己能解释清楚的技术词，删除没有实践证据的表述。",
                "准备常见追问答案：FastAPI、RAG、Embedding、LangGraph、Chroma、评测。",
            ],
            [
                "简历项目描述",
                "技术追问清单",
                "面试回答草稿",
            ],
        ),
        (
            "综合演练和答辩",
            ["Agent", "RAG", "FastAPI", "Evaluation"],
            [
                "从零演示一次：上传 JD、上传简历、生成匹配报告、运行 Agent、查看日志。",
                "记录演示中出现的卡点，并修正页面文案、接口错误和 README 步骤。",
                "用 STAR 法准备项目讲述，突出问题、方案、实现和结果。",
            ],
            [
                "完整演示录屏或截图",
                "修正后的 README",
                "STAR 项目讲述稿",
            ],
        ),
    ]


def build_extended_week_plan(
    start_week: int,
    weeks: int,
    existing_focuses: set[str],
) -> list[WeeklyPlanItem]:
    items: list[WeeklyPlanItem] = []
    templates = [
        template
        for template in extended_week_templates()
        if template[0] not in existing_focuses
    ]

    for index in range(weeks):
        focus, target_skills, tasks, deliverables = templates[index % len(templates)]
        suffix = "" if index < len(templates) else "复盘"
        items.append(
            WeeklyPlanItem(
                week=start_week + index,
                focus=f"{focus}{suffix}",
                target_skills=target_skills,
                tasks=tasks,
                deliverables=deliverables,
            )
        )

    return items


def build_weekly_plan(priority_gaps: list[SkillGapPlan], weeks: int) -> list[WeeklyPlanItem]:
    if not priority_gaps:
        return build_extended_week_plan(
            start_week=1,
            weeks=weeks,
            existing_focuses=set(),
        )

    plan = []
    gap_weeks = min(weeks, len(priority_gaps))
    for week in range(1, gap_weeks + 1):
        gap = priority_gaps[week - 1]
        tasks, deliverables = task_templates_for_category(gap.category, gap.missing_skills)
        plan.append(
            WeeklyPlanItem(
                week=week,
                focus=category_display_name(gap.category),
                target_skills=gap.missing_skills,
                tasks=tasks,
                deliverables=deliverables,
            )
        )

    remaining_weeks = weeks - len(plan)
    if remaining_weeks > 0:
        plan.extend(
            build_extended_week_plan(
                start_week=len(plan) + 1,
                weeks=remaining_weeks,
                existing_focuses={item.focus for item in plan},
            )
        )

    return plan


def build_resume_actions(match_response: MatchResponse) -> list[str]:
    actions = [
        "把当前项目写成一条完整项目经历：背景、技术栈、核心功能、工程化能力、结果。",
        "在简历技能栏补充已经真实做过并能解释的技能，不要写没有实践过的词。",
    ]
    if match_response.missing_skills:
        actions.append(
            "优先补齐缺失技能后，再把对应功能写进项目经历："
            + "、".join(match_response.missing_skills[:5])
            + "。"
        )
    return actions


def build_project_actions(match_response: MatchResponse) -> list[str]:
    actions = [
        "保留 FastAPI、Swagger、smoke test、README，作为项目可复现证据。",
        "把 JD 分析、简历分析、匹配度计算和差距计划串成一条演示流程。",
    ]
    if (
        "Agent" in match_response.missing_skills
        or "Tool Calling" in match_response.missing_skills
        or "LangGraph" in match_response.missing_skills
    ):
        actions.append("补充 /agent/chat 的 LangGraph 工具编排说明和演示截图，证明 Agent 能串联业务流程。")
    if match_response.missing_skills:
        actions.append("为缺失技能各补一个最小可运行功能，而不是只写学习笔记。")
    return actions


def llm_gap_plan_prompt(
    match_response: MatchResponse,
    priority_gaps: list[SkillGapPlan],
    weeks: int,
) -> str:
    context = {
        "weeks": weeks,
        "match_score": match_response.overall_score,
        "match_level": match_response.level,
        "matched_skills": match_response.matched_skills[:20],
        "missing_skills": match_response.missing_skills[:20],
        "priority_gaps": [
            {
                "category": category_display_name(gap.category),
                "priority": gap.priority,
                "missing_skills": gap.missing_skills,
                "reason": gap.reason,
            }
            for gap in priority_gaps[:8]
        ],
        "jd_summary": match_response.jd_analysis.summary,
        "resume_summary": match_response.resume_analysis.summary,
    }
    return (
        "请根据 JD/简历匹配结果，生成严格 JSON，不要输出 Markdown。\n"
        "JSON 字段：\n"
        "{\n"
        '  "weekly_plan": [{"week": 1, "focus": "主题", "target_skills": ["技能"], "tasks": ["任务"], "deliverables": ["交付物"]}],\n'
        '  "resume_actions": ["简历优化建议"],\n'
        '  "project_actions": ["项目补强建议"]\n'
        "}\n\n"
        "要求：\n"
        "1. weekly_plan 必须正好等于指定周数。\n"
        "2. 每周任务要能落到当前 FastAPI/RAG/Agent 项目里。\n"
        "3. 不要编造用户没有的经历，只能建议补强。\n\n"
        f"匹配上下文：\n{json.dumps(context, ensure_ascii=False, indent=2)}"
    )


def parse_llm_weekly_plan(raw_items: object, weeks: int) -> list[WeeklyPlanItem]:
    if not isinstance(raw_items, list):
        return []

    plan: list[WeeklyPlanItem] = []
    for index, raw_item in enumerate(raw_items[:weeks]):
        if not isinstance(raw_item, dict):
            continue

        focus = str(raw_item.get("focus") or raw_item.get("title") or f"第 {index + 1} 周").strip()
        target_skills = coerce_text_list(raw_item.get("target_skills") or raw_item.get("skills"), limit=8, max_length=60)
        tasks = coerce_text_list(raw_item.get("tasks"), limit=6, max_length=180)
        deliverables = coerce_text_list(raw_item.get("deliverables"), limit=5, max_length=120)
        if not tasks or not deliverables:
            continue

        plan.append(
            WeeklyPlanItem(
                week=index + 1,
                focus=focus[:80],
                target_skills=target_skills,
                tasks=tasks,
                deliverables=deliverables,
            )
        )

    return plan if len(plan) == weeks else []


def build_llm_gap_plan_sections(
    match_response: MatchResponse,
    priority_gaps: list[SkillGapPlan],
    weeks: int,
) -> tuple[list[WeeklyPlanItem], list[str], list[str]] | None:
    data = call_llm_json(
        prompt=llm_gap_plan_prompt(match_response, priority_gaps, weeks),
        system_prompt="你是一个大模型应用求职学习路线规划助手，只返回合法 JSON。",
    )
    if not data:
        return None

    weekly_plan = parse_llm_weekly_plan(data.get("weekly_plan"), weeks)
    if not weekly_plan:
        return None

    resume_actions = coerce_text_list(data.get("resume_actions"), limit=6, max_length=180)
    project_actions = coerce_text_list(data.get("project_actions"), limit=6, max_length=180)
    return (
        weekly_plan,
        resume_actions or build_resume_actions(match_response),
        project_actions or build_project_actions(match_response),
    )


def build_gap_plan_from_match(match_response: MatchResponse, weeks: int) -> GapPlanResponse:
    priority_gaps = build_priority_gaps(match_response)
    weekly_plan = build_weekly_plan(priority_gaps, weeks)
    resume_actions = build_resume_actions(match_response)
    project_actions = build_project_actions(match_response)
    plan_extractor = "rule"

    llm_sections = build_llm_gap_plan_sections(match_response, priority_gaps, weeks)
    if llm_sections:
        weekly_plan, resume_actions, project_actions = llm_sections
        plan_extractor = "llm"

    return GapPlanResponse(
        match_score=match_response.overall_score,
        match_level=match_response.level,
        missing_skill_count=match_response.missing_skill_count,
        plan_extractor=plan_extractor,
        priority_gaps=priority_gaps,
        weekly_plan=weekly_plan,
        resume_actions=resume_actions,
        project_actions=project_actions,
        match=match_response,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def build_gap_plan_response(payload: GapPlanRequest) -> GapPlanResponse:
    match_response = build_match_response(
        MatchRequest(
            jd_text=payload.jd_text,
            jd_filename=payload.jd_filename,
            resume_text=payload.resume_text,
            resume_filename=payload.resume_filename,
            max_keywords=payload.max_keywords,
        )
    )
    return build_gap_plan_from_match(match_response, payload.weeks)


AGENT_WORKFLOW = [
    "prepare_input",
    "analyze_jd_resume",
    "match_and_plan",
    "search_uploaded_doc",
    "compose_reply",
]


def has_text_or_filename(text: str | None, filename: str | None) -> bool:
    return bool((text and text.strip()) or (filename and filename.strip()))


def add_agent_tool_call(
    state: AgentWorkflowState,
    name: str,
    reason: str,
    status: str,
    summary: str,
) -> list[dict[str, str]]:
    return [
        *state.get("tool_calls", []),
        {
            "name": name,
            "reason": reason,
            "status": status,
            "summary": summary,
        },
    ]


def prepare_agent_input_node(state: AgentWorkflowState) -> AgentWorkflowState:
    message = state.get("message", "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="message cannot be blank")

    return {
        "message": message,
        "session_id": state.get("session_id") or f"session-{uuid4().hex[:12]}",
        "jd_text": state.get("jd_text"),
        "jd_filename": state.get("jd_filename"),
        "resume_text": state.get("resume_text"),
        "resume_filename": state.get("resume_filename"),
        "filename": state.get("filename"),
        "weeks": state.get("weeks", 4),
        "max_keywords": state.get("max_keywords", 20),
        "top_k": state.get("top_k", DEFAULT_TOP_K),
        "tool_calls": [],
    }


def analyze_jd_agent_node(state: AgentWorkflowState) -> AgentWorkflowState:
    if not has_text_or_filename(state.get("jd_text"), state.get("jd_filename")):
        return {
            "tool_calls": add_agent_tool_call(
                state,
                name="jd_analyze",
                reason="没有提供 jd_text 或 jd_filename",
                status="skipped",
                summary="跳过岗位 JD 分析。",
            )
        }

    jd_analysis = build_jd_analyze_response(
        JDAnalyzeRequest(
            jd_text=state.get("jd_text"),
            filename=state.get("jd_filename"),
            max_keywords=state.get("max_keywords", 20),
        )
    )
    return {
        "jd_analysis": jd_analysis,
        "tool_calls": add_agent_tool_call(
            state,
            name="jd_analyze",
            reason="需要把岗位要求转成结构化技能。",
            status="ok",
            summary=f"命中 {jd_analysis.skill_count} 个岗位技能。",
        ),
    }


def analyze_resume_agent_node(state: AgentWorkflowState) -> AgentWorkflowState:
    if not has_text_or_filename(state.get("resume_text"), state.get("resume_filename")):
        return {
            "tool_calls": add_agent_tool_call(
                state,
                name="resume_analyze",
                reason="没有提供 resume_text 或 resume_filename",
                status="skipped",
                summary="跳过简历分析。",
            )
        }

    resume_analysis = build_resume_analyze_response(
        ResumeAnalyzeRequest(
            resume_text=state.get("resume_text"),
            filename=state.get("resume_filename"),
            max_keywords=state.get("max_keywords", 20),
        )
    )
    return {
        "resume_analysis": resume_analysis,
        "tool_calls": add_agent_tool_call(
            state,
            name="resume_analyze",
            reason="需要把简历转成结构化技能和项目经历。",
            status="ok",
            summary=(
                f"命中 {resume_analysis.skill_count} 个简历技能，"
                f"识别 {len(resume_analysis.projects)} 条项目线索。"
            ),
        ),
    }


def analyze_jd_resume_agent_node(state: AgentWorkflowState) -> AgentWorkflowState:
    has_jd = has_text_or_filename(state.get("jd_text"), state.get("jd_filename"))
    has_resume = has_text_or_filename(state.get("resume_text"), state.get("resume_filename"))

    if has_jd and has_resume:
        jd_text, jd_source_type, jd_filename = read_jd_source(
            JDAnalyzeRequest(
                jd_text=state.get("jd_text"),
                filename=state.get("jd_filename"),
                max_keywords=state.get("max_keywords", 20),
            )
        )
        resume_text, resume_source_type, resume_filename = read_resume_source(
            ResumeAnalyzeRequest(
                resume_text=state.get("resume_text"),
                filename=state.get("resume_filename"),
                max_keywords=state.get("max_keywords", 20),
            )
        )
        jd_analysis, resume_analysis = build_combined_or_separate_analyses(
            jd_text=jd_text,
            jd_source_type=jd_source_type,
            jd_filename=jd_filename,
            resume_text=resume_text,
            resume_source_type=resume_source_type,
            resume_filename=resume_filename,
            max_keywords=state.get("max_keywords", 20),
        )
        return {
            "jd_analysis": jd_analysis,
            "resume_analysis": resume_analysis,
            "tool_calls": add_agent_tool_call(
                state,
                name="jd_resume_analyze",
                reason="同时提供了 JD 和简历，合并成一次模型抽取以减少调用次数。",
                status="ok",
                summary=(
                    f"JD {jd_analysis.extractor} 命中 {jd_analysis.skill_count} 个技能；"
                    f"简历 {resume_analysis.extractor} 命中 {resume_analysis.skill_count} 个技能。"
                ),
            ),
        }

    if has_jd:
        return analyze_jd_agent_node(state)

    if has_resume:
        return analyze_resume_agent_node(state)

    return {
        "tool_calls": add_agent_tool_call(
            state,
            name="jd_resume_analyze",
            reason="没有提供 JD 或简历。",
            status="skipped",
            summary="跳过 JD/简历联合分析。",
        )
    }


def match_and_plan_agent_node(state: AgentWorkflowState) -> AgentWorkflowState:
    has_jd = has_text_or_filename(state.get("jd_text"), state.get("jd_filename"))
    has_resume = has_text_or_filename(state.get("resume_text"), state.get("resume_filename"))

    if not (has_jd and has_resume):
        return {
            "tool_calls": add_agent_tool_call(
                state,
                name="gap_plan",
                reason="匹配和学习计划需要同时提供 JD 和简历。",
                status="skipped",
                summary="跳过匹配度计算和学习计划生成。",
            )
        }

    jd_analysis = state.get("jd_analysis")
    resume_analysis = state.get("resume_analysis")

    if jd_analysis and resume_analysis:
        match_response = build_match_response_from_analyses(jd_analysis, resume_analysis)
        gap_plan = build_gap_plan_from_match(match_response, state.get("weeks", 4))
    else:
        gap_plan = build_gap_plan_response(
            GapPlanRequest(
                jd_text=state.get("jd_text"),
                jd_filename=state.get("jd_filename"),
                resume_text=state.get("resume_text"),
                resume_filename=state.get("resume_filename"),
                max_keywords=state.get("max_keywords", 20),
                weeks=state.get("weeks", 4),
            )
        )
    return {
        "match": gap_plan.match,
        "gap_plan": gap_plan,
        "tool_calls": add_agent_tool_call(
            state,
            name="gap_plan",
            reason="需要根据岗位和简历生成差距、优先级和学习计划。",
            status="ok",
            summary=(
                f"匹配度 {gap_plan.match_score}，"
                f"缺失 {gap_plan.missing_skill_count} 个技能。"
            ),
        ),
    }


def search_uploaded_doc_agent_node(state: AgentWorkflowState) -> AgentWorkflowState:
    filename = state.get("filename")
    if not filename:
        return {
            "tool_calls": add_agent_tool_call(
                state,
                name="rag_chat",
                reason="没有提供 filename",
                status="skipped",
                summary="跳过已上传资料检索。",
            )
        }

    rag_chat_response = build_rag_chat_response(
        RagChatRequest(
            message=state.get("message", ""),
            filename=filename,
            session_id=state.get("session_id"),
            top_k=state.get("top_k", DEFAULT_TOP_K),
            use_vector_store=True,
        )
    )
    return {
        "rag_chat": rag_chat_response,
        "tool_calls": add_agent_tool_call(
            state,
            name="rag_chat",
            reason="用户提供了已上传资料，需要先检索再回答。",
            status="ok",
            summary=(
                f"使用 {rag_chat_response.retrieval_backend} "
                f"命中 {len(rag_chat_response.sources)} 个资料片段。"
            ),
        ),
    }


def build_agent_llm_context(state: AgentWorkflowState, draft_reply: str) -> dict:
    gap_plan = state.get("gap_plan")
    jd_analysis = state.get("jd_analysis")
    resume_analysis = state.get("resume_analysis")
    rag_chat_response = state.get("rag_chat")

    context: dict[str, object] = {
        "user_message": state.get("message", ""),
        "draft_reply": draft_reply,
    }

    if jd_analysis:
        context["jd"] = {
            "skill_count": jd_analysis.skill_count,
            "keywords": jd_analysis.keywords[:12],
            "summary": jd_analysis.summary,
        }

    if resume_analysis:
        context["resume"] = {
            "skill_count": resume_analysis.skill_count,
            "keywords": resume_analysis.keywords[:12],
            "project_count": len(resume_analysis.projects),
            "summary": resume_analysis.summary,
        }

    if gap_plan:
        context["match"] = {
            "score": gap_plan.match_score,
            "level": gap_plan.match_level,
            "matched_skills": gap_plan.match.matched_skills[:12],
            "missing_skills": gap_plan.match.missing_skills[:12],
            "priority_gaps": [
                {
                    "category": gap.category,
                    "priority": gap.priority,
                    "missing_skills": gap.missing_skills[:6],
                    "reason": gap.reason,
                }
                for gap in gap_plan.priority_gaps[:5]
            ],
            "weekly_plan": [
                {
                    "week": item.week,
                    "focus": item.focus,
                    "target_skills": item.target_skills[:6],
                    "deliverables": item.deliverables[:4],
                }
                for item in gap_plan.weekly_plan[:12]
            ],
        }

    if rag_chat_response:
        context["rag"] = {
            "filename": rag_chat_response.filename,
            "source_count": len(rag_chat_response.sources),
            "sources": [
                {
                    "rank": source.rank,
                    "score": source.score,
                    "relevance": source.relevance,
                    "preview": source.text.replace("\n", " ")[:160],
                }
                for source in rag_chat_response.sources[:5]
            ],
        }

    return context


def generate_agent_llm_reply(state: AgentWorkflowState, draft_reply: str) -> str:
    context = build_agent_llm_context(state, draft_reply)
    prompt = (
        "请基于下面的 Agent 结构化结果，生成一段中文最终回复。\n"
        "要求：\n"
        "1. 不要编造结构化结果里没有的经历、技能或分数。\n"
        "2. 先说匹配结论，再说缺失技能，再说下一步学习计划。\n"
        "3. 语气适合求职项目演示，简洁具体。\n\n"
        f"结构化结果：\n{json.dumps(context, ensure_ascii=False, indent=2)}"
    )
    reply, _ = call_openai_compatible_messages(
        [
            {
                "role": "system",
                "content": "你是一个大模型应用项目的求职辅导助手，擅长解释 JD/简历匹配结果。",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.3,
    )
    return reply


def compose_agent_reply(state: AgentWorkflowState) -> str:
    gap_plan = state.get("gap_plan")
    jd_analysis = state.get("jd_analysis")
    resume_analysis = state.get("resume_analysis")
    rag_chat_response = state.get("rag_chat")

    if gap_plan:
        missing = "、".join(gap_plan.match.missing_skills[:6]) or "暂无明显缺失技能"
        first_week = gap_plan.weekly_plan[0] if gap_plan.weekly_plan else None
        first_week_text = (
            f"第一周先做：{first_week.focus}，交付物是"
            f"{'、'.join(first_week.deliverables[:3])}。"
            if first_week
            else "暂未生成周计划。"
        )
        reply = (
            "我已经用 LangGraph 跑完 Agent 工作流：JD/简历联合分析 -> "
            "匹配度计算 -> 学习计划生成。"
            f"当前匹配度是 {gap_plan.match_score}，"
            f"缺失技能有 {missing}。{first_week_text}"
        )
    elif jd_analysis and resume_analysis:
        reply = (
            "我已经完成 JD 和简历分析，但没有生成差距计划。"
            "请检查输入是否同时包含完整 JD 和简历内容。"
        )
    elif jd_analysis:
        skills = "、".join(jd_analysis.keywords[:8]) or "暂无"
        reply = f"我已经分析岗位 JD，命中 {jd_analysis.skill_count} 个技能，关键词包括：{skills}。"
    elif resume_analysis:
        skills = "、".join(resume_analysis.keywords[:8]) or "暂无"
        reply = f"我已经分析简历，命中 {resume_analysis.skill_count} 个技能，关键词包括：{skills}。"
    elif rag_chat_response:
        reply = rag_chat_response.reply
    else:
        reply = (
            "这次只收到普通问题，还没有足够材料启动业务工具。"
            "你可以传 jd_text 和 resume_text，让 Agent 自动分析差距和学习计划。"
        )

    if rag_chat_response and gap_plan:
        reply += (
            f"\n\n同时我检索了资料文件 {rag_chat_response.filename}，"
            f"命中 {len(rag_chat_response.sources)} 个片段，可作为补充依据。"
        )

    if LLM_PROVIDER in {"openai-compatible", "qwen"}:
        return generate_agent_llm_reply(state, reply)

    return reply


def compose_reply_agent_node(state: AgentWorkflowState) -> AgentWorkflowState:
    return {
        "reply": compose_agent_reply(state),
        "tool_calls": add_agent_tool_call(
            state,
            name="compose_reply",
            reason="把前面工具节点的结构化结果整理成用户能读懂的回答。",
            status="ok",
            summary="已生成最终回答。",
        ),
    }


def get_agent_graph():
    global AGENT_GRAPH

    if StateGraph is None or START is None or END is None:
        raise HTTPException(
            status_code=500,
            detail="langgraph is not installed. Run: python -m pip install -r requirements.txt",
        )

    if AGENT_GRAPH is not None:
        return AGENT_GRAPH

    workflow = StateGraph(AgentWorkflowState)
    workflow.add_node("prepare_input", prepare_agent_input_node)
    workflow.add_node("analyze_jd_resume", analyze_jd_resume_agent_node)
    workflow.add_node("match_and_plan", match_and_plan_agent_node)
    workflow.add_node("search_uploaded_doc", search_uploaded_doc_agent_node)
    workflow.add_node("compose_reply", compose_reply_agent_node)

    workflow.add_edge(START, "prepare_input")
    workflow.add_edge("prepare_input", "analyze_jd_resume")
    workflow.add_edge("analyze_jd_resume", "match_and_plan")
    workflow.add_edge("match_and_plan", "search_uploaded_doc")
    workflow.add_edge("search_uploaded_doc", "compose_reply")
    workflow.add_edge("compose_reply", END)

    AGENT_GRAPH = workflow.compile()
    return AGENT_GRAPH


def build_agent_chat_response(payload: AgentChatRequest) -> AgentChatResponse:
    graph = get_agent_graph()
    session_id = payload.session_id or f"session-{uuid4().hex[:12]}"
    final_state = graph.invoke(
        {
            "message": payload.message,
            "session_id": session_id,
            "jd_text": payload.jd_text,
            "jd_filename": payload.jd_filename,
            "resume_text": payload.resume_text,
            "resume_filename": payload.resume_filename,
            "filename": payload.filename,
            "weeks": payload.weeks,
            "max_keywords": payload.max_keywords,
            "top_k": payload.top_k,
            "tool_calls": [],
        }
    )
    gap_plan = final_state.get("gap_plan")
    match_response = final_state.get("match")

    return AgentChatResponse(
        reply=final_state.get("reply", ""),
        session_id=final_state.get("session_id", session_id),
        framework="LangGraph",
        workflow=AGENT_WORKFLOW,
        tool_calls=[
            AgentToolCall(**tool_call)
            for tool_call in final_state.get("tool_calls", [])
        ],
        match_score=gap_plan.match_score if gap_plan else None,
        missing_skills=match_response.missing_skills if match_response else [],
        weekly_plan=gap_plan.weekly_plan if gap_plan else [],
        jd_analysis=final_state.get("jd_analysis"),
        resume_analysis=final_state.get("resume_analysis"),
        match=match_response,
        gap_plan=gap_plan,
        rag_chat=final_state.get("rag_chat"),
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def build_rag_prompt(question: str, sources: list[SearchResult]) -> str:
    context = "\n\n".join(
        (
            f"[片段 {source.rank} | relevance={source.relevance} | "
            f"score={source.score} | embedding_score={source.embedding_score} | "
            f"keywords={', '.join(source.matched_keywords) or 'none'}]\n{source.text}"
        )
        for source in sources
    )
    return (
        "请只根据下面的资料片段回答问题。如果资料里没有答案，就说资料不足。\n\n"
        f"资料片段：\n{context}\n\n"
        f"用户问题：{question}\n\n"
        "回答："
    )


def build_rag_stub_reply(question: str, sources: list[SearchResult]) -> str:
    if not sources:
        return "没有检索到可用资料片段，暂时无法回答。"

    if all(source.relevance == "low" for source in sources):
        return (
            "检索到的片段相关性较低，当前文件可能和问题不匹配。\n\n"
            f"你的问题：{question}\n\n"
            "建议：先确认左侧选中的文件是否就是这个项目资料，再重新入库和检索。"
        )

    source_lines = []
    for source in sources:
        preview = source.text.replace("\n", " ")[:160]
        source_lines.append(
            f"- 片段 {source.rank}，relevance={source.relevance}，score={source.score}：{preview}"
        )

    return (
        "这是最小版 RAG 回答。当前还没有接真实大模型，所以我先把检索到的依据展示出来。\n\n"
        f"你的问题：{question}\n\n"
        "命中的资料片段：\n"
        + "\n".join(source_lines)
        + "\n\n真实项目中，后端会把 rag_prompt 发给大模型，让大模型基于这些资料生成最终回答。"
    )


def call_openai_compatible_messages(messages: list[dict[str, str]], temperature: float = 0.2) -> tuple[str, str]:
    if not LLM_API_BASE_URL:
        raise HTTPException(status_code=500, detail="LLM_API_BASE_URL is not configured")
    if not LLM_API_KEY:
        raise HTTPException(status_code=500, detail="LLM_API_KEY is not configured")

    payload = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    http_request = request.Request(
        url=f"{LLM_API_BASE_URL}/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {LLM_API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with request.urlopen(http_request, timeout=LLM_TIMEOUT_SECONDS) as response:
            response_body = response.read().decode("utf-8")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"LLM API HTTP error: {detail}") from exc
    except error.URLError as exc:
        raise HTTPException(status_code=502, detail=f"LLM API request failed: {exc.reason}") from exc

    try:
        data = json.loads(response_body)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="LLM API returned non-JSON response") from exc

    try:
        reply = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="LLM API returned an unexpected response") from exc

    return reply, LLM_MODEL


def call_openai_compatible_chat(prompt: str) -> tuple[str, str]:
    return call_openai_compatible_messages(
        [
            {
                "role": "system",
                "content": "你是一个严谨的 RAG 问答助手，只能根据给定资料回答。",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
    )


def generate_rag_answer(question: str, prompt: str, sources: list[SearchResult]) -> tuple[str, str, str]:
    if LLM_PROVIDER == "stub":
        return build_rag_stub_reply(question, sources), "week1-rag-stub", LLM_PROVIDER

    if LLM_PROVIDER in {"openai-compatible", "qwen"}:
        reply, model = call_openai_compatible_chat(prompt)
        return reply, model, LLM_PROVIDER

    raise HTTPException(
        status_code=500,
        detail="LLM_PROVIDER must be 'stub', 'openai-compatible', or 'qwen'",
    )


def check_upload_storage_ready() -> ReadyCheck:
    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        probe_path = UPLOAD_DIR / ".ready-check"
        probe_path.write_text("ok", encoding="utf-8")
        probe_path.unlink(missing_ok=True)
    except OSError as exc:
        return ReadyCheck(
            name="upload_storage_writable",
            passed=False,
            detail=str(exc),
        )

    return ReadyCheck(
        name="upload_storage_writable",
        passed=True,
        detail=str(UPLOAD_DIR),
    )


def check_llm_config_ready() -> ReadyCheck:
    if LLM_PROVIDER not in ALLOWED_LLM_PROVIDERS:
        return ReadyCheck(
            name="llm_provider_config",
            passed=False,
            detail=f"unsupported LLM_PROVIDER={LLM_PROVIDER}",
        )

    if LLM_PROVIDER in {"openai-compatible", "qwen"} and (not LLM_API_BASE_URL or not LLM_API_KEY):
        return ReadyCheck(
            name="llm_provider_config",
            passed=False,
            detail=f"{LLM_PROVIDER} requires LLM_API_BASE_URL and LLM_API_KEY",
        )

    return ReadyCheck(
        name="llm_provider_config",
        passed=True,
        detail=f"LLM_PROVIDER={LLM_PROVIDER}, model={LLM_MODEL}",
    )


def check_auth_config_ready() -> ReadyCheck:
    return ReadyCheck(
        name="api_key_auth_config",
        passed=True,
        detail="APP_API_KEY is configured" if APP_API_KEY else "APP_API_KEY is not configured; auth disabled",
    )


def check_rate_limit_config_ready() -> ReadyCheck:
    passed = RATE_LIMIT_REQUESTS > 0 and RATE_LIMIT_WINDOW_SECONDS > 0
    return ReadyCheck(
        name="rate_limit_config",
        passed=passed,
        detail=(
            f"enabled={RATE_LIMIT_ENABLED}, requests={RATE_LIMIT_REQUESTS}, "
            f"window_seconds={RATE_LIMIT_WINDOW_SECONDS}"
        ),
    )


def check_vector_store_ready() -> ReadyCheck:
    if chromadb is None:
        return ReadyCheck(
            name="vector_store_config",
            passed=False,
            detail="chromadb is not installed",
        )

    try:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return ReadyCheck(
            name="vector_store_config",
            passed=False,
            detail=str(exc),
        )

    return ReadyCheck(
        name="vector_store_config",
        passed=True,
        detail=f"chroma path={CHROMA_DIR}, collection={CHROMA_COLLECTION_NAME}",
    )


def build_rag_chat_response(payload: RagChatRequest) -> RagChatResponse:
    session_id = payload.session_id or f"session-{uuid4().hex[:12]}"
    normalized_message = payload.message.strip()

    if not normalized_message:
        raise HTTPException(status_code=400, detail="message cannot be blank")

    path = get_upload_path(payload.filename)
    retrieval_backend = "local-file-search"
    sources: list[SearchResult] = []

    if payload.use_vector_store and chromadb is not None:
        sources, _collection_count = search_chroma_upload(
            filename=path.name,
            query=normalized_message,
            top_k=payload.top_k,
        )
        if sources:
            retrieval_backend = "chroma"

    if not sources:
        text = read_text_upload(path)
        sources, _chunk_count = search_text_chunks(
            text=text,
            query=normalized_message,
            top_k=payload.top_k,
            chunk_size=payload.chunk_size,
            overlap=payload.overlap,
        )

    rag_prompt = build_rag_prompt(normalized_message, sources)
    reply, model, llm_provider = generate_rag_answer(
        question=normalized_message,
        prompt=rag_prompt,
        sources=sources,
    )

    return RagChatResponse(
        reply=reply,
        session_id=session_id,
        model=model,
        llm_provider=llm_provider,
        retrieval_backend=retrieval_backend,
        filename=path.name,
        query=normalized_message,
        rag_prompt=rag_prompt,
        sources=sources,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def build_eval_checks(
    rag_chat_response: RagChatResponse,
    min_score: float,
) -> list[EvalCheck]:
    top_score = rag_chat_response.sources[0].score if rag_chat_response.sources else 0.0
    return [
        EvalCheck(
            name="has_sources",
            passed=len(rag_chat_response.sources) > 0,
            detail=f"source_count={len(rag_chat_response.sources)}",
        ),
        EvalCheck(
            name="top_score_at_least_min_score",
            passed=top_score >= min_score,
            detail=f"top_score={top_score}, min_score={min_score}",
        ),
        EvalCheck(
            name="prompt_not_empty",
            passed=len(rag_chat_response.rag_prompt.strip()) > 0,
            detail=f"prompt_length={len(rag_chat_response.rag_prompt)}",
        ),
        EvalCheck(
            name="reply_not_empty",
            passed=len(rag_chat_response.reply.strip()) > 0,
            detail=f"reply_length={len(rag_chat_response.reply)}",
        ),
    ]


@app.middleware("http")
async def collect_request_metrics(request_info: Request, call_next):
    request_id = request_info.headers.get("X-Request-ID") or f"req-{uuid4().hex[:12]}"
    start = time.perf_counter()

    if api_key_auth_required(request_info.url.path) and not api_key_is_valid(request_info):
        response = JSONResponse(
            status_code=401,
            content={"detail": "missing or invalid X-API-Key"},
        )
    elif rate_limit_required(request_info.url.path):
        allowed, remaining, retry_after = check_rate_limit(request_info)
        if not allowed:
            response = JSONResponse(
                status_code=429,
                content={"detail": "rate limit exceeded"},
                headers={"Retry-After": str(retry_after)},
            )
        else:
            response = await call_next(request_info)
        response.headers["X-RateLimit-Limit"] = str(RATE_LIMIT_REQUESTS)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
    else:
        response = await call_next(request_info)

    duration_seconds = time.perf_counter() - start
    duration_ms = round(duration_seconds * 1000, 3)

    record_request_metric(
        method=request_info.method,
        path=request_info.url.path,
        status_code=response.status_code,
        duration_seconds=duration_seconds,
    )
    write_request_log(
        RequestLogEntry(
            request_id=request_id,
            method=request_info.method,
            path=request_info.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
    )
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = f"{duration_ms:.2f}"
    if request_info.url.path.startswith("/ui"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": APP_NAME,
        "ui": "/ui/",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/app", include_in_schema=False)
def app_ui() -> RedirectResponse:
    return RedirectResponse(url="/ui/")


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": APP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/ready", response_model=ReadyResponse)
def ready(response: Response) -> ReadyResponse:
    checks = [
        check_upload_storage_ready(),
        check_llm_config_ready(),
        check_auth_config_ready(),
        check_rate_limit_config_ready(),
        check_vector_store_ready(),
    ]
    is_ready = all(check.passed for check in checks)

    if not is_ready:
        response.status_code = 503

    return ReadyResponse(
        status="ready" if is_ready else "not_ready",
        service=APP_NAME,
        checks=checks,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@app.get("/metrics", response_model=MetricsResponse)
def metrics() -> MetricsResponse:
    average_duration_seconds = (
        TOTAL_REQUEST_DURATION_SECONDS / REQUEST_COUNT
        if REQUEST_COUNT
        else 0.0
    )

    return MetricsResponse(
        service=APP_NAME,
        uptime_seconds=round((datetime.now(timezone.utc) - SERVICE_STARTED_AT).total_seconds(), 3),
        request_count=REQUEST_COUNT,
        average_duration_ms=round(average_duration_seconds * 1000, 3),
        last_request_method=LAST_REQUEST_METHOD,
        last_request_path=LAST_REQUEST_PATH,
        last_response_status_code=LAST_RESPONSE_STATUS_CODE,
        last_request_duration_ms=(
            round(LAST_REQUEST_DURATION_SECONDS * 1000, 3)
            if LAST_REQUEST_DURATION_SECONDS is not None
            else None
        ),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@app.get("/logs/recent", response_model=RecentLogsResponse)
def recent_logs(limit: int = Query(default=20, ge=1, le=100)) -> RecentLogsResponse:
    logs = read_recent_request_logs(limit)
    return RecentLogsResponse(count=len(logs), logs=logs)


@app.get("/rate-limit/status", response_model=RateLimitStatusResponse)
def rate_limit_status() -> RateLimitStatusResponse:
    return RateLimitStatusResponse(
        enabled=RATE_LIMIT_ENABLED,
        requests=RATE_LIMIT_REQUESTS,
        window_seconds=RATE_LIMIT_WINDOW_SECONDS,
        protected_paths=sorted(PROTECTED_PATH_PREFIXES),
        tracked_clients=len(RATE_LIMIT_BUCKETS),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    session_id = payload.session_id or f"session-{uuid4().hex[:12]}"
    normalized_message = payload.message.strip()

    if not normalized_message:
        raise HTTPException(status_code=400, detail="message cannot be blank")

    model = "week1-fake-model"
    reply = (
        "这是后端 /chat 接口返回的模拟回复。"
        "以后这里会替换成真正的大模型或 RAG-Agent。"
        f"你刚才输入的是：{normalized_message}"
    )

    if LLM_PROVIDER in {"openai-compatible", "qwen"}:
        reply, model = call_openai_compatible_messages(
            [
                {
                    "role": "system",
                    "content": "你是一个中文大模型应用学习助手，回答要清楚、具体、适合初学者。",
                },
                {"role": "user", "content": normalized_message},
            ],
            temperature=0.4,
        )

    return ChatResponse(
        reply=reply,
        session_id=session_id,
        model=model,
        message_length=len(normalized_message),
        created_at=datetime.now(timezone.utc).isoformat(),
    )


@app.post("/rag-chat", response_model=RagChatResponse)
def rag_chat(payload: RagChatRequest) -> RagChatResponse:
    return build_rag_chat_response(payload)


@app.post("/rag-evaluate", response_model=RagEvaluateResponse)
def rag_evaluate(payload: RagEvaluateRequest) -> RagEvaluateResponse:
    rag_chat_response = build_rag_chat_response(payload)
    checks = build_eval_checks(rag_chat_response, min_score=payload.min_score)
    top_score = rag_chat_response.sources[0].score if rag_chat_response.sources else 0.0

    return RagEvaluateResponse(
        passed=all(check.passed for check in checks),
        filename=rag_chat_response.filename,
        query=rag_chat_response.query,
        source_count=len(rag_chat_response.sources),
        top_score=top_score,
        prompt_length=len(rag_chat_response.rag_prompt),
        reply_length=len(rag_chat_response.reply),
        checks=checks,
        rag_chat=rag_chat_response,
    )


@app.post("/jd/analyze", response_model=JDAnalyzeResponse)
def analyze_jd(payload: JDAnalyzeRequest) -> JDAnalyzeResponse:
    return build_jd_analyze_response(payload)


@app.post("/resume/analyze", response_model=ResumeAnalyzeResponse)
def analyze_resume(payload: ResumeAnalyzeRequest) -> ResumeAnalyzeResponse:
    return build_resume_analyze_response(payload)


@app.post("/match", response_model=MatchResponse)
def match_jd_and_resume(payload: MatchRequest) -> MatchResponse:
    return build_match_response(payload)


@app.post("/gap-plan", response_model=GapPlanResponse)
def build_gap_plan(payload: GapPlanRequest) -> GapPlanResponse:
    return build_gap_plan_response(payload)


@app.post("/agent/chat", response_model=AgentChatResponse)
def agent_chat(payload: AgentChatRequest) -> AgentChatResponse:
    return build_agent_chat_response(payload)


@app.post("/upload")
async def upload(file: UploadFile = File(...)) -> dict[str, object]:
    original_name = Path(file.filename or "upload.bin").name
    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"unsupported file type '{extension}'. Allowed: {allowed}",
        )

    content = await file.read()
    size_bytes = len(content)

    if size_bytes > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"file too large. Max upload size is {MAX_UPLOAD_BYTES} bytes",
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved_name = f"{uuid4().hex}{extension}"
    saved_path = UPLOAD_DIR / saved_name
    saved_path.write_bytes(content)
    update_upload_manifest(
        saved_filename=saved_name,
        original_filename=original_name,
        content_type=file.content_type,
        size_bytes=size_bytes,
    )

    return {
        "original_filename": original_name,
        "saved_filename": saved_name,
        "display_name": original_name,
        "content_type": file.content_type,
        "size_bytes": size_bytes,
        "path": str(saved_path),
    }


@app.get("/collections", response_model=CollectionsResponse)
def list_collections() -> CollectionsResponse:
    client = get_chroma_client()
    collection_items = []

    for item in client.list_collections():
        name = item.name if hasattr(item, "name") else str(item)
        collection = client.get_collection(name)
        collection_items.append(
            VectorCollectionInfo(
                name=name,
                count=collection.count(),
            )
        )

    return CollectionsResponse(
        vector_store="chroma",
        storage_path=str(CHROMA_DIR),
        collections=collection_items,
    )


@app.post("/ingest/{filename}", response_model=IngestResponse)
def ingest_upload(
    filename: str,
    chunk_size: int = Query(default=DEFAULT_CHUNK_SIZE, ge=100, le=2000),
    overlap: int = Query(default=DEFAULT_CHUNK_OVERLAP, ge=0, le=500),
) -> IngestResponse:
    return ingest_upload_to_chroma(
        filename=filename,
        chunk_size=chunk_size,
        overlap=overlap,
    )


@app.get("/uploads", response_model=UploadListResponse)
def list_uploads() -> UploadListResponse:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    files = [
        build_uploaded_file_info(path)
        for path in UPLOAD_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS
    ]
    files.sort(key=lambda item: item.modified_at, reverse=True)
    return UploadListResponse(count=len(files), files=files)


@app.get("/uploads/{filename}/preview", response_model=UploadPreviewResponse)
def preview_upload(filename: str) -> UploadPreviewResponse:
    path = get_upload_path(filename)
    text = read_text_upload(path)

    preview = text[:MAX_PREVIEW_CHARS]
    return UploadPreviewResponse(
        saved_filename=path.name,
        size_bytes=path.stat().st_size,
        preview=preview,
        truncated=len(text) > MAX_PREVIEW_CHARS,
    )


@app.get("/uploads/{filename}/chunks", response_model=UploadChunksResponse)
def chunk_upload(
    filename: str,
    chunk_size: int = Query(default=DEFAULT_CHUNK_SIZE, ge=100, le=2000),
    overlap: int = Query(default=DEFAULT_CHUNK_OVERLAP, ge=0, le=500),
) -> UploadChunksResponse:
    path = get_upload_path(filename)
    text = read_text_upload(path)
    chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)

    return UploadChunksResponse(
        saved_filename=path.name,
        chunk_size=chunk_size,
        overlap=overlap,
        chunk_count=len(chunks),
        chunks=chunks,
    )


@app.get("/uploads/{filename}/embeddings", response_model=UploadEmbeddingsResponse)
def embed_upload(
    filename: str,
    chunk_size: int = Query(default=DEFAULT_CHUNK_SIZE, ge=100, le=2000),
    overlap: int = Query(default=DEFAULT_CHUNK_OVERLAP, ge=0, le=500),
) -> UploadEmbeddingsResponse:
    path = get_upload_path(filename)
    text = read_text_upload(path)
    chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)

    embeddings = [
        ChunkEmbedding(
            chunk_index=chunk.index,
            text_preview=chunk.text[:MAX_EMBEDDING_TEXT_PREVIEW_CHARS],
            vector=build_toy_embedding(chunk.text),
        )
        for chunk in chunks
    ]

    return UploadEmbeddingsResponse(
        saved_filename=path.name,
        chunk_size=chunk_size,
        overlap=overlap,
        embedding_model=TOY_EMBEDDING_MODEL,
        embedding_dimension=TOY_EMBEDDING_DIMENSION,
        chunk_count=len(chunks),
        embeddings=embeddings,
    )


@app.get("/uploads/{filename}/search", response_model=UploadSearchResponse)
def search_upload(
    filename: str,
    query: str = Query(..., min_length=1, max_length=500),
    top_k: int = Query(default=DEFAULT_TOP_K, ge=1, le=10),
    chunk_size: int = Query(default=DEFAULT_CHUNK_SIZE, ge=100, le=2000),
    overlap: int = Query(default=DEFAULT_CHUNK_OVERLAP, ge=0, le=500),
) -> UploadSearchResponse:
    normalized_query = query.strip()
    if not normalized_query:
        raise HTTPException(status_code=400, detail="query cannot be blank")

    path = get_upload_path(filename)
    text = read_text_upload(path)
    results, chunk_count = search_text_chunks(
        text=text,
        query=normalized_query,
        top_k=top_k,
        chunk_size=chunk_size,
        overlap=overlap,
    )

    return UploadSearchResponse(
        saved_filename=path.name,
        query=normalized_query,
        top_k=top_k,
        chunk_size=chunk_size,
        overlap=overlap,
        embedding_model=TOY_EMBEDDING_MODEL,
        chunk_count=chunk_count,
        results=results,
    )


@app.get("/uploads/{filename}/vector-search", response_model=VectorSearchResponse)
def vector_search_upload(
    filename: str,
    query: str = Query(..., min_length=1, max_length=500),
    top_k: int = Query(default=DEFAULT_TOP_K, ge=1, le=10),
) -> VectorSearchResponse:
    return build_vector_search_response(
        filename=filename,
        query=query,
        top_k=top_k,
    )
