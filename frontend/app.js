/**
 * DocIntel — Frontend Application
 * Vanilla JavaScript — no framework dependencies
 */

'use strict';

// ── API client ────────────────────────────────────────────────────────────────

const API_BASE = '';

async function apiFetch(path, options = {}) {
  const url = API_BASE + path;
  const resp = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const err = await resp.json();
      detail = err.detail || err.message || detail;
    } catch (_) {}
    throw new Error(detail);
  }
  return resp.json();
}

// ── State ─────────────────────────────────────────────────────────────────────

const state = {
  documents: [],
  selectedDocId: null,
  currentMode: 'qa',
  chatHistory: [],   // { role, content }
  debugEnabled: false,
  lastCitations: [],
  lastDebug: null,
};

// ── DOM refs ──────────────────────────────────────────────────────────────────

const $ = id => document.getElementById(id);

const dom = {
  statusDot:       $('status-dot'),
  statusText:      $('status-text'),
  docList:         $('doc-list'),
  docEmpty:        $('doc-empty'),
  docCount:        $('doc-count'),
  uploadZone:      $('upload-zone'),
  fileInput:       $('file-input'),
  btnIndexAll:     $('btn-index-all'),
  btnRefreshDocs:  $('btn-refresh-docs'),
  indexProgress:   $('index-progress'),
  progressLabel:   $('progress-label'),
  progressBar:     $('progress-bar-fill'),
  chatMessages:    $('chat-messages'),
  chatWelcome:     $('chat-welcome'),
  chatInput:       $('chat-input'),
  btnSend:         $('btn-send'),
  sourcesPanel:    $('sources-panel'),
  sourcesList:     $('sources-list'),
  btnCloseSources: $('btn-close-sources'),
  previewOverlay:  $('source-preview-overlay'),
  previewDocName:  $('preview-doc-name'),
  previewMeta:     $('preview-meta'),
  previewText:     $('preview-text'),
  btnClosePreview: $('btn-close-preview'),
  btnClearChat:    $('btn-clear-chat'),
  btnDebugToggle:  $('btn-debug-toggle'),
  panelDebug:      $('panel-debug'),
  debugContent:    $('debug-content'),
  btnCloseDebug:   $('btn-close-debug'),
  chkDebugMode:    $('chk-debug-mode'),
  appLayout:       $('app-layout'),
  // Mode tabs
  tabQa:           $('tab-qa'),
  tabSummarize:    $('tab-summarize'),
  tabExtract:      $('tab-extract'),
  tabCompare:      $('tab-compare'),
  // Mode controls
  controlsSummarize: $('controls-summarize'),
  controlsExtract:   $('controls-extract'),
  controlsCompare:   $('controls-compare'),
  chatInputBar:      $('chat-input-bar'),
  // Mode selects
  selectSummarizeDoc: $('select-summarize-doc'),
  selectExtractDoc:   $('select-extract-doc'),
  selectCompareDocA:  $('select-compare-doc-a'),
  selectCompareDocB:  $('select-compare-doc-b'),
  btnSummarize:       $('btn-summarize'),
  btnExtract:         $('btn-extract'),
  btnCompare:         $('btn-compare'),
  toastContainer:     $('toast-container'),
  inputHint:          $('input-hint'),
};

// ── Toast notifications ───────────────────────────────────────────────────────

function showToast(message, type = 'info', duration = 3500) {
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  dom.toastContainer.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transition = 'opacity 300ms';
    setTimeout(() => toast.remove(), 300);
  }, duration);
}

// ── Health check ──────────────────────────────────────────────────────────────

async function checkHealth() {
  try {
    const h = await apiFetch('/api/health');
    const ok = h.status === 'ok';
    const warn = h.status === 'degraded';
    dom.statusDot.className = 'status-dot ' + (ok ? 'ok' : warn ? 'warn' : 'error');

    const llmStatus = h.components?.llm?.status;
    const embedStatus = h.components?.embedding?.status;

    if (ok) {
      dom.statusText.textContent = 'All systems ready';
    } else if (warn || llmStatus === 'unavailable' || embedStatus === 'unavailable') {
      const missing = [];
      if (llmStatus !== 'ok') missing.push('LLM');
      if (embedStatus !== 'ok') missing.push('Embeddings');
      dom.statusText.textContent = `Degraded — ${missing.join(', ')} unavailable`;
      showToast(
        `⚠️ Some AI models are unavailable. Run 'ollama pull <model>' to fix.`,
        'warning', 6000
      );
    } else {
      dom.statusText.textContent = 'Error — check Ollama';
    }
  } catch {
    dom.statusDot.className = 'status-dot error';
    dom.statusText.textContent = 'Ollama unreachable';
    showToast('Cannot connect to backend. Is the server running?', 'error', 5000);
  }
}

// ── Document list ─────────────────────────────────────────────────────────────

async function loadDocuments() {
  try {
    const data = await apiFetch('/api/documents');
    state.documents = data.documents || [];
    renderDocumentList();
    updateDocumentSelects();
  } catch (err) {
    showToast('Failed to load documents: ' + err.message, 'error');
  }
}

function renderDocumentList() {
  const docs = state.documents;
  dom.docCount.textContent = docs.length;

  if (!docs.length) {
    dom.docEmpty.classList.remove('hidden');
    dom.docList.querySelectorAll('.doc-item').forEach(el => el.remove());
    return;
  }
  dom.docEmpty.classList.add('hidden');

  // Re-render all items
  dom.docList.querySelectorAll('.doc-item').forEach(el => el.remove());

  docs.forEach(doc => {
    const el = document.createElement('div');
    el.className = 'doc-item' + (state.selectedDocId === doc.document_id ? ' selected' : '');
    el.dataset.docId = doc.document_id;

    const statusBadge = `<span class="doc-status-badge ${doc.status}">${doc.status}</span>`;
    const chunks = doc.chunk_count ? `<span class="doc-item-chunks">${doc.chunk_count} chunks</span>` : '';

    el.innerHTML = `
      <span class="doc-item-name" title="${escapeHtml(doc.document_name)}">${escapeHtml(doc.document_name)}</span>
      <div class="doc-item-meta">
        ${statusBadge}
        ${chunks}
      </div>
      <button class="doc-item-delete" title="Delete document" data-doc-id="${doc.document_id}">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>
        </svg>
      </button>
    `;

    el.addEventListener('click', (e) => {
      if (e.target.closest('.doc-item-delete')) return;
      selectDocument(doc.document_id);
    });

    el.querySelector('.doc-item-delete').addEventListener('click', (e) => {
      e.stopPropagation();
      deleteDocument(doc.document_id, doc.document_name);
    });

    dom.docList.appendChild(el);
  });
}

function selectDocument(docId) {
  state.selectedDocId = state.selectedDocId === docId ? null : docId;
  renderDocumentList();
}

function updateDocumentSelects() {
  const indexedDocs = state.documents.filter(d => d.status === 'indexed');

  [dom.selectSummarizeDoc, dom.selectExtractDoc, dom.selectCompareDocA, dom.selectCompareDocB].forEach(sel => {
    const current = sel.value;
    while (sel.options.length > 1) sel.remove(1);
    indexedDocs.forEach(doc => {
      const opt = document.createElement('option');
      opt.value = doc.document_id;
      opt.textContent = doc.document_name;
      sel.appendChild(opt);
    });
    if (current) sel.value = current;
  });
}

// ── Upload ────────────────────────────────────────────────────────────────────

async function uploadFile(file) {
  const formData = new FormData();
  formData.append('file', file);

  const resp = await fetch('/api/documents/upload', {
    method: 'POST',
    body: formData,
  });

  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.detail || `Upload failed: HTTP ${resp.status}`);
  }

  return resp.json();
}

async function handleFiles(files) {
  const fileArray = Array.from(files);
  if (!fileArray.length) return;

  for (const file of fileArray) {
    showToast(`Uploading ${file.name}...`, 'info', 2000);
    try {
      const result = await uploadFile(file);
      showToast(`✓ ${result.document_name} uploaded`, 'success');
    } catch (err) {
      showToast(`✗ ${file.name}: ${err.message}`, 'error', 5000);
    }
  }

  await loadDocuments();
}

// ── Indexing ──────────────────────────────────────────────────────────────────

async function indexAllDocuments() {
  const pending = state.documents.filter(d => d.status !== 'indexed');
  if (!pending.length) {
    showToast('All documents are already indexed.', 'info');
    return;
  }

  dom.indexProgress.classList.remove('hidden');
  dom.btnIndexAll.disabled = true;

  let done = 0;
  for (const doc of pending) {
    dom.progressLabel.textContent = `Indexing ${doc.document_name}...`;
    dom.progressBar.style.width = `${(done / pending.length) * 100}%`;

    try {
      await apiFetch('/api/documents/index', {
        method: 'POST',
        body: JSON.stringify({ document_ids: [doc.document_id] }),
      });
      showToast(`✓ ${doc.document_name} indexed`, 'success', 2000);
    } catch (err) {
      showToast(`✗ ${doc.document_name}: ${err.message}`, 'error', 5000);
    }
    done++;
  }

  dom.progressBar.style.width = '100%';
  await loadDocuments();
  setTimeout(() => {
    dom.indexProgress.classList.add('hidden');
    dom.progressBar.style.width = '0%';
  }, 1000);
  dom.btnIndexAll.disabled = false;
}

async function deleteDocument(docId, docName) {
  if (!confirm(`Delete "${docName}"? This cannot be undone.`)) return;
  try {
    await apiFetch(`/api/documents/${docId}`, { method: 'DELETE' });
    showToast(`Deleted ${docName}`, 'success');
    if (state.selectedDocId === docId) state.selectedDocId = null;
    await loadDocuments();
  } catch (err) {
    showToast('Delete failed: ' + err.message, 'error');
  }
}

// ── Chat ──────────────────────────────────────────────────────────────────────

function addMessage(role, content, citations = [], meta = {}, debugInfo = null) {
  dom.chatWelcome?.classList.add('hidden');

  const msgEl = document.createElement('div');
  msgEl.className = `msg msg-${role}`;

  const bubbleEl = document.createElement('div');
  bubbleEl.className = 'msg-bubble';
  bubbleEl.innerHTML = formatMessage(content);
  msgEl.appendChild(bubbleEl);

  // Citations
  if (citations.length) {
    const citeEl = document.createElement('div');
    citeEl.className = 'msg-citations';
    citations.forEach(c => {
      const chip = document.createElement('button');
      chip.className = 'citation-chip';
      const page = c.page ? ` · p.${c.page}` : '';
      chip.innerHTML = `
        <span class="chip-id">${c.id}</span>
        <span>${escapeHtml(c.document_name)}${escapeHtml(page)}</span>
        <span class="citation-score">${(c.score * 100).toFixed(0)}%</span>
      `;
      chip.addEventListener('click', () => showSourcePreview(c));
      citeEl.appendChild(chip);
    });
    msgEl.appendChild(citeEl);

    // Update sources panel
    state.lastCitations = citations;
    renderSourcesPanel(citations);
  }

  // Metadata row
  if (role === 'assistant' && meta.latency_ms) {
    const metaEl = document.createElement('div');
    metaEl.className = 'msg-meta';
    metaEl.innerHTML = `
      <span class="msg-latency">${meta.latency_ms}ms</span>
      <span>${meta.model || ''}</span>
      ${meta.retrieved_chunks ? `<span>${meta.retrieved_chunks} chunks retrieved</span>` : ''}
    `;
    msgEl.appendChild(metaEl);
  }

  dom.chatMessages.appendChild(msgEl);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;

  // Update debug panel
  if (debugInfo && state.debugEnabled) {
    renderDebugPanel(debugInfo);
  }
}

function addTypingIndicator() {
  const el = document.createElement('div');
  el.className = 'msg msg-assistant';
  el.id = 'typing-indicator';
  el.innerHTML = `
    <div class="typing-indicator">
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
    </div>
  `;
  dom.chatMessages.appendChild(el);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;
}

function removeTypingIndicator() {
  document.getElementById('typing-indicator')?.remove();
}

async function sendMessage() {
  const q = dom.chatInput.value.trim();
  if (!q) return;

  dom.chatInput.value = '';
  dom.chatInput.style.height = 'auto';
  dom.btnSend.disabled = true;

  addMessage('user', q);
  state.chatHistory.push({ role: 'user', content: q });
  addTypingIndicator();

  const docIds = state.selectedDocId ? [state.selectedDocId] : null;

  try {
    const resp = await apiFetch('/api/chat', {
      method: 'POST',
      body: JSON.stringify({
        question: q,
        history: state.chatHistory.slice(-10),
        document_ids: docIds,
        debug: state.debugEnabled,
      }),
    });

    removeTypingIndicator();
    addMessage('assistant', resp.answer, resp.citations || [], resp.metadata || {}, resp.debug);
    state.chatHistory.push({ role: 'assistant', content: resp.answer });

  } catch (err) {
    removeTypingIndicator();
    addMessage('assistant', `⚠️ Error: ${err.message}`);
    showToast('Chat error: ' + err.message, 'error');
  }

  dom.btnSend.disabled = false;
  dom.chatInput.focus();
}

// ── Summarize ─────────────────────────────────────────────────────────────────

async function runSummarize() {
  const docId = dom.selectSummarizeDoc.value;
  if (!docId) { showToast('Select a document first.', 'warning'); return; }

  dom.btnSummarize.disabled = true;
  addMessage('user', `📄 Summarize: ${getDocName(docId)}`);
  addTypingIndicator();

  try {
    const resp = await apiFetch(`/api/documents/${docId}/summarize`, { method: 'POST' });
    removeTypingIndicator();
    addMessage('assistant', resp.summary, [], resp.metadata || {});
  } catch (err) {
    removeTypingIndicator();
    addMessage('assistant', `⚠️ Summarization failed: ${err.message}`);
    showToast('Summarization error: ' + err.message, 'error');
  }
  dom.btnSummarize.disabled = false;
}

// ── Extract ───────────────────────────────────────────────────────────────────

async function runExtract() {
  const docId = dom.selectExtractDoc.value;
  if (!docId) { showToast('Select a document first.', 'warning'); return; }

  const prompt = dom.chatInput.value.trim() ||
    'Extract the main technologies, tools, concepts, and key points mentioned.';

  dom.btnExtract.disabled = true;
  addMessage('user', `🔍 Extract from ${getDocName(docId)}: ${prompt}`);
  addTypingIndicator();

  try {
    const resp = await apiFetch(`/api/documents/${docId}/extract`, {
      method: 'POST',
      body: JSON.stringify({ document_id: docId, extraction_prompt: prompt }),
    });
    removeTypingIndicator();

    const jsonStr = JSON.stringify(resp.extracted, null, 2);
    const content = `**Extracted information:**\n\n\`\`\`json\n${jsonStr}\n\`\`\``;
    addMessage('assistant', content, [], resp.metadata || {});
  } catch (err) {
    removeTypingIndicator();
    addMessage('assistant', `⚠️ Extraction failed: ${err.message}`);
    showToast('Extraction error: ' + err.message, 'error');
  }
  dom.btnExtract.disabled = false;
  dom.chatInput.value = '';
}

// ── Compare ───────────────────────────────────────────────────────────────────

async function runCompare() {
  const docIdA = dom.selectCompareDocA.value;
  const docIdB = dom.selectCompareDocB.value;
  if (!docIdA || !docIdB) { showToast('Select both documents to compare.', 'warning'); return; }
  if (docIdA === docIdB) { showToast('Select two different documents.', 'warning'); return; }

  const aspect = dom.chatInput.value.trim() || 'overall concepts and key differences';

  dom.btnCompare.disabled = true;
  addMessage('user', `⚖️ Compare: ${getDocName(docIdA)} vs ${getDocName(docIdB)}\nAspect: ${aspect}`);
  addTypingIndicator();

  try {
    const resp = await apiFetch('/api/compare', {
      method: 'POST',
      body: JSON.stringify({ document_id_a: docIdA, document_id_b: docIdB, aspect }),
    });
    removeTypingIndicator();
    addMessage('assistant', resp.comparison, resp.citations || [], resp.metadata || {});
  } catch (err) {
    removeTypingIndicator();
    addMessage('assistant', `⚠️ Comparison failed: ${err.message}`);
    showToast('Comparison error: ' + err.message, 'error');
  }
  dom.btnCompare.disabled = false;
  dom.chatInput.value = '';
}

// ── Sources panel ─────────────────────────────────────────────────────────────

function renderSourcesPanel(citations) {
  dom.sourcesList.innerHTML = '';
  citations.forEach(c => {
    const chip = document.createElement('button');
    chip.className = 'citation-chip';
    const page = c.page ? ` — Page ${c.page}` : '';
    chip.innerHTML = `
      <span class="chip-id">${c.id}</span>
      <span>${escapeHtml(c.document_name)}${escapeHtml(page)}</span>
      <span class="citation-score">${(c.score * 100).toFixed(0)}%</span>
    `;
    chip.addEventListener('click', () => showSourcePreview(c));
    dom.sourcesList.appendChild(chip);
  });
  dom.sourcesPanel.classList.remove('hidden');
}

function showSourcePreview(citation) {
  dom.previewDocName.textContent = citation.document_name;
  const page = citation.page ? `Page ${citation.page}` : '';
  const section = citation.section || '';
  const parts = [page, section].filter(Boolean);
  dom.previewMeta.textContent = parts.join(' · ') + (citation.score ? ` · Score: ${(citation.score * 100).toFixed(0)}%` : '');
  dom.previewText.textContent = citation.full_text || citation.text_preview || '(No text available)';
  dom.previewOverlay.classList.remove('hidden');
}

// ── Debug panel ───────────────────────────────────────────────────────────────

function renderDebugPanel(debugInfo) {
  dom.debugContent.innerHTML = '';
  if (!debugInfo || !debugInfo.chunks?.length) {
    dom.debugContent.innerHTML = '<p class="debug-empty">No retrieval data.</p>';
    return;
  }

  const queryEl = document.createElement('div');
  queryEl.className = 'debug-chunk';
  queryEl.innerHTML = `<div class="debug-chunk-doc" style="font-weight:600">Query</div>
    <div class="debug-chunk-preview">${escapeHtml(debugInfo.query)}</div>`;
  dom.debugContent.appendChild(queryEl);

  debugInfo.chunks.forEach(chunk => {
    const el = document.createElement('div');
    el.className = 'debug-chunk';
    const page = chunk.page ? ` · p.${chunk.page}` : '';
    el.innerHTML = `
      <div class="debug-chunk-header">
        <span class="debug-chunk-id">${chunk.id}</span>
        <span class="debug-score">${(chunk.score * 100).toFixed(1)}%</span>
      </div>
      <div class="debug-chunk-doc">${escapeHtml(chunk.document)}${escapeHtml(page)}</div>
      <div class="debug-chunk-preview">${escapeHtml(chunk.text_preview || '')}</div>
    `;
    dom.debugContent.appendChild(el);
  });
}

// ── Mode switching ────────────────────────────────────────────────────────────

function switchMode(mode) {
  state.currentMode = mode;
  ['qa', 'summarize', 'extract', 'compare'].forEach(m => {
    document.getElementById(`tab-${m}`).classList.toggle('active', m === mode);
  });

  dom.controlsSummarize.classList.toggle('hidden', mode !== 'summarize');
  dom.controlsExtract.classList.toggle('hidden', mode !== 'extract');
  dom.controlsCompare.classList.toggle('hidden', mode !== 'compare');
  dom.chatInputBar.classList.toggle('hidden', mode === 'summarize' || mode === 'compare');

  if (mode === 'extract') {
    dom.chatInput.placeholder = 'Describe what to extract (or leave blank for default)...';
    dom.inputHint.textContent = 'Describe what to extract';
  } else {
    dom.chatInput.placeholder = 'Ask a question about your documents...';
    dom.inputHint.textContent = 'Ctrl+Enter to send';
  }
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function formatMessage(content) {
  if (!content) return '';
  // Simple markdown: code blocks, inline code, bold, newlines
  let html = escapeHtml(content);
  // Code blocks (```...```)
  html = html.replace(/```(?:json|python|bash|text)?\n?([\s\S]*?)```/g,
    (_, code) => `<pre><code>${code}</code></pre>`);
  // Inline code
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  // Bold
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  // Citation markers [S1] → styled span
  html = html.replace(/\[S(\d+)\]/g,
    '<span style="font-family:var(--font-mono);font-size:11px;color:var(--color-primary);background:var(--color-primary-dim);padding:1px 4px;border-radius:3px;">[S$1]</span>');
  // Paragraphs
  html = html.split('\n\n').map(p => `<p>${p.replace(/\n/g, '<br>')}</p>`).join('');
  return html;
}

function getDocName(docId) {
  const doc = state.documents.find(d => d.document_id === docId);
  return doc ? doc.document_name : docId;
}

// ── Event listeners ───────────────────────────────────────────────────────────

// Upload zone
dom.uploadZone.addEventListener('click', () => dom.fileInput.click());
dom.uploadZone.addEventListener('dragover', e => {
  e.preventDefault();
  dom.uploadZone.classList.add('drag-over');
});
dom.uploadZone.addEventListener('dragleave', () => dom.uploadZone.classList.remove('drag-over'));
dom.uploadZone.addEventListener('drop', e => {
  e.preventDefault();
  dom.uploadZone.classList.remove('drag-over');
  handleFiles(e.dataTransfer.files);
});
dom.fileInput.addEventListener('change', e => {
  handleFiles(e.target.files);
  e.target.value = '';
});
dom.uploadZone.querySelector('.upload-link')?.addEventListener('click', e => {
  e.stopPropagation();
  dom.fileInput.click();
});

// Index all
dom.btnIndexAll.addEventListener('click', indexAllDocuments);
dom.btnRefreshDocs.addEventListener('click', loadDocuments);

// Send message
dom.btnSend.addEventListener('click', sendMessage);
dom.chatInput.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault();
    if (state.currentMode === 'qa' || state.currentMode === 'extract') sendMessage();
  }
});
dom.chatInput.addEventListener('input', () => {
  // Auto-resize textarea
  dom.chatInput.style.height = 'auto';
  dom.chatInput.style.height = Math.min(dom.chatInput.scrollHeight, 160) + 'px';
  // Enable send button
  dom.btnSend.disabled = !dom.chatInput.value.trim();
});

// Mode tabs
['qa', 'summarize', 'extract', 'compare'].forEach(mode => {
  document.getElementById(`tab-${mode}`).addEventListener('click', () => switchMode(mode));
});

// Workflow buttons
dom.btnSummarize.addEventListener('click', runSummarize);
dom.btnExtract.addEventListener('click', runExtract);
dom.btnCompare.addEventListener('click', runCompare);

// Sources panel
dom.btnCloseSources.addEventListener('click', () => dom.sourcesPanel.classList.add('hidden'));

// Source preview
dom.btnClosePreview.addEventListener('click', () => dom.previewOverlay.classList.add('hidden'));
dom.previewOverlay.addEventListener('click', e => {
  if (e.target === dom.previewOverlay) dom.previewOverlay.classList.add('hidden');
});

// Clear chat
dom.btnClearChat.addEventListener('click', () => {
  state.chatHistory = [];
  state.lastCitations = [];
  dom.chatMessages.innerHTML = '';
  dom.chatMessages.appendChild(dom.chatWelcome);
  dom.chatWelcome.classList.remove('hidden');
  dom.sourcesPanel.classList.add('hidden');
  dom.debugContent.innerHTML = '<p class="debug-empty">Ask a question to see retrieval details.</p>';
});

// Debug panel
dom.btnDebugToggle.addEventListener('click', () => {
  state.debugEnabled = !state.debugEnabled;
  dom.panelDebug.classList.toggle('hidden', !state.debugEnabled);
  dom.appLayout.classList.toggle('debug-open', state.debugEnabled);
  dom.chkDebugMode.checked = state.debugEnabled;
  dom.btnDebugToggle.style.color = state.debugEnabled ? 'var(--color-primary)' : '';
});
dom.chkDebugMode.addEventListener('change', () => {
  state.debugEnabled = dom.chkDebugMode.checked;
  dom.panelDebug.classList.toggle('hidden', !state.debugEnabled);
  dom.appLayout.classList.toggle('debug-open', state.debugEnabled);
  dom.btnDebugToggle.style.color = state.debugEnabled ? 'var(--color-primary)' : '';
});
dom.btnCloseDebug.addEventListener('click', () => {
  state.debugEnabled = false;
  dom.panelDebug.classList.add('hidden');
  dom.appLayout.classList.remove('debug-open');
  dom.chkDebugMode.checked = false;
  dom.btnDebugToggle.style.color = '';
});

// Example questions
document.querySelectorAll('.example-q').forEach(btn => {
  btn.addEventListener('click', () => {
    dom.chatInput.value = btn.dataset.q;
    dom.btnSend.disabled = false;
    dom.chatInput.dispatchEvent(new Event('input'));
    dom.chatInput.focus();
  });
});

// Keyboard shortcut: Escape closes modals
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    dom.previewOverlay.classList.add('hidden');
  }
});

// ── Initialise ────────────────────────────────────────────────────────────────

async function init() {
  await checkHealth();
  await loadDocuments();

  // Periodic health check every 30s
  setInterval(checkHealth, 30000);
  // Refresh doc list every 5s (to pick up indexing status)
  setInterval(loadDocuments, 5000);
}

init();
