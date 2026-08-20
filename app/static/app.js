const state = {
  files: [],
  selectedFile: null,
  jdFile: null,
  resumeFile: null,
  latestGapPlan: null,
};

const dom = {
  apiKeyInput: document.querySelector("#apiKeyInput"),
  errorBox: document.querySelector("#errorBox"),
  serviceStatus: document.querySelector("#serviceStatus"),
  serviceText: document.querySelector("#serviceText"),
  jdFileInput: document.querySelector("#jdFileInput"),
  jdUploadButton: document.querySelector("#jdUploadButton"),
  jdSourceName: document.querySelector("#jdSourceName"),
  resumeFileInput: document.querySelector("#resumeFileInput"),
  resumeUploadButton: document.querySelector("#resumeUploadButton"),
  resumeSourceName: document.querySelector("#resumeSourceName"),
  fileInput: document.querySelector("#fileInput"),
  uploadButton: document.querySelector("#uploadButton"),
  refreshFilesButton: document.querySelector("#refreshFilesButton"),
  selectedFilename: document.querySelector("#selectedFilename"),
  fileList: document.querySelector("#fileList"),
  fileSizeValue: document.querySelector("#fileSizeValue"),
  chunkCountValue: document.querySelector("#chunkCountValue"),
  vectorStoreValue: document.querySelector("#vectorStoreValue"),
  ragSourceCountValue: document.querySelector("#ragSourceCountValue"),
  previewButton: document.querySelector("#previewButton"),
  chunksButton: document.querySelector("#chunksButton"),
  ingestButton: document.querySelector("#ingestButton"),
  documentPreview: document.querySelector("#documentPreview"),
  ragQuestion: document.querySelector("#ragQuestion"),
  vectorSearchButton: document.querySelector("#vectorSearchButton"),
  ragChatButton: document.querySelector("#ragChatButton"),
  ragAnswer: document.querySelector("#ragAnswer"),
  jdText: document.querySelector("#jdText"),
  resumeText: document.querySelector("#resumeText"),
  weeksInput: document.querySelector("#weeksInput"),
  sampleButton: document.querySelector("#sampleButton"),
  clearButton: document.querySelector("#clearButton"),
  runButton: document.querySelector("#runButton"),
  agentMessage: document.querySelector("#agentMessage"),
  agentButton: document.querySelector("#agentButton"),
  agentReply: document.querySelector("#agentReply"),
  toolCalls: document.querySelector("#toolCalls"),
  workspaceTabButtons: document.querySelectorAll("[data-workspace-tab]"),
  workspacePanes: document.querySelectorAll("[data-workspace-pane]"),
  resultTabButtons: document.querySelectorAll("[data-result-tab]"),
  resultPanes: document.querySelectorAll("[data-result-pane]"),
};

const levelLabels = {
  strong_match: "高匹配",
  partial_match: "部分匹配",
  weak_match: "弱匹配",
  large_gap: "差距较大",
};

const extractorLabels = {
  llm: "LLM",
  llm_combined: "联合LLM",
  rule: "规则",
  rule_fallback: "规则兜底",
};

const categoryLabels = {
  backend_engineering: "后端工程",
  rag_knowledge_base: "RAG/知识库",
  agent_workflow: "Agent/工作流",
  prompt_model_api: "Prompt/模型 API",
  evaluation_observability: "评测/可观测性",
  business_landing: "业务落地",
  llm_extracted: "大模型抽取技能",
};

const toolLabels = {
  jd_analyze: "JD分析",
  resume_analyze: "简历分析",
  jd_resume_analyze: "JD+简历分析",
  gap_plan: "生成计划",
  rag_chat: "RAG检索",
  compose_reply: "汇总回复",
};

const sampleJD = [
  "岗位职责：",
  "1. 负责大模型应用后端开发，建设企业知识库问答、JD 简历匹配和智能体工作流。",
  "2. 设计 RAG 检索链路，包括文档切分、Embedding、Chroma/Qdrant 向量库和重排。",
  "3. 接入 OpenAI-compatible API，沉淀 Prompt 模板，支持评测、日志、指标和部署。",
  "任职要求：",
  "熟悉 Python、FastAPI、Docker、REST API、Agent、Tool Calling、LangGraph、Ragas、Langfuse。",
].join("\n");

const sampleResume = [
  "项目：大模型 JD 简历匹配 RAG-Agent",
  "使用 FastAPI 实现 REST API、文件上传、文档切分、Chroma 向量数据库、RAG 问答和 Swagger 文档。",
  "实现 JD 分析、简历分析、匹配度计算和技能差距计划，加入 API Key 鉴权、限流、日志、metrics 和 smoke test。",
  "当前已完成 Chroma 入库、vector-search、rag-chat、rag-evaluate、match 和 gap-plan。",
].join("\n");

function setText(selector, value) {
  document.querySelector(selector).textContent = value;
}

function clearNode(node) {
  node.replaceChildren();
}

function activateWorkspaceTab(name) {
  dom.workspaceTabButtons.forEach((button) => {
    button.classList.toggle("active", button.dataset.workspaceTab === name);
  });
  dom.workspacePanes.forEach((pane) => {
    pane.classList.toggle("active", pane.dataset.workspacePane === name);
  });
}

function activateResultTab(name) {
  dom.resultTabButtons.forEach((button) => {
    button.classList.toggle("active", button.dataset.resultTab === name);
  });
  dom.resultPanes.forEach((pane) => {
    pane.classList.toggle("active", pane.dataset.resultPane === name);
  });
}

function showError(message) {
  dom.errorBox.textContent = message;
  dom.errorBox.classList.remove("hidden");
}

function hideError() {
  dom.errorBox.textContent = "";
  dom.errorBox.classList.add("hidden");
}

function getHeaders(contentType = "application/json") {
  const headers = {};
  if (contentType) {
    headers["Content-Type"] = contentType;
  }
  const apiKey = dom.apiKeyInput.value.trim();
  if (apiKey) {
    headers["X-API-Key"] = apiKey;
  }
  return headers;
}

async function readApiError(response) {
  try {
    const data = await response.json();
    return data.detail || "请求失败";
  } catch {
    return "请求失败";
  }
}

async function apiJson(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    throw new Error(await readApiError(response));
  }
  return response.json();
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) {
    return "--";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function requireSelectedFile() {
  if (!state.selectedFile) {
    throw new Error("请先上传或选择一个文件。");
  }
  return state.selectedFile.saved_filename;
}

function getFileDisplayName(file) {
  return file?.display_name || file?.original_filename || file?.saved_filename || "未选择";
}

function getShortSavedName(filename) {
  if (!filename || filename.length <= 18) {
    return filename || "";
  }
  return `${filename.slice(0, 8)}...${filename.slice(-7)}`;
}

function setBusy(button, busyText, isBusy) {
  if (!button.dataset.defaultText) {
    button.dataset.defaultText = button.textContent;
  }
  button.disabled = isBusy;
  button.textContent = isBusy ? busyText : button.dataset.defaultText;
}

function createChip(label, kind = "matched") {
  const chip = document.createElement("span");
  chip.className = `chip ${kind}`;
  chip.textContent = label;
  return chip;
}

function renderChips(selector, values, kind) {
  const node = document.querySelector(selector);
  clearNode(node);
  if (!values || values.length === 0) {
    const empty = document.createElement("span");
    empty.className = "empty";
    empty.textContent = "暂无";
    node.append(empty);
    return;
  }
  values.forEach((value) => node.append(createChip(value, kind)));
}

function createList(items) {
  const list = document.createElement("ul");
  list.className = "sublist";
  items.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    list.append(li);
  });
  return list;
}

function renderPriorityGaps(gaps) {
  const node = document.querySelector("#priorityGaps");
  clearNode(node);
  if (!gaps || gaps.length === 0) {
    const empty = document.createElement("span");
    empty.className = "empty";
    empty.textContent = "暂无明确缺口";
    node.append(empty);
    return;
  }

  gaps.forEach((gap) => {
    const item = document.createElement("article");
    item.className = "item";

    const title = document.createElement("div");
    title.className = "item-title";
    const name = document.createElement("strong");
    name.textContent = categoryLabels[gap.category] || gap.category;
    const priority = document.createElement("span");
    priority.textContent = `P${gap.priority}`;
    title.append(name, priority);

    const reason = document.createElement("p");
    reason.textContent = gap.reason;

    item.append(title, reason, createList(gap.missing_skills || []));
    node.append(item);
  });
}

function renderWeeklyPlan(plan) {
  const node = document.querySelector("#weeklyPlan");
  clearNode(node);
  if (!plan || plan.length === 0) {
    const empty = document.createElement("span");
    empty.className = "empty";
    empty.textContent = "暂无计划";
    node.append(empty);
    return;
  }

  plan.forEach((week) => {
    const item = document.createElement("article");
    item.className = "item";

    const title = document.createElement("div");
    title.className = "item-title";
    const name = document.createElement("strong");
    name.textContent = `第 ${week.week} 周：${week.focus}`;
    const skillCount = document.createElement("span");
    skillCount.textContent = `${(week.target_skills || []).length} skills`;
    title.append(name, skillCount);

    item.append(title);
    item.append(createList(week.tasks || []));
    item.append(createList(week.deliverables || []));
    node.append(item);
  });
}

function renderActions(selector, actions) {
  const node = document.querySelector(selector);
  clearNode(node);
  if (!actions || actions.length === 0) {
    const item = document.createElement("li");
    item.textContent = "暂无";
    node.append(item);
    return;
  }
  actions.forEach((action) => {
    const item = document.createElement("li");
    item.textContent = action;
    node.append(item);
  });
}

function renderGapResult(data) {
  state.latestGapPlan = data;
  const matched = data.match?.matched_skills || [];
  const missing = data.match?.missing_skills || [];
  const weeklyPlan = data.weekly_plan || [];
  const priorityGaps = data.priority_gaps || [];
  const jdExtractor = data.match?.jd_analysis?.extractor || "--";
  const resumeExtractor = data.match?.resume_analysis?.extractor || "--";
  const planExtractor = data.plan_extractor || "--";

  setText("#scoreValue", `${data.match_score ?? "--"}`);
  setText("#levelValue", levelLabels[data.match_level] || data.match_level || "已生成");
  setText("#matchedCount", matched.length);
  setText("#missingCount", missing.length);
  setText("#planCount", weeklyPlan.length);
  setText("#gapCount", missing.length);
  setText("#coveredCount", matched.length);
  setText("#priorityCount", priorityGaps.length);
  setText("#weekCount", weeklyPlan.length);
  setText("#jdExtractorValue", extractorLabels[jdExtractor] || jdExtractor);
  setText("#resumeExtractorValue", extractorLabels[resumeExtractor] || resumeExtractor);
  setText("#planSourceValue", extractorLabels[planExtractor] || planExtractor);

  renderChips("#missingSkills", missing, "missing");
  renderChips("#matchedSkills", matched, "matched");
  renderPriorityGaps(priorityGaps);
  renderWeeklyPlan(weeklyPlan);
  renderActions("#projectActions", data.project_actions || []);
  renderActions("#resumeActions", data.resume_actions || []);
}

function selectFile(file) {
  state.selectedFile = file;
  dom.selectedFilename.textContent = file ? getFileDisplayName(file) : "未选择";
  dom.selectedFilename.title = file ? file.saved_filename : "";
  dom.fileSizeValue.textContent = file ? formatBytes(file.size_bytes) : "--";
  dom.chunkCountValue.textContent = "--";
  dom.vectorStoreValue.textContent = "--";
  dom.ragSourceCountValue.textContent = "--";
  dom.documentPreview.value = "";
  dom.ragAnswer.textContent = "等待 RAG 问答结果";
  renderFileList();
}

async function loadFilePreviewIntoTextarea(file, textarea, sourceNode) {
  const data = await apiJson(`/uploads/${encodeURIComponent(file.saved_filename)}/preview`);
  textarea.value = data.preview;
  sourceNode.textContent = getFileDisplayName(file);
  sourceNode.title = file.saved_filename;
  return data;
}

function renderFileList() {
  clearNode(dom.fileList);
  if (!state.files.length) {
    const empty = document.createElement("span");
    empty.className = "empty";
    empty.textContent = "暂无上传文件";
    dom.fileList.append(empty);
    return;
  }

  state.files.forEach((file) => {
    const item = document.createElement("button");
    item.className = "file-item";
    item.type = "button";
    if (state.selectedFile?.saved_filename === file.saved_filename) {
      item.classList.add("active");
    }

    const name = document.createElement("strong");
    name.textContent = getFileDisplayName(file);
    name.title = file.saved_filename;
    const meta = document.createElement("span");
    const savedId = getShortSavedName(file.saved_filename);
    meta.textContent = `${file.extension} · ${formatBytes(file.size_bytes)} · id: ${savedId}`;
    item.append(name, meta);
    item.addEventListener("click", () => selectFile(file));
    dom.fileList.append(item);
  });
}

async function refreshFiles() {
  hideError();
  try {
    const data = await apiJson("/uploads");
    state.files = data.files || [];
    const selectedName = state.selectedFile?.saved_filename;
    const selected = state.files.find((file) => file.saved_filename === selectedName);
    if (selected) {
      selectFile(selected);
    } else if (state.files.length > 0) {
      selectFile(state.files[0]);
    } else {
      selectFile(null);
    }
  } catch (error) {
    showError(error.message);
  }
}

async function uploadFile() {
  hideError();
  const file = dom.fileInput.files[0];
  if (!file) {
    showError("请先选择一个文件。");
    return;
  }

  setBusy(dom.uploadButton, "上传中", true);
  try {
    const formData = new FormData();
    formData.append("file", file);
    const headers = getHeaders(null);
    const data = await apiJson("/upload", {
      method: "POST",
      headers,
      body: formData,
    });
    await refreshFiles();
    const uploaded = state.files.find((item) => item.saved_filename === data.saved_filename);
    if (uploaded) {
      selectFile(uploaded);
    }
    activateWorkspaceTab("rag");
    dom.documentPreview.value = JSON.stringify(data, null, 2);
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(dom.uploadButton, "上传中", false);
  }
}

async function uploadRoleFile(role) {
  hideError();
  const isJD = role === "jd";
  const input = isJD ? dom.jdFileInput : dom.resumeFileInput;
  const button = isJD ? dom.jdUploadButton : dom.resumeUploadButton;
  const textarea = isJD ? dom.jdText : dom.resumeText;
  const sourceNode = isJD ? dom.jdSourceName : dom.resumeSourceName;
  const file = input.files[0];

  if (!file) {
    showError(isJD ? "请先选择 JD 文件。" : "请先选择简历文件。");
    return;
  }

  setBusy(button, "上传中", true);
  try {
    const formData = new FormData();
    formData.append("file", file);
    const uploaded = await apiJson("/upload", {
      method: "POST",
      headers: getHeaders(null),
      body: formData,
    });
    await refreshFiles();
    const savedFile = state.files.find((item) => item.saved_filename === uploaded.saved_filename) || uploaded;
    if (isJD) {
      state.jdFile = savedFile;
    } else {
      state.resumeFile = savedFile;
    }
    await loadFilePreviewIntoTextarea(savedFile, textarea, sourceNode);
    activateWorkspaceTab("match");
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(button, "上传中", false);
  }
}

async function previewSelectedFile() {
  hideError();
  try {
    const filename = requireSelectedFile();
    setBusy(dom.previewButton, "预览中", true);
    const data = await apiJson(`/uploads/${encodeURIComponent(filename)}/preview`);
    dom.documentPreview.value = data.preview;
    dom.fileSizeValue.textContent = formatBytes(data.size_bytes);
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(dom.previewButton, "预览中", false);
  }
}

async function chunkSelectedFile() {
  hideError();
  try {
    const filename = requireSelectedFile();
    setBusy(dom.chunksButton, "切分中", true);
    const data = await apiJson(`/uploads/${encodeURIComponent(filename)}/chunks?chunk_size=500&overlap=80`);
    dom.chunkCountValue.textContent = data.chunk_count;
    dom.documentPreview.value = (data.chunks || [])
      .slice(0, 5)
      .map((chunk) => `[chunk ${chunk.index} | ${chunk.length} chars]\n${chunk.text}`)
      .join("\n\n---\n\n");
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(dom.chunksButton, "切分中", false);
  }
}

async function ingestSelectedFile() {
  hideError();
  try {
    const filename = requireSelectedFile();
    setBusy(dom.ingestButton, "入库中", true);
    const data = await apiJson(`/ingest/${encodeURIComponent(filename)}?chunk_size=500&overlap=80`, {
      method: "POST",
      headers: getHeaders(),
    });
    dom.chunkCountValue.textContent = data.chunk_count;
    dom.vectorStoreValue.textContent = data.vector_store;
    dom.documentPreview.value = JSON.stringify({
      saved_filename: data.saved_filename,
      vector_store: data.vector_store,
      collection: data.collection,
      chunk_count: data.chunk_count,
      ingested_id_count: data.ingested_ids.length,
    }, null, 2);
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(dom.ingestButton, "入库中", false);
  }
}

function renderSearchResults(results) {
  if (!results || results.length === 0) {
    return "没有检索到结果。";
  }
  return results.map((item) => (
    [
      `[Top ${item.rank} | relevance=${item.relevance || "unknown"} | score=${item.score} | embedding=${item.embedding_score ?? "--"} | keywords=${item.keyword_overlap ?? 0} | chunk=${item.chunk_index}]`,
      item.matched_keywords?.length ? `命中关键词：${item.matched_keywords.join(", ")}` : "命中关键词：无",
      item.score_note ? `说明：${item.score_note}` : "",
      item.text,
    ].filter(Boolean).join("\n")
  )).join("\n\n---\n\n");
}

async function runVectorSearch() {
  hideError();
  const query = dom.ragQuestion.value.trim();
  if (!query) {
    showError("请先输入 RAG 问题。");
    return;
  }

  try {
    const filename = requireSelectedFile();
    setBusy(dom.vectorSearchButton, "检索中", true);
    const data = await apiJson(
      `/uploads/${encodeURIComponent(filename)}/vector-search?query=${encodeURIComponent(query)}&top_k=3`
    );
    dom.ragSourceCountValue.textContent = data.result_count;
    dom.documentPreview.value = renderSearchResults(data.results || []);
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(dom.vectorSearchButton, "检索中", false);
  }
}

async function runRagChat() {
  hideError();
  const query = dom.ragQuestion.value.trim();
  if (!query) {
    showError("请先输入 RAG 问题。");
    return;
  }

  try {
    const filename = requireSelectedFile();
    setBusy(dom.ragChatButton, "问答中", true);
    const data = await apiJson("/rag-chat", {
      method: "POST",
      headers: getHeaders(),
      body: JSON.stringify({
        message: query,
        filename,
        session_id: "ui-rag-session",
        top_k: 3,
        chunk_size: 500,
        overlap: 80,
        use_vector_store: true,
      }),
    });
    dom.ragSourceCountValue.textContent = (data.sources || []).length;
    dom.vectorStoreValue.textContent = data.retrieval_backend;
    dom.ragAnswer.textContent = data.reply;
    dom.documentPreview.value = renderSearchResults(data.sources || []);
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(dom.ragChatButton, "问答中", false);
  }
}

async function runGapPlan() {
  hideError();
  const jd = dom.jdText.value.trim();
  const resume = dom.resumeText.value.trim();
  const weeks = Number(dom.weeksInput.value || 4);

  if (!jd || !resume) {
    showError("JD 和简历都需要填写。");
    return;
  }

  setBusy(dom.runButton, "生成中", true);
  try {
    const data = await apiJson("/gap-plan", {
      method: "POST",
      headers: getHeaders(),
      body: JSON.stringify({
        jd_text: jd,
        resume_text: resume,
        max_keywords: 20,
        weeks,
      }),
    });
    renderGapResult(data);
    activateResultTab("plan");
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(dom.runButton, "生成中", false);
  }
}

function renderToolCalls(toolCalls) {
  clearNode(dom.toolCalls);
  if (!toolCalls || toolCalls.length === 0) {
    const empty = document.createElement("span");
    empty.className = "empty";
    empty.textContent = "暂无工具调用";
    dom.toolCalls.append(empty);
    return;
  }

  toolCalls.forEach((call) => {
    const item = document.createElement("article");
    item.className = "tool-item";
    const title = document.createElement("div");
    title.className = "tool-title";
    const name = document.createElement("strong");
    name.textContent = toolLabels[call.name] || call.name;
    name.title = call.name;
    const status = document.createElement("span");
    status.textContent = call.status;
    title.append(name, status);

    const summary = document.createElement("p");
    summary.textContent = call.summary || call.reason || "";
    item.append(title, summary);
    dom.toolCalls.append(item);
  });
}

async function runAgentChat() {
  hideError();
  const message = dom.agentMessage.value.trim();
  const jd = dom.jdText.value.trim();
  const resume = dom.resumeText.value.trim();
  const weeks = Number(dom.weeksInput.value || 4);

  if (!message) {
    showError("请先输入 Agent 问题。");
    return;
  }
  if (!jd || !resume) {
    showError("运行 Agent 前需要先上传或填写 JD 和简历。");
    activateWorkspaceTab("match");
    return;
  }

  setBusy(dom.agentButton, "运行中", true);
  try {
    const payload = {
      message,
      jd_text: jd || null,
      resume_text: resume || null,
      weeks,
      max_keywords: 20,
      top_k: 3,
    };
    if (state.selectedFile) {
      payload.filename = state.selectedFile.saved_filename;
    }

    const data = await apiJson("/agent/chat", {
      method: "POST",
      headers: getHeaders(),
      body: JSON.stringify(payload),
    });
    dom.agentReply.textContent = data.reply;
    renderToolCalls(data.tool_calls || []);
    if (data.gap_plan) {
      renderGapResult(data.gap_plan);
      activateResultTab("plan");
    }
    if (data.rag_chat) {
      dom.ragAnswer.textContent = data.rag_chat.reply;
      dom.ragSourceCountValue.textContent = (data.rag_chat.sources || []).length;
      dom.vectorStoreValue.textContent = data.rag_chat.retrieval_backend;
      dom.documentPreview.value = renderSearchResults(data.rag_chat.sources || []);
    }
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(dom.agentButton, "运行中", false);
  }
}

async function checkService() {
  try {
    const response = await fetch("/ready");
    const data = await response.json();
    dom.serviceStatus.className = `status-dot ${response.ok ? "ready" : "down"}`;
    dom.serviceText.textContent = data.status || "not_ready";
  } catch {
    dom.serviceStatus.className = "status-dot down";
    dom.serviceText.textContent = "down";
  }
}

function fillSamples() {
  dom.jdText.value = sampleJD;
  dom.resumeText.value = sampleResume;
  dom.agentMessage.value = "我和这个岗位差距在哪里？请给我第一周任务。";
  dom.ragQuestion.value = "这个项目的 RAG 链路包含哪些步骤？";
  dom.jdSourceName.textContent = "演示 JD";
  dom.resumeSourceName.textContent = "演示简历";
  hideError();
}

function clearInputs() {
  state.jdFile = null;
  state.resumeFile = null;
  state.latestGapPlan = null;
  dom.jdText.value = "";
  dom.resumeText.value = "";
  dom.agentMessage.value = "";
  dom.ragQuestion.value = "";
  dom.jdSourceName.textContent = "未上传";
  dom.resumeSourceName.textContent = "未上传";
  dom.agentReply.textContent = "等待 Agent 回复";
  dom.ragAnswer.textContent = "等待 RAG 问答结果";
  dom.documentPreview.value = "";
  dom.jdFileInput.value = "";
  dom.resumeFileInput.value = "";
  dom.fileInput.value = "";
  setText("#scoreValue", "--");
  setText("#levelValue", "等待分析");
  setText("#matchedCount", "--");
  setText("#missingCount", "--");
  setText("#planCount", "--");
  setText("#gapCount", "0");
  setText("#coveredCount", "0");
  setText("#priorityCount", "0");
  setText("#weekCount", "0");
  setText("#jdExtractorValue", "--");
  setText("#resumeExtractorValue", "--");
  setText("#planSourceValue", "--");
  renderChips("#missingSkills", [], "missing");
  renderChips("#matchedSkills", [], "matched");
  renderPriorityGaps([]);
  renderWeeklyPlan([]);
  renderActions("#projectActions", []);
  renderActions("#resumeActions", []);
  renderToolCalls([]);
  hideError();
}

dom.jdUploadButton.addEventListener("click", () => uploadRoleFile("jd"));
dom.resumeUploadButton.addEventListener("click", () => uploadRoleFile("resume"));
dom.uploadButton.addEventListener("click", uploadFile);
dom.refreshFilesButton.addEventListener("click", refreshFiles);
dom.previewButton.addEventListener("click", previewSelectedFile);
dom.chunksButton.addEventListener("click", chunkSelectedFile);
dom.ingestButton.addEventListener("click", ingestSelectedFile);
dom.vectorSearchButton.addEventListener("click", runVectorSearch);
dom.ragChatButton.addEventListener("click", runRagChat);
dom.sampleButton.addEventListener("click", fillSamples);
dom.clearButton.addEventListener("click", clearInputs);
dom.runButton.addEventListener("click", runGapPlan);
dom.agentButton.addEventListener("click", runAgentChat);
dom.workspaceTabButtons.forEach((button) => {
  button.addEventListener("click", () => activateWorkspaceTab(button.dataset.workspaceTab));
});
dom.resultTabButtons.forEach((button) => {
  button.addEventListener("click", () => activateResultTab(button.dataset.resultTab));
});

renderChips("#missingSkills", [], "missing");
renderChips("#matchedSkills", [], "matched");
renderPriorityGaps([]);
renderWeeklyPlan([]);
renderActions("#projectActions", []);
renderActions("#resumeActions", []);
renderToolCalls([]);
checkService();
refreshFiles();
