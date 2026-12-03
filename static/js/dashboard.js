document.addEventListener("DOMContentLoaded", function () {
    const ACCESS_KEY = "medassist_access_token";
    const REFRESH_KEY = "medassist_refresh_token";

    // Core Elements
    const sidebar = document.getElementById("sidebar");
    const sidebarOverlay = document.getElementById("sidebarOverlay");
    const mobileMenuButton = document.getElementById("mobileMenuButton");
    const logoutBtn = document.getElementById("logoutBtn");

    const topbarTitle = document.getElementById("topbarTitle");
    const topbarSubtitleText = document.getElementById("topbarSubtitleText");
    const modeSelector = document.getElementById("modeSelector");
    const profileContextToggle = document.getElementById("profileContextToggle");
    const exportChatBtn = document.getElementById("exportChatBtn");
    const doctorSummaryBtn = document.getElementById("doctorSummaryBtn");
    const chatTopControls = document.getElementById("chatTopControls");

    // Views
    const viewPanels = {
        chat: document.getElementById("chatView"),
        tools: document.getElementById("toolsView"),
        notes: document.getElementById("notesView"),
        profile: document.getElementById("profileView"),
    };
    const navButtons = document.querySelectorAll(".dash-nav-btn");

    // Chat Elements
    const chatBox = document.getElementById("chatBox");
    const messageForm = document.getElementById("messageForm");
    const userInput = document.getElementById("userInput");
    const sendButton = document.getElementById("sendButton");
    const newChatButton = document.getElementById("newChatButton");
    const conversationList = document.getElementById("conversationList");
    const searchChatsInput = document.getElementById("searchChatsInput");

    const attachFileBtn = document.getElementById("attachFileBtn");
    const contextFileInput = document.getElementById("contextFileInput");
    const attachmentPillBar = document.getElementById("attachmentPillBar");
    const attachmentLabel = document.getElementById("attachmentLabel");
    const removeAttachmentBtn = document.getElementById("removeAttachmentBtn");
    const voiceInputBtn = document.getElementById("voiceInputBtn");

    // State
    let currentConversationId = null;
    let isGenerating = false;
    let currentMode = modeSelector ? modeSelector.value : "general";
    let attachedContext = { filename: "", text: "" };
    let activeSpeechUtterance = null;
    let recognition = null;
    let isRecording = false;

    const welcomeTemplateHtml = chatBox ? chatBox.innerHTML : "";

    /* =====================================================
       AUTH FETCH WITH AUTOMATIC JWT REFRESH
       ===================================================== */

    async function refreshAccessToken() {
        const refreshToken = localStorage.getItem(REFRESH_KEY) || "";
        try {
            const res = await fetch("/api/auth/refresh", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({ refresh_token: refreshToken }),
            });
            if (!res.ok) return null;
            const data = await res.json();
            if (data.success && data.access_token) {
                localStorage.setItem(ACCESS_KEY, data.access_token);
                return data.access_token;
            }
            return null;
        } catch (err) {
            return null;
        }
    }

    async function authFetch(url, options = {}, retried = false) {
        const token = localStorage.getItem(ACCESS_KEY);
        const headers = new Headers(options.headers || {});
        if (token && !headers.has("Authorization")) {
            headers.set("Authorization", "Bearer " + token);
        }

        const res = await fetch(url, {
            ...options,
            headers,
            credentials: "same-origin",
        });

        if (res.status === 401 && !retried) {
            const newToken = await refreshAccessToken();
            if (newToken) {
                return authFetch(url, options, true);
            }
            localStorage.removeItem(ACCESS_KEY);
            localStorage.removeItem(REFRESH_KEY);
            window.location.href = "/login";
            throw new Error("Session expired.");
        }
        return res;
    }

    /* =====================================================
       TOASTS & UTILITIES
       ===================================================== */

    function showToast(message, type = "info") {
        let container = document.getElementById("toastContainer");
        if (!container) {
            container = document.createElement("div");
            container.id = "toastContainer";
            container.className = "toast-container";
            document.body.appendChild(container);
        }
        const toast = document.createElement("div");
        toast.className = "toast " + (type === "success" ? "toast-success" : type === "error" ? "toast-error" : "");
        toast.textContent = message;
        container.appendChild(toast);
        setTimeout(() => toast.remove(), 3200);
    }

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text;
        return div.innerHTML;
    }

    function scrollBottom() {
        if (chatBox) {
            chatBox.scrollTop = chatBox.scrollHeight;
        }
    }

    /* =====================================================
       SAFE MARKDOWN FORMATTER
       ===================================================== */

    function formatAssistantResponse(text) {
        if (!text) return "";

        let isEmergency = /medical emergency|nearest emergency room|call your local emergency/i.test(text);
        let html = escapeHtml(text).replace(/\r\n/g, "\n").replace(/\r/g, "\n");

        // Code blocks
        const codeBlocks = [];
        html = html.replace(/```([\s\S]*?)```/g, function (_, code) {
            const idx = codeBlocks.length;
            codeBlocks.push("<pre><code>" + code.trim() + "</code></pre>");
            return "__CODE_BLOCK_" + idx + "__";
        });

        // Inline formatting
        html = html.replace(/^###\s+(.+)$/gm, "<h4>$1</h4>");
        html = html.replace(/^##\s+(.+)$/gm, "<h3>$1</h3>");
        html = html.replace(/^#\s+(.+)$/gm, "<h3>$1</h3>");
        html = html.replace(/^&gt;\s+(.+)$/gm, "<blockquote>$1</blockquote>");
        html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
        html = html.replace(/(^|[^\*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
        html = html.replace(/`([^`]+)`/g, "<code>$1</code>");

        // Lists (bullet & numbered)
        const lines = html.split("\n");
        const out = [];
        let listType = null;

        function closeList() {
            if (listType) {
                out.push("</" + listType + ">");
                listType = null;
            }
        }

        for (let i = 0; i < lines.length; i++) {
            const line = lines[i];
            const bulletMatch = line.match(/^\s*[-*]\s+(.+)$/);
            const numMatch = line.match(/^\s*\d+\.\s+(.+)$/);

            if (bulletMatch) {
                if (listType !== "ul") {
                    closeList();
                    listType = "ul";
                    out.push("<ul>");
                }
                out.push("<li>" + bulletMatch[1] + "</li>");
            } else if (numMatch) {
                if (listType !== "ol") {
                    closeList();
                    listType = "ol";
                    out.push("<ol>");
                }
                out.push("<li>" + numMatch[1] + "</li>");
            } else {
                closeList();
                if (/^<(h3|h4|blockquote)>/i.test(line) || /^__CODE_BLOCK_\d+__$/.test(line)) {
                    out.push(line);
                } else if (line.trim() === "---") {
                    out.push("<hr>");
                } else if (line.trim() === "") {
                    out.push("");
                } else {
                    out.push("<p>" + line + "</p>");
                }
            }
        }
        closeList();

        html = out.join("\n").replace(/__CODE_BLOCK_(\d+)__/g, (_, idx) => codeBlocks[Number(idx)] || "");

        if (isEmergency) {
            html =
                '<div class="emergency-inline-banner">Emergency Safety Alert: If this is urgent, seek immediate emergency medical care or call local emergency services.</div>' +
                html;
        }
        return html;
    }

    /* =====================================================
       VIEW NAVIGATION
       ===================================================== */

    function switchView(viewName) {
        Object.keys(viewPanels).forEach((key) => {
            if (viewPanels[key]) {
                viewPanels[key].classList.toggle("hidden", key !== viewName);
            }
        });
        navButtons.forEach((btn) => {
            btn.classList.toggle("active", btn.dataset.view === viewName);
        });
        if (chatTopControls) {
            chatTopControls.classList.toggle("hidden", viewName !== "chat");
        }

        const titles = {
            chat: ["AI Consultation", "Evidence-grounded medical companion"],
            tools: ["Health Calculators & Clinical Tools", "BMI, metabolic estimation, vitals reference & visit prep"],
            notes: ["Saved Notes & Medical Bookmarks", "Your personal library of bookmarked answers and notes"],
            profile: ["Health Profile & JWT Security", "Manage medical context preferences and session security"],
        };
        const [t, s] = titles[viewName] || titles.chat;
        if (topbarTitle) topbarTitle.textContent = t;
        if (topbarSubtitleText) topbarSubtitleText.textContent = s;

        if (window.innerWidth <= 860) {
            closeMobileSidebar();
        }
    }

    navButtons.forEach((btn) => {
        btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    /* =====================================================
       MOBILE SIDEBAR & LOGOUT
       ===================================================== */

    function closeMobileSidebar() {
        if (sidebar) sidebar.classList.remove("open");
        if (sidebarOverlay) sidebarOverlay.classList.remove("show");
    }

    if (mobileMenuButton) {
        mobileMenuButton.addEventListener("click", () => {
            sidebar.classList.toggle("open");
            sidebarOverlay.classList.toggle("show");
        });
    }
    if (sidebarOverlay) {
        sidebarOverlay.addEventListener("click", closeMobileSidebar);
    }

    if (logoutBtn) {
        logoutBtn.addEventListener("click", async () => {
            try {
                await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
            } finally {
                localStorage.removeItem(ACCESS_KEY);
                localStorage.removeItem(REFRESH_KEY);
                window.location.href = "/login";
            }
        });
    }

    /* =====================================================
       CHAT MESSAGE RENDERING + POWER FEATURES
       ===================================================== */

    function removeWelcomeIfPresent() {
        const welcome = chatBox.querySelector(".welcome-container");
        if (welcome) welcome.remove();
    }

    function addUserMessage(text) {
        removeWelcomeIfPresent();
        const wrap = document.createElement("div");
        wrap.className = "chat-message user";
        const bubble = document.createElement("div");
        bubble.className = "bubble";
        bubble.textContent = text;
        wrap.appendChild(bubble);
        chatBox.appendChild(wrap);
        scrollBottom();
    }

    function createBotMessageShell() {
        removeWelcomeIfPresent();
        const wrap = document.createElement("div");
        wrap.className = "chat-message bot";

        const avatar = document.createElement("div");
        avatar.className = "bot-avatar-badge";
        avatar.innerHTML =
            '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14M5 12h14"/></svg>';

        const col = document.createElement("div");
        col.className = "message-col";

        const bubble = document.createElement("div");
        bubble.className = "bubble assistant-response";

        const metaSlot = document.createElement("div");
        metaSlot.className = "message-meta-slot";

        col.appendChild(bubble);
        col.appendChild(metaSlot);
        wrap.appendChild(avatar);
        wrap.appendChild(col);
        chatBox.appendChild(wrap);
        scrollBottom();

        return { wrap, bubble, metaSlot };
    }

    function attachBotMessageExtras(metaSlot, rawText, meta) {
        if (!metaSlot) return;
        metaSlot.innerHTML = "";

        const messageId = meta && meta.id ? meta.id : null;
        const sources = (meta && meta.sources) || [];
        const followUps = (meta && meta.follow_ups) || [];
        const currentFeedback = meta && meta.feedback ? meta.feedback : null;

        // 1. Toolbar (Copy, Listen, Bookmark, Feedback, Regenerate)
        const toolbar = document.createElement("div");
        toolbar.className = "message-toolbar";

        const copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "msg-action-btn";
        copyBtn.textContent = "Copy";
        copyBtn.addEventListener("click", async () => {
            await navigator.clipboard.writeText(rawText);
            copyBtn.textContent = "Copied";
            setTimeout(() => (copyBtn.textContent = "Copy"), 1400);
        });
        toolbar.appendChild(copyBtn);

        if ("speechSynthesis" in window) {
            const speakBtn = document.createElement("button");
            speakBtn.type = "button";
            speakBtn.className = "msg-action-btn";
            speakBtn.textContent = "Read Aloud";
            speakBtn.addEventListener("click", () => {
                if (window.speechSynthesis.speaking) {
                    window.speechSynthesis.cancel();
                    speakBtn.textContent = "Read Aloud";
                    speakBtn.classList.remove("active");
                    return;
                }
                const cleanSpeech = rawText.replace(/[*#`>_]/g, " ");
                activeSpeechUtterance = new SpeechSynthesisUtterance(cleanSpeech);
                activeSpeechUtterance.onend = () => {
                    speakBtn.textContent = "Read Aloud";
                    speakBtn.classList.remove("active");
                };
                speakBtn.textContent = "Stop Audio";
                speakBtn.classList.add("active");
                window.speechSynthesis.speak(activeSpeechUtterance);
            });
            toolbar.appendChild(speakBtn);
        }

        const saveNoteBtn = document.createElement("button");
        saveNoteBtn.type = "button";
        saveNoteBtn.className = "msg-action-btn";
        saveNoteBtn.textContent = "Save to Notes";
        saveNoteBtn.addEventListener("click", async () => {
            const title = rawText.split("\n")[0].replace(/[*#]/g, "").trim().slice(0, 75) || "Medical Answer";
            try {
                const res = await authFetch("/api/notes", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ title, content: rawText, category: "Bookmarked Answer" }),
                });
                const data = await res.json();
                if (res.ok && data.success) {
                    prependNoteCard(data.note);
                    saveNoteBtn.textContent = "Saved";
                    saveNoteBtn.classList.add("active");
                    showToast("Answer saved to Health Notes.", "success");
                }
            } catch (e) {
                showToast("Could not save note.", "error");
            }
        });
        toolbar.appendChild(saveNoteBtn);

        if (messageId) {
            const upBtn = document.createElement("button");
            upBtn.type = "button";
            upBtn.className = "msg-action-btn" + (currentFeedback === "helpful" ? " active" : "");
            upBtn.textContent = "Helpful";

            const downBtn = document.createElement("button");
            downBtn.type = "button";
            downBtn.className = "msg-action-btn" + (currentFeedback === "not_helpful" ? " active" : "");
            downBtn.textContent = "Not Helpful";

            async function sendFeedback(val) {
                const res = await authFetch(`/api/message/${messageId}/feedback`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ feedback: val }),
                });
                if (res.ok) {
                    upBtn.classList.toggle("active", val === "helpful");
                    downBtn.classList.toggle("active", val === "not_helpful");
                    showToast("Feedback recorded.", "success");
                }
            }
            upBtn.addEventListener("click", () => sendFeedback("helpful"));
            downBtn.addEventListener("click", () => sendFeedback("not_helpful"));
            toolbar.appendChild(upBtn);
            toolbar.appendChild(downBtn);
        }

        const regenBtn = document.createElement("button");
        regenBtn.type = "button";
        regenBtn.className = "msg-action-btn";
        regenBtn.textContent = "Regenerate";
        regenBtn.addEventListener("click", () => {
            if (!isGenerating && currentConversationId) {
                sendMessage(null, true);
            }
        });
        toolbar.appendChild(regenBtn);

        metaSlot.appendChild(toolbar);

        // 2. Source Citations Drawer
        if (sources.length > 0) {
            const drawer = document.createElement("div");
            drawer.className = "sources-drawer";

            const toggleBtn = document.createElement("button");
            toggleBtn.type = "button";
            toggleBtn.className = "sources-toggle-btn";
            toggleBtn.textContent = `View ${sources.length} Medical Reference Source${sources.length > 1 ? "s" : ""}`;

            const list = document.createElement("div");
            list.className = "sources-list hidden";

            sources.forEach((src) => {
                const item = document.createElement("div");
                item.className = "source-item";
                const pageInfo = src.page ? ` • Page ${src.page}` : "";
                item.innerHTML = `<div class="source-item-title">${escapeHtml(src.source)}${escapeHtml(pageInfo)}</div>
                    <div class="source-item-excerpt">${escapeHtml(src.excerpt || "")}</div>`;
                list.appendChild(item);
            });

            toggleBtn.addEventListener("click", () => list.classList.toggle("hidden"));
            drawer.appendChild(toggleBtn);
            drawer.appendChild(list);
            metaSlot.appendChild(drawer);
        }

        // 3. Smart Follow-up Chips
        if (followUps.length > 0) {
            const chipsRow = document.createElement("div");
            chipsRow.className = "followup-chips";
            followUps.forEach((q) => {
                const chip = document.createElement("button");
                chip.type = "button";
                chip.className = "followup-chip";
                chip.textContent = q;
                chip.addEventListener("click", () => {
                    if (!isGenerating) {
                        sendMessage(q, false);
                    }
                });
                chipsRow.appendChild(chip);
            });
            metaSlot.appendChild(chipsRow);
        }
    }

    function showWelcome() {
        chatBox.innerHTML = welcomeTemplateHtml;
        bindWelcomeListeners();
    }

    /* =====================================================
       CONVERSATION MANAGEMENT
       ===================================================== */

    function renderConversationItem(conv) {
        const existing = document.querySelector(`.conversation-item[data-id="${conv.id}"]`);
        if (existing) {
            const nameEl = existing.querySelector(".conversation-name");
            if (nameEl) nameEl.textContent = conv.title;
            return existing;
        }

        const item = document.createElement("div");
        item.className = "conversation-item" + (conv.is_pinned ? " pinned" : "");
        item.dataset.id = conv.id;
        item.dataset.title = conv.title;

        item.innerHTML = `
            <div class="conversation-info">
                <span class="conversation-name">${escapeHtml(conv.title)}</span>
            </div>
            <div class="conv-item-actions">
                <button type="button" class="conv-icon-btn pin-btn ${conv.is_pinned ? "is-pinned" : ""}" data-id="${conv.id}" title="Pin conversation">★</button>
                <button type="button" class="conv-icon-btn rename-btn" data-id="${conv.id}" title="Rename">✎</button>
                <button type="button" class="conv-icon-btn delete-btn" data-id="${conv.id}" title="Delete">×</button>
            </div>
        `;
        conversationList.prepend(item);
        return item;
    }

    function setActiveConversationItem(id) {
        document.querySelectorAll(".conversation-item").forEach((el) => {
            el.classList.toggle("active", el.dataset.id === id);
        });
    }

    async function loadConversation(id) {
        try {
            const res = await authFetch("/conversation/" + encodeURIComponent(id));
            if (!res.ok) return;
            const data = await res.json();
            if (!data.success) return;

            switchView("chat");
            currentConversationId = id;
            setActiveConversationItem(id);

            if (data.conversation && data.conversation.mode && modeSelector) {
                currentMode = data.conversation.mode;
                modeSelector.value = currentMode;
            }

            chatBox.innerHTML = "";
            if (!data.messages || data.messages.length === 0) {
                showWelcome();
                return;
            }

            data.messages.forEach((msg, index) => {
                if (msg.role === "user") {
                    addUserMessage(msg.content);
                } else if (msg.role === "assistant") {
                    const { bubble, metaSlot } = createBotMessageShell();
                    bubble.innerHTML = formatAssistantResponse(msg.content);
                    const isLast = index === data.messages.length - 1;
                    attachBotMessageExtras(metaSlot, msg.content, {
                        id: msg.id,
                        sources: msg.sources || [],
                        follow_ups: isLast ? [] : [],
                        feedback: msg.feedback,
                    });
                }
            });
            scrollBottom();
            if (window.innerWidth <= 860) closeMobileSidebar();
        } catch (err) {
            console.error("Failed to load conversation:", err);
        }
    }

    async function createNewChat() {
        if (isGenerating) return;
        try {
            const res = await authFetch("/new_chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mode: currentMode }),
            });
            const data = await res.json();
            if (!res.ok || !data.success) return;

            currentConversationId = data.conversation_id;
            switchView("chat");
            showWelcome();
            renderConversationItem({
                id: data.conversation_id,
                title: data.title,
                is_pinned: false,
            });
            setActiveConversationItem(data.conversation_id);
            userInput.focus();
        } catch (err) {
            showToast("Could not create consultation.", "error");
        }
    }

    if (newChatButton) {
        newChatButton.addEventListener("click", createNewChat);
    }

    if (searchChatsInput) {
        searchChatsInput.addEventListener("input", () => {
            const query = searchChatsInput.value.trim().toLowerCase();
            document.querySelectorAll(".conversation-item").forEach((item) => {
                const text = (item.querySelector(".conversation-name")?.textContent || "").toLowerCase();
                item.style.display = text.includes(query) ? "flex" : "none";
            });
        });
    }

    if (conversationList) {
        conversationList.addEventListener("click", async (event) => {
            const deleteBtn = event.target.closest(".delete-btn");
            if (deleteBtn) {
                event.stopPropagation();
                const id = deleteBtn.dataset.id;
                if (!confirm("Delete this consultation permanently?")) return;
                const res = await authFetch("/conversation/" + encodeURIComponent(id), { method: "DELETE" });
                if (res.ok) {
                    document.querySelector(`.conversation-item[data-id="${id}"]`)?.remove();
                    if (currentConversationId === id) {
                        currentConversationId = null;
                        showWelcome();
                    }
                    showToast("Consultation deleted.", "success");
                }
                return;
            }

            const pinBtn = event.target.closest(".pin-btn");
            if (pinBtn) {
                event.stopPropagation();
                const id = pinBtn.dataset.id;
                const nextPinned = !pinBtn.classList.contains("is-pinned");
                const res = await authFetch("/conversation/" + encodeURIComponent(id), {
                    method: "PATCH",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ is_pinned: nextPinned }),
                });
                if (res.ok) {
                    pinBtn.classList.toggle("is-pinned", nextPinned);
                    pinBtn.closest(".conversation-item")?.classList.toggle("pinned", nextPinned);
                    showToast(nextPinned ? "Pinned consultation." : "Unpinned.", "success");
                }
                return;
            }

            const renameBtn = event.target.closest(".rename-btn");
            if (renameBtn) {
                event.stopPropagation();
                const id = renameBtn.dataset.id;
                const item = renameBtn.closest(".conversation-item");
                const nameEl = item.querySelector(".conversation-name");
                const updated = prompt("Rename consultation:", nameEl.textContent);
                if (updated && updated.trim()) {
                    const res = await authFetch("/conversation/" + encodeURIComponent(id), {
                        method: "PATCH",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ title: updated.trim() }),
                    });
                    if (res.ok) {
                        nameEl.textContent = updated.trim();
                        showToast("Renamed.", "success");
                    }
                }
                return;
            }

            const item = event.target.closest(".conversation-item");
            if (item) {
                loadConversation(item.dataset.id);
            }
        });
    }

    if (exportChatBtn) {
        exportChatBtn.addEventListener("click", async () => {
            if (!currentConversationId) {
                showToast("Start or select a conversation first.", "error");
                return;
            }
            exportChatBtn.disabled = true;
            const prevLabel = exportChatBtn.textContent;
            exportChatBtn.textContent = "Generating PDF...";
            try {
                const res = await authFetch(
                    "/conversation/" + encodeURIComponent(currentConversationId) + "/export.pdf"
                );
                if (!res.ok) {
                    throw new Error("PDF export failed.");
                }
                const blob = await res.blob();
                const disposition = res.headers.get("Content-Disposition") || "";
                const match = disposition.match(/filename="([^"]+)"/);
                const filename = match ? match[1] : "medical-consultation-report.pdf";

                const blobUrl = URL.createObjectURL(blob);
                const link = document.createElement("a");
                link.href = blobUrl;
                link.download = filename;
                document.body.appendChild(link);
                link.click();
                link.remove();
                setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
                showToast("PDF report downloaded.", "success");
            } catch (err) {
                showToast("Could not export PDF report.", "error");
            } finally {
                exportChatBtn.disabled = false;
                exportChatBtn.textContent = prevLabel;
            }
        });
    }

    if (doctorSummaryBtn) {
        doctorSummaryBtn.addEventListener("click", async () => {
            if (!currentConversationId) {
                showToast("Start or select a conversation first.", "error");
                return;
            }
            try {
                const res = await authFetch("/conversation/" + encodeURIComponent(currentConversationId) + "/doctor-summary");
                const data = await res.json();
                if (!res.ok || !data.success) {
                    showToast(data.error || "Unable to generate doctor summary.", "error");
                    return;
                }
                await navigator.clipboard.writeText(data.summary);
                showToast("Doctor Visit Handoff Summary copied to clipboard!", "success");
            } catch (err) {
                showToast("Could not copy doctor summary.", "error");
            }
        });
    }

    if (modeSelector) {
        modeSelector.addEventListener("change", async () => {
            currentMode = modeSelector.value;
            syncWelcomeModeCards();
            if (currentConversationId) {
                await authFetch("/conversation/" + encodeURIComponent(currentConversationId), {
                    method: "PATCH",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ mode: currentMode }),
                });
            }
        });
    }

    /* =====================================================
       ATTACHMENT UPLOAD & VOICE INPUT
       ===================================================== */

    if (attachFileBtn && contextFileInput) {
        attachFileBtn.addEventListener("click", () => contextFileInput.click());
        contextFileInput.addEventListener("change", async () => {
            const file = contextFileInput.files[0];
            if (!file) return;

            const fd = new FormData();
            fd.append("file", file);
            showToast("Extracting text from " + file.name + "...");

            try {
                const res = await authFetch("/api/upload-context", { method: "POST", body: fd });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    showToast(data.error || "File upload failed.", "error");
                    return;
                }
                attachedContext = { filename: data.filename, text: data.text };
                attachmentLabel.textContent = `Attached: ${data.filename} (${data.char_count} chars)`;
                attachmentPillBar.classList.remove("hidden");
                showToast("Clinical context attached for your next question.", "success");
            } catch (e) {
                showToast("Unable to process file.", "error");
            } finally {
                contextFileInput.value = "";
            }
        });
    }

    if (removeAttachmentBtn) {
        removeAttachmentBtn.addEventListener("click", () => {
            attachedContext = { filename: "", text: "" };
            attachmentPillBar.classList.add("hidden");
        });
    }

    if (voiceInputBtn) {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            voiceInputBtn.title = "Voice input not supported in this browser";
            voiceInputBtn.style.opacity = "0.5";
        } else {
            recognition = new SpeechRecognition();
            recognition.lang = "en-US";
            recognition.interimResults = false;

            recognition.onresult = (event) => {
                const transcript = event.results[0][0].transcript;
                userInput.value = (userInput.value ? userInput.value + " " : "") + transcript;
                userInput.focus();
            };
            recognition.onend = () => {
                isRecording = false;
                voiceInputBtn.classList.remove("recording");
            };
            recognition.onerror = () => {
                isRecording = false;
                voiceInputBtn.classList.remove("recording");
                showToast("Microphone input stopped.", "error");
            };

            voiceInputBtn.addEventListener("click", () => {
                if (isRecording) {
                    recognition.stop();
                } else {
                    isRecording = true;
                    voiceInputBtn.classList.add("recording");
                    recognition.start();
                }
            });
        }
    }

    /* =====================================================
       SEND / STREAM CHAT MESSAGE
       ===================================================== */

    async function sendMessage(overrideText = null, regenerate = false) {
        if (isGenerating) return;

        const message = overrideText !== null ? overrideText.trim() : userInput.value.trim();
        if (!regenerate && !message) return;

        isGenerating = true;
        sendButton.disabled = true;

        let bubble = null;
        let metaSlot = null;

        try {
            if (!currentConversationId) {
                const res = await authFetch("/new_chat", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ mode: currentMode }),
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    showToast(data.error || "Unable to start consultation.", "error");
                    return;
                }
                currentConversationId = data.conversation_id;
                renderConversationItem({ id: currentConversationId, title: data.title, is_pinned: false });
                setActiveConversationItem(currentConversationId);
            }

            if (regenerate) {
                const botMessages = chatBox.querySelectorAll(".chat-message.bot");
                if (botMessages.length > 0) {
                    botMessages[botMessages.length - 1].remove();
                }
            } else {
                const displayMsg = attachedContext.filename
                    ? `[Attached: ${attachedContext.filename}]\n${message}`
                    : message;
                addUserMessage(displayMsg);
                if (overrideText === null) userInput.value = "";
            }

            const shell = createBotMessageShell();
            bubble = shell.bubble;
            metaSlot = shell.metaSlot;
            bubble.innerHTML = '<div class="typing-indicator"><span></span><span></span><span></span></div>';

            const fd = new FormData();
            fd.append("msg", message);
            fd.append("conversation_id", currentConversationId);
            fd.append("mode", currentMode);
            fd.append("use_profile", profileContextToggle && profileContextToggle.checked ? "true" : "false");
            fd.append("regenerate", regenerate ? "true" : "false");
            if (!regenerate && attachedContext.text) {
                fd.append("attachment_text", attachedContext.text);
                fd.append("attachment_name", attachedContext.filename);
                attachedContext = { filename: "", text: "" };
                attachmentPillBar.classList.add("hidden");
            }

            const res = await authFetch("/chat", { method: "POST", body: fd });
            if (!res.ok || !res.body) throw new Error("Streaming error");

            const headerConvId = res.headers.get("X-Conversation-Id");
            if (headerConvId) {
                currentConversationId = headerConvId;
            }

            const reader = res.body.getReader();
            const decoder = new TextDecoder("utf-8");
            let fullText = "";
            bubble.innerHTML = "";

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                const chunk = decoder.decode(value, { stream: true });
                if (chunk) {
                    fullText += chunk;
                    bubble.innerHTML = formatAssistantResponse(fullText);
                    scrollBottom();
                }
            }
            const tail = decoder.decode();
            if (tail) fullText += tail;
            bubble.innerHTML = formatAssistantResponse(fullText);

            // Immediately re-enable input/send so user can ask the next question without waiting
            isGenerating = false;
            sendButton.disabled = false;
            userInput.disabled = false;
            userInput.focus();

            // Update sidebar title if it's still New Consultation
            if (!regenerate) {
                const item = document.querySelector(`.conversation-item[data-id="${currentConversationId}"]`);
                const nameEl = item?.querySelector(".conversation-name");
                if (nameEl && nameEl.textContent.trim() === "New Consultation") {
                    const cleanTitle = message.replace(/\s+/g, " ").trim();
                    nameEl.textContent = cleanTitle.length > 48 ? cleanTitle.slice(0, 48).trim() + "..." : cleanTitle;
                }
                if (item) conversationList.prepend(item);
            }

            // Fetch saved message ID, retrieved sources, and smart follow-ups non-blockingly
            try {
                const metaController = typeof AbortController !== "undefined" ? new AbortController() : null;
                const metaTimer = metaController ? setTimeout(() => metaController.abort(), 6000) : null;
                const metaRes = await authFetch(
                    `/api/conversation/${encodeURIComponent(currentConversationId)}/latest-meta`,
                    metaController ? { signal: metaController.signal } : {}
                );
                if (metaTimer) clearTimeout(metaTimer);
                if (metaRes.ok) {
                    const metaData = await metaRes.json();
                    attachBotMessageExtras(metaSlot, fullText, metaData.meta || {});
                } else {
                    attachBotMessageExtras(metaSlot, fullText, {});
                }
            } catch (e) {
                attachBotMessageExtras(metaSlot, fullText, {});
            }

            scrollBottom();
        } catch (err) {
            if (bubble) {
                bubble.innerHTML = "<p><strong>Unable to generate response.</strong> Please try again.</p>";
            } else {
                showToast("Unable to send message. Please try again.", "error");
            }
        } finally {
            isGenerating = false;
            sendButton.disabled = false;
            userInput.disabled = false;
            userInput.focus();
        }
    }

    if (messageForm) {
        messageForm.addEventListener("submit", (e) => {
            e.preventDefault();
            sendMessage();
        });
    }

    function syncWelcomeModeCards() {
        document.querySelectorAll(".mode-quick-card").forEach((card) => {
            card.classList.toggle("active", card.dataset.mode === currentMode);
        });
    }

    function bindWelcomeListeners() {
        document.querySelectorAll(".suggestion").forEach((btn) => {
            btn.addEventListener("click", () => {
                if (!isGenerating) sendMessage(btn.dataset.question, false);
            });
        });
        document.querySelectorAll(".mode-quick-card").forEach((card) => {
            card.addEventListener("click", () => {
                currentMode = card.dataset.mode;
                if (modeSelector) modeSelector.value = currentMode;
                syncWelcomeModeCards();
            });
        });
        syncWelcomeModeCards();
    }
    bindWelcomeListeners();

    /* =====================================================
       INTERACTIVE HEALTH CALCULATORS & TOOLS
       ===================================================== */

    const bmiForm = document.getElementById("bmiForm");
    const bmiResult = document.getElementById("bmiResult");
    if (bmiForm && bmiResult) {
        bmiForm.addEventListener("submit", (e) => {
            e.preventDefault();
            const weightKg = parseFloat(document.getElementById("bmiWeight").value);
            const heightCm = parseFloat(document.getElementById("bmiHeight").value);
            if (!weightKg || !heightCm || heightCm <= 0) return;

            const heightM = heightCm / 100;
            const bmi = weightKg / (heightM * heightM);
            let category = "Normal weight";
            if (bmi < 18.5) category = "Underweight";
            else if (bmi >= 25 && bmi < 30) category = "Overweight";
            else if (bmi >= 30) category = "Obesity range";

            const minIdeal = (18.5 * heightM * heightM).toFixed(1);
            const maxIdeal = (24.9 * heightM * heightM).toFixed(1);

            bmiResult.innerHTML = `
                <strong>BMI: ${bmi.toFixed(1)} kg/m² (${category})</strong><br>
                Reference healthy weight range for ${heightCm} cm: <strong>${minIdeal} – ${maxIdeal} kg</strong>.<br>
                <button type="button" class="btn btn-secondary btn-sm" style="margin-top:8px" id="askBmiAiBtn">
                    Ask AI About Healthy Weight & BMI
                </button>
            `;
            bmiResult.classList.remove("hidden");
            document.getElementById("askBmiAiBtn")?.addEventListener("click", () => {
                switchView("chat");
                sendMessage("What health risks and preventive recommendations are associated with BMI and weight management?", false);
            });
        });
    }

    const bmrForm = document.getElementById("bmrForm");
    const bmrResult = document.getElementById("bmrResult");
    if (bmrForm && bmrResult) {
        bmrForm.addEventListener("submit", (e) => {
            e.preventDefault();
            const age = parseFloat(document.getElementById("bmrAge").value);
            const sex = document.getElementById("bmrSex").value;
            const weight = parseFloat(document.getElementById("bmrWeight").value);
            const height = parseFloat(document.getElementById("bmrHeight").value);
            const activity = parseFloat(document.getElementById("bmrActivity").value);
            if (!age || !weight || !height) return;

            const bmr =
                sex === "male"
                    ? 10 * weight + 6.25 * height - 5 * age + 5
                    : 10 * weight + 6.25 * height - 5 * age - 161;
            const tdee = bmr * activity;
            const waterLiters = (weight * 0.033).toFixed(2);

            bmrResult.innerHTML = `
                <strong>Estimated BMR:</strong> ${Math.round(bmr)} kcal/day<br>
                <strong>Daily Energy Maintenance (TDEE):</strong> ~${Math.round(tdee)} kcal/day<br>
                <strong>Baseline Hydration Guide:</strong> ~${waterLiters} L/day
            `;
            bmrResult.classList.remove("hidden");
        });
    }

    const copyVisitPrepBtn = document.getElementById("copyVisitPrepBtn");
    if (copyVisitPrepBtn) {
        copyVisitPrepBtn.addEventListener("click", async () => {
            const chief = document.getElementById("prepChiefConcern").value.trim();
            const duration = document.getElementById("prepDuration").value.trim();
            const meds = document.getElementById("prepMeds").value.trim();
            const questions = document.getElementById("prepQuestions").value.trim();

            const summary = [
                "DOCTOR VISIT PREPARATION SUMMARY",
                `Primary Concern: ${chief || "Not specified"}`,
                `Duration & Severity: ${duration || "Not specified"}`,
                `Current Medications / Allergies: ${meds || "None listed"}`,
                `Questions for Clinician: ${questions || "None listed"}`,
            ].join("\n");

            await navigator.clipboard.writeText(summary);
            showToast("Visit preparation summary copied to clipboard.", "success");
        });
    }

    /* =====================================================
       SAVED NOTES & HEALTH PROFILE
       ===================================================== */

    const notesGrid = document.getElementById("notesGrid");
    const newNoteForm = document.getElementById("newNoteForm");

    function prependNoteCard(note) {
        if (!notesGrid || !note) return;
        const emptyMsg = document.getElementById("emptyNotesState");
        if (emptyMsg) emptyMsg.remove();

        const card = document.createElement("div");
        card.className = "note-card";
        card.dataset.noteId = note.id;
        card.innerHTML = `
            <div class="note-card-head">
                <div>
                    <span class="note-tag">${escapeHtml(note.category || "Note")}</span>
                    <h4 style="margin-top:6px;">${escapeHtml(note.title)}</h4>
                </div>
                <button type="button" class="btn btn-danger-outline btn-sm delete-note-btn" data-id="${note.id}">Delete</button>
            </div>
            <div class="note-content">${escapeHtml(note.content)}</div>
        `;
        notesGrid.prepend(card);
    }

    if (newNoteForm) {
        newNoteForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const title = document.getElementById("noteTitleInput").value.trim();
            const category = document.getElementById("noteCategoryInput").value;
            const content = document.getElementById("noteContentInput").value.trim();
            if (!content) return;

            const res = await authFetch("/api/notes", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ title, category, content }),
            });
            const data = await res.json();
            if (res.ok && data.success) {
                prependNoteCard(data.note);
                newNoteForm.reset();
                showToast("Health note saved.", "success");
            }
        });
    }

    if (notesGrid) {
        notesGrid.addEventListener("click", async (e) => {
            const delBtn = e.target.closest(".delete-note-btn");
            if (!delBtn) return;
            const id = delBtn.dataset.id;
            const res = await authFetch(`/api/notes/${encodeURIComponent(id)}`, { method: "DELETE" });
            if (res.ok) {
                delBtn.closest(".note-card")?.remove();
                showToast("Note deleted.", "success");
            }
        });
    }

    const healthProfileForm = document.getElementById("healthProfileForm");
    if (healthProfileForm) {
        healthProfileForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const payload = {
                full_name: document.getElementById("profName").value.trim(),
                age: document.getElementById("profAge").value,
                biological_sex: document.getElementById("profSex").value,
                blood_group: document.getElementById("profBlood").value,
                allergies: document.getElementById("profAllergies").value.trim(),
                chronic_conditions: document.getElementById("profConditions").value.trim(),
                medications: document.getElementById("profMeds").value.trim(),
            };
            const res = await authFetch("/api/profile", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const data = await res.json();
            if (res.ok && data.success) {
                const nameDisplay = document.getElementById("sidebarUserName");
                if (nameDisplay && data.user.full_name) {
                    nameDisplay.textContent = data.user.full_name;
                }
                showToast("Health profile updated.", "success");
            } else {
                showToast(data.error || "Update failed.", "error");
            }
        });
    }

    const changePasswordForm = document.getElementById("changePasswordForm");
    if (changePasswordForm) {
        changePasswordForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const current_password = document.getElementById("curPassword").value;
            const new_password = document.getElementById("newPassword").value;
            const res = await authFetch("/api/auth/change-password", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ current_password, new_password }),
            });
            const data = await res.json();
            if (res.ok && data.success) {
                changePasswordForm.reset();
                showToast("Password changed successfully.", "success");
            } else {
                showToast(data.error || "Unable to change password.", "error");
            }
        });
    }

    // Load initial conversation if present
    const firstConv = document.querySelector(".conversation-item");
    if (firstConv) {
        loadConversation(firstConv.dataset.id);
    }
});
