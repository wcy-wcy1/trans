param(
    [string]$BaseUrl = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Stop"
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host "Checking $BaseUrl/health"
$health = Invoke-RestMethod -Uri "$BaseUrl/health"
[pscustomobject]@{
    status = $health.status
    service = $health.service
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/ui/"
$ui = Invoke-WebRequest -Uri "$BaseUrl/ui/" -UseBasicParsing
[pscustomobject]@{
    status_code = $ui.StatusCode
    content_length = $ui.Content.Length
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/ready"
$ready = Invoke-RestMethod -Uri "$BaseUrl/ready"
[pscustomobject]@{
    status = $ready.status
    service = $ready.service
    check_count = $ready.checks.Count
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/metrics"
$metrics = Invoke-RestMethod -Uri "$BaseUrl/metrics"
[pscustomobject]@{
    service = $metrics.service
    request_count = $metrics.request_count
    average_duration_ms = $metrics.average_duration_ms
    last_request_path = $metrics.last_request_path
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/logs/recent"
$logs = Invoke-RestMethod -Uri "$BaseUrl/logs/recent?limit=5"
[pscustomobject]@{
    count = $logs.count
    latest_request_id = $logs.logs[-1].request_id
    latest_path = $logs.logs[-1].path
    latest_status_code = $logs.logs[-1].status_code
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/rate-limit/status"
$rateLimit = Invoke-RestMethod -Uri "$BaseUrl/rate-limit/status"
[pscustomobject]@{
    enabled = $rateLimit.enabled
    requests = $rateLimit.requests
    window_seconds = $rateLimit.window_seconds
    protected_path_count = $rateLimit.protected_paths.Count
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/chat"
$chatBody = @{
    message = "I am learning LLM application development"
    session_id = "week1-smoke-test"
} | ConvertTo-Json
$chat = Invoke-RestMethod -Method Post -Uri "$BaseUrl/chat" -ContentType "application/json" -Body $chatBody
[pscustomobject]@{
    session_id = $chat.session_id
    model = $chat.model
    message_length = $chat.message_length
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/jd/analyze"
$jdText = @(
    "Responsibilities:"
    "1. Build an LLM RAG knowledge base service with Python, FastAPI, Chroma and REST API."
    "2. Design Agent tool calling workflows and integrate an OpenAI-compatible API."
    "Requirements:"
    "Familiar with Docker, Prompt Engineering, LangGraph, Ragas, Langfuse, enterprise knowledge base or JD resume matching projects."
) -join "`n"
$jdBody = @{
    jd_text = $jdText
    max_keywords = 20
} | ConvertTo-Json -Depth 4
$jd = Invoke-RestMethod -Method Post -Uri "$BaseUrl/jd/analyze" -ContentType "application/json" -Body $jdBody
[pscustomobject]@{
    source_type = $jd.source_type
    skill_count = $jd.skill_count
    top_skill = $jd.skills[0].name
    keyword_count = $jd.keywords.Count
    category_count = @($jd.skills_by_category.PSObject.Properties).Count
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/resume/analyze"
$resumeText = @(
    "Project: LLM JD Resume Matching RAG Agent"
    "Implemented a FastAPI backend with REST API, upload, chunking, Chroma vector database and RAG chat."
    "Designed Agent tool calling workflow for JD analysis, resume analysis and gap planning."
    "Added Docker, metrics, logs, rate limiting, API key auth, Ragas style evaluation and Langfuse-ready tracing fields."
) -join "`n"
$resumeBody = @{
    resume_text = $resumeText
    max_keywords = 20
} | ConvertTo-Json -Depth 4
$resume = Invoke-RestMethod -Method Post -Uri "$BaseUrl/resume/analyze" -ContentType "application/json" -Body $resumeBody
[pscustomobject]@{
    source_type = $resume.source_type
    skill_count = $resume.skill_count
    project_count = $resume.projects.Count
    experience_count = $resume.experiences.Count
    top_skill = $resume.skills[0].name
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/match"
$matchBody = @{
    jd_text = $jdText
    resume_text = $resumeText
    max_keywords = 20
} | ConvertTo-Json -Depth 4
$match = Invoke-RestMethod -Method Post -Uri "$BaseUrl/match" -ContentType "application/json" -Body $matchBody
[pscustomobject]@{
    overall_score = $match.overall_score
    level = $match.level
    required_skill_count = $match.required_skill_count
    matched_skill_count = $match.matched_skill_count
    missing_skill_count = $match.missing_skill_count
    category_match_count = $match.category_matches.Count
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/gap-plan"
$gapPlanBody = @{
    jd_text = $jdText
    resume_text = $resumeText
    max_keywords = 20
    weeks = 4
} | ConvertTo-Json -Depth 4
$gapPlan = Invoke-RestMethod -Method Post -Uri "$BaseUrl/gap-plan" -ContentType "application/json" -Body $gapPlanBody
[pscustomobject]@{
    match_score = $gapPlan.match_score
    match_level = $gapPlan.match_level
    missing_skill_count = $gapPlan.missing_skill_count
    priority_gap_count = $gapPlan.priority_gaps.Count
    weekly_plan_count = $gapPlan.weekly_plan.Count
    first_week_focus = $gapPlan.weekly_plan[0].focus
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking ${BaseUrl}/agent/chat"
$agentBody = @{
    message = "What gaps do I have for this JD? Give me week 1 tasks."
    jd_text = $jdText
    resume_text = $resumeText
    max_keywords = 20
    weeks = 4
} | ConvertTo-Json -Depth 4
$agent = Invoke-RestMethod -Method Post -Uri "${BaseUrl}/agent/chat" -ContentType "application/json" -Body $agentBody
[pscustomobject]@{
    framework = $agent.framework
    tool_call_count = $agent.tool_calls.Count
    match_score = $agent.match_score
    missing_skill_count = $agent.missing_skills.Count
    weekly_plan_count = $agent.weekly_plan.Count
    first_tool = $agent.tool_calls[0].name
    last_tool = $agent.tool_calls[-1].name
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/upload"
$readmePath = Join-Path (Split-Path $PSScriptRoot -Parent) "README.md"
$upload = curl.exe -s -X POST "$BaseUrl/upload" -F "file=@$readmePath"
$uploaded = $upload | ConvertFrom-Json
[pscustomobject]@{
    original_filename = $uploaded.original_filename
    saved_filename = $uploaded.saved_filename
    size_bytes = $uploaded.size_bytes
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/uploads"
$uploads = Invoke-RestMethod -Uri "$BaseUrl/uploads"
[pscustomobject]@{
    count = $uploads.count
    latest_file = $uploads.files[0].saved_filename
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/uploads/$($uploaded.saved_filename)/preview"
$preview = Invoke-RestMethod -Uri "$BaseUrl/uploads/$($uploaded.saved_filename)/preview"
[pscustomobject]@{
    saved_filename = $preview.saved_filename
    size_bytes = $preview.size_bytes
    preview_length = $preview.preview.Length
    truncated = $preview.truncated
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/uploads/$($uploaded.saved_filename)/chunks"
$chunks = Invoke-RestMethod -Uri "$BaseUrl/uploads/$($uploaded.saved_filename)/chunks?chunk_size=500&overlap=80"
[pscustomobject]@{
    saved_filename = $chunks.saved_filename
    chunk_size = $chunks.chunk_size
    overlap = $chunks.overlap
    chunk_count = $chunks.chunk_count
    first_chunk_length = $chunks.chunks[0].length
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/uploads/$($uploaded.saved_filename)/embeddings"
$embeddings = Invoke-RestMethod -Uri "$BaseUrl/uploads/$($uploaded.saved_filename)/embeddings?chunk_size=500&overlap=80"
[pscustomobject]@{
    saved_filename = $embeddings.saved_filename
    embedding_model = $embeddings.embedding_model
    embedding_dimension = $embeddings.embedding_dimension
    chunk_count = $embeddings.chunk_count
    first_vector_length = $embeddings.embeddings[0].vector.Count
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/ingest/$($uploaded.saved_filename)"
$ingest = Invoke-RestMethod -Method Post -Uri "$BaseUrl/ingest/$($uploaded.saved_filename)?chunk_size=500&overlap=80"
[pscustomobject]@{
    saved_filename = $ingest.saved_filename
    vector_store = $ingest.vector_store
    collection = $ingest.collection
    chunk_count = $ingest.chunk_count
    ingested_id_count = $ingest.ingested_ids.Count
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/collections"
$collections = Invoke-RestMethod -Uri "$BaseUrl/collections"
[pscustomobject]@{
    vector_store = $collections.vector_store
    collection_count = $collections.collections.Count
    first_collection = $collections.collections[0].name
    first_collection_item_count = $collections.collections[0].count
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/uploads/$($uploaded.saved_filename)/search"
$search = Invoke-RestMethod -Uri "$BaseUrl/uploads/$($uploaded.saved_filename)/search?query=RAG&top_k=3&chunk_size=500&overlap=80"
[pscustomobject]@{
    saved_filename = $search.saved_filename
    query = $search.query
    result_count = $search.results.Count
    top_chunk_index = $search.results[0].chunk_index
    top_score = $search.results[0].score
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/uploads/$($uploaded.saved_filename)/vector-search"
$vectorSearch = Invoke-RestMethod -Uri "$BaseUrl/uploads/$($uploaded.saved_filename)/vector-search?query=RAG&top_k=3"
[pscustomobject]@{
    saved_filename = $vectorSearch.saved_filename
    query = $vectorSearch.query
    collection = $vectorSearch.collection
    result_count = $vectorSearch.results.Count
    top_chunk_index = $vectorSearch.results[0].chunk_index
    top_score = $vectorSearch.results[0].score
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/rag-chat"
$ragBody = @{
    message = "What is RAG?"
    filename = $uploaded.saved_filename
    session_id = "week1-rag-smoke-test"
    top_k = 3
    chunk_size = 500
    overlap = 80
    use_vector_store = $true
} | ConvertTo-Json
$rag = Invoke-RestMethod -Method Post -Uri "$BaseUrl/rag-chat" -ContentType "application/json" -Body $ragBody
[pscustomobject]@{
    session_id = $rag.session_id
    model = $rag.model
    llm_provider = $rag.llm_provider
    retrieval_backend = $rag.retrieval_backend
    filename = $rag.filename
    source_count = $rag.sources.Count
    prompt_length = $rag.rag_prompt.Length
} | ConvertTo-Json -Depth 4

Write-Host "`nChecking $BaseUrl/rag-evaluate"
$evalBody = @{
    message = "What is RAG?"
    filename = $uploaded.saved_filename
    session_id = "week1-rag-eval-smoke-test"
    top_k = 3
    chunk_size = 500
    overlap = 80
    min_score = 0.2
    use_vector_store = $true
} | ConvertTo-Json
$eval = Invoke-RestMethod -Method Post -Uri "$BaseUrl/rag-evaluate" -ContentType "application/json" -Body $evalBody
[pscustomobject]@{
    passed = $eval.passed
    source_count = $eval.source_count
    top_score = $eval.top_score
    prompt_length = $eval.prompt_length
    check_count = $eval.checks.Count
} | ConvertTo-Json -Depth 4

Write-Host "`nSmoke test completed."
