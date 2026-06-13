document.addEventListener("DOMContentLoaded", () => {
    // DOM Cache
    const repoSelector = document.getElementById("repo-selector");
    const runBtn = document.getElementById("run-btn");
    const configBtn = document.getElementById("config-btn");
    const configModal = document.getElementById("config-modal");
    const configClose = document.getElementById("config-close");
    const configCancel = document.getElementById("config-cancel");
    const configSave = document.getElementById("config-save");
    
    // Inputs
    const githubTokenInput = document.getElementById("github-token-input");
    const geminiKeyInput = document.getElementById("gemini-key-input");
    const reposInput = document.getElementById("repos-input");
    
    // Metrics
    const metricProgress = document.getElementById("metric-progress");
    const metricActions = document.getElementById("metric-actions");
    const metricSecurity = document.getElementById("metric-security");
    const metricMode = document.getElementById("metric-mode");
    const metricModeCard = document.getElementById("metric-mode-card");
    
    // Content containers
    const execSummary = document.getElementById("exec-summary");
    const summaryText = document.getElementById("summary-text");
    const milestonesList = document.getElementById("milestones-list");
    const securityList = document.getElementById("security-list");
    const alertsList = document.getElementById("alerts-list");
    const roadmapContent = document.getElementById("roadmap-content");
    const saveRoadmapBtn = document.getElementById("save-roadmap-btn");
    const loadingView = document.getElementById("loading-view");
    const toastCenter = document.getElementById("toast-center");
    
    // Chat Console references
    const chatMessagesBox = document.getElementById("chat-messages-box");
    const agentChatForm = document.getElementById("agent-chat-form");
    const agentInput = document.getElementById("agent-input");
    const agentSendBtn = document.getElementById("agent-send-btn");

    let appConfig = {
        github_token_configured: false,
        gemini_api_key_configured: false,
        repos: []
    };

    // --- Toast Notifications helper ---
    function showToast(message, type = "info") {
        const toast = document.createElement("div");
        toast.className = `toast ${type}`;
        
        let icon = "fa-circle-info";
        if (type === "success") icon = "fa-circle-check";
        if (type === "error") icon = "fa-circle-exclamation";
        
        toast.innerHTML = `
            <i class="fa-solid ${icon}"></i>
            <span>${message}</span>
        `;
        
        toastCenter.appendChild(toast);
        
        // Trigger reflow
        toast.offsetHeight;
        toast.classList.add("show");
        
        setTimeout(() => {
            toast.classList.remove("show");
            setTimeout(() => toast.remove(), 300);
        }, 4000);
    }

    // --- Fetch App Configurations ---
    async function loadConfig() {
        try {
            const res = await fetch("/api/config");
            const data = await res.json();
            appConfig = data;
            
            // Populate select dropdown
            repoSelector.innerHTML = "";
            
            // Default Demo option
            const demoOpt = document.createElement("option");
            demoOpt.value = "demo/repo-sentinel";
            demoOpt.textContent = "demo/repo-sentinel (Demo Mode)";
            repoSelector.appendChild(demoOpt);
            
            data.repos.forEach(repo => {
                if (repo !== "demo/repo-sentinel" && repo.trim() !== "") {
                    const opt = document.createElement("option");
                    opt.value = repo;
                    opt.textContent = repo;
                    repoSelector.appendChild(opt);
                }
            });
            
            // Prefill inputs in modal
            githubTokenInput.value = data.github_token_masked || "";
            geminiKeyInput.value = data.gemini_api_key_masked || "";
            reposInput.value = data.repos.join(", ");
            
            updateModeIndicator();
        } catch (err) {
            console.error("Error loading config:", err);
            showToast("Failed to fetch server configurations", "error");
        }
    }

    // --- Fetch Project Roadmap file ---
    async function loadRoadmap() {
        try {
            const res = await fetch("/api/roadmap");
            const data = await res.json();
            roadmapContent.value = data.content;
        } catch (err) {
            console.error("Error loading roadmap:", err);
            showToast("Failed to load roadmap.md", "error");
        }
    }

    // --- Update Mode Card display ---
    function updateModeIndicator() {
        const hasGithub = appConfig.github_token_configured;
        const hasGemini = appConfig.gemini_api_key_configured;
        
        const selectedRepo = repoSelector.value;
        
        if (selectedRepo === "demo/repo-sentinel" || !hasGithub || !hasGemini) {
            metricMode.textContent = "Demo / Simulated";
            metricModeCard.className = "metric-card info";
        } else {
            metricMode.textContent = "Live gitSense";
            metricModeCard.className = "metric-card success";
        }
    }

    // --- Save Configuration handler ---
    async function saveConfig() {
        const github_token = githubTokenInput.value.trim();
        const gemini_api_key = geminiKeyInput.value.trim();
        const repos = reposInput.value.split(",")
            .map(r => r.trim())
            .filter(r => r.length > 0);
            
        try {
            const res = await fetch("/api/config", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ github_token, gemini_api_key, repos })
            });
            
            if (res.ok) {
                showToast("Configurations updated successfully!", "success");
                configModal.classList.remove("open");
                await loadConfig();
            } else {
                showToast("Failed to update config settings", "error");
            }
        } catch (err) {
            showToast("Error updating config settings", "error");
        }
    }

    // --- Save Roadmap handler ---
    async function saveRoadmap() {
        const content = roadmapContent.value;
        try {
            const res = await fetch("/api/roadmap", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ content })
            });
            
            if (res.ok) {
                showToast("Roadmap (roadmap.md) saved successfully", "success");
            } else {
                showToast("Failed to save roadmap milestones", "error");
            }
        } catch (err) {
            showToast("Error saving roadmap files", "error");
        }
    }

    // --- Run Analysis handler ---
    async function triggerAnalysis() {
        const repo_name = repoSelector.value;
        
        // Show loading state inline inside panels
        loadingView.style.display = "flex";
        runBtn.disabled = true;
        runBtn.querySelector("span").textContent = "Analyzing...";
        
        try {
            const res = await fetch("/api/analyze", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ repo_name })
            });
            
            if (!res.ok) {
                throw new Error("Analysis request failed");
            }
            
            const data = await res.json();
            populateDashboard(data);
            showToast(`Analysis completed for ${repo_name}!`, "success");
            
        } catch (err) {
            console.error("Analysis error:", err);
            showToast("Failed to run gitSense scan. Server returned error.", "error");
        } finally {
            loadingView.style.display = "none";
            runBtn.disabled = false;
            runBtn.querySelector("span").textContent = "Run gitSense Analysis";
        }
    }

    // --- Populate DOM with Analysis response ---
    function populateDashboard(data) {
        console.log("gitSense Analysis output data:", data);
        
        // Mode indicator correction
        if (data.live_data) {
            metricMode.textContent = "Live gitSense";
            metricModeCard.className = "metric-card success";
        } else {
            metricMode.textContent = "Demo / Simulated";
            metricModeCard.className = "metric-card info";
        }
        
        // Summary text
        summaryText.innerHTML = data.summary || "No executive summary returned.";
        
        // Milestones
        milestonesList.innerHTML = "";
        let totalPercent = 0;
        let milestoneCount = 0;
        
        if (data.milestones && data.milestones.length > 0) {
            data.milestones.forEach(m => {
                milestoneCount++;
                totalPercent += m.progress_percent;
                
                const mCard = document.createElement("div");
                mCard.className = "milestone-item";
                
                let badgeClass = "badge-planned";
                if (m.status === "Completed") badgeClass = "badge-completed";
                if (m.status === "In Progress") badgeClass = "badge-progress";
                if (m.status === "Blocked") badgeClass = "badge-blocked";
                
                mCard.innerHTML = `
                    <div class="milestone-top">
                        <span class="milestone-name">${m.name}</span>
                        <span class="badge ${badgeClass}">${m.status} (${m.progress_percent}%)</span>
                    </div>
                    <div class="progress-bar-bg">
                        <div class="progress-bar-fill" style="width: ${m.progress_percent}%"></div>
                    </div>
                    <div class="milestone-explanation">${m.explanation}</div>
                `;
                milestonesList.appendChild(mCard);
            });
        } else {
            milestonesList.innerHTML = `<p style="color:var(--text-muted); font-size:13px; text-align:center;">No roadmap milestones tracked in analysis.</p>`;
        }
        
        // Update circular progress metric card
        const avgProgress = milestoneCount > 0 ? Math.round(totalPercent / milestoneCount) : 0;
        metricProgress.textContent = `${avgProgress}%`;
        
        // Attention Required Alerts
        alertsList.innerHTML = "";
        let alertCount = 0;
        if (data.attention_required && data.attention_required.length > 0) {
            data.attention_required.forEach(a => {
                alertCount++;
                const item = document.createElement("div");
                item.className = `alert-item ${a.type || "stale"}`;
                
                let assignmentHtml = "";
                let footerHtml = "";
                
                if (a.suggested_assignee) {
                    assignmentHtml = `
                        <div class="alert-assignment">
                            <div class="assignment-rec">
                                Suggested Assignee: <span>@${a.suggested_assignee}</span>
                            </div>
                            <div style="font-size:11.5px; color:var(--text-muted); margin-top:2px;">
                                <strong>Reason:</strong> ${a.suggested_assignee_reason || "Git author ownership"}
                            </div>
                        </div>
                    `;
                    
                    footerHtml = `
                        <div class="alert-footer">
                            <button class="btn btn-secondary assign-btn" 
                                    data-issue="${a.issue_number}" 
                                    data-assignee="${a.suggested_assignee}">
                                <i class="fa-solid fa-user-plus"></i> Approve & Assign
                            </button>
                        </div>
                    `;
                }
                
                item.innerHTML = `
                    <div class="alert-body">
                        <div class="alert-title">${a.title}</div>
                        <div class="alert-desc">${a.description}</div>
                        ${assignmentHtml}
                    </div>
                    ${footerHtml}
                `;
                alertsList.appendChild(item);
            });
            
            // Connect "Approve & Assign" click handlers
            document.querySelectorAll(".assign-btn").forEach(btn => {
                btn.addEventListener("click", async (e) => {
                    const btnEl = e.currentTarget;
                    const issueNo = btnEl.getAttribute("data-issue");
                    const dev = btnEl.getAttribute("data-assignee");
                    const activeRepo = repoSelector.value;
                    
                    btnEl.disabled = true;
                    btnEl.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Assigning...`;
                    
                    try {
                        const res = await fetch("/api/assign", {
                            method: "POST",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({
                                repo_name: activeRepo,
                                issue_number: issueNo,
                                assignee: dev
                            })
                        });
                        const assignResult = await res.json();
                        
                        if (res.ok) {
                            showToast(`Assigned Issue #${issueNo} to @${dev} on GitHub!`, "success");
                            btnEl.className = "btn btn-primary";
                            btnEl.innerHTML = `<i class="fa-solid fa-check"></i> Assigned`;
                        } else {
                            throw new Error(assignResult.message);
                        }
                    } catch (err) {
                        console.error("Assign error:", err);
                        showToast(`Failed to assign issue: ${err.message || err}`, "error");
                        btnEl.disabled = false;
                        btnEl.innerHTML = `<i class="fa-solid fa-user-plus"></i> Approve & Assign`;
                    }
                });
            });
            
        } else {
            alertsList.innerHTML = `<p style="color:var(--text-muted); font-size:13px; text-align:center;">No high priority items require attention.</p>`;
        }
        metricActions.textContent = alertCount;
        
        // Security Findings
        securityList.innerHTML = "";
        let securityCount = 0;
        if (data.security_findings && data.security_findings.length > 0) {
            data.security_findings.forEach(s => {
                securityCount++;
                const item = document.createElement("div");
                item.className = `security-item ${s.severity.toLowerCase()}`;
                
                let codeHtml = "";
                if (s.redacted_content) {
                    codeHtml = `
                        <pre class="code-snippet"><code>${escapeHtml(s.redacted_content)}</code></pre>
                    `;
                }
                
                item.innerHTML = `
                    <div class="security-top">
                        <span class="security-title">${s.title}</span>
                        <span class="badge badge-blocked">${s.severity}</span>
                    </div>
                    <div class="security-meta">${s.file_path} ${s.line_number ? ': Line ' + s.line_number : ''}</div>
                    <div class="security-desc">${s.description}</div>
                    ${codeHtml}
                `;
                securityList.appendChild(item);
            });
        } else {
            securityList.innerHTML = `
                <div style="background:rgba(16, 185, 129, 0.05); border:1px dashed rgba(16, 185, 129, 0.2); border-radius:var(--radius-md); padding:20px; text-align:center; color:var(--success);">
                    <i class="fa-solid fa-circle-check" style="font-size:24px; margin-bottom:8px;"></i>
                    <p style="font-size:13.5px; font-weight:500;">No security or architectural hazards found.</p>
                </div>
            `;
        }
        metricSecurity.textContent = securityCount;
    }

    // HTML escape utility helper
    function escapeHtml(text) {
        return text
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    // --- AI Agent Chat Console Functions ---

    // Simple markdown parsing helper
    function parseMarkdown(text) {
        if (!text) return "";
        
        // Escape HTML tags to prevent XSS
        let html = text
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;");
            
        // Render headers
        html = html.replace(/^### (.*$)/gim, '<h3>$1</h3>');
        html = html.replace(/^## (.*$)/gim, '<h3>$1</h3>');
        html = html.replace(/^# (.*$)/gim, '<h3>$1</h3>');
        
        // Render bold text
        html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
        
        // Render inline code
        html = html.replace(/`(.*?)`/g, '<code>$1</code>');
        
        // Render list items (starts with * or - followed by space)
        html = html.replace(/^\s*[\*\-]\s+(.*)$/gim, '<li>$1</li>');
        
        // Render paragraph breaks
        const sections = html.split('\n\n');
        html = sections.map(sec => {
            const trimmed = sec.trim();
            if (trimmed.startsWith('<li>') || trimmed.startsWith('<h3>') || trimmed.startsWith('<pre>') || trimmed.startsWith('<div')) {
                if (trimmed.startsWith('<li>')) {
                    return `<ul>${sec}</ul>`;
                }
                return sec;
            }
            return `<p>${sec.replace(/\n/g, '<br>')}</p>`;
        }).join('\n');
        
        return html;
    }

    // Append a user chat message bubble
    function appendUserMessage(text) {
        const msg = document.createElement("div");
        msg.className = "chat-message user";
        msg.innerHTML = `
            <div class="message-sender">You</div>
            <div class="message-content">
                <p>${escapeHtml(text)}</p>
            </div>
        `;
        chatMessagesBox.appendChild(msg);
        chatMessagesBox.scrollTop = chatMessagesBox.scrollHeight;
    }

    // Append an agent chat message bubble with collapsible thinking, diagram, and actions
    function appendAgentMessage(data) {
        const msg = document.createElement("div");
        msg.className = "chat-message agent";
        
        // Build inner HTML structure
        let detailsHtml = "";
        if (data.thought_process) {
            detailsHtml = `
                <details class="thinking-box" open>
                    <summary><i class="fa-solid fa-brain"></i> View Agent Thinking Process...</summary>
                    <p>${escapeHtml(data.thought_process)}</p>
                </details>
            `;
        }
        
        let actionsHtml = "";
        if (data.actions && data.actions.length > 0) {
            actionsHtml = `<div class="chat-actions-container">`;
            data.actions.forEach((act) => {
                if (act.type === "assign_issue" && act.issue_number) {
                    actionsHtml += `
                        <button class="chat-action-btn" 
                                data-type="${act.type}" 
                                data-issue="${act.issue_number}" 
                                data-assignee="${act.assignee || ''}">
                            <i class="fa-solid fa-user-plus"></i> ${escapeHtml(act.label || 'Assign Task')}
                        </button>
                    `;
                }
            });
            actionsHtml += `</div>`;
        }
        
        const contentHtml = parseMarkdown(data.response);
        
        msg.innerHTML = `
            <div class="message-sender">gitSense AI Agent</div>
            <div class="message-content">
                ${detailsHtml}
                <div class="response-body">${contentHtml}</div>
                ${actionsHtml}
            </div>
        `;
        
        chatMessagesBox.appendChild(msg);
        
        // Dynamically render Mermaid diagram if present
        if (data.diagram && window.mermaid) {
            const diagContainer = document.createElement("div");
            diagContainer.className = "mermaid-container";
            const diagId = "mermaid-" + Math.floor(Math.random() * 100000);
            diagContainer.innerHTML = `<div class="mermaid" id="${diagId}">${data.diagram}</div>`;
            
            const actionsBox = msg.querySelector(".chat-actions-container");
            if (actionsBox) {
                msg.querySelector(".message-content").insertBefore(diagContainer, actionsBox);
            } else {
                msg.querySelector(".message-content").appendChild(diagContainer);
            }
            
            try {
                window.mermaid.init(undefined, diagContainer.querySelectorAll(".mermaid"));
            } catch (err) {
                console.error("Mermaid initialization error:", err);
            }
        }
        
        // Connect click handlers for action buttons inside the message bubble
        msg.querySelectorAll(".chat-action-btn").forEach(btn => {
            btn.addEventListener("click", async (e) => {
                const btnEl = e.currentTarget;
                const type = btnEl.getAttribute("data-type");
                const issueNo = btnEl.getAttribute("data-issue");
                const dev = btnEl.getAttribute("data-assignee");
                const activeRepo = repoSelector.value;
                
                btnEl.disabled = true;
                btnEl.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Dispatching...`;
                
                try {
                    const res = await fetch("/api/assign", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            repo_name: activeRepo,
                            issue_number: issueNo,
                            assignee: dev
                        })
                    });
                    const result = await res.json();
                    
                    if (res.ok) {
                        showToast(`Successfully assigned Issue #${issueNo} to @${dev}!`, "success");
                        btnEl.className = "btn btn-primary";
                        btnEl.innerHTML = `<i class="fa-solid fa-check"></i> Dispatched & Assigned`;
                    } else {
                        throw new Error(result.message);
                    }
                } catch (err) {
                    console.error("Action dispatch error:", err);
                    showToast(`Failed to dispatch action: ${err.message || err}`, "error");
                    btnEl.disabled = false;
                    btnEl.innerHTML = `<i class="fa-solid fa-user-plus"></i> Approve: Retry`;
                }
            });
        });
        
        chatMessagesBox.scrollTop = chatMessagesBox.scrollHeight;
    }

    // Typing bubble loading indicator
    function showChatTypingIndicator() {
        const msg = document.createElement("div");
        msg.className = "chat-message agent typing-indicator-msg";
        msg.innerHTML = `
            <div class="message-sender">gitSense AI Agent</div>
            <div class="message-content" style="width: auto;">
                <div class="typing-bubble">
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                    <div class="typing-dot"></div>
                </div>
            </div>
        `;
        chatMessagesBox.appendChild(msg);
        chatMessagesBox.scrollTop = chatMessagesBox.scrollHeight;
    }

    function removeChatTypingIndicator() {
        const indicator = chatMessagesBox.querySelector(".typing-indicator-msg");
        if (indicator) {
            indicator.remove();
        }
    }

    // Send chat message to backend api
    async function sendChatMessage(message) {
        if (!message || message.trim() === "") return;
        
        const text = message.trim();
        appendUserMessage(text);
        agentInput.value = "";
        
        showChatTypingIndicator();
        
        const activeRepo = repoSelector.value;
        try {
            const res = await fetch("/api/agent/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    repo_name: activeRepo,
                    message: text
                })
            });
            
            if (!res.ok) {
                let errMsg = "I failed to reach the Gemini API endpoint. Please check your Gemini credentials in Settings or try again later.";
                try {
                    const errData = await res.json();
                    if (errData && errData.message) {
                        errMsg = errData.message;
                    }
                } catch (jsonErr) {}
                throw new Error(errMsg);
            }
            
            const data = await res.json();
            removeChatTypingIndicator();
            appendAgentMessage(data);
            
        } catch (err) {
            console.error("Agent chat error:", err);
            removeChatTypingIndicator();
            appendAgentMessage({
                thought_process: "Internal Error: Agent connection failed to establish.",
                response: `⚠️ **Connection Error**: ${err.message}`,
                actions: [],
                diagram: null
            });
            showToast("Agent connection failed", "error");
        }
    }

    // --- Event Listeners ---
    
    // Modal toggle
    configBtn.addEventListener("click", () => configModal.classList.add("open"));
    configClose.addEventListener("click", () => configModal.classList.remove("open"));
    configCancel.addEventListener("click", () => configModal.classList.remove("open"));
    
    // Config save
    configSave.addEventListener("click", saveConfig);
    
    // Selector change -> update mode indicator
    repoSelector.addEventListener("change", updateModeIndicator);
    
    // Save roadmap file
    saveRoadmapBtn.addEventListener("click", saveRoadmap);
    
    // Run sentinel analytics
    runBtn.addEventListener("click", triggerAnalysis);

    // Chat submit
    agentChatForm.addEventListener("submit", (e) => {
        e.preventDefault();
        sendChatMessage(agentInput.value);
    });

    // Quick command chip listeners
    document.querySelectorAll(".quick-chip").forEach(chip => {
        chip.addEventListener("click", (e) => {
            const cmd = e.currentTarget.getAttribute("data-cmd");
            sendChatMessage(cmd);
        });
    });

    // Initializer routine
    (async function init() {
        // Initialize Mermaid
        if (window.mermaid) {
            window.mermaid.initialize({
                startOnLoad: false,
                theme: 'dark',
                securityLevel: 'loose'
            });
        }
        await loadConfig();
        await loadRoadmap();
        showToast("gitSense AI Dashboard loaded. Ready for scan.", "info");
    })();
});
