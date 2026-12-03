/* =====================================================================
   JiraniNet: Jirani AI chat widget (floating ghost guide)

   Talks to the EXISTING endpoint POST /api/ai/chat. It does not change the
   backend and adds no second AI integration.
     request : { question, conversation_id? }
     response: { conversation_id, response, context_references }

   Add to any page, after its own script:
       admin pages:    <script src="js/jirani-chat.js"></script>
       resident pages: <script src="js/jirani-chat.js" data-role="resident"></script>

   Each page reads ONLY its own role's token, so a resident page never sends
   the admin token (and the reverse). The backend decides what each role may
   see; resident answers carry no internal context references.
   It shows only when that token is present in sessionStorage.
   The widget declares nothing in the global scope.
   ===================================================================== */
(() => {
    'use strict';

    const ENDPOINT = '/api/ai/chat';

    const PAGE_ROLE =
        document.currentScript && document.currentScript.dataset.role === 'resident'
            ? 'resident'
            : 'admin';

    const ROLE_CONFIG = {
        admin: {
            tokenKey: 'jiraninet_admin_token',
            stateKey: 'jiraninet_jirani_chat',
            loginPage: 'login.html',
            subtitle: 'Answers from your network data',
            welcome: "Hi, I'm Jirani. Ask me about alerts, zones or what a report outcome means. I only use your network's recent data, and I'll say so when I don't have enough.",
            starters: [
                'Which zones have active alerts right now?',
                'How is Zone A doing?',
                'What does a Blind Spot report mean?'
            ],
            note: 'AI-generated from recent network data. It can make mistakes, so check important details.',
            offlineMessage: null
        },
        resident: {
            tokenKey: 'jiraninet_resident_token',
            stateKey: 'jiraninet_jirani_chat_resident',
            loginPage: 'resident-login.html',
            subtitle: 'Help with your connection and reports',
            welcome: "Hi, I'm Jirani. Ask me about your connection, how to report a problem or what happens to your reports. I'll say so when I don't have enough information.",
            starters: [
                'Is there a network problem in my area?',
                'How do I report a connectivity issue?',
                'What happens to reports I save offline?'
            ],
            note: 'AI-generated from community network information. It can make mistakes, so check important details.',
            offlineMessage: "You're offline, so Jirani can't answer right now. Reports you submit while offline are kept on this device and sync from Offline Reports when you reconnect."
        }
    };

    const CONFIG = ROLE_CONFIG[PAGE_ROLE];
    const TOKEN_KEYS = [CONFIG.tokenKey];
    const STATE_KEY = CONFIG.stateKey;
    const TIP_KEY = 'jiraninet_jirani_tip_seen';
    const MAX_SAVED = 30;

    const STARTERS = CONFIG.starters;

    const GHOST =
        '<svg viewBox="0 0 64 64" aria-hidden="true" focusable="false">' +
        '<path d="M32 7C20.4 7 12 15.6 12 27.5V55l6.7-5.2 6.6 5.2 6.7-5.2 6.7 5.2 6.6-5.2L52 55V27.5C52 15.6 43.6 7 32 7z" fill="#fff" stroke="#2563EB" stroke-width="3" stroke-linejoin="round"/>' +
        '<circle cx="25" cy="28" r="3.4" fill="#0B1120"/><circle cx="39" cy="28" r="3.4" fill="#0B1120"/>' +
        '<path d="M27 36c1.6 2.2 8.4 2.2 10 0" fill="none" stroke="#0B1120" stroke-width="2.6" stroke-linecap="round"/>' +
        '</svg>';

    /* ---------- token and saved conversation ---------- */

    function readToken() {
        try {
            for (const key of TOKEN_KEYS) {
                const value = sessionStorage.getItem(key);
                if (value) return value;
            }
        } catch (e) { /* storage blocked */ }
        return null;
    }

    let token = readToken();
    if (!token || document.getElementById('jiraniLauncher')) return;

    function hash(text) {
        let h = 5381;
        for (let i = 0; i < text.length; i++) h = ((h << 5) + h + text.charCodeAt(i)) | 0;
        return String(h);
    }

    const tag = hash(token);   // keeps one person's chat from showing up under another token

    function loadState() {
        try {
            const raw = sessionStorage.getItem(STATE_KEY);
            const saved = raw ? JSON.parse(raw) : null;
            if (saved && saved.tag === tag && Array.isArray(saved.messages)) return saved;
        } catch (e) { /* ignore */ }
        return { tag, conversationId: null, messages: [] };
    }

    let state = loadState();
    let pending = false;

    function saveState() {
        try {
            state.messages = state.messages.slice(-MAX_SAVED);
            sessionStorage.setItem(STATE_KEY, JSON.stringify(state));
        } catch (e) { /* storage full or blocked */ }
    }

    /* ---------- small DOM helper ---------- */

    function el(tagName, className, text) {
        const node = document.createElement(tagName);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    /* ---------- build the launcher and panel ---------- */

    const launcher = el('button', 'jirani-launcher');
    launcher.id = 'jiraniLauncher';
    launcher.type = 'button';
    launcher.setAttribute('aria-label', 'Ask Jirani AI');
    launcher.setAttribute('aria-expanded', 'false');
    launcher.setAttribute('aria-controls', 'jiraniPanel');
    launcher.innerHTML = GHOST;   // constant markup defined above, never user data

    const tip = el('div', 'jirani-tip', 'Boo! Need a hand with your network?');
    tip.setAttribute('aria-hidden', 'true');

    const panel = el('section', 'jirani-panel');
    panel.id = 'jiraniPanel';
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-label', 'Jirani AI chat');
    panel.hidden = true;

    const head = el('div', 'jirani-head');
    const headGhost = el('span', 'jirani-head-ghost');
    headGhost.innerHTML = GHOST;
    const headText = el('div', 'jirani-head-text');
    headText.append(el('strong', '', 'Jirani AI'), el('span', '', CONFIG.subtitle));
    const closeBtn = el('button', 'jirani-close', '×');
    closeBtn.type = 'button';
    closeBtn.setAttribute('aria-label', 'Close chat');
    head.append(headGhost, headText, closeBtn);

    const log = el('div', 'jirani-log');
    log.setAttribute('role', 'log');
    log.setAttribute('aria-live', 'polite');
    log.setAttribute('aria-label', 'Conversation with Jirani');

    const chips = el('div', 'jirani-chips');
    STARTERS.forEach((text) => {
        const chip = el('button', 'jirani-chip', text);
        chip.type = 'button';
        chip.addEventListener('click', () => ask(text));
        chips.appendChild(chip);
    });

    const form = el('form', 'jirani-form');
    const input = el('input');
    input.type = 'text';
    input.maxLength = 2000;
    input.placeholder = 'Ask about alerts, zones or reports…';
    input.setAttribute('aria-label', 'Ask Jirani a question');
    input.autocomplete = 'off';
    const sendBtn = el('button', '', 'Send');
    sendBtn.type = 'submit';
    form.append(input, sendBtn);

    const note = el('p', 'jirani-note', CONFIG.note);

    panel.append(head, log, chips, form, note);
    document.body.append(launcher, tip, panel);
    document.body.classList.add('jirani-' + PAGE_ROLE);

    /* ---------- messages ---------- */

    function scrollToEnd() {
        log.scrollTop = log.scrollHeight;
    }

    function sourceLine(refs) {
        if (!refs || typeof refs !== 'object') return '';
        const alerts = Array.isArray(refs.alert_ids) ? refs.alert_ids.length : 0;
        const checks = Array.isArray(refs.analysis_ids) ? refs.analysis_ids.length : 0;
        if (!alerts && !checks) return '';

        const parts = [];
        if (alerts) parts.push(alerts + (alerts === 1 ? ' active alert' : ' active alerts'));
        if (checks) parts.push(checks + (checks === 1 ? ' report assessment' : ' report assessments'));

        const zones = refs.context_snapshot && Array.isArray(refs.context_snapshot.zones)
            ? refs.context_snapshot.zones : [];
        const where = zones.length > 0 && zones.length < 5 ? ' · ' + zones.join(', ') : '';

        return 'Based on ' + parts.join(' and ') + where;
    }

    function addMessage(role, text, options = {}) {
        const bubble = el('div', 'jirani-msg ' + (role === 'user' ? 'jirani-msg-user' : 'jirani-msg-bot'));
        bubble.append(document.createTextNode(text));   // plain text only, never HTML

        if (options.pending) bubble.classList.add('jirani-msg-pending');

        if (options.sources) {
            bubble.appendChild(el('span', 'jirani-sources', options.sources));
        }

        if (options.link) {
            const link = el('a', 'jirani-link', options.link.label);
            link.href = options.link.href;
            bubble.append(document.createTextNode(' '), link);
        }

        log.appendChild(bubble);
        scrollToEnd();

        if (options.persist) {
            state.messages.push({ role, text, sources: options.sources || '' });
            saveState();
        }

        chips.hidden = state.messages.some((m) => m.role === 'user');
        return bubble;
    }

    function renderSaved() {
        log.replaceChildren();

        if (state.messages.length === 0) {
            addMessage('bot', CONFIG.welcome);
        }

        state.messages.forEach((m) => {
            addMessage(m.role, m.text, { sources: m.sources });
        });

        chips.hidden = state.messages.some((m) => m.role === 'user');
    }

    /* ---------- talking to /api/ai/chat ---------- */

    async function request(question, conversationId) {
        const res = await fetch(ENDPOINT, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'Authorization': 'Bearer ' + (token = readToken())
            },
            body: JSON.stringify({ question, conversation_id: conversationId })
        });

        let data = null;
        try { data = await res.json(); } catch (e) { /* no JSON body */ }
        return { res, data };
    }

    async function ask(rawQuestion) {
        const question = String(rawQuestion || '').trim();
        if (!question || pending) return;

        pending = true;
        sendBtn.disabled = true;
        addMessage('user', question, { persist: true });
        const thinking = addMessage('bot', 'Jirani is checking the network…', { pending: true });

        try {
            let { res, data } = await request(question, state.conversationId);

            // A saved conversation can disappear (for example after a database reset): start fresh once.
            if (res.status === 404 && state.conversationId !== null) {
                state.conversationId = null;
                ({ res, data } = await request(question, null));
            }

            thinking.remove();

            // 401: the session is invalid or expired. Clear it everywhere (no
            // redirect mid-conversation). 403: valid session, action not allowed.
            if (res.status === 401) {
                if (window.JiraniSession) {
                    window.JiraniSession.handleAuthError(res, PAGE_ROLE, { redirect: false });
                }
                addMessage('bot', 'Jirani can no longer see your session, so it has gone back to haunting the login page.', {
                    link: { href: CONFIG.loginPage, label: 'Sign in again' }
                });
            } else if (res.status === 403) {
                addMessage('bot', 'Jirani is not available for this account.');
            } else if (res.status === 400) {
                addMessage('bot', 'Type a question first, then I will float over to the data.');
            } else if (!res.ok) {
                addMessage('bot', 'Jirani is catching its breath. The AI service is unavailable right now, so please try again in a moment.');
            } else {
                state.conversationId = data.conversation_id ?? state.conversationId;
                addMessage('bot', data.response || 'Jirani had nothing to say about that.', {
                    sources: sourceLine(data.context_references),
                    persist: true
                });
            }
        } catch (error) {
            thinking.remove();
            addMessage(
                'bot',
                !navigator.onLine && CONFIG.offlineMessage
                    ? CONFIG.offlineMessage
                    : "Jirani can't reach the server. Check your connection and try again. Nothing was lost."
            );
        } finally {
            pending = false;
            sendBtn.disabled = false;
            saveState();
        }
    }

    /* ---------- open, close, events ---------- */

    function openPanel() {
        panel.hidden = false;
        launcher.setAttribute('aria-expanded', 'true');
        tip.classList.remove('is-visible');
        try { sessionStorage.setItem(TIP_KEY, '1'); } catch (e) { /* ignore */ }
        scrollToEnd();
        input.focus();
    }

    function closePanel() {
        panel.hidden = true;
        launcher.setAttribute('aria-expanded', 'false');
    }

    launcher.addEventListener('click', () => (panel.hidden ? openPanel() : closePanel()));

    closeBtn.addEventListener('click', () => {
        closePanel();
        launcher.focus();
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && !panel.hidden) {
            closePanel();
            launcher.focus();
        }
    });

    form.addEventListener('submit', (event) => {
        event.preventDefault();
        const value = input.value;
        input.value = '';
        ask(value);
    });

    renderSaved();

    // One gentle nudge per browser session, hidden again after a few seconds.
    let seen = false;
    try { seen = sessionStorage.getItem(TIP_KEY) === '1'; } catch (e) { /* ignore */ }
    if (!seen) {
        setTimeout(() => {
            if (panel.hidden) tip.classList.add('is-visible');
        }, 2500);
        setTimeout(() => tip.classList.remove('is-visible'), 9000);
    }
})();