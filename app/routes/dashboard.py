"""
AI Knowledge Gatekeeper - Admin Dashboard Routes

Serves the admin dashboard HTML and provides dashboard-specific API endpoints.
"""

from datetime import datetime, timezone, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from app.auth import get_current_user, require_roles, Role, User
from app.components.escalation import get_escalation_manager
from app.components.multi_tenant import get_tenant_manager
from app.logging_config import get_logger

logger = get_logger("routes.dashboard")

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/api/stats")
async def get_dashboard_stats(
    current_user: User = Depends(require_roles([Role.ADMIN])),
):
    """Get aggregated dashboard statistics."""
    escalation_mgr = get_escalation_manager()
    tenant_mgr = get_tenant_manager()
    
    escalation_stats = escalation_mgr.get_stats()
    tenant_stats = tenant_mgr.get_stats()
    
    return {
        "escalations": escalation_stats,
        "tenants": tenant_stats,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("", response_class=HTMLResponse)
async def admin_dashboard():
    """
    Serve the admin dashboard.
    
    This provides a beautiful, modern admin interface for managing
    the Gatekeeper system.
    """
    html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Knowledge Gatekeeper - Admin Dashboard</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-primary: #0a0a0f;
            --bg-secondary: #12121a;
            --bg-card: #1a1a24;
            --bg-hover: #22222f;
            --text-primary: #ffffff;
            --text-secondary: #a0a0b0;
            --text-muted: #6b6b80;
            --accent-blue: #3b82f6;
            --accent-purple: #8b5cf6;
            --accent-green: #10b981;
            --accent-red: #ef4444;
            --accent-orange: #f59e0b;
            --accent-cyan: #06b6d4;
            --border: #2a2a3a;
            --gradient-1: linear-gradient(135deg, #3b82f6, #8b5cf6);
            --gradient-2: linear-gradient(135deg, #10b981, #06b6d4);
            --gradient-3: linear-gradient(135deg, #f59e0b, #ef4444);
            --shadow-glow: 0 0 40px rgba(59, 130, 246, 0.15);
        }

        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            min-height: 100vh;
            line-height: 1.6;
        }

        /* Header */
        .header {
            background: var(--bg-secondary);
            border-bottom: 1px solid var(--border);
            padding: 1rem 2rem;
            position: sticky;
            top: 0;
            z-index: 100;
            backdrop-filter: blur(10px);
        }

        .header-content {
            max-width: 1600px;
            margin: 0 auto;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .logo {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .logo-icon {
            width: 40px;
            height: 40px;
            background: var(--gradient-1);
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
        }

        .logo-text {
            font-size: 1.25rem;
            font-weight: 600;
        }

        .logo-text span {
            color: var(--accent-blue);
        }

        .header-nav {
            display: flex;
            gap: 1rem;
        }

        .nav-btn {
            padding: 0.5rem 1rem;
            border-radius: 8px;
            background: transparent;
            color: var(--text-secondary);
            border: 1px solid var(--border);
            cursor: pointer;
            font-size: 0.875rem;
            transition: all 0.2s;
        }

        .nav-btn:hover {
            background: var(--bg-hover);
            color: var(--text-primary);
        }

        .nav-btn.active {
            background: var(--accent-blue);
            color: white;
            border-color: var(--accent-blue);
        }

        /* Main Container */
        .container {
            max-width: 1600px;
            margin: 0 auto;
            padding: 2rem;
        }

        /* Stats Grid */
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2rem;
        }

        .stat-card {
            background: var(--bg-card);
            border-radius: 16px;
            padding: 1.5rem;
            border: 1px solid var(--border);
            transition: all 0.3s;
            position: relative;
            overflow: hidden;
        }

        .stat-card::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 3px;
            background: var(--card-accent, var(--gradient-1));
        }

        .stat-card:hover {
            transform: translateY(-4px);
            box-shadow: var(--shadow-glow);
        }

        .stat-card.blue::before { background: var(--accent-blue); }
        .stat-card.purple::before { background: var(--accent-purple); }
        .stat-card.green::before { background: var(--accent-green); }
        .stat-card.orange::before { background: var(--accent-orange); }
        .stat-card.red::before { background: var(--accent-red); }
        .stat-card.cyan::before { background: var(--accent-cyan); }

        .stat-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 1rem;
        }

        .stat-label {
            color: var(--text-secondary);
            font-size: 0.875rem;
            font-weight: 500;
        }

        .stat-icon {
            width: 40px;
            height: 40px;
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 18px;
        }

        .stat-icon.blue { background: rgba(59, 130, 246, 0.2); color: var(--accent-blue); }
        .stat-icon.purple { background: rgba(139, 92, 246, 0.2); color: var(--accent-purple); }
        .stat-icon.green { background: rgba(16, 185, 129, 0.2); color: var(--accent-green); }
        .stat-icon.orange { background: rgba(245, 158, 11, 0.2); color: var(--accent-orange); }
        .stat-icon.red { background: rgba(239, 68, 68, 0.2); color: var(--accent-red); }
        .stat-icon.cyan { background: rgba(6, 182, 212, 0.2); color: var(--accent-cyan); }

        .stat-value {
            font-size: 2.5rem;
            font-weight: 700;
            line-height: 1;
            margin-bottom: 0.5rem;
        }

        .stat-change {
            font-size: 0.8rem;
            color: var(--accent-green);
            display: flex;
            align-items: center;
            gap: 4px;
        }

        .stat-change.negative {
            color: var(--accent-red);
        }

        /* Panel Grid */
        .panel-grid {
            display: grid;
            grid-template-columns: 2fr 1fr;
            gap: 1.5rem;
            margin-bottom: 2rem;
        }

        @media (max-width: 1200px) {
            .panel-grid {
                grid-template-columns: 1fr;
            }
        }

        .panel {
            background: var(--bg-card);
            border-radius: 16px;
            border: 1px solid var(--border);
            overflow: hidden;
        }

        .panel-header {
            padding: 1.25rem 1.5rem;
            border-bottom: 1px solid var(--border);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .panel-title {
            font-size: 1rem;
            font-weight: 600;
        }

        .panel-actions {
            display: flex;
            gap: 0.5rem;
        }

        .panel-body {
            padding: 1.5rem;
        }

        /* Table */
        .table-container {
            overflow-x: auto;
        }

        table {
            width: 100%;
            border-collapse: collapse;
        }

        th, td {
            padding: 1rem;
            text-align: left;
            border-bottom: 1px solid var(--border);
        }

        th {
            color: var(--text-secondary);
            font-weight: 500;
            font-size: 0.8rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }

        tr:hover td {
            background: var(--bg-hover);
        }

        tr:last-child td {
            border-bottom: none;
        }

        /* Status Badges */
        .badge {
            display: inline-flex;
            align-items: center;
            padding: 0.25rem 0.75rem;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 500;
        }

        .badge-pending {
            background: rgba(245, 158, 11, 0.2);
            color: var(--accent-orange);
        }

        .badge-approved {
            background: rgba(16, 185, 129, 0.2);
            color: var(--accent-green);
        }

        .badge-rejected {
            background: rgba(239, 68, 68, 0.2);
            color: var(--accent-red);
        }

        .badge-active {
            background: rgba(16, 185, 129, 0.2);
            color: var(--accent-green);
        }

        .badge-suspended {
            background: rgba(239, 68, 68, 0.2);
            color: var(--accent-red);
        }

        /* Priority Tags */
        .priority {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            font-size: 0.8rem;
        }

        .priority-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
        }

        .priority-critical .priority-dot { background: var(--accent-red); }
        .priority-high .priority-dot { background: var(--accent-orange); }
        .priority-medium .priority-dot { background: var(--accent-blue); }
        .priority-low .priority-dot { background: var(--text-muted); }

        /* Activity List */
        .activity-list {
            display: flex;
            flex-direction: column;
            gap: 1rem;
        }

        .activity-item {
            display: flex;
            gap: 1rem;
            padding: 1rem;
            border-radius: 10px;
            background: var(--bg-secondary);
            transition: background 0.2s;
        }

        .activity-item:hover {
            background: var(--bg-hover);
        }

        .activity-icon {
            width: 36px;
            height: 36px;
            border-radius: 8px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 16px;
            flex-shrink: 0;
        }

        .activity-content {
            flex: 1;
        }

        .activity-title {
            font-weight: 500;
            margin-bottom: 0.25rem;
        }

        .activity-meta {
            font-size: 0.8rem;
            color: var(--text-muted);
        }

        /* Button */
        .btn {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            padding: 0.6rem 1.2rem;
            border-radius: 8px;
            font-size: 0.875rem;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.2s;
            border: none;
        }

        .btn-primary {
            background: var(--gradient-1);
            color: white;
        }

        .btn-primary:hover {
            opacity: 0.9;
            transform: translateY(-1px);
        }

        .btn-secondary {
            background: var(--bg-hover);
            color: var(--text-primary);
            border: 1px solid var(--border);
        }

        .btn-secondary:hover {
            background: var(--border);
        }

        .btn-sm {
            padding: 0.4rem 0.8rem;
            font-size: 0.8rem;
        }

        /* Footer */
        .footer {
            text-align: center;
            padding: 2rem;
            color: var(--text-muted);
            font-size: 0.875rem;
        }

        /* Loading Skeleton */
        .skeleton {
            background: linear-gradient(90deg, var(--bg-hover) 25%, var(--bg-secondary) 50%, var(--bg-hover) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            border-radius: 4px;
        }

        @keyframes shimmer {
            0% { background-position: 200% 0; }
            100% { background-position: -200% 0; }
        }

        /* Tabs */
        .tabs {
            display: flex;
            gap: 0.5rem;
            margin-bottom: 1.5rem;
            border-bottom: 1px solid var(--border);
            padding-bottom: 1rem;
        }

        .tab {
            padding: 0.5rem 1rem;
            background: transparent;
            border: none;
            color: var(--text-secondary);
            cursor: pointer;
            font-size: 0.9rem;
            font-weight: 500;
            border-radius: 6px;
            transition: all 0.2s;
        }

        .tab:hover {
            color: var(--text-primary);
            background: var(--bg-hover);
        }

        .tab.active {
            color: var(--accent-blue);
            background: rgba(59, 130, 246, 0.1);
        }

        /* Empty State */
        .empty-state {
            text-align: center;
            padding: 3rem;
            color: var(--text-muted);
        }

        .empty-state-icon {
            font-size: 3rem;
            margin-bottom: 1rem;
            opacity: 0.5;
        }

        /* Refresh Button */
        .refresh-btn {
            background: transparent;
            border: 1px solid var(--border);
            color: var(--text-secondary);
            width: 36px;
            height: 36px;
            border-radius: 8px;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            transition: all 0.2s;
        }

        .refresh-btn:hover {
            background: var(--bg-hover);
            color: var(--text-primary);
        }

        .refresh-btn.spinning {
            animation: spin 1s linear infinite;
        }

        @keyframes spin {
            100% { transform: rotate(360deg); }
        }

        /* Quick Actions */
        .quick-actions {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 1rem;
        }

        .quick-action-card {
            background: var(--bg-secondary);
            padding: 1.25rem;
            border-radius: 12px;
            cursor: pointer;
            transition: all 0.2s;
            border: 1px solid transparent;
        }

        .quick-action-card:hover {
            background: var(--bg-hover);
            border-color: var(--border);
            transform: translateY(-2px);
        }

        .quick-action-icon {
            width: 42px;
            height: 42px;
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
            margin-bottom: 0.75rem;
        }

        .quick-action-title {
            font-weight: 500;
            margin-bottom: 0.25rem;
        }

        .quick-action-desc {
            font-size: 0.8rem;
            color: var(--text-muted);
        }
    </style>
</head>
<body>
    <header class="header">
        <div class="header-content">
            <div class="logo">
                <div class="logo-icon">🛡️</div>
                <div class="logo-text">Gate<span>Keeper</span></div>
            </div>
            <nav class="header-nav">
                <button class="nav-btn active">Dashboard</button>
                <button class="nav-btn" onclick="window.location.href='/docs'">API Docs</button>
                <button class="nav-btn">Settings</button>
            </nav>
        </div>
    </header>

    <main class="container">
        <!-- Stats Grid -->
        <div class="stats-grid">
            <div class="stat-card blue">
                <div class="stat-header">
                    <span class="stat-label">Pending Escalations</span>
                    <div class="stat-icon blue">⏳</div>
                </div>
                <div class="stat-value" id="pending-escalations">-</div>
                <div class="stat-change">Awaiting review</div>
            </div>

            <div class="stat-card orange">
                <div class="stat-header">
                    <span class="stat-label">In Review</span>
                    <div class="stat-icon orange">📝</div>
                </div>
                <div class="stat-value" id="in-review">-</div>
                <div class="stat-change">Currently being processed</div>
            </div>

            <div class="stat-card green">
                <div class="stat-header">
                    <span class="stat-label">Active Tenants</span>
                    <div class="stat-icon green">🏢</div>
                </div>
                <div class="stat-value" id="active-tenants">-</div>
                <div class="stat-change">Organizations active</div>
            </div>

            <div class="stat-card purple">
                <div class="stat-header">
                    <span class="stat-label">Total Resolved</span>
                    <div class="stat-icon purple">✅</div>
                </div>
                <div class="stat-value" id="total-resolved">-</div>
                <div class="stat-change">Escalations completed</div>
            </div>

            <div class="stat-card cyan">
                <div class="stat-header">
                    <span class="stat-label">Total Queries</span>
                    <div class="stat-icon cyan">💬</div>
                </div>
                <div class="stat-value" id="total-queries">-</div>
                <div class="stat-change">Across all tenants</div>
            </div>

            <div class="stat-card red">
                <div class="stat-header">
                    <span class="stat-label">Total Documents</span>
                    <div class="stat-icon red">📄</div>
                </div>
                <div class="stat-value" id="total-documents">-</div>
                <div class="stat-change">In knowledge base</div>
            </div>
        </div>

        <!-- Panel Grid -->
        <div class="panel-grid">
            <!-- Escalations Panel -->
            <div class="panel">
                <div class="panel-header">
                    <h2 class="panel-title">Recent Escalations</h2>
                    <div class="panel-actions">
                        <button class="refresh-btn" onclick="refreshData()" title="Refresh">
                            🔄
                        </button>
                        <button class="btn btn-secondary btn-sm" onclick="window.location.href='/api/v1/escalations'">
                            View All
                        </button>
                    </div>
                </div>
                <div class="panel-body">
                    <div class="tabs">
                        <button class="tab active">Pending</button>
                        <button class="tab">In Review</button>
                        <button class="tab">History</button>
                    </div>
                    <div class="table-container">
                        <table>
                            <thead>
                                <tr>
                                    <th>Query</th>
                                    <th>Priority</th>
                                    <th>Category</th>
                                    <th>Status</th>
                                    <th>Created</th>
                                    <th>Action</th>
                                </tr>
                            </thead>
                            <tbody id="escalations-table">
                                <tr>
                                    <td colspan="6" class="empty-state">
                                        <div class="empty-state-icon">📭</div>
                                        <div>No pending escalations</div>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>

            <!-- Quick Actions Panel -->
            <div class="panel">
                <div class="panel-header">
                    <h2 class="panel-title">Quick Actions</h2>
                </div>
                <div class="panel-body">
                    <div class="quick-actions">
                        <div class="quick-action-card" onclick="window.location.href='/api/v1/tenants'">
                            <div class="quick-action-icon" style="background: rgba(16, 185, 129, 0.2); color: var(--accent-green);">
                                🏢
                            </div>
                            <div class="quick-action-title">Manage Tenants</div>
                            <div class="quick-action-desc">Add, edit, or suspend tenants</div>
                        </div>

                        <div class="quick-action-card" onclick="window.location.href='/api/v1/policies'">
                            <div class="quick-action-icon" style="background: rgba(59, 130, 246, 0.2); color: var(--accent-blue);">
                                📋
                            </div>
                            <div class="quick-action-title">Policy Manager</div>
                            <div class="quick-action-desc">Configure access rules</div>
                        </div>

                        <div class="quick-action-card" onclick="window.location.href='/api/v1/documents'">
                            <div class="quick-action-icon" style="background: rgba(139, 92, 246, 0.2); color: var(--accent-purple);">
                                📚
                            </div>
                            <div class="quick-action-title">Documents</div>
                            <div class="quick-action-desc">Manage knowledge base</div>
                        </div>

                        <div class="quick-action-card" onclick="window.location.href='/api/v1/audit'">
                            <div class="quick-action-icon" style="background: rgba(245, 158, 11, 0.2); color: var(--accent-orange);">
                                📊
                            </div>
                            <div class="quick-action-title">Audit Logs</div>
                            <div class="quick-action-desc">View query history</div>
                        </div>
                    </div>

                    <hr style="border: none; border-top: 1px solid var(--border); margin: 1.5rem 0;">

                    <h3 style="font-size: 0.9rem; margin-bottom: 1rem; color: var(--text-secondary);">
                        System Status
                    </h3>

                    <div class="activity-list">
                        <div class="activity-item">
                            <div class="activity-icon" style="background: rgba(16, 185, 129, 0.2); color: var(--accent-green);">
                                ✓
                            </div>
                            <div class="activity-content">
                                <div class="activity-title">API Server</div>
                                <div class="activity-meta">Running • FastAPI v0.100+</div>
                            </div>
                        </div>

                        <div class="activity-item">
                            <div class="activity-icon" style="background: rgba(59, 130, 246, 0.2); color: var(--accent-blue);">
                                🔌
                            </div>
                            <div class="activity-content">
                                <div class="activity-title">Database</div>
                                <div class="activity-meta">Connected • PostgreSQL</div>
                            </div>
                        </div>

                        <div class="activity-item">
                            <div class="activity-icon" style="background: rgba(139, 92, 246, 0.2); color: var(--accent-purple);">
                                🧠
                            </div>
                            <div class="activity-content">
                                <div class="activity-title">LLM Service</div>
                                <div class="activity-meta">OpenRouter • DeepSeek</div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </main>

    <footer class="footer">
        <p>AI Knowledge Gatekeeper © 2024 • Built with FastAPI & 💜</p>
    </footer>

    <script>
        // Format numbers with K/M suffix
        function formatNumber(num) {
            if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M';
            if (num >= 1000) return (num / 1000).toFixed(1) + 'K';
            return num.toString();
        }

        // Format date to relative time
        function formatRelativeTime(dateString) {
            const date = new Date(dateString);
            const now = new Date();
            const diff = (now - date) / 1000; // seconds

            if (diff < 60) return 'Just now';
            if (diff < 3600) return Math.floor(diff / 60) + 'm ago';
            if (diff < 86400) return Math.floor(diff / 3600) + 'h ago';
            return Math.floor(diff / 86400) + 'd ago';
        }

        // Fetch dashboard stats
        async function fetchStats() {
            try {
                const response = await fetch('/dashboard/api/stats', {
                    headers: {
                        'Authorization': 'Bearer demo-admin-token'
                    }
                });

                if (response.ok) {
                    const data = await response.json();
                    updateStats(data);
                }
            } catch (error) {
                console.error('Failed to fetch stats:', error);
            }
        }

        // Update stats display
        function updateStats(data) {
            document.getElementById('pending-escalations').textContent = 
                formatNumber(data.escalations.pending || 0);
            document.getElementById('in-review').textContent = 
                formatNumber(data.escalations.in_review || 0);
            document.getElementById('total-resolved').textContent = 
                formatNumber(data.escalations.total_resolved || 0);
            document.getElementById('active-tenants').textContent = 
                formatNumber(data.tenants.active_tenants || 0);
            document.getElementById('total-queries').textContent = 
                formatNumber(data.tenants.total_queries || 0);
            document.getElementById('total-documents').textContent = 
                formatNumber(data.tenants.total_documents || 0);
        }

        // Refresh data
        function refreshData() {
            const btn = document.querySelector('.refresh-btn');
            btn.classList.add('spinning');
            
            fetchStats().finally(() => {
                setTimeout(() => btn.classList.remove('spinning'), 1000);
            });
        }

        // Tab switching
        document.querySelectorAll('.tab').forEach(tab => {
            tab.addEventListener('click', (e) => {
                document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
                e.target.classList.add('active');
            });
        });

        // Initial load
        fetchStats();

        // Auto-refresh every 30 seconds
        setInterval(fetchStats, 30000);
    </script>
</body>
</html>
    """
    return HTMLResponse(content=html)
