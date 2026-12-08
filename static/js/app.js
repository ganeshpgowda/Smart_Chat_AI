(() => {
  const state = {
    conversations: [],
    activeConversationId: null,
    isSending: false,
    searchQuery: "",
  };

  const els = {
    sidebar: document.getElementById("sidebar"),
    sidebarOverlay: document.getElementById("sidebar-overlay"),
    menuToggleBtn: document.getElementById("menu-toggle-btn"),
    newChatBtn: document.getElementById("new-chat-btn"),
    conversationSearch: document.getElementById("conversation-search"),
    conversationList: document.getElementById("conversation-list"),
    activeChatTitle: document.getElementById("active-chat-title"),
    modeSelect: document.getElementById("mode-select"),
    languageSelect: document.getElementById("language-select"),
    exportBtn: document.getElementById("export-btn"),
    messagesContainer: document.getElementById("messages-container"),
    welcomeScreen: document.getElementById("welcome-screen"),
    chatForm: document.getElementById("chat-form"),
    messageInput: document.getElementById("message-input"),
    sendBtn: document.getElementById("send-btn"),
    errorBanner: document.getElementById("error-banner"),
    errorBannerText: document.getElementById("error-banner-text"),
    errorCloseBtn: document.getElementById("error-close-btn"),
    apiStatusBadge: document.getElementById("api-status-badge"),
    apiStatusText: document.getElementById("api-status-text"),
    apiKeyModal: document.getElementById("api-key-modal"),
    apiModalClose: document.getElementById("api-modal-close"),
    apiKeyForm: document.getElementById("api-key-form"),
    apiKeyInput: document.getElementById("api-key-input"),
    themeToggleBtn: document.getElementById("theme-toggle-btn"),
    modePills: document.getElementById("mode-pills"),
  };

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderMarkdown(text) {
    const blocks = [];
    const placeholderText = text.replace(/```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
      const idx = blocks.length;
      blocks.push({ lang: (lang || "code").toLowerCase(), code: code.replace(/\n$/, "") });
      return `@@BLOCK_${idx}@@`;
    });

    const images = [];
    const withImages = placeholderText.replace(/!\[([^\]]*)\]\(([^)]+)\)/g, (_, alt, url) => {
      const idx = images.length;
      images.push({ alt, url });
      return `@@IMAGE_${idx}@@`;
    });

    let html = escapeHtml(withImages);
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");

    const lines = html.split("\n");
    const out = [];
    let inList = false;

    for (const line of lines) {
      const trimmed = line.trim();
      if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
        if (!inList) {
          out.push("<ul>");
          inList = true;
        }
        out.push(`<li>${trimmed.slice(2)}</li>`);
      } else {
        if (inList) {
          out.push("</ul>");
          inList = false;
        }
        if (trimmed === "") continue;

        if (/^@@(BLOCK|IMAGE)_\d+@@$/.test(trimmed)) {
          out.push(trimmed);
        } else if (trimmed.startsWith("### ")) {
          out.push(`<h3>${trimmed.slice(4)}</h3>`);
        } else if (trimmed.startsWith("## ")) {
          out.push(`<h2>${trimmed.slice(3)}</h2>`);
        } else if (trimmed.startsWith("# ")) {
          out.push(`<h1>${trimmed.slice(2)}</h1>`);
        } else if (trimmed.startsWith("&gt; ")) {
          out.push(`<blockquote>${trimmed.slice(5)}</blockquote>`);
        } else {
          out.push(`<p>${line}</p>`);
        }
      }
    }
    if (inList) out.push("</ul>");

    let finalHtml = out.join("");

    blocks.forEach((block, idx) => {
      const blockHtml = `
        <div class="code-block-wrapper">
          <div class="code-block-header">
            <span>${escapeHtml(block.lang)}</span>
            <button type="button" class="copy-code-btn">Copy</button>
          </div>
          <pre><code>${escapeHtml(block.code)}</code></pre>
        </div>`;
      finalHtml = finalHtml.replace(`@@BLOCK_${idx}@@`, blockHtml);
    });

    images.forEach((img, idx) => {
      const safeUrl = escapeHtml(img.url);
      const safeAlt = escapeHtml(img.alt || "Image");
      finalHtml = finalHtml.replace(`@@IMAGE_${idx}@@`, `<img src="${safeUrl}" alt="${safeAlt}" style="max-width:100%;border-radius:8px;" />`);
    });

    return finalHtml || `<p>${escapeHtml(text)}</p>`;
  }

  function showError(msg) {
    els.errorBannerText.textContent = msg;
    els.errorBanner.classList.remove("hidden");
  }

  function hideError() {
    els.errorBanner.classList.add("hidden");
  }

  function closeSidebar() {
    els.sidebar.classList.remove("open");
    els.sidebarOverlay.classList.remove("open");
  }

  function scrollToBottom() {
    els.messagesContainer.scrollTop = els.messagesContainer.scrollHeight;
  }

  function syncModeUI(mode) {
    els.modeSelect.value = mode;
    els.modePills.querySelectorAll(".mode-pill").forEach((pill) => {
      pill.classList.toggle("active", pill.dataset.mode === mode);
    });
  }

  async function apiFetch(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  async function checkHealth() {
    try {
      const data = await apiFetch("/api/health");
      if (data.gemini_configured) {
        els.apiStatusBadge.classList.add("ready");
        els.apiStatusText.textContent = `Gemini (${data.model})`;
      } else {
        els.apiStatusBadge.classList.remove("ready");
        els.apiStatusText.textContent = "API key needed (.env)";
      }
    } catch {
      els.apiStatusText.textContent = "Server offline";
    }
  }

  async function loadConversations() {
    const data = await apiFetch("/api/conversations");
    state.conversations = data.conversations || [];
    renderConversationList();
  }

  async function selectConversation(conversationId) {
    hideError();
    const data = await apiFetch(`/api/conversations/${conversationId}`);
    const conv = data.conversation;
    state.activeConversationId = conv.id;
    els.activeChatTitle.textContent = conv.title;
    syncModeUI(conv.mode || "general");
    els.languageSelect.value = conv.language || "auto";
    els.exportBtn.classList.remove("hidden");
    renderConversationList();
    await renderMessages(conv.messages || []);
    closeSidebar();
  }

  async function renameConversation(conversationId, currentTitle, event) {
    event.stopPropagation();
    const next = window.prompt("Rename conversation:", currentTitle);
    if (!next || !next.trim()) return;
    await apiFetch(`/api/conversations/${conversationId}`, {
      method: "PATCH",
      body: JSON.stringify({ title: next.trim() }),
    });
    if (state.activeConversationId === conversationId) {
      els.activeChatTitle.textContent = next.trim();
    }
    await loadConversations();
  }

  async function deleteConversation(conversationId, event) {
    event.stopPropagation();
    await apiFetch(`/api/conversations/${conversationId}`, { method: "DELETE" });
    if (state.activeConversationId === conversationId) {
      startNewChatView();
    }
    await loadConversations();
  }

  function startNewChatView() {
    state.activeConversationId = null;
    els.activeChatTitle.textContent = "New Conversation";
    els.exportBtn.classList.add("hidden");
    renderConversationList();
    els.messagesContainer.innerHTML = "";
    els.messagesContainer.appendChild(els.welcomeScreen);
    els.welcomeScreen.classList.remove("hidden");
    closeSidebar();
    els.messageInput.focus();
  }

  function renderConversationList() {
    els.conversationList.innerHTML = "";
    const query = state.searchQuery.toLowerCase();
    const filtered = state.conversations.filter((c) => c.title.toLowerCase().includes(query));

    if (filtered.length === 0) {
      const empty = document.createElement("div");
      empty.style.padding = "12px";
      empty.style.fontSize = "0.84rem";
      empty.style.color = "var(--text-secondary)";
      empty.textContent = state.conversations.length ? "No matching chats." : "No conversations yet.";
      els.conversationList.appendChild(empty);
      return;
    }

    for (const conv of filtered) {
      const item = document.createElement("div");
      item.className = "conv-item" + (conv.id === state.activeConversationId ? " active" : "");
      item.addEventListener("click", () => selectConversation(conv.id));

      const title = document.createElement("span");
      title.className = "conv-title";
      title.textContent = conv.title;

      const actions = document.createElement("div");
      actions.className = "conv-actions";

      const renameBtn = document.createElement("button");
      renameBtn.className = "conv-action-btn";
      renameBtn.type = "button";
      renameBtn.title = "Rename";
      renameBtn.textContent = "✎";
      renameBtn.addEventListener("click", (e) => renameConversation(conv.id, conv.title, e));

      const delBtn = document.createElement("button");
      delBtn.className = "conv-action-btn delete";
      delBtn.type = "button";
      delBtn.title = "Delete";
      delBtn.textContent = "✕";
      delBtn.addEventListener("click", (e) => deleteConversation(conv.id, e));

      actions.appendChild(renameBtn);
      actions.appendChild(delBtn);
      item.appendChild(title);
      item.appendChild(actions);
      els.conversationList.appendChild(item);
    }
  }

  async function appendMessageElement(role, content) {
    els.welcomeScreen.classList.add("hidden");

    const row = document.createElement("div");
    row.className = `message-row ${role}`;

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";

    const roleLabel = document.createElement("div");
    roleLabel.className = "message-role";
    roleLabel.textContent = role === "user" ? "You" : "SmartChat AI";

    const body = document.createElement("div");
    body.className = "message-content";
    body.innerHTML =
      role === "model" ? renderMarkdown(content) : `<p>${escapeHtml(content).replace(/\n/g, "<br>")}</p>`;

    bubble.appendChild(roleLabel);
    bubble.appendChild(body);
    row.appendChild(bubble);
    els.messagesContainer.appendChild(row);
    scrollToBottom();
    return row;
  }

  function appendTypingIndicator() {
    els.welcomeScreen.classList.add("hidden");
    const row = document.createElement("div");
    row.className = "message-row model";
    row.innerHTML = `
      <div class="message-bubble">
        <div class="message-role">SmartChat AI</div>
        <div class="typing-dots"><span></span><span></span><span></span></div>
      </div>`;
    els.messagesContainer.appendChild(row);
    scrollToBottom();
    return row;
  }

  async function renderMessages(messages) {
    els.messagesContainer.innerHTML = "";
    if (!messages.length) {
      els.messagesContainer.appendChild(els.welcomeScreen);
      els.welcomeScreen.classList.remove("hidden");
      return;
    }
    for (const msg of messages) {
      await appendMessageElement(msg.role, msg.content);
    }
  }

  async function sendMessage(text) {
    const trimmed = text.trim();
    if (!trimmed || state.isSending) return;

    hideError();
    state.isSending = true;
    els.sendBtn.disabled = true;
    els.messageInput.value = "";
    els.messageInput.style.height = "auto";

    const userRow = await appendMessageElement("user", trimmed);
    const typingRow = appendTypingIndicator();

    try {
      const data = await apiFetch("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          conversation_id: state.activeConversationId,
          message: trimmed,
          mode: els.modeSelect.value,
          language: els.languageSelect.value,
        }),
      });

      typingRow.remove();
      state.activeConversationId = data.conversation.id;
      els.activeChatTitle.textContent = data.conversation.title;
      els.exportBtn.classList.remove("hidden");
      await appendMessageElement("model", data.assistant_message.content);
      await loadConversations();
    } catch (err) {
      typingRow.remove();
      userRow.remove();
      if (!els.messagesContainer.querySelector(".message-row")) {
        els.welcomeScreen.classList.remove("hidden");
      }
      els.messageInput.value = trimmed;
      showError(err.message);
    } finally {
      state.isSending = false;
      els.sendBtn.disabled = false;
      els.messageInput.focus();
    }
  }

  els.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(els.messageInput.value);
  });

  els.messageInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage(els.messageInput.value);
    }
  });

  els.messageInput.addEventListener("input", () => {
    els.messageInput.style.height = "auto";
    els.messageInput.style.height = Math.min(els.messageInput.scrollHeight, 160) + "px";
  });

  els.newChatBtn.addEventListener("click", startNewChatView);
  els.errorCloseBtn.addEventListener("click", hideError);

  els.conversationSearch.addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    renderConversationList();
  });

  els.menuToggleBtn.addEventListener("click", () => {
    els.sidebar.classList.add("open");
    els.sidebarOverlay.classList.add("open");
  });
  els.sidebarOverlay.addEventListener("click", closeSidebar);

  async function handleModeChange(newMode) {
    syncModeUI(newMode);
    if (state.activeConversationId) {
      await apiFetch(`/api/conversations/${state.activeConversationId}`, {
        method: "PATCH",
        body: JSON.stringify({ mode: newMode }),
      }).catch(() => {});
    }
  }

  els.modeSelect.addEventListener("change", () => handleModeChange(els.modeSelect.value));
  els.modePills.addEventListener("click", (e) => {
    const pill = e.target.closest(".mode-pill");
    if (pill) handleModeChange(pill.dataset.mode);
  });

  els.languageSelect.addEventListener("change", async () => {
    if (state.activeConversationId) {
      await apiFetch(`/api/conversations/${state.activeConversationId}`, {
        method: "PATCH",
        body: JSON.stringify({ language: els.languageSelect.value }),
      }).catch(() => {});
    }
  });

  els.exportBtn.addEventListener("click", () => {
    if (state.activeConversationId) {
      window.location.href = `/api/conversations/${state.activeConversationId}/export`;
    }
  });

  els.messagesContainer.addEventListener("click", async (e) => {
    if (e.target.classList.contains("copy-code-btn")) {
      const code = e.target.closest(".code-block-wrapper").querySelector("code").textContent;
      await navigator.clipboard.writeText(code);
      e.target.textContent = "Copied!";
      setTimeout(() => (e.target.textContent = "Copy"), 1500);
    }
  });

  els.themeToggleBtn.addEventListener("click", () => {
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    localStorage.setItem("smartchat-theme", next);
  });

  els.apiStatusBadge.addEventListener("click", () => {
    els.apiKeyModal.classList.remove("hidden");
    els.apiKeyInput.focus();
  });
  els.apiModalClose.addEventListener("click", () => els.apiKeyModal.classList.add("hidden"));

  els.apiKeyForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const key = els.apiKeyInput.value.trim();
    if (!key) return;
    try {
      await apiFetch("/api/config", {
        method: "POST",
        body: JSON.stringify({ gemini_api_key: key }),
      });
      els.apiKeyInput.value = "";
      els.apiKeyModal.classList.add("hidden");
      hideError();
      await checkHealth();
    } catch (err) {
      showError(err.message);
    }
  });

  const savedTheme = localStorage.getItem("smartchat-theme");
  if (savedTheme) {
    document.documentElement.setAttribute("data-theme", savedTheme);
  }
  syncModeUI("general");
  checkHealth();
  loadConversations();
})();
