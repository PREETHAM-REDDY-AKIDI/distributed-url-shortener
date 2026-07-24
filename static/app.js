/**
 * Shortify — Distributed URL Shortener Frontend Application Logic
 * Integrates with FastAPI REST APIs (Auth, URLs, Analytics, Admin)
 */

const API_BASE = ""; // Relative to host

// ── State ───────────────────────────────────────────────────────
let state = {
    token: localStorage.getItem("access_token") || null,
    user: null,
    userUrls: [],
    selectedUrlCode: null,
};

// ── DOM Elements ────────────────────────────────────────────────
const DOM = {
    userSection: document.getElementById("user-section"),
    shortenForm: document.getElementById("shorten-form"),
    longUrlInput: document.getElementById("long-url"),
    customAliasInput: document.getElementById("custom-alias"),
    expiresAtInput: document.getElementById("expires-at"),
    toggleOptionsBtn: document.getElementById("toggle-options-btn"),
    advancedOptions: document.getElementById("advanced-options"),
    optionsArrow: document.getElementById("options-arrow"),
    resultCard: document.getElementById("result-card"),
    resultUrl: document.getElementById("result-url"),
    copyBtn: document.getElementById("copy-btn"),
    linksContainer: document.getElementById("links-container"),
    refreshLinksBtn: document.getElementById("refresh-links-btn"),
    analyticsTabBtn: document.getElementById("analytics-tab-btn"),
    adminTabBtn: document.getElementById("admin-tab-btn"),
    urlSelector: document.getElementById("url-selector"),
    analyticsBody: document.getElementById("analytics-body"),
    adminStatsGrid: document.getElementById("admin-stats-grid"),
    adminUsersTable: document.getElementById("admin-users-table"),
    authModal: document.getElementById("auth-modal"),
    modalCloseBtn: document.getElementById("modal-close-btn"),
    loginView: document.getElementById("login-view"),
    registerView: document.getElementById("register-view"),
    loginForm: document.getElementById("login-form"),
    registerForm: document.getElementById("register-form"),
    switchToRegister: document.getElementById("switch-to-register"),
    switchToLogin: document.getElementById("switch-to-login"),
    toastContainer: document.getElementById("toast-container"),
};

// ── Initialization ──────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", async () => {
    setupEventListeners();
    if (state.token) {
        await fetchCurrentUser();
    } else {
        renderUserSection();
    }
    await loadUserLinks();
});

// ── Event Listeners ──────────────────────────────────────────────
function setupEventListeners() {
    // Advanced options toggle
    DOM.toggleOptionsBtn.addEventListener("click", () => {
        const isHidden = DOM.advancedOptions.classList.contains("hidden");
        if (isHidden) {
            DOM.advancedOptions.classList.remove("hidden");
            DOM.optionsArrow.textContent = "▲";
        } else {
            DOM.advancedOptions.classList.add("hidden");
            DOM.optionsArrow.textContent = "▼";
        }
    });

    // Form submit — Shorten URL
    DOM.shortenForm.addEventListener("submit", handleShortenSubmit);

    // Copy to clipboard
    DOM.copyBtn.addEventListener("click", () => {
        const url = DOM.resultUrl.href;
        navigator.clipboard.writeText(url);
        showToast("Short link copied to clipboard!", "success");
    });

    // Refresh links
    DOM.refreshLinksBtn.addEventListener("click", loadUserLinks);

    // Tab switches
    document.querySelectorAll(".tab-btn").forEach((btn) => {
        btn.addEventListener("click", (e) => {
            document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
            document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));

            btn.classList.add("active");
            const targetTab = btn.getAttribute("data-tab");
            document.getElementById(targetTab).classList.add("active");

            if (targetTab === "admin-tab") {
                loadAdminData();
            }
        });
    });

    // URL Selector in Analytics tab
    DOM.urlSelector.addEventListener("change", (e) => {
        const code = e.target.value;
        if (code) {
            loadAnalyticsForUrl(code);
        }
    });

    // Modal controls
    DOM.modalCloseBtn.addEventListener("click", closeModal);
    DOM.DOM_overlay = document.querySelector(".modal-overlay");
    if (DOM.DOM_overlay) {
        DOM.DOM_overlay.addEventListener("click", closeModal);
    }

    DOM.switchToRegister.addEventListener("click", (e) => {
        e.preventDefault();
        DOM.loginView.classList.add("hidden");
        DOM.registerView.classList.remove("hidden");
    });

    DOM.switchToLogin.addEventListener("click", (e) => {
        e.preventDefault();
        DOM.registerView.classList.add("hidden");
        DOM.loginView.classList.remove("hidden");
    });

    // Auth forms
    DOM.loginForm.addEventListener("submit", handleLogin);
    DOM.registerForm.addEventListener("submit", handleRegister);
}

// ── Auth Handlers ────────────────────────────────────────────────
async function fetchCurrentUser() {
    try {
        const res = await fetch(`${API_BASE}/auth/me`, {
            headers: { Authorization: `Bearer ${state.token}` },
        });
        if (res.ok) {
            state.user = await res.json();
            renderUserSection();
        } else {
            // Token expired or invalid
            logout();
        }
    } catch (err) {
        console.error("Error fetching user profile:", err);
    }
}

function renderUserSection() {
    if (state.user) {
        DOM.userSection.innerHTML = `
            <span class="user-greeting">👋 Hi, <strong>${escapeHtml(state.user.username)}</strong></span>
            ${state.user.is_admin ? '<span class="badge badge-admin">Admin</span>' : ''}
            <button id="logout-btn" class="btn btn-secondary btn-sm">Logout</button>
        `;
        document.getElementById("logout-btn").addEventListener("click", logout);

        if (state.user.is_admin) {
            DOM.adminTabBtn.classList.remove("hidden");
        } else {
            DOM.adminTabBtn.classList.add("hidden");
        }
    } else {
        DOM.userSection.innerHTML = `
            <button id="open-login-btn" class="btn btn-secondary btn-sm">Login</button>
            <button id="open-reg-btn" class="btn btn-primary btn-sm">Sign Up</button>
        `;
        document.getElementById("open-login-btn").addEventListener("click", () => openModal("login"));
        document.getElementById("open-reg-btn").addEventListener("click", () => openModal("register"));
        DOM.adminTabBtn.classList.add("hidden");
    }
}

async function handleLogin(e) {
    e.preventDefault();
    const email = document.getElementById("login-email").value;
    const password = document.getElementById("login-password").value;

    try {
        const res = await fetch(`${API_BASE}/auth/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password }),
        });

        const data = await res.json();
        if (res.ok) {
            state.token = data.access_token;
            localStorage.setItem("access_token", state.token);
            showToast("Logged in successfully!", "success");
            closeModal();
            await fetchCurrentUser();
            await loadUserLinks();
        } else {
            showToast(formatApiError(data, "Login failed."), "error");
        }
    } catch (err) {
        showToast("Network error during login.", "error");
    }
}

async function handleRegister(e) {
    e.preventDefault();
    const email = document.getElementById("reg-email").value.trim();
    const username = document.getElementById("reg-username").value.trim();
    const password = document.getElementById("reg-password").value;

    try {
        const res = await fetch(`${API_BASE}/auth/register`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, username, password }),
        });

        const data = await res.json();
        if (res.ok) {
            showToast("Account created! Logging you in...", "success");
            // Auto login after register
            const loginRes = await fetch(`${API_BASE}/auth/login`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email, password }),
            });
            const loginData = await loginRes.json();
            if (loginRes.ok) {
                state.token = loginData.access_token;
                localStorage.setItem("access_token", state.token);
                closeModal();
                await fetchCurrentUser();
                await loadUserLinks();
            }
        } else {
            showToast(formatApiError(data, "Registration failed."), "error");
        }
    } catch (err) {
        showToast("Network error during registration.", "error");
    }
}

function logout() {
    state.token = null;
    state.user = null;
    localStorage.removeItem("access_token");
    renderUserSection();
    loadUserLinks();
    showToast("Logged out.", "info");
}

function openModal(view = "login") {
    DOM.authModal.classList.remove("hidden");
    if (view === "login") {
        DOM.loginView.classList.remove("hidden");
        DOM.registerView.classList.add("hidden");
    } else {
        DOM.registerView.classList.remove("hidden");
        DOM.loginView.classList.add("hidden");
    }
}

function closeModal() {
    DOM.authModal.classList.add("hidden");
}

// ── Shorten URL Handler ──────────────────────────────────────────
async function handleShortenSubmit(e) {
    e.preventDefault();
    const originalUrl = DOM.longUrlInput.value.trim();
    const customAlias = DOM.customAliasInput.value.trim() || null;
    const expiresAtRaw = DOM.expiresAtInput.value;

    let expiresAt = null;
    if (expiresAtRaw) {
        expiresAt = new Date(expiresAtRaw).toISOString();
    }

    const payload = {
        original_url: originalUrl,
        custom_alias: customAlias,
        expires_at: expiresAt,
    };

    const headers = { "Content-Type": "application/json" };
    if (state.token) {
        headers["Authorization"] = `Bearer ${state.token}`;
    }

    try {
        const res = await fetch(`${API_BASE}/api/urls`, {
            method: "POST",
            headers: headers,
            body: JSON.stringify(payload),
        });

        const data = await res.json();
        if (res.ok) {
            DOM.resultUrl.href = data.short_url;
            DOM.resultUrl.textContent = data.short_url;
            DOM.resultCard.classList.remove("hidden");
            showToast("Short link generated successfully!", "success");

            // Refresh user links list
            await loadUserLinks();
        } else {
            showToast(data.detail || "Failed to shorten URL.", "error");
        }
    } catch (err) {
        showToast("Error connecting to shortener API.", "error");
    }
}

// ── User Links Handler ────────────────────────────────────────────
async function loadUserLinks() {
    if (!state.token) {
        DOM.linksContainer.innerHTML = `
            <div class="placeholder-state">
                <span class="icon-lg">🔒</span>
                <p>Login to view your saved URLs and track their performance.</p>
            </div>
        `;
        populateUrlSelector([]);
        return;
    }

    try {
        const res = await fetch(`${API_BASE}/api/urls?page=1&page_size=50`, {
            headers: { Authorization: `Bearer ${state.token}` },
        });

        if (res.ok) {
            const data = await res.json();
            state.userUrls = data.urls;
            renderUserLinks(data.urls);
            populateUrlSelector(data.urls);
        } else {
            DOM.linksContainer.innerHTML = `<p class="text-muted">Error loading links.</p>`;
        }
    } catch (err) {
        DOM.linksContainer.innerHTML = `<p class="text-muted">Failed to connect to backend.</p>`;
    }
}

function renderUserLinks(urls) {
    if (!urls || urls.length === 0) {
        DOM.linksContainer.innerHTML = `
            <div class="placeholder-state">
                <span class="icon-lg">🔗</span>
                <p>You haven't created any shortened links yet. Create one above!</p>
            </div>
        `;
        return;
    }

    DOM.linksContainer.innerHTML = urls.map((u) => `
        <div class="link-item">
            <div class="link-details">
                <a href="${u.short_url}" target="_blank" class="link-short">${escapeHtml(u.short_url)}</a>
                <span class="link-original" title="${escapeHtml(u.original_url)}">➡️ ${escapeHtml(u.original_url)}</span>
            </div>
            <div class="link-meta">
                <span class="click-badge">👇 ${u.click_count} clicks</span>
                <button class="btn btn-secondary btn-sm" onclick="inspectAnalytics('${u.short_code}')">📊 Stats</button>
                <button class="btn btn-secondary btn-sm btn-danger" onclick="deleteLink('${u.short_code}')">🗑️</button>
            </div>
        </div>
    `).join("");
}

function populateUrlSelector(urls) {
    DOM.urlSelector.innerHTML = `<option value="">Select a URL to inspect...</option>` +
        urls.map((u) => `<option value="${u.short_code}">${u.short_code} — ${escapeHtml(u.original_url.substring(0, 30))}...</option>`).join("");
}

// ── Delete Link Handler ──────────────────────────────────────────
async function deleteLink(code) {
    if (!confirm(`Are you sure you want to delete short link '${code}'?`)) return;

    try {
        const res = await fetch(`${API_BASE}/api/urls/${code}`, {
            method: "DELETE",
            headers: { Authorization: `Bearer ${state.token}` },
        });

        if (res.ok) {
            showToast("Link deleted.", "success");
            await loadUserLinks();
        } else {
            showToast("Failed to delete link.", "error");
        }
    } catch (err) {
        showToast("Error deleting link.", "error");
    }
}

// ── Analytics Inspector ──────────────────────────────────────────
window.inspectAnalytics = function(code) {
    // Switch to Analytics tab
    DOM.analyticsTabBtn.click();
    DOM.urlSelector.value = code;
    loadAnalyticsForUrl(code);
};

async function loadAnalyticsForUrl(code) {
    DOM.analyticsBody.innerHTML = `<div class="loading-spinner">Loading analytics for '${code}'...</div>`;

    try {
        const res = await fetch(`${API_BASE}/api/analytics/${code}`, {
            headers: { Authorization: `Bearer ${state.token}` },
        });

        if (res.ok) {
            const data = await res.json();
            renderAnalyticsData(data);
        } else {
            DOM.analyticsBody.innerHTML = `<p class="text-muted">Unable to load analytics for '${code}'.</p>`;
        }
    } catch (err) {
        DOM.analyticsBody.innerHTML = `<p class="text-muted">Network error loading analytics.</p>`;
    }
}

function renderAnalyticsData(data) {
    const lastAccessedText = data.last_accessed ? new Date(data.last_accessed).toLocaleString() : "Never";

    DOM.analyticsBody.innerHTML = `
        <div class="analytics-metrics-grid">
            <div class="metric-card">
                <div class="metric-value">${data.total_clicks}</div>
                <div class="metric-label">Total Clicks</div>
            </div>
            <div class="metric-card">
                <div class="metric-value">${data.unique_visitors}</div>
                <div class="metric-label">Unique Visitors (IPs)</div>
            </div>
            <div class="metric-card">
                <div class="metric-value" style="font-size: 1.1rem; font-weight: 600;">${lastAccessedText}</div>
                <div class="metric-label">Last Clicked</div>
            </div>
        </div>

        <div class="charts-row">
            <!-- Browser Breakdown -->
            <div class="card glass-panel" style="padding: 16px;">
                <h3>Browsers</h3>
                <div class="distribution-list">
                    ${data.top_browsers.length > 0 ? data.top_browsers.map((b) => `
                        <div class="dist-item-wrapper">
                            <div class="dist-item">
                                <span>${escapeHtml(b.browser)}</span>
                                <strong>${b.clicks} (${b.percentage}%)</strong>
                            </div>
                            <div class="progress-bar-bg">
                                <div class="progress-bar-fill" style="width: ${b.percentage}%"></div>
                            </div>
                        </div>
                    `).join("") : '<p class="text-muted">No browser data recorded yet.</p>'}
                </div>
            </div>

            <!-- Device Type Breakdown -->
            <div class="card glass-panel" style="padding: 16px;">
                <h3>Device Types</h3>
                <div class="distribution-list">
                    ${data.top_devices.length > 0 ? data.top_devices.map((d) => `
                        <div class="dist-item-wrapper">
                            <div class="dist-item">
                                <span>${escapeHtml(d.device_type)}</span>
                                <strong>${d.clicks} (${d.percentage}%)</strong>
                            </div>
                            <div class="progress-bar-bg">
                                <div class="progress-bar-fill" style="width: ${d.percentage}%"></div>
                            </div>
                        </div>
                    `).join("") : '<p class="text-muted">No device data recorded yet.</p>'}
                </div>
            </div>
        </div>
    `;
}

// ── Admin Panel Handler ──────────────────────────────────────────
async function loadAdminData() {
    if (!state.user || !state.user.is_admin) return;

    try {
        const statsRes = await fetch(`${API_BASE}/api/admin/dashboard`, {
            headers: { Authorization: `Bearer ${state.token}` },
        });

        if (statsRes.ok) {
            const stats = await statsRes.json();
            renderAdminStats(stats);
        }

        const usersRes = await fetch(`${API_BASE}/api/admin/users`, {
            headers: { Authorization: `Bearer ${state.token}` },
        });

        if (usersRes.ok) {
            const usersData = await usersRes.json();
            renderAdminUsers(usersData.users);
        }
    } catch (err) {
        showToast("Error loading admin dashboard.", "error");
    }
}

function renderAdminStats(stats) {
    DOM.adminStatsGrid.innerHTML = `
        <div class="metric-card">
            <div class="metric-value">${stats.total_users}</div>
            <div class="metric-label">Total Users</div>
        </div>
        <div class="metric-card">
            <div class="metric-value">${stats.total_urls}</div>
            <div class="metric-label">Total URLs</div>
        </div>
        <div class="metric-card">
            <div class="metric-value">${stats.total_clicks}</div>
            <div class="metric-label">Total Clicks Recorded</div>
        </div>
        <div class="metric-card">
            <div class="metric-value">${stats.recent_clicks_24h}</div>
            <div class="metric-label">Clicks (Last 24h)</div>
        </div>
    `;
}

function renderAdminUsers(users) {
    DOM.adminUsersTable.innerHTML = `
        <table style="width: 100%; border-collapse: collapse; text-align: left; font-size: 0.9rem;">
            <thead>
                <tr style="border-bottom: 1px solid var(--border-color); color: var(--text-muted);">
                    <th style="padding: 10px;">Username</th>
                    <th style="padding: 10px;">Email</th>
                    <th style="padding: 10px;">URLs Created</th>
                    <th style="padding: 10px;">Status</th>
                    <th style="padding: 10px;">Action</th>
                </tr>
            </thead>
            <tbody>
                ${users.map((u) => `
                    <tr style="border-bottom: 1px solid var(--border-color);">
                        <td style="padding: 10px;"><strong>${escapeHtml(u.username)}</strong></td>
                        <td style="padding: 10px;">${escapeHtml(u.email)}</td>
                        <td style="padding: 10px;">${u.url_count}</td>
                        <td style="padding: 10px;">${u.is_active ? '🟢 Active' : '🔴 Deactivated'}</td>
                        <td style="padding: 10px;">
                            <button class="btn btn-secondary btn-sm" onclick="toggleUserStatus('${u.id}')">
                                ${u.is_active ? 'Deactivate' : 'Activate'}
                            </button>
                        </td>
                    </tr>
                `).join("")}
            </tbody>
        </table>
    `;
}

window.toggleUserStatus = async function(userId) {
    try {
        const res = await fetch(`${API_BASE}/api/admin/users/${userId}/toggle`, {
            method: "PUT",
            headers: { Authorization: `Bearer ${state.token}` },
        });
        if (res.ok) {
            showToast("User status updated.", "success");
            loadAdminData();
        } else {
            showToast("Failed to update user status.", "error");
        }
    } catch (err) {
        showToast("Error updating user status.", "error");
    }
};

// ── Toast Helpers ────────────────────────────────────────────────
function showToast(message, type = "info") {
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    DOM.toastContainer.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 4000);
}

function escapeHtml(str) {
    if (!str) return "";
    return str.replace(/[&<>"']/g, (m) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;",
    })[m]);
}

function formatApiError(data, fallback = "Operation failed.") {
    if (!data) return fallback;
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) {
        return data.detail.map(err => {
            const field = err.loc ? err.loc[err.loc.length - 1] : "";
            return field ? `${field}: ${err.msg}` : err.msg;
        }).join(" | ");
    }
    return fallback;
}
