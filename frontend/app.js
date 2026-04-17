const API_BASE = (typeof FRONTEND_CONFIG !== 'undefined' && FRONTEND_CONFIG.API_BASE) 
    ? FRONTEND_CONFIG.API_BASE 
    : '';
const HISTORY_KEY = 'NeurSQL_chat_history';
const MAX_HISTORY = 100;

class NeurSQLApp {
    constructor() {
        this.chatMessages = document.getElementById('chatMessages');
        this.queryInput = document.getElementById('queryInput');
        this.sendBtn = document.getElementById('sendBtn');
        this.loadingOverlay = document.getElementById('loadingOverlay');
        this.backendAvailable = false;
        this.currentThinkingMsg = null;
        this.currentResponseSection = null;
        this.sessionId = this.getOrCreateSessionId();
        this.chatHistory = [];
        
        this.init();
    }
    
    getOrCreateSessionId() {
        let sessionId = localStorage.getItem('NeurSQL_session_id');
        if (!sessionId) {
            sessionId = 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
            localStorage.setItem('NeurSQL_session_id', sessionId);
        }
        return sessionId;
    }

    async init() {
        this.loadChatHistory();
        this.bindEvents();
        this.autoResizeTextarea();
        await this.checkBackend();
    }

    loadChatHistory() {
        try {
            const saved = localStorage.getItem(HISTORY_KEY);
            if (saved) {
                this.chatHistory = JSON.parse(saved);
                this.renderChatHistory();
            }
        } catch (e) {
            console.error('加载聊天历史失败:', e);
            this.chatHistory = [];
        }
    }

    saveChatHistory() {
        try {
            localStorage.setItem(HISTORY_KEY, JSON.stringify(this.chatHistory));
        } catch (e) {
            console.error('保存聊天历史失败:', e);
        }
    }

    renderChatHistory() {
        const welcomeMsg = this.chatMessages.querySelector('.welcome-message');
        if (welcomeMsg) {
            welcomeMsg.remove();
        }
        
        this.chatHistory.forEach(msg => {
            if (msg.type === 'user') {
                this.addMessageToDOM(msg.content, 'user', false);
            } else if (msg.type === 'assistant') {
                this.addAssistantMessageToDOM(msg, false);
            }
        });
        
        this.scrollToBottom();
    }

    addMessageToDOM(content, type, save = true) {
        const messageDiv = document.createElement('div');
        messageDiv.className = `message message-${type}`;
        
        const contentDiv = document.createElement('div');
        contentDiv.className = 'message-content';
        contentDiv.textContent = content;
        
        messageDiv.appendChild(contentDiv);
        
        const welcomeMsg = this.chatMessages.querySelector('.welcome-message');
        if (welcomeMsg) {
            welcomeMsg.remove();
        }
        
        this.chatMessages.appendChild(messageDiv);
        this.scrollToBottom();
        
        return messageDiv;
    }

    addAssistantMessageToDOM(msgData, save = true) {
        const messageDiv = document.createElement('div');
        messageDiv.className = 'message message-assistant';
        
        const contentDiv = document.createElement('div');
        contentDiv.className = 'message-content';
        
        if (msgData.sql) {
            const sqlSection = this.createCollapsibleSection(
                null, '生成的 SQL', '📝', true
            );
            const codeEl = sqlSection.querySelector('.collapsible-content');
            codeEl.innerHTML = `<pre><code>${this.escapeHtml(msgData.sql)}</code></pre>`;
            contentDiv.appendChild(sqlSection);
        }
        
        if (msgData.result && msgData.result.rows && msgData.result.rows.length > 0) {
            const tableContainer = document.createElement('div');
            tableContainer.className = 'result-table-container';
            const table = this.createResultTable(msgData.result);
            tableContainer.appendChild(table);
            contentDiv.appendChild(tableContainer);
            
            const infoDiv = document.createElement('div');
            infoDiv.className = 'result-info';
            infoDiv.textContent = `共 ${msgData.result.rows.length} 条记录`;
            contentDiv.appendChild(infoDiv);
        }
        
        if (msgData.explanation) {
            const explanationDiv = document.createElement('div');
            explanationDiv.className = 'explanation-section';
            explanationDiv.innerHTML = `<strong>解释:</strong> ${msgData.explanation}`;
            contentDiv.appendChild(explanationDiv);
        }
        
        if (msgData.error) {
            const errorDiv = document.createElement('div');
            errorDiv.className = 'message-error';
            errorDiv.innerHTML = `
                <div class="error-title">错误</div>
                <div class="error-detail">${msgData.error}</div>
            `;
            contentDiv.appendChild(errorDiv);
        }
        
        messageDiv.appendChild(contentDiv);
        this.chatMessages.appendChild(messageDiv);
        this.scrollToBottom();
        
        return messageDiv;
    }

    addToHistory(msg) {
        this.chatHistory.push(msg);
        if (this.chatHistory.length > MAX_HISTORY) {
            this.chatHistory = this.chatHistory.slice(-MAX_HISTORY);
        }
        this.saveChatHistory();
    }

    clearChatHistory() {
        this.chatHistory = [];
        this.saveChatHistory();
        this.chatMessages.innerHTML = `
            <div class="welcome-message">
                <h2>欢迎使用 NeurSQL</h2>
                <p>请输入您的数据库查询问题，我将为您转换为 SQL 并执行。</p>
                <p style="margin-top: 15px; color: #888;">示例问题：</p>
                <ul style="margin-top: 10px; color: #666; padding-left: 20px;">
                    <li>查询所有用户信息</li>
                    <li>统计每个店铺的员工数量</li>
                    <li>最近一周的订单</li>
                </ul>
            </div>
        `;
    }

    async checkBackend() {
        try {
            const response = await fetch(`${API_BASE}/health`, {
                method: 'GET',
                signal: AbortSignal.timeout(3000)
            });
            if (response.ok) {
                this.backendAvailable = true;
            }
        } catch (error) {
            this.backendAvailable = false;
            this.showBackendUnavailable();
        }
    }

    showBackendUnavailable() {
        const welcomeMsg = this.chatMessages.querySelector('.welcome-message');
        if (welcomeMsg) {
            welcomeMsg.innerHTML = `
                <h2 style="color: #dc3545;">后端服务未启动</h2>
                <p>请先启动后端服务，然后刷新页面。</p>
                <p style="margin-top: 10px; font-family: monospace; background: #f5f5f5; padding: 10px; border-radius: 4px;">
                    启动命令: python -m NeurSQL.api.app
                </p>
            `;
        }
    }

    bindEvents() {
        this.sendBtn.addEventListener('click', () => this.sendQuery());
        
        this.queryInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                this.sendQuery();
            }
        });

        document.getElementById('clearBtn').addEventListener('click', () => this.clearChat());
    }

    autoResizeTextarea() {
        this.queryInput.addEventListener('input', () => {
            this.queryInput.style.height = 'auto';
            this.queryInput.style.height = Math.min(this.queryInput.scrollHeight, 150) + 'px';
        });
    }

    clearChat() {
        if (confirm('确定要清除所有对话记录吗？')) {
            this.chatMessages.innerHTML = `
                <div class="welcome-message">
                    <h2>欢迎使用 NeurSQL</h2>
                    <p>请输入自然语言查询数据，我将自动生成可执行的 SQL 查询。</p>
                    <p>例如："查询所有用户的信息" 或 "统计每个月的新产品数量"</p>
                </div>
            `;
            this.chatHistory = [];
            localStorage.removeItem(HISTORY_KEY);
            this.sessionId = 'session_' + Date.now();
            localStorage.setItem('NeurSQL_session_id', this.sessionId);
            this.showNotification('对话已清空', 'success');
        }
    }

    createCollapsibleSection(id, title, icon, defaultCollapsed = true) {
        const section = document.createElement('div');
        section.className = `collapsible-section ${defaultCollapsed ? 'collapsed' : ''}`;
        if (id) section.id = id;
        
        section.innerHTML = `
            <div class="collapsible-header" onclick="this.parentElement.classList.toggle('collapsed')">
                <span class="collapsible-icon">${icon}</span>
                <span class="collapsible-title">${title}</span>
                <span class="collapsible-toggle">▼</span>
            </div>
            <div class="collapsible-body">
                <div class="collapsible-content"></div>
            </div>
        `;
        
        return section;
    }

    showThinkingMessage() {
        const messageDiv = document.createElement('div');
        messageDiv.className = 'message message-assistant thinking-message';
        
        const contentDiv = document.createElement('div');
        contentDiv.className = 'message-content';
        
        const thinkingSection = this.createCollapsibleSection(
            null, 
            '思考过程', 
            '🧠', 
            false
        );
        const thinkingContent = thinkingSection.querySelector('.collapsible-content');
        thinkingContent.className = 'collapsible-content thinking-content';
        contentDiv.appendChild(thinkingSection);
        
        const responseSection = document.createElement('div');
        responseSection.className = 'response-section';
        contentDiv.appendChild(responseSection);
        
        messageDiv.appendChild(contentDiv);
        
        const welcomeMsg = this.chatMessages.querySelector('.welcome-message');
        if (welcomeMsg) {
            welcomeMsg.remove();
        }
        
        this.chatMessages.appendChild(messageDiv);
        
        this.currentThinkingMsg = messageDiv;
        this.currentResponseSection = responseSection;
        this.currentThinkingContent = thinkingContent;
        
        this.scrollToBottom();
        return messageDiv;
    }

    addThinkingStep(step, status, message, detail = null) {
        if (!this.currentThinkingContent) return;
        
        const stepDiv = document.createElement('div');
        stepDiv.className = `thinking-step-item ${status}`;
        
        const icon = status === 'done' ? '✓' : status === 'error' ? '✗' : status === 'warning' ? '⚠' : '⏳';
        const iconClass = status === 'done' ? 'success' : status === 'error' ? 'error' : status === 'warning' ? 'warning' : 'pending';
        
        stepDiv.innerHTML = `
            <span class="step-icon ${iconClass}">${icon}</span>
            <div class="step-content">
                <span class="step-message">${message}</span>
                ${detail ? `<div class="step-detail">${detail}</div>` : ''}
            </div>
        `;
        
        const existingStep = this.currentThinkingContent.querySelector(`[data-step="${step}"]`);
        if (existingStep) {
            existingStep.replaceWith(stepDiv);
        } else {
            stepDiv.setAttribute('data-step', step);
            this.currentThinkingContent.appendChild(stepDiv);
        }
        
        this.scrollToBottom();
    }

    collapseThinking() {
        if (this.currentThinkingMsg) {
            const thinkingSection = this.currentThinkingMsg.querySelector('.collapsible-section');
            if (thinkingSection) {
                thinkingSection.classList.add('collapsed');
            }
        }
    }

    removeThinkingMessage() {
        if (this.currentThinkingMsg) {
            this.currentThinkingMsg.remove();
            this.currentThinkingMsg = null;
            this.currentResponseSection = null;
            this.currentThinkingContent = null;
        }
    }

    async sendQuery() {
        if (!this.backendAvailable) {
            this.showNotification('后端服务未启动，请先启动服务', 'error');
            return;
        }

        const question = this.queryInput.value.trim();
        if (!question) return;

        this.addMessageToDOM(question, 'user');
        this.addToHistory({ type: 'user', content: question });
        
        this.queryInput.value = '';
        this.queryInput.style.height = 'auto';

        this.sendBtn.disabled = true;
        this.queryInput.disabled = true;
        this.showThinkingMessage();

        const currentMsgData = {
            type: 'assistant',
            sql: null,
            result: null,
            explanation: '',
            error: null
        };

        try {
            const response = await fetch(`${API_BASE}/query/stream`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Accept': 'text/event-stream'
                },
                body: JSON.stringify({
                    question: question,
                    use_rag: true,
                    session_id: this.sessionId
                })
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const reader = response.body.getReader();
            const decoder = new TextDecoder('utf-8');
            let buffer = '';

            const processBuffer = () => {
                const lines = buffer.split('\n');
                buffer = lines.pop() || '';
                
                for (const line of lines) {
                    if (line.startsWith('data: ')) {
                        try {
                            const eventData = line.slice(6).trim();
                            if (eventData) {
                                const event = JSON.parse(eventData);
                                this.handleStreamEvent(event, currentMsgData);
                            }
                        } catch (e) {
                            console.error('解析事件失败:', e, line);
                        }
                    }
                }
            };

            while (true) {
                const { done, value } = await reader.read();
                
                if (done) {
                    if (buffer.trim()) {
                        if (buffer.startsWith('data: ')) {
                            try {
                                const eventData = buffer.slice(6).trim();
                                if (eventData) {
                                    const event = JSON.parse(eventData);
                                    this.handleStreamEvent(event, currentMsgData);
                                }
                            } catch (e) {
                                console.error('解析最后事件失败:', e);
                            }
                        }
                    }
                    break;
                }

                buffer += decoder.decode(value, { stream: true });
                processBuffer();
            }
            
            this.addToHistory(currentMsgData);

        } catch (error) {
            this.removeThinkingMessage();
            const errorMsg = `无法连接到后端服务: ${error.message}`;
            this.addErrorMessage({ error: errorMsg, error_code: 'NETWORK_ERROR' });
            this.addToHistory({ type: 'assistant', error: errorMsg });
        } finally {
            this.sendBtn.disabled = false;
            this.queryInput.disabled = false;
            this.queryInput.focus();
        }
    }

    handleStreamEvent(event, msgData) {
        const { event: eventType, data } = event;

        switch (eventType) {
            case 'thinking':
                this.addThinkingStep(
                    data.step, 
                    data.status, 
                    data.message,
                    data.detail
                );
                break;

            case 'react_step':
                this.handleReactStep(data);
                break;

            case 'sql':
                if (this.currentResponseSection && data.sql) {
                    this.addSqlSection(this.currentResponseSection, data.sql, data.confidence, data.reasoning);
                    msgData.sql = data.sql;
                }
                break;

            case 'validation':
                if (this.currentResponseSection && data.issues) {
                    this.addValidationSection(this.currentResponseSection, data);
                }
                break;

            case 'execution_preview':
                if (this.currentResponseSection && data.preview) {
                    this.addExecutionPreviewSection(this.currentResponseSection, data.preview);
                }
                break;

            case 'result':
                if (this.currentResponseSection && data.rows) {
                    this.addResultSection(this.currentResponseSection, data);
                    msgData.result = { rows: data.rows, columns: data.columns };
                }
                break;

            case 'explanation':
                if (this.currentResponseSection) {
                    this.addExplanationSection(this.currentResponseSection, data);
                    msgData.explanation = (msgData.explanation || '') + (data.text || '');
                }
                break;

            case 'insights':
                if (this.currentResponseSection && data.insights) {
                    this.addInsightsSection(this.currentResponseSection, data.insights);
                }
                break;

            case 'suggestions':
                if (this.currentResponseSection && data.suggestions) {
                    this.addSuggestionsSection(this.currentResponseSection, data.suggestions);
                }
                break;

            case 'cache_hit':
                this.addCacheIndicator(data);
                break;

            case 'done':
                this.collapseThinking();
                if (data.session_id) {
                    this.sessionId = data.session_id;
                    localStorage.setItem('NeurSQL_session_id', data.session_id);
                }
                this.currentThinkingMsg = null;
                this.currentResponseSection = null;
                this.currentThinkingContent = null;
                break;

            case 'error':
                this.removeThinkingMessage();
                this.addErrorMessage({ error: data.message, error_code: 'STREAM_ERROR' });
                msgData.error = data.message;
                break;
        }
    }

    handleReactStep(data) {
        if (!this.currentThinkingContent) return;

        const reactSection = this.currentThinkingContent.querySelector('.react-steps') || 
            this.createReactStepsSection(this.currentThinkingContent);
        
        const stepDiv = document.createElement('div');
        stepDiv.className = 'react-step';
        stepDiv.innerHTML = `
            <div class="react-step-header">
                <span class="react-iteration">第 ${data.iteration} 轮</span>
            </div>
            <div class="react-thought">
                <span class="react-label">思考:</span> ${data.thought}
            </div>
            <div class="react-action">
                <span class="react-label">行动:</span> ${data.action}
            </div>
            ${data.observation ? `
            <div class="react-observation">
                <span class="react-label">观察:</span> ${data.observation}
            </div>
            ` : ''}
        `;
        
        reactSection.appendChild(stepDiv);
        this.scrollToBottom();
    }

    createReactStepsSection(container) {
        const section = document.createElement('div');
        section.className = 'react-steps';
        section.innerHTML = '<div class="react-steps-title">ReAct 推理过程</div>';
        container.appendChild(section);
        return section;
    }

    addSqlSection(container, sql, confidence, reasoning) {
        let sqlSection = container.querySelector('.sql-section');
        if (!sqlSection) {
            sqlSection = this.createCollapsibleSection(null, '生成的 SQL', '📝', false);
            container.insertBefore(sqlSection, container.firstChild);
        }
        
        const codeEl = sqlSection.querySelector('.collapsible-content');
        if (codeEl) {
            codeEl.innerHTML = `<pre><code>${this.escapeHtml(sql)}</code></pre>
                ${reasoning ? `<div class="sql-reasoning"><strong>推理:</strong> ${reasoning}</div>` : ''}`;
        }
        
        if (confidence) {
            const header = sqlSection.querySelector('.collapsible-header');
            if (header && !header.querySelector('.confidence-badge')) {
                const badge = document.createElement('span');
                badge.className = 'confidence-badge';
                badge.style.cssText = 'margin-left: auto; margin-right: 10px;';
                badge.textContent = `置信度: ${(confidence * 100).toFixed(0)}%`;
                header.insertBefore(badge, header.querySelector('.collapsible-toggle'));
            }
        }
    }

    addValidationSection(container, data) {
        if (!data.issues || data.issues.length === 0) return;
        
        let validationSection = container.querySelector('.validation-section');
        if (!validationSection) {
            validationSection = this.createCollapsibleSection(null, 'SQL 验证', '🔍', true);
            
            const content = validationSection.querySelector('.collapsible-content');
            const issuesList = document.createElement('div');
            issuesList.className = 'validation-issues';
            content.appendChild(issuesList);
            
            const sqlSection = container.querySelector('.sql-section');
            if (sqlSection) {
                sqlSection.after(validationSection);
            } else {
                container.insertBefore(validationSection, container.firstChild);
            }
        }
        
        const issuesList = validationSection.querySelector('.validation-issues');
        issuesList.innerHTML = '';
        
        data.issues.forEach(issue => {
            const issueDiv = document.createElement('div');
            issueDiv.className = `validation-issue ${issue.level}`;
            issueDiv.innerHTML = `
                <span class="issue-icon">${issue.level === 'error' ? '✗' : issue.level === 'warning' ? '⚠' : 'ℹ'}</span>
                <span class="issue-message">${issue.message}</span>
                ${issue.suggestion ? `<span class="issue-suggestion">建议: ${issue.suggestion}</span>` : ''}
            `;
            issuesList.appendChild(issueDiv);
        });
    }

    addExecutionPreviewSection(container, preview) {
        let previewSection = container.querySelector('.execution-preview-section');
        if (!previewSection) {
            previewSection = this.createCollapsibleSection(null, '执行计划预览', '📊', true);
            
            const content = previewSection.querySelector('.collapsible-content');
            content.innerHTML = `
                <div class="preview-info">
                    ${preview.tables_scanned ? `<div class="preview-item"><span class="preview-label">扫描表:</span> ${preview.tables_scanned.join(', ')}</div>` : ''}
                    ${preview.estimated_rows ? `<div class="preview-item"><span class="preview-label">预计行数:</span> ${preview.estimated_rows}</div>` : ''}
                    ${preview.warnings && preview.warnings.length > 0 ? `
                        <div class="preview-warnings">
                            <span class="preview-label">警告:</span>
                            ${preview.warnings.map(w => `<span class="preview-warning">${w}</span>`).join('')}
                        </div>
                    ` : ''}
                </div>
            `;
            
            const validationSection = container.querySelector('.validation-section');
            if (validationSection) {
                validationSection.after(previewSection);
            } else {
                const sqlSection = container.querySelector('.sql-section');
                if (sqlSection) {
                    sqlSection.after(previewSection);
                } else {
                    container.insertBefore(previewSection, container.firstChild);
                }
            }
        }
    }

    addResultSection(container, data) {
        let tableContainer = container.querySelector('.result-table-container');
        if (!tableContainer) {
            tableContainer = document.createElement('div');
            tableContainer.className = 'result-table-container';
            container.appendChild(tableContainer);
        }
        
        const table = this.createResultTable({ rows: data.rows, columns: data.columns });
        tableContainer.innerHTML = '';
        tableContainer.appendChild(table);
        
        const infoDiv = document.createElement('div');
        infoDiv.className = 'result-info';
        infoDiv.textContent = `共 ${data.row_count} 条记录`;
        tableContainer.appendChild(infoDiv);
    }

    addExplanationSection(container, data) {
        let explanationDiv = container.querySelector('.explanation-text-container');
        if (!explanationDiv) {
            const section = this.createCollapsibleSection(null, '查询解释', '💡', false);
            const content = section.querySelector('.collapsible-content');
            explanationDiv = document.createElement('div');
            explanationDiv.className = 'explanation-text-container explanation-text';
            content.appendChild(explanationDiv);
            container.appendChild(section);
        }
        
        if (data.text) {
            explanationDiv.textContent += data.text;
        }
        this.scrollToBottom();
    }

    addInsightsSection(container, insights) {
        if (!insights || insights.length === 0) return;
        
        let insightsSection = container.querySelector('.insights-section');
        if (!insightsSection) {
            insightsSection = this.createCollapsibleSection(null, '数据洞察', '🔍', true);
            
            const content = insightsSection.querySelector('.collapsible-content');
            const insightsList = document.createElement('div');
            insightsList.className = 'insights-list';
            content.appendChild(insightsList);
            
            container.appendChild(insightsSection);
        }
        
        const insightsList = insightsSection.querySelector('.insights-list');
        insightsList.innerHTML = '';
        
        insights.forEach(insight => {
            const insightDiv = document.createElement('div');
            insightDiv.className = `insight-item importance-${insight.importance || 'medium'}`;
            insightDiv.innerHTML = `
                <div class="insight-header">
                    <span class="insight-type">${insight.type}</span>
                    <span class="insight-title">${insight.title}</span>
                </div>
                <div class="insight-description">${insight.description}</div>
            `;
            insightsList.appendChild(insightDiv);
        });
    }

    addSuggestionsSection(container, suggestions) {
        if (!suggestions || suggestions.length === 0) return;
        
        let suggestionsSection = container.querySelector('.suggestions-section');
        if (!suggestionsSection) {
            suggestionsSection = this.createCollapsibleSection(null, '后续建议', '💡', true);
            
            const content = suggestionsSection.querySelector('.collapsible-content');
            const suggestionsList = document.createElement('div');
            suggestionsList.className = 'suggestions-list';
            content.appendChild(suggestionsList);
            
            container.appendChild(suggestionsSection);
        }
        
        const suggestionsList = suggestionsSection.querySelector('.suggestions-list');
        suggestionsList.innerHTML = '';
        
        suggestions.forEach(suggestion => {
            const suggestionDiv = document.createElement('div');
            suggestionDiv.className = 'suggestion-item';
            suggestionDiv.innerHTML = `
                <span class="suggestion-type">${suggestion.type}</span>
                <span class="suggestion-text">${suggestion.question || suggestion}</span>
            `;
            suggestionDiv.style.cursor = 'pointer';
            suggestionDiv.addEventListener('click', () => {
                this.queryInput.value = suggestion.question || suggestion;
                this.queryInput.focus();
            });
            suggestionsList.appendChild(suggestionDiv);
        });
    }

    addCacheIndicator(data) {
        if (!this.currentThinkingMsg) return;
        const header = this.currentThinkingMsg.querySelector('.collapsible-header');
        if (header && !header.querySelector('.cache-indicator')) {
            const indicator = document.createElement('span');
            indicator.className = 'cache-indicator';
            indicator.innerHTML = `⚡ 缓存命中`;
            indicator.style.cssText = 'margin-left: auto; margin-right: 10px; font-size: 0.75rem; color: var(--success-color);';
            header.insertBefore(indicator, header.querySelector('.collapsible-toggle'));
        }
    }

    addErrorMessage(data) {
        const messageDiv = document.createElement('div');
        messageDiv.className = 'message message-assistant';
        
        const contentDiv = document.createElement('div');
        contentDiv.className = 'message-content';
        
        const errorDiv = document.createElement('div');
        errorDiv.className = 'message-error';
        
        const titleDiv = document.createElement('div');
        titleDiv.className = 'error-title';
        titleDiv.textContent = this.getErrorTitle(data.error_code);
        errorDiv.appendChild(titleDiv);
        
        const detailDiv = document.createElement('div');
        detailDiv.className = 'error-detail';
        detailDiv.textContent = data.error || '未知错误';
        errorDiv.appendChild(detailDiv);
        
        contentDiv.appendChild(errorDiv);
        messageDiv.appendChild(contentDiv);
        this.chatMessages.appendChild(messageDiv);
        this.scrollToBottom();
    }

    getErrorTitle(errorCode) {
        const errorTitles = {
            'DATABASE_NOT_FOUND': '数据库不存在',
            'NO_CURRENT_DATABASE': '未设置当前数据库',
            'SQL_GENERATION_ERROR': 'SQL 生成失败',
            'SQL_NOT_ALLOWED': 'SQL 操作不允许',
            'SQL_EXECUTION_ERROR': 'SQL 执行错误',
            'DATABASE_CONNECTION_ERROR': '数据库连接错误',
            'SCHEMA_FETCH_ERROR': '获取数据库结构失败',
            'RAG_UNAVAILABLE': 'RAG 服务不可用',
            'NETWORK_ERROR': '网络连接错误',
            'INTERNAL_ERROR': '内部服务器错误'
        };
        return errorTitles[errorCode] || '查询错误';
    }

    scrollToBottom() {
        const container = document.getElementById('chatContainer');
        if (container) {
            container.scrollTop = container.scrollHeight;
        }
    }

    showNotification(message, type = 'info') {
        const notification = document.createElement('div');
        notification.className = `notification notification-${type}`;
        
        const content = document.createElement('div');
        content.style.whiteSpace = 'pre-wrap';
        content.textContent = message;
        notification.appendChild(content);
        
        notification.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            padding: 12px 20px;
            border-radius: 8px;
            color: white;
            font-size: 14px;
            z-index: 3000;
            max-width: 400px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
            background-color: ${type === 'success' ? '#28a745' : type === 'info' ? '#17a2b8' : '#dc3545'};
        `;
        
        document.body.appendChild(notification);
        
        setTimeout(() => {
            notification.style.opacity = '0';
            notification.style.transition = 'opacity 0.3s';
            setTimeout(() => notification.remove(), 300);
        }, 4000);
    }

    escapeHtml(text) {
        if (!text) return '';
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    createResultTable(result) {
        const table = document.createElement('table');
        table.className = 'result-table';
        
        const thead = document.createElement('thead');
        const headerRow = document.createElement('tr');
        
        let columns = result.columns;
        if (!columns && result.rows && result.rows.length > 0) {
            columns = Object.keys(result.rows[0]);
        }
        
        if (columns) {
            columns.forEach(col => {
                const th = document.createElement('th');
                th.textContent = col;
                headerRow.appendChild(th);
            });
        }
        
        thead.appendChild(headerRow);
        table.appendChild(thead);
        
        const tbody = document.createElement('tbody');
        
        if (result.rows && result.rows.length > 0) {
            result.rows.forEach(row => {
                const tr = document.createElement('tr');
                
                if (Array.isArray(row)) {
                    row.forEach(value => {
                        const td = document.createElement('td');
                        td.textContent = value !== null && value !== undefined ? value : 'NULL';
                        tr.appendChild(td);
                    });
                } else {
                    Object.values(row).forEach(value => {
                        const td = document.createElement('td');
                        td.textContent = value !== null && value !== undefined ? value : 'NULL';
                        tr.appendChild(td);
                    });
                }
                
                tbody.appendChild(tr);
            });
        }
        
        table.appendChild(tbody);
        return table;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    new NeurSQLApp();
});
