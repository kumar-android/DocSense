/**
 * DocSense — Beautiful UI AI-Native Frontend Engine
 * Crafted primitives, interaction physics, and streaming states.
 */

'use strict';

// ── API Client ────────────────────────────────────────────────────────────────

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
  targetDocIds: new Set(), // Documents targeted via @ mentions
  currentMode: 'qa',
  chatHistory: [],         // { role, content, citations, meta, thinking }
  debugEnabled: false,
  sidebarCollapsed: false,
  lastDebug: null,
  activePaletteIndex: 0,
  paletteItems: [],
};

// ── DOM References ────────────────────────────────────────────────────────────

const $ = id => document.getElementById(id);

const dom = {
  // Header
  statusDot:            $('status-dot'),
  statusText:           $('status-text'),
  btnPaletteOpen:       $('btn-palette-open'),
  btnSidebarToggle:     $('btn-sidebar-toggle'),
  btnDebugToggle:       $('btn-debug-toggle'),
  btnShortcuts:         $('btn-shortcuts'),
  headerBrand:          $('header-brand'),

  // Layout & Sidebar
  appLayout:            $('app-layout'),
  panelDocs:            $('panel-docs'),
  docCount:             $('doc-count'),
  docFilterInput:       $('doc-filter-input'),
  uploadZone:           $('upload-zone'),
  fileInput:            $('file-input'),
  btnIndexAll:          $('btn-index-all'),
  btnRefreshDocs:       $('btn-refresh-docs'),
  docList:              $('doc-list'),
  docGlideIndicator:    $('doc-glide-indicator'),
  docEmpty:             $('doc-empty'),
  taskRowsContainer:    $('task-rows-container'),

  // Mode tabs
  modeTabsContainer:    $('mode-tabs-container'),
  tabGlidePill:         $('tab-glide-pill'),
  tabQa:                $('tab-qa'),
  tabSummarize:         $('tab-summarize'),
  tabExtract:           $('tab-extract'),
  tabCompare:           $('tab-compare'),

  // Chat Area
  chatMessages:         $('chat-messages'),
  chatWelcome:          $('chat-welcome'),
  btnClearChat:         $('btn-clear-chat'),

  // Mode Controls
  controlsSummarize:    $('controls-summarize'),
  controlsExtract:      $('controls-extract'),
  controlsCompare:      $('controls-compare'),
  selectSummarizeDoc:   $('select-summarize-doc'),
  selectExtractDoc:     $('select-extract-doc'),
  selectCompareDocA:    $('select-compare-doc-a'),
  selectCompareDocB:    $('select-compare-doc-b'),
  btnSummarize:         $('btn-summarize'),
  btnExtract:           $('btn-extract'),
  btnCompare:           $('btn-compare'),

  // Prompt Bar Composer
  chatInputBar:         $('chat-input-bar'),
  promptBarContainer:   $('prompt-bar-container'),
  promptChips:          $('prompt-chips'),
  chatInput:            $('chat-input'),
  btnPromptMention:     $('btn-prompt-mention'),
  btnPromptCommand:     $('btn-prompt-command'),
  modelNameText:        $('model-name-text'),
  btnSend:              $('btn-send'),
  mentionPopup:         $('mention-popup'),
  mentionHeader:        $('mention-header'),
  mentionList:          $('mention-list'),

  // Command Palette
  paletteOverlay:       $('palette-overlay'),
  paletteModal:         $('palette-modal'),
  paletteInput:         $('palette-input'),
  paletteResults:       $('palette-results'),
  paletteGlideIndicator:$('palette-glide-indicator'),

  // Debug Panel
  panelDebug:           $('panel-debug'),
  debugContent:         $('debug-content'),
  btnCloseDebug:        $('btn-close-debug'),

  // Overlays
  sourcePreviewOverlay: $('source-preview-overlay'),
  previewDocName:       $('preview-doc-name'),
  previewMeta:          $('preview-meta'),
  previewText:          $('preview-text'),
  btnClosePreview:      $('btn-close-preview'),
  shortcutsOverlay:     $('shortcuts-overlay'),
  toastContainer:       $('toast-container'),
};

// ── Toast Notifications ───────────────────────────────────────────────────────

function showToast(message, type = 'info', duration = 3000) {
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  dom.toastContainer.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(6px) scale(0.96)';
    toast.style.transition = 'all 200ms cubic-bezier(0.23, 1, 0.32, 1)';
    setTimeout(() => toast.remove(), 200);
  }, duration);
}

// ── GlideMenu Physics Engine ──────────────────────────────────────────────────

function setupGlideIndicator(container, itemSelector, indicatorEl) {
  if (!container || !indicatorEl) return;

  function updateTo(el) {
    if (!el) {
      indicatorEl.style.opacity = '0';
      return;
    }
    const cRect = container.getBoundingClientRect();
    const eRect = el.getBoundingClientRect();
    indicatorEl.style.top = `${eRect.top - cRect.top}px`;
    indicatorEl.style.left = `${eRect.left - cRect.left}px`;
    indicatorEl.style.width = `${eRect.width}px`;
    indicatorEl.style.height = `${eRect.height}px`;
    indicatorEl.style.opacity = '1';
  }

  container.addEventListener('mouseover', e => {
    const item = e.target.closest(itemSelector);
    if (item && container.contains(item)) updateTo(item);
  });

  container.addEventListener('mouseleave', () => {
    const activeItem = container.querySelector(`${itemSelector}.active, ${itemSelector}.selected`);
    updateTo(activeItem);
  });
}

function updateTabPill() {
  const activeTab = dom.modeTabsContainer.querySelector('.mode-tab.active');
  if (activeTab && dom.tabGlidePill) {
    const cRect = dom.modeTabsContainer.getBoundingClientRect();
    const tRect = activeTab.getBoundingClientRect();
    dom.tabGlidePill.style.left = `${tRect.left - cRect.left}px`;
    dom.tabGlidePill.style.width = `${tRect.width}px`;
  }
}

// ── Health Check ──────────────────────────────────────────────────────────────

async function checkHealth() {
  try {
    const h = await apiFetch('/api/health');
    const ok = h.status === 'ok';
    const warn = h.status === 'degraded';
    dom.statusDot.className = 'status-dot ' + (ok ? 'ok' : warn ? 'warn' : 'error');

    const llmModel = h.components?.llm?.model || 'qwen2.5-coder:7b';
    dom.modelNameText.textContent = llmModel.split(':')[0];

    if (ok) {
      dom.statusText.textContent = 'All models ready';
    } else if (warn) {
      dom.statusText.textContent = 'Degraded — check Ollama';
    } else {
      dom.statusText.textContent = 'Ollama unavailable';
    }
  } catch {
    dom.statusDot.className = 'status-dot error';
    dom.statusText.textContent = 'Backend offline';
  }
}

// ── Document List & Filtering ─────────────────────────────────────────────────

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
  const query = (dom.docFilterInput?.value || '').toLowerCase().trim();
  const filtered = state.documents.filter(d =>
    d.document_name.toLowerCase().includes(query)
  );

  dom.docCount.textContent = state.documents.length;

  // Clear existing doc items
  dom.docList.querySelectorAll('.doc-item').forEach(el => el.remove());

  if (!filtered.length) {
    dom.docEmpty.classList.remove('hidden');
    dom.docEmpty.querySelector('p').textContent = query ? 'No matching documents.' : 'No documents yet.';
    return;
  }
  dom.docEmpty.classList.add('hidden');

  filtered.forEach(doc => {
    const el = document.createElement('div');
    const isSelected = state.selectedDocId === doc.document_id || state.targetDocIds.has(doc.document_id);
    el.className = 'doc-item' + (isSelected ? ' selected' : '');
    el.dataset.docId = doc.document_id;

    const statusClass = doc.status === 'indexed' ? 'indexed' : doc.status === 'indexing' ? 'indexing' : 'uploaded';
    const chunksText = doc.chunk_count ? `<span class="doc-item-chunks">${doc.chunk_count} chunks</span>` : '';

    el.innerHTML = `
      <div class="doc-item-header">
        <span class="doc-item-name" title="${escapeHtml(doc.document_name)}">${escapeHtml(doc.document_name)}</span>
        <button class="doc-item-delete" title="Delete document" data-doc-id="${doc.document_id}">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>
          </svg>
        </button>
      </div>
      <div class="doc-item-meta">
        <span class="doc-status-badge ${statusClass}">${doc.status}</span>
        ${chunksText}
      </div>
    `;

    el.addEventListener('click', (e) => {
      if (e.target.closest('.doc-item-delete')) return;
      toggleTargetDocument(doc.document_id, doc.document_name);
    });

    el.querySelector('.doc-item-delete').addEventListener('click', (e) => {
      e.stopPropagation();
      deleteDocument(doc.document_id, doc.document_name);
    });

    dom.docList.appendChild(el);
  });
}

function updateDocumentSelects() {
  const indexedDocs = state.documents.filter(d => d.status === 'indexed');
  [dom.selectSummarizeDoc, dom.selectExtractDoc, dom.selectCompareDocA, dom.selectCompareDocB].forEach(sel => {
    if (!sel) return;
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

// ── Target Document Tags (@ Mentions) ─────────────────────────────────────────

function toggleTargetDocument(docId, docName) {
  if (state.targetDocIds.has(docId)) {
    state.targetDocIds.delete(docId);
  } else {
    state.targetDocIds.add(docId);
  }
  renderPromptChips();
  renderDocumentList();
}

function renderPromptChips() {
  dom.promptChips.innerHTML = '';
  state.targetDocIds.forEach(docId => {
    const doc = state.documents.find(d => d.document_id === docId);
    const name = doc ? doc.document_name : docId;

    const chip = document.createElement('span');
    chip.className = 'prompt-doc-tag';
    chip.innerHTML = `
      <span>@${escapeHtml(name)}</span>
      <button type="button" title="Remove">✕</button>
    `;
    chip.querySelector('button').addEventListener('click', (e) => {
      e.stopPropagation();
      state.targetDocIds.delete(docId);
      renderPromptChips();
      renderDocumentList();
    });
    dom.promptChips.appendChild(chip);
  });
}

// ── TaskRows: Live Indexing Progress ──────────────────────────────────────────

async function indexAllDocuments() {
  const pending = state.documents.filter(d => d.status !== 'indexed');
  if (!pending.length) {
    showToast('All documents already indexed.', 'info');
    return;
  }

  dom.taskRowsContainer.classList.remove('hidden');
  dom.taskRowsContainer.innerHTML = '';
  dom.btnIndexAll.disabled = true;

  for (const doc of pending) {
    const row = document.createElement('div');
    row.className = 'task-row-item';
    row.id = `task-row-${doc.document_id}`;
    row.innerHTML = `
      <div class="task-row-spinner"></div>
      <span class="task-row-title">${escapeHtml(doc.document_name)}</span>
      <span class="task-row-meta">Indexing…</span>
    `;
    dom.taskRowsContainer.appendChild(row);

    const startTime = performance.now();
    try {
      const resp = await apiFetch('/api/documents/index', {
        method: 'POST',
        body: JSON.stringify({ document_ids: [doc.document_id] }),
      });
      const elapsed = ((performance.now() - startTime) / 1000).toFixed(1);
      const chunks = resp.total_chunks_indexed || doc.chunk_count || 1;

      row.innerHTML = `
        <div class="task-row-check">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round"><path d="M20 6L9 17l-5-5"/></svg>
        </div>
        <span class="task-row-title">${escapeHtml(doc.document_name)}</span>
        <span class="task-row-meta">${chunks} chunks · ${elapsed}s</span>
      `;
    } catch (err) {
      row.innerHTML = `
        <span style="color:var(--red);font-weight:bold;font-size:12px;">✕</span>
        <span class="task-row-title">${escapeHtml(doc.document_name)}</span>
        <span class="task-row-meta" style="color:var(--red);">Failed</span>
      `;
    }
  }

  dom.btnIndexAll.disabled = false;
  await loadDocuments();

  setTimeout(() => {
    dom.taskRowsContainer.classList.add('hidden');
    dom.taskRowsContainer.innerHTML = '';
  }, 4000);
}

// ── Upload ────────────────────────────────────────────────────────────────────

async function uploadFile(file) {
  const formData = new FormData();
  formData.append('file', file);
  const resp = await fetch('/api/documents/upload', { method: 'POST', body: formData });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error(err.detail || `Upload failed: HTTP ${resp.status}`);
  }
  return resp.json();
}

async function handleFiles(files) {
  const fileArray = Array.from(files);
  if (!fileArray.length) return;

  dom.taskRowsContainer.classList.remove('hidden');
  dom.taskRowsContainer.innerHTML = '';

  for (const file of fileArray) {
    const row = document.createElement('div');
    row.className = 'task-row-item';
    row.innerHTML = `
      <div class="task-row-spinner"></div>
      <span class="task-row-title">${escapeHtml(file.name)}</span>
      <span class="task-row-meta">Uploading…</span>
    `;
    dom.taskRowsContainer.appendChild(row);

    try {
      const result = await uploadFile(file);
      row.innerHTML = `
        <div class="task-row-check">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round"><path d="M20 6L9 17l-5-5"/></svg>
        </div>
        <span class="task-row-title">${escapeHtml(result.document_name)}</span>
        <span class="task-row-meta">Ready to index</span>
      `;
      showToast(`Uploaded ${result.document_name}`, 'success');
    } catch (err) {
      row.innerHTML = `
        <span style="color:var(--red);font-weight:bold;">✕</span>
        <span class="task-row-title">${escapeHtml(file.name)}</span>
        <span class="task-row-meta" style="color:var(--red);">Failed</span>
      `;
      showToast(err.message, 'error');
    }
  }

  await loadDocuments();
  setTimeout(() => {
    dom.taskRowsContainer.classList.add('hidden');
    dom.taskRowsContainer.innerHTML = '';
  }, 4000);
}

async function deleteDocument(docId, docName) {
  if (!confirm(`Delete "${docName}"?`)) return;
  try {
    await apiFetch(`/api/documents/${docId}`, { method: 'DELETE' });
    showToast(`Deleted ${docName}`, 'success');
    state.targetDocIds.delete(docId);
    renderPromptChips();
    await loadDocuments();
  } catch (err) {
    showToast('Delete failed: ' + err.message, 'error');
  }
}

// ── Thinking State Primitive (AI Reasoning Accordion) ─────────────────────────

function createThinkingAccordion() {
  const container = document.createElement('div');
  container.className = 'thinking-accordion open';
  container.id = 'active-thinking-accordion';

  container.innerHTML = `
    <button type="button" class="thinking-trigger" aria-expanded="true">
      <span class="thinking-sparkle">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8z"/></svg>
      </span>
      <span class="shimmer-text">Thinking</span>
      <span class="thinking-timer" id="thinking-timer">0.0s</span>
      <span class="thinking-chevron">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 9l6 6 6-6"/></svg>
      </span>
    </button>
    <div class="thinking-body">
      <div class="thinking-inner">
        <div class="thinking-tree">
          <div class="thinking-connector"></div>
          <div class="thinking-step-row" id="think-step-1">
            <div class="thinking-step-dot active"></div>
            <span class="thinking-step-text">Searching ChromaDB vector store…</span>
            <span class="thinking-step-meta">running</span>
          </div>
          <div class="thinking-step-row" id="think-step-2" style="opacity:0.4;">
            <div class="thinking-step-dot"></div>
            <span class="thinking-step-text">Scoring chunk relevance…</span>
            <span class="thinking-step-meta">pending</span>
          </div>
          <div class="thinking-step-row" id="think-step-3" style="opacity:0.4;">
            <div class="thinking-step-dot"></div>
            <span class="thinking-step-text">Generating citation-grounded response…</span>
            <span class="thinking-step-meta">pending</span>
          </div>
        </div>
      </div>
    </div>
  `;

  const trigger = container.querySelector('.thinking-trigger');
  trigger.addEventListener('click', () => {
    container.classList.toggle('open');
    trigger.setAttribute('aria-expanded', container.classList.contains('open'));
  });

  const startTime = performance.now();
  const timerEl = container.querySelector('#thinking-timer');
  const timerInterval = setInterval(() => {
    const elapsed = ((performance.now() - startTime) / 1000).toFixed(1);
    if (timerEl) timerEl.textContent = `${elapsed}s`;
  }, 100);

  // Progressive step animations
  setTimeout(() => {
    const s1 = container.querySelector('#think-step-1');
    const s2 = container.querySelector('#think-step-2');
    if (s1 && s2) {
      s1.querySelector('.thinking-step-dot').className = 'thinking-step-dot done';
      s1.querySelector('.thinking-step-meta').textContent = 'done';
      s2.style.opacity = '1';
      s2.querySelector('.thinking-step-dot').className = 'thinking-step-dot active';
      s2.querySelector('.thinking-step-meta').textContent = 'running';
    }
  }, 400);

  setTimeout(() => {
    const s2 = container.querySelector('#think-step-2');
    const s3 = container.querySelector('#think-step-3');
    if (s2 && s3) {
      s2.querySelector('.thinking-step-dot').className = 'thinking-step-dot done';
      s2.querySelector('.thinking-step-meta').textContent = 'done';
      s3.style.opacity = '1';
      s3.querySelector('.thinking-step-dot').className = 'thinking-step-dot active';
      s3.querySelector('.thinking-step-meta').textContent = 'running';
    }
  }, 900);

  return {
    element: container,
    finish: (finalText = null) => {
      clearInterval(timerInterval);
      const totalElapsed = ((performance.now() - startTime) / 1000).toFixed(1);
      const label = container.querySelector('.shimmer-text');
      if (label) {
        label.className = '';
        label.textContent = `Thought for ${totalElapsed}s`;
      }
      if (timerEl) timerEl.textContent = '';

      container.querySelectorAll('.thinking-step-dot').forEach(d => d.className = 'thinking-step-dot done');
      container.querySelectorAll('.thinking-step-meta').forEach(m => m.textContent = 'done');

      // Auto-collapse cleanly after finished so response takes focus
      container.classList.remove('open');
      trigger.setAttribute('aria-expanded', 'false');
    }
  };
}

// ── Streaming Message Rendering & Action Bar ──────────────────────────────────

async function streamMessageContent(bubbleEl, text, speed = 12) {
  const words = text.split(' ');
  bubbleEl.innerHTML = '';

  const caret = document.createElement('span');
  caret.className = 'streaming-caret';

  let currentText = '';
  for (let i = 0; i < words.length; i++) {
    currentText += (i === 0 ? '' : ' ') + words[i];
    bubbleEl.innerHTML = formatMessage(currentText);
    bubbleEl.appendChild(caret);
    dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;
    await new Promise(r => setTimeout(r, speed));
  }
  caret.remove();
  bubbleEl.innerHTML = formatMessage(text);
}

function attachActionBar(msgEl, rawText, citations = [], followUps = []) {
  const bar = document.createElement('div');
  bar.className = 'msg-action-bar';

  // Copy button
  const copyBtn = document.createElement('button');
  copyBtn.className = 'action-btn';
  copyBtn.title = 'Copy response';
  copyBtn.innerHTML = `
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
  `;
  copyBtn.addEventListener('click', async () => {
    await navigator.clipboard.writeText(rawText);
    copyBtn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="var(--green)" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>`;
    showToast('Copied to clipboard', 'success', 1500);
    setTimeout(() => {
      copyBtn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`;
    }, 2000);
  });
  bar.appendChild(copyBtn);

  // Thumbs up / down
  const thumbsUp = document.createElement('button');
  thumbsUp.className = 'action-btn';
  thumbsUp.title = 'Helpful';
  thumbsUp.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M7 10v12M15 5.88L14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88z"/></svg>`;
  thumbsUp.addEventListener('click', () => {
    thumbsUp.classList.toggle('active');
    showToast('Feedback submitted', 'info', 1500);
  });
  bar.appendChild(thumbsUp);

  // Stacked Sources Pill (Beautiful UI primitive)
  if (citations.length) {
    const sourcesPill = document.createElement('button');
    sourcesPill.className = 'stacked-sources-pill';
    sourcesPill.title = 'View sources';

    const count = citations.length;
    sourcesPill.innerHTML = `
      <div class="source-avatars">
        <span class="source-avatar-icon">1</span>
        ${count > 1 ? '<span class="source-avatar-icon" style="background:var(--green);">2</span>' : ''}
        ${count > 2 ? '<span class="source-avatar-icon" style="background:var(--orange);">3</span>' : ''}
      </div>
      <span>${count} ${count === 1 ? 'source' : 'sources'}</span>
    `;

    // Inline sources popover list
    const popover = document.createElement('div');
    popover.className = 'inline-sources-popover hidden';
    citations.forEach(c => {
      const item = document.createElement('div');
      item.className = 'inline-source-item';
      const pageText = c.page ? ` · p.${c.page}` : '';
      const scorePct = c.score ? `${(c.score * 100).toFixed(0)}%` : '';

      item.innerHTML = `
        <span class="inline-source-chip">${c.id || 'S'}</span>
        <span class="inline-source-title">${escapeHtml(c.document_name)}${escapeHtml(pageText)}</span>
        <span class="inline-source-score">${scorePct}</span>
      `;
      item.addEventListener('click', () => showSourcePreview(c));
      popover.appendChild(item);
    });

    sourcesPill.addEventListener('click', () => {
      popover.classList.toggle('hidden');
      sourcesPill.classList.toggle('active', !popover.classList.contains('hidden'));
    });

    bar.appendChild(sourcesPill);
    msgEl.appendChild(bar);
    msgEl.appendChild(popover);
  } else {
    msgEl.appendChild(bar);
  }

  // Follow-up suggestions
  if (followUps.length) {
    const followContainer = document.createElement('div');
    followContainer.className = 'msg-followups';
    followContainer.innerHTML = `<div class="followup-label">Suggested follow-ups</div>`;
    followUps.forEach(f => {
      const fBtn = document.createElement('button');
      fBtn.className = 'followup-chip';
      fBtn.innerHTML = `
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color:var(--ink-3);"><path d="M9 10l-5 5 5 5"/><path d="M20 4v7a4 4 0 0 1-4 4H4"/></svg>
        <span>${escapeHtml(f)}</span>
      `;
      fBtn.addEventListener('click', () => {
        dom.chatInput.value = f;
        sendMessage();
      });
      followContainer.appendChild(fBtn);
    });
    msgEl.appendChild(followContainer);
  }
}

function showSourcePreview(citation) {
  dom.previewDocName.textContent = citation.document_name;
  const page = citation.page ? `Page ${citation.page}` : '';
  const score = citation.score ? `Score: ${(citation.score * 100).toFixed(0)}%` : '';
  dom.previewMeta.textContent = [page, score].filter(Boolean).join(' · ');
  dom.previewText.textContent = citation.full_text || citation.text_preview || '(No text available)';
  dom.sourcePreviewOverlay.classList.remove('hidden');
}

// ── Send Message ──────────────────────────────────────────────────────────────

async function sendMessage() {
  const q = dom.chatInput.value.trim();
  if (!q) return;

  dom.chatWelcome?.classList.add('hidden');
  dom.chatInput.value = '';
  dom.chatInput.style.height = 'auto';
  dom.btnSend.disabled = true;
  dom.btnSend.classList.remove('ready');

  // Add User Message
  const userMsg = document.createElement('div');
  userMsg.className = 'msg msg-user';
  userMsg.innerHTML = `<div class="msg-bubble">${escapeHtml(q)}</div>`;
  dom.chatMessages.appendChild(userMsg);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;

  state.chatHistory.push({ role: 'user', content: q });

  // Create Assistant Message container immediately
  const asstMsg = document.createElement('div');
  asstMsg.className = 'msg msg-assistant';

  // Add Thinking Accordion INSIDE assistant message
  const thinking = createThinkingAccordion();
  asstMsg.appendChild(thinking.element);

  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  asstMsg.appendChild(bubble);

  dom.chatMessages.appendChild(asstMsg);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;

  // Build target doc IDs
  const targetIds = state.targetDocIds.size ? Array.from(state.targetDocIds) : (state.selectedDocId ? [state.selectedDocId] : null);

  try {
    const resp = await apiFetch('/api/chat', {
      method: 'POST',
      body: JSON.stringify({
        question: q,
        history: state.chatHistory.slice(-10),
        document_ids: targetIds,
        debug: state.debugEnabled,
      }),
    });

    thinking.finish();

    // Stream text directly into bubble
    await streamMessageContent(bubble, resp.answer, 10);

    // Attach Action bar & sources
    const followUps = generateFollowUps(q);
    attachActionBar(asstMsg, resp.answer, resp.citations || [], followUps);

    state.chatHistory.push({ role: 'assistant', content: resp.answer });

    if (resp.debug && state.debugEnabled) {
      renderDebugPanel(resp.debug);
    }
  } catch (err) {
    thinking.finish('Failed');
    bubble.innerHTML = `<span style="color:var(--red);">⚠️ Error: ${escapeHtml(err.message)}</span>`;
    showToast('Chat error: ' + err.message, 'error');
  }

  dom.btnSend.disabled = false;
  dom.chatInput.focus();
}

function generateFollowUps(question) {
  const q = question.toLowerCase();
  if (q.includes('fastapi')) {
    return ['How does FastAPI handle dependency injection?', 'What are the performance benefits of ASGI?'];
  }
  if (q.includes('docker')) {
    return ['What is the difference between an image and a container?', 'How does Docker networking work?'];
  }
  if (q.includes('git')) {
    return ['Explain git rebase vs merge', 'How to resolve merge conflicts in Git?'];
  }
  return ['Can you summarize the key points?', 'Are there any related sections in other documents?'];
}

// ── Workflows: Summarize, Extract, Compare ─────────────────────────────────────

async function runSummarize() {
  const docId = dom.selectSummarizeDoc.value;
  if (!docId) { showToast('Select a document first.', 'warning'); return; }

  dom.btnSummarize.disabled = true;
  dom.chatWelcome?.classList.add('hidden');

  const userMsg = document.createElement('div');
  userMsg.className = 'msg msg-user';
  userMsg.innerHTML = `<div class="msg-bubble">📄 Summarize: ${escapeHtml(getDocName(docId))}</div>`;
  dom.chatMessages.appendChild(userMsg);

  const asstMsg = document.createElement('div');
  asstMsg.className = 'msg msg-assistant';
  const thinking = createThinkingAccordion();
  asstMsg.appendChild(thinking.element);
  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  asstMsg.appendChild(bubble);
  dom.chatMessages.appendChild(asstMsg);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;

  try {
    const resp = await apiFetch(`/api/documents/${docId}/summarize`, { method: 'POST' });
    thinking.finish();
    await streamMessageContent(bubble, resp.summary, 8);
    attachActionBar(asstMsg, resp.summary, [], ['Extract key technical concepts from this summary']);
  } catch (err) {
    thinking.finish('Failed');
    bubble.innerHTML = `<span style="color:var(--red);">⚠️ ${escapeHtml(err.message)}</span>`;
    showToast(err.message, 'error');
  }
  dom.btnSummarize.disabled = false;
}

async function runExtract() {
  const docId = dom.selectExtractDoc.value;
  if (!docId) { showToast('Select a document first.', 'warning'); return; }

  const prompt = dom.chatInput.value.trim() || 'Extract the main technologies, tools, and concepts mentioned.';
  dom.btnExtract.disabled = true;
  dom.chatWelcome?.classList.add('hidden');

  const userMsg = document.createElement('div');
  userMsg.className = 'msg msg-user';
  userMsg.innerHTML = `<div class="msg-bubble">🔍 Extract from ${escapeHtml(getDocName(docId))}: ${escapeHtml(prompt)}</div>`;
  dom.chatMessages.appendChild(userMsg);

  const asstMsg = document.createElement('div');
  asstMsg.className = 'msg msg-assistant';
  const thinking = createThinkingAccordion();
  asstMsg.appendChild(thinking.element);
  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  asstMsg.appendChild(bubble);
  dom.chatMessages.appendChild(asstMsg);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;

  try {
    const resp = await apiFetch(`/api/documents/${docId}/extract`, {
      method: 'POST',
      body: JSON.stringify({ document_id: docId, extraction_prompt: prompt }),
    });
    thinking.finish();

    const jsonStr = JSON.stringify(resp.extracted, null, 2);
    const content = `\`\`\`json\n${jsonStr}\n\`\`\``;
    bubble.innerHTML = formatMessage(content);
    attachActionBar(asstMsg, jsonStr);
  } catch (err) {
    thinking.finish('Failed');
    bubble.innerHTML = `<span style="color:var(--red);">⚠️ ${escapeHtml(err.message)}</span>`;
    showToast(err.message, 'error');
  }
  dom.btnExtract.disabled = false;
  dom.chatInput.value = '';
}

async function runCompare() {
  const docIdA = dom.selectCompareDocA.value;
  const docIdB = dom.selectCompareDocB.value;
  if (!docIdA || !docIdB || docIdA === docIdB) {
    showToast('Select two different documents.', 'warning');
    return;
  }

  const aspect = dom.chatInput.value.trim() || 'key differences and core concepts';
  dom.btnCompare.disabled = true;
  dom.chatWelcome?.classList.add('hidden');

  const userMsg = document.createElement('div');
  userMsg.className = 'msg msg-user';
  userMsg.innerHTML = `<div class="msg-bubble">⚖️ Compare ${escapeHtml(getDocName(docIdA))} vs ${escapeHtml(getDocName(docIdB))}</div>`;
  dom.chatMessages.appendChild(userMsg);

  const asstMsg = document.createElement('div');
  asstMsg.className = 'msg msg-assistant';
  const thinking = createThinkingAccordion();
  asstMsg.appendChild(thinking.element);
  const bubble = document.createElement('div');
  bubble.className = 'msg-bubble';
  asstMsg.appendChild(bubble);
  dom.chatMessages.appendChild(asstMsg);
  dom.chatMessages.scrollTop = dom.chatMessages.scrollHeight;

  try {
    const resp = await apiFetch('/api/compare', {
      method: 'POST',
      body: JSON.stringify({ document_id_a: docIdA, document_id_b: docIdB, aspect }),
    });
    thinking.finish();

    await streamMessageContent(bubble, resp.comparison, 8);
    attachActionBar(asstMsg, resp.comparison, resp.citations || []);
  } catch (err) {
    thinking.finish('Failed');
    bubble.innerHTML = `<span style="color:var(--red);">⚠️ ${escapeHtml(err.message)}</span>`;
    showToast(err.message, 'error');
  }
  dom.btnCompare.disabled = false;
  dom.chatInput.value = '';
}

// ── Mode Switcher ─────────────────────────────────────────────────────────────

function switchMode(mode) {
  state.currentMode = mode;
  ['qa', 'summarize', 'extract', 'compare'].forEach(m => {
    const tab = $(`tab-${m}`);
    if (tab) tab.classList.toggle('active', m === mode);
  });

  updateTabPill();

  dom.controlsSummarize.classList.toggle('hidden', mode !== 'summarize');
  dom.controlsExtract.classList.toggle('hidden', mode !== 'extract');
  dom.controlsCompare.classList.toggle('hidden', mode !== 'compare');
  dom.chatInputBar.classList.toggle('hidden', mode === 'summarize' || mode === 'compare');

  if (mode === 'extract') {
    dom.chatInput.placeholder = 'Describe what properties or tables to extract (or press Enter)…';
  } else {
    dom.chatInput.placeholder = 'Write a message, or type @ to mention documents, / for commands…';
  }
}

// ── Command Palette Primitive (Ctrl+K) ────────────────────────────────────────

const PALETTE_COMMANDS = [
  { id: 'mode_qa', title: 'Q&A Mode', group: 'Navigation', icon: '💬', action: () => switchMode('qa') },
  { id: 'mode_summarize', title: 'Summarize Document', group: 'Navigation', icon: '📄', action: () => switchMode('summarize') },
  { id: 'mode_extract', title: 'Extract Structured Data', group: 'Navigation', icon: '🔍', action: () => switchMode('extract') },
  { id: 'mode_compare', title: 'Compare Documents', group: 'Navigation', icon: '⚖️', action: () => switchMode('compare') },
  { id: 'cmd_index_all', title: 'Index All Pending Documents', group: 'Actions', icon: '⚡', action: () => indexAllDocuments() },
  { id: 'cmd_toggle_sidebar', title: 'Toggle Document Sidebar', group: 'View', icon: '📐', action: () => toggleSidebar() },
  { id: 'cmd_toggle_debug', title: 'Toggle Vector Retrieval Debug', group: 'View', icon: '🐞', action: () => toggleDebug() },
  { id: 'cmd_clear', title: 'Clear Chat Conversation', group: 'Actions', icon: '🧹', action: () => clearChat() },
];

function openCommandPalette() {
  dom.paletteOverlay.classList.remove('hidden');
  dom.paletteInput.value = '';
  renderPaletteResults('');
  dom.paletteInput.focus();
}

function closeCommandPalette() {
  dom.paletteOverlay.classList.add('hidden');
}

function renderPaletteResults(filterText) {
  const q = filterText.toLowerCase().trim();
  dom.paletteResults.innerHTML = '<div class="glide-indicator" id="palette-glide-indicator"></div>';

  let items = [];

  // Filter commands
  const matchedCmds = PALETTE_COMMANDS.filter(c => c.title.toLowerCase().includes(q));
  if (matchedCmds.length) {
    const group = document.createElement('div');
    group.className = 'palette-group-title';
    group.textContent = 'Commands';
    dom.paletteResults.appendChild(group);

    matchedCmds.forEach(cmd => {
      items.push({ type: 'cmd', data: cmd });
      const el = document.createElement('div');
      el.className = 'palette-item' + (items.length - 1 === 0 ? ' active' : '');
      el.innerHTML = `
        <div class="palette-item-left">
          <span>${cmd.icon}</span>
          <span>${escapeHtml(cmd.title)}</span>
        </div>
      `;
      el.addEventListener('click', () => {
        closeCommandPalette();
        cmd.action();
      });
      dom.paletteResults.appendChild(el);
    });
  }

  // Filter documents
  const matchedDocs = state.documents.filter(d => d.document_name.toLowerCase().includes(q));
  if (matchedDocs.length) {
    const group = document.createElement('div');
    group.className = 'palette-group-title';
    group.textContent = 'Documents';
    dom.paletteResults.appendChild(group);

    matchedDocs.forEach(doc => {
      items.push({ type: 'doc', data: doc });
      const el = document.createElement('div');
      el.className = 'palette-item' + (items.length - 1 === 0 ? ' active' : '');
      el.innerHTML = `
        <div class="palette-item-left">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color:var(--accent);"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/></svg>
          <span>${escapeHtml(doc.document_name)}</span>
        </div>
        <span class="doc-status-badge ${doc.status}">${doc.status}</span>
      `;
      el.addEventListener('click', () => {
        closeCommandPalette();
        toggleTargetDocument(doc.document_id, doc.document_name);
        showToast(`Targeted @${doc.document_name}`, 'info');
      });
      dom.paletteResults.appendChild(el);
    });
  }

  state.paletteItems = items;
  state.activePaletteIndex = 0;

  // Setup glide indicator for palette
  const indicator = dom.paletteResults.querySelector('#palette-glide-indicator');
  setupGlideIndicator(dom.paletteResults, '.palette-item', indicator);
}

// ── Inline Mention & Command Popup ────────────────────────────────────────────

function showMentionPopup(type = 'mention') {
  dom.mentionList.innerHTML = '';
  dom.mentionHeader.textContent = type === 'mention' ? 'Target Document (@)' : 'Commands (/)';

  if (type === 'mention') {
    const indexed = state.documents.filter(d => d.status === 'indexed');
    if (!indexed.length) {
      dom.mentionList.innerHTML = '<div style="padding:8px;font-size:11.5px;color:var(--ink-3);">No indexed documents.</div>';
    } else {
      indexed.forEach(doc => {
        const item = document.createElement('div');
        item.className = 'mention-item';
        item.innerHTML = `
          <span class="mention-item-icon">@</span>
          <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(doc.document_name)}</span>
        `;
        item.addEventListener('click', () => {
          toggleTargetDocument(doc.document_id, doc.document_name);
          dom.mentionPopup.classList.add('hidden');
          dom.chatInput.focus();
        });
        dom.mentionList.appendChild(item);
      });
    }
  } else {
    PALETTE_COMMANDS.forEach(cmd => {
      const item = document.createElement('div');
      item.className = 'mention-item';
      item.innerHTML = `
        <span>${cmd.icon}</span>
        <span style="flex:1;">${escapeHtml(cmd.title)}</span>
      `;
      item.addEventListener('click', () => {
        dom.mentionPopup.classList.add('hidden');
        cmd.action();
      });
      dom.mentionList.appendChild(item);
    });
  }

  dom.mentionPopup.classList.remove('hidden');
}

// ── Debug Panel ───────────────────────────────────────────────────────────────

function renderDebugPanel(debugInfo) {
  dom.debugContent.innerHTML = '';
  if (!debugInfo || !debugInfo.chunks?.length) {
    dom.debugContent.innerHTML = '<p class="debug-empty">No retrieval vectors retrieved.</p>';
    return;
  }

  const queryEl = document.createElement('div');
  queryEl.className = 'debug-chunk';
  queryEl.innerHTML = `
    <div style="font-weight:600;color:var(--ink);margin-bottom:2px;">Query</div>
    <div class="debug-chunk-preview">${escapeHtml(debugInfo.query)}</div>
  `;
  dom.debugContent.appendChild(queryEl);

  debugInfo.chunks.forEach(chunk => {
    const el = document.createElement('div');
    el.className = 'debug-chunk';
    const page = chunk.page ? ` · p.${chunk.page}` : '';
    el.innerHTML = `
      <div class="debug-chunk-header">
        <span class="debug-chunk-id">${chunk.id}</span>
        <span class="debug-score">${(chunk.score * 100).toFixed(1)}% match</span>
      </div>
      <div class="debug-chunk-doc">${escapeHtml(chunk.document)}${escapeHtml(page)}</div>
      <div class="debug-chunk-preview">${escapeHtml(chunk.text_preview || '')}</div>
    `;
    dom.debugContent.appendChild(el);
  });
}

function toggleDebug() {
  state.debugEnabled = !state.debugEnabled;
  dom.panelDebug.classList.toggle('hidden', !state.debugEnabled);
  dom.appLayout.classList.toggle('debug-open', state.debugEnabled);
  dom.btnDebugToggle.style.color = state.debugEnabled ? 'var(--accent)' : '';
  showToast(state.debugEnabled ? 'Debug panel opened' : 'Debug panel closed', 'info', 1500);
}

function toggleSidebar() {
  state.sidebarCollapsed = !state.sidebarCollapsed;
  dom.appLayout.classList.toggle('sidebar-collapsed', state.sidebarCollapsed);
}

function clearChat() {
  state.chatHistory = [];
  dom.chatMessages.innerHTML = '';
  dom.chatMessages.appendChild(dom.chatWelcome);
  dom.chatWelcome.classList.remove('hidden');
  dom.debugContent.innerHTML = '<p class="debug-empty">Ask a question to see retrieval details.</p>';
  showToast('Chat cleared', 'info', 1500);
}

// ── Helpers ───────────────────────────────────────────────────────────────────

// ── CodeBlock Primitive & Syntax Highlighting ─────────────────────────────────

const CODE_KEYWORDS = new Set([
  'import', 'from', 'export', 'default', 'async', 'function', 'const', 'let', 'var',
  'await', 'return', 'if', 'else', 'for', 'while', 'new', 'throw', 'try', 'catch',
  'null', 'true', 'false', 'undefined', 'def', 'class', 'self', 'print', 'in', 'is',
  'not', 'and', 'or', 'yield', 'raise', 'except', 'finally', 'with', 'as', 'lambda',
  'pass', 'break', 'continue', 'None', 'True', 'False', 'type', 'int', 'str', 'bool',
  'float', 'dict', 'list', 'set', 'tuple', 'struct', 'pub', 'fn', 'mut', 'impl',
  'select', 'from', 'where', 'insert', 'update', 'delete', 'join'
]);

function highlightCodeLine(line) {
  const tokenRegex = /(\/\/.*$|#.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][\w$]*\b)/gm;
  let lastIndex = 0;
  let html = '';
  let match;
  while ((match = tokenRegex.exec(line)) !== null) {
    const idx = match.index;
    if (idx > lastIndex) {
      html += escapeHtml(line.slice(lastIndex, idx));
    }
    const t = match[0];
    if (t.startsWith('//') || t.startsWith('#')) {
      html += `<span class="code-cmt">${escapeHtml(t)}</span>`;
    } else if (/^["'`]/.test(t)) {
      html += `<span class="code-str">${escapeHtml(t)}</span>`;
    } else if (/^\d/.test(t)) {
      html += `<span class="code-num">${escapeHtml(t)}</span>`;
    } else if (CODE_KEYWORDS.has(t)) {
      html += `<span class="code-kw">${escapeHtml(t)}</span>`;
    } else if (/^[A-Za-z_$][\w$]*$/.test(t) && line[tokenRegex.lastIndex] === '(') {
      html += `<span class="code-fn">${escapeHtml(t)}</span>`;
    } else {
      html += escapeHtml(t);
    }
    lastIndex = tokenRegex.lastIndex;
  }
  if (lastIndex < line.length) {
    html += escapeHtml(line.slice(lastIndex));
  }
  return html;
}

function renderCodeBlock(lang, rawCode) {
  const cleanCode = rawCode.replace(/^\n+|\n+$/g, '');
  const lines = cleanCode.split('\n');
  const filename = (lang || 'code').trim();
  const isDiff = filename.toLowerCase() === 'diff' || lines.some(l => l.startsWith('+ ') || l.startsWith('- '));

  let added = 0;
  let removed = 0;
  let rowsHtml = '';
  let oldLine = 1;
  let curLine = 1;

  lines.forEach((line, idx) => {
    if (isDiff) {
      const isAdd = line.startsWith('+') && !line.startsWith('+++');
      const isDel = line.startsWith('-') && !line.startsWith('---');
      if (isAdd) added++;
      if (isDel) removed++;

      const rowClass = isAdd ? 'diff-add' : isDel ? 'diff-del' : '';
      const num = isDel ? oldLine++ : isAdd ? curLine++ : curLine++;
      if (!isAdd && !isDel) oldLine++;

      const lineText = isAdd || isDel ? line.substring(1) : line;
      rowsHtml += `
        <div class="code-line-row ${rowClass}">
          <span class="code-line-num">${num}</span>
          <code class="code-line-content">${highlightCodeLine(lineText)}</code>
        </div>
      `;
    } else {
      rowsHtml += `
        <div class="code-line-row">
          <span class="code-line-num">${idx + 1}</span>
          <code class="code-line-content">${highlightCodeLine(line)}</code>
        </div>
      `;
    }
  });

  const headerStats = isDiff ? `
    <span class="code-diff-stats">
      <span class="diff-stat-add">+${added}</span>
      <span class="diff-stat-del">-${removed}</span>
    </span>
  ` : '';

  const rawSafe = encodeURIComponent(cleanCode);

  return `
    <div class="code-block-card">
      <div class="code-block-header">
        <span class="code-block-file">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" class="text-ink-3" style="color:var(--ink-3);"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>
          <span class="code-block-filename">${escapeHtml(filename)}</span>
        </span>
        ${headerStats}
        <button type="button" class="code-copy-btn" data-code="${rawSafe}" onclick="window.copyCodeBlock(this)">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
          <span>Copy</span>
        </button>
      </div>
      <div class="code-block-body">
        <div class="code-gutter-line"></div>
        ${rowsHtml}
      </div>
    </div>
  `;
}

window.copyCodeBlock = function(btn) {
  const raw = decodeURIComponent(btn.dataset.code || '');
  navigator.clipboard.writeText(raw).then(() => {
    btn.classList.add('copied');
    btn.innerHTML = `
      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"/></svg>
      <span>Copied</span>
    `;
    setTimeout(() => {
      btn.classList.remove('copied');
      btn.innerHTML = `
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
        <span>Copy</span>
      `;
    }, 1500);
  });
};

function formatMessage(content) {
  if (!content) return '';

  // Extract code blocks first so paragraph formatting doesn't disrupt them
  const blocks = [];
  const text = content.replace(/```([a-zA-Z0-9_\-\.]+)?\n?([\s\S]*?)```/g, (_, lang, code) => {
    const placeholder = `__CODE_BLOCK_${blocks.length}__`;
    blocks.push(renderCodeBlock(lang, code));
    return placeholder;
  });

  let html = escapeHtml(text);
  // Inline code
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  // Bold
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  // Citations [S1]
  html = html.replace(/\[S(\d+)\]/g, '<span style="font-family:var(--mono);font-size:10.5px;color:var(--accent);background:var(--accent-tint);padding:1px 5px;border-radius:4px;font-weight:600;">[S$1]</span>');
  // Paragraphs
  html = html.split('\n\n').map(p => `<p>${p.replace(/\n/g, '<br>')}</p>`).join('');

  // Re-insert rendered code blocks
  blocks.forEach((blockHtml, i) => {
    html = html.replace(`<p>__CODE_BLOCK_${i}__</p>`, blockHtml);
    html = html.replace(`__CODE_BLOCK_${i}__`, blockHtml);
  });

  return html;
}

function getDocName(docId) {
  const doc = state.documents.find(d => d.document_id === docId);
  return doc ? doc.document_name : docId;
}

// ── Event Listeners ───────────────────────────────────────────────────────────

// Sidebar Filter
dom.docFilterInput?.addEventListener('input', renderDocumentList);

// Upload Drag & Drop
dom.uploadZone.addEventListener('click', () => dom.fileInput.click());
dom.uploadZone.addEventListener('dragover', e => { e.preventDefault(); dom.uploadZone.classList.add('drag-over'); });
dom.uploadZone.addEventListener('dragleave', () => dom.uploadZone.classList.remove('drag-over'));
dom.uploadZone.addEventListener('drop', e => {
  e.preventDefault();
  dom.uploadZone.classList.remove('drag-over');
  handleFiles(e.dataTransfer.files);
});
dom.fileInput.addEventListener('change', e => { handleFiles(e.target.files); e.target.value = ''; });

// Index & Refresh
dom.btnIndexAll.addEventListener('click', indexAllDocuments);
dom.btnRefreshDocs.addEventListener('click', loadDocuments);

// Mode Tabs
['qa', 'summarize', 'extract', 'compare'].forEach(mode => {
  $(`tab-${mode}`)?.addEventListener('click', () => switchMode(mode));
});

// Action buttons
dom.btnSummarize?.addEventListener('click', runSummarize);
dom.btnExtract?.addEventListener('click', runExtract);
dom.btnCompare?.addEventListener('click', runCompare);

// Chat Input Auto-Resize & Send State
dom.chatInput.addEventListener('input', () => {
  dom.chatInput.style.height = 'auto';
  dom.chatInput.style.height = Math.min(dom.chatInput.scrollHeight, 120) + 'px';
  const hasText = dom.chatInput.value.trim().length > 0;
  dom.btnSend.disabled = !hasText;
  dom.btnSend.classList.toggle('ready', hasText);

  // Trigger @ mention or / command
  const val = dom.chatInput.value;
  if (val.endsWith('@')) {
    showMentionPopup('mention');
  } else if (val.startsWith('/')) {
    showMentionPopup('command');
  } else {
    dom.mentionPopup.classList.add('hidden');
  }
});

dom.chatInput.addEventListener('keydown', e => {
  // Ctrl + Enter, Cmd + Enter, or Shift + Enter -> Insert a new line
  if ((e.ctrlKey || e.metaKey || e.shiftKey) && e.key === 'Enter') {
    e.preventDefault();
    const start = dom.chatInput.selectionStart;
    const end = dom.chatInput.selectionEnd;
    const val = dom.chatInput.value;
    dom.chatInput.value = val.substring(0, start) + '\n' + val.substring(end);
    dom.chatInput.selectionStart = dom.chatInput.selectionEnd = start + 1;
    dom.chatInput.dispatchEvent(new Event('input'));
    return;
  }

  // Plain Enter -> Send message
  if (e.key === 'Enter' && !e.isComposing) {
    e.preventDefault();
    if (!dom.mentionPopup.classList.contains('hidden')) {
      const firstItem = dom.mentionList.querySelector('.mention-item');
      if (firstItem) {
        firstItem.click();
        return;
      }
    }
    if (state.currentMode === 'qa' || state.currentMode === 'extract') {
      sendMessage();
    }
  }
});

dom.btnSend.addEventListener('click', sendMessage);

// Toolbar buttons
dom.btnPromptMention?.addEventListener('click', () => showMentionPopup('mention'));
dom.btnPromptCommand?.addEventListener('click', () => showMentionPopup('command'));

// Header Buttons
dom.btnSidebarToggle?.addEventListener('click', toggleSidebar);
dom.btnDebugToggle?.addEventListener('click', toggleDebug);
dom.btnCloseDebug?.addEventListener('click', toggleDebug);
dom.btnClearChat?.addEventListener('click', clearChat);
dom.btnShortcuts?.addEventListener('click', () => dom.shortcutsOverlay.classList.toggle('hidden'));
dom.shortcutsOverlay?.addEventListener('click', e => { if (e.target === dom.shortcutsOverlay) dom.shortcutsOverlay.classList.add('hidden'); });

// Source Preview Modal
dom.btnClosePreview?.addEventListener('click', () => dom.sourcePreviewOverlay.classList.add('hidden'));
dom.sourcePreviewOverlay?.addEventListener('click', e => { if (e.target === dom.sourcePreviewOverlay) dom.sourcePreviewOverlay.classList.add('hidden'); });

// Command Palette
dom.btnPaletteOpen?.addEventListener('click', openCommandPalette);
dom.paletteOverlay?.addEventListener('click', e => { if (e.target === dom.paletteOverlay) closeCommandPalette(); });
dom.paletteInput?.addEventListener('input', e => renderPaletteResults(e.target.value));

dom.paletteInput?.addEventListener('keydown', e => {
  const items = dom.paletteResults.querySelectorAll('.palette-item');
  if (!items.length) return;

  if (e.key === 'ArrowDown') {
    e.preventDefault();
    state.activePaletteIndex = (state.activePaletteIndex + 1) % items.length;
    items.forEach((it, idx) => it.classList.toggle('active', idx === state.activePaletteIndex));
    items[state.activePaletteIndex]?.scrollIntoView({ block: 'nearest' });
  } else if (e.key === 'ArrowUp') {
    e.preventDefault();
    state.activePaletteIndex = (state.activePaletteIndex - 1 + items.length) % items.length;
    items.forEach((it, idx) => it.classList.toggle('active', idx === state.activePaletteIndex));
    items[state.activePaletteIndex]?.scrollIntoView({ block: 'nearest' });
  } else if (e.key === 'Enter') {
    e.preventDefault();
    items[state.activePaletteIndex]?.click();
  }
});

// Example questions
document.querySelectorAll('.example-q').forEach(btn => {
  btn.addEventListener('click', () => {
    dom.chatInput.value = btn.dataset.q;
    dom.chatInput.dispatchEvent(new Event('input'));
    sendMessage();
  });
});

// Keyboard Shortcuts
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    dom.sourcePreviewOverlay.classList.add('hidden');
    dom.shortcutsOverlay.classList.add('hidden');
    dom.mentionPopup.classList.add('hidden');
    closeCommandPalette();
    return;
  }

  // Ctrl+K / Cmd+K — Command Palette
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if (dom.paletteOverlay.classList.contains('hidden')) {
      openCommandPalette();
    } else {
      closeCommandPalette();
    }
    return;
  }

  const isTyping = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName);

  // Ctrl+B — Toggle Sidebar
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
    e.preventDefault();
    toggleSidebar();
    return;
  }

  // Ctrl+D — Toggle Debug
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'd') {
    e.preventDefault();
    toggleDebug();
    return;
  }

  // Ctrl+L — Clear Chat
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'l') {
    e.preventDefault();
    clearChat();
    return;
  }

  // / — Focus prompt bar (only when not typing)
  if (e.key === '/' && !isTyping) {
    e.preventDefault();
    dom.chatInput.focus();
    return;
  }

  // ? — Shortcuts modal
  if (e.key === '?' && !isTyping) {
    e.preventDefault();
    dom.shortcutsOverlay.classList.toggle('hidden');
    return;
  }
});

// ── Initialization ───────────────────────────────────────────────────────────

async function init() {
  // Setup GlideMenu Physics on Document list
  setupGlideIndicator(dom.docList, '.doc-item', dom.docGlideIndicator);
  updateTabPill();

  window.addEventListener('resize', updateTabPill);

  await checkHealth();
  await loadDocuments();

  setInterval(checkHealth, 30000);
  setInterval(loadDocuments, 5000);
}

init();
