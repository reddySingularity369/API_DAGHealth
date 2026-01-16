from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse

from .models import SystemConfig, SystemHealth, HealthStatus
from .checker import DAGHealthChecker
from .graph import generate_graph_image

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="DAG Health Checker API",
    description="""
A web API for checking the health of systems with multi-level correlated
components organized in a Directed Acyclic Graph (DAG).
""",
    version="1.0.0",
)

current_checker: DAGHealthChecker | None = None


@app.get("/", response_class=HTMLResponse)
async def root():
    return """
    <html>
      <head><title>DAG Health Checker</title></head>
      <body style="font-family: Arial; max-width: 900px; margin: 40px auto;">
        <h1>🔍 DAG Health Checker API</h1>
        <p>POST config to <code>/config</code>, then GET <code>/health</code> or <code>/health/table</code>.</p>
        <ul>
          <li><b>POST</b> /config</li>
          <li><b>GET</b> /health</li>
          <li><b>GET</b> /health/table</li>
          <li><b>GET</b> /graph</li>
          <li><b>GET</b> /graph/health</li>
          <li><b>GET</b> /docs</li>
        </ul>
      </body>
    </html>
    """


@app.post("/config", response_model=dict)
async def load_configuration(config: SystemConfig):
    global current_checker
    try:
        current_checker = DAGHealthChecker(config)
        traversal = current_checker.bfs_traversal()
        return {
            "status": "success",
            "message": f"Configuration loaded for system: {config.system_name}",
            "components": len(config.components),
            "root_nodes": current_checker.get_root_nodes(),
            "traversal_order": [n for n, _ in traversal],
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/health", response_model=SystemHealth)
async def check_health():
    if current_checker is None:
        raise HTTPException(status_code=400, detail="No configuration loaded. POST to /config first.")
    return await current_checker.check_system_health()


@app.get("/health/table", response_class=HTMLResponse)
async def check_health_table():
    if current_checker is None:
        raise HTTPException(status_code=400, detail="No configuration loaded. POST to /config first.")

    health = await current_checker.check_system_health()

    status_colors = {
        HealthStatus.HEALTHY: ("#4CAF50", "white"),
        HealthStatus.UNHEALTHY: ("#F44336", "white"),
        HealthStatus.DEGRADED: ("#FF9800", "black"),
        HealthStatus.UNKNOWN: ("#9E9E9E", "white"),
    }

    overall_color, overall_text = status_colors[health.overall_status]

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <title>Health - {health.system_name}</title>
      <style>
        body {{ font-family: Arial, sans-serif; max-width: 1200px; margin: 20px auto; padding: 20px; }}
        h1 {{ color: #333; }}
        .summary {{ background: #f5f5f5; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
        .overall-status {{
          display: inline-block; padding: 10px 20px; border-radius: 5px; font-weight: bold;
          background: {overall_color}; color: {overall_text};
        }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #ddd; }}
        th {{ background: #333; color: white; }}
        tr:hover {{ background: #f5f5f5; }}
        .status-badge {{ padding: 5px 10px; border-radius: 3px; font-weight: bold; display: inline-block; }}
        .healthy {{ background: #4CAF50; color: white; }}
        .unhealthy {{ background: #F44336; color: white; }}
        .degraded {{ background: #FF9800; color: black; }}
        .unknown {{ background: #9E9E9E; color: white; }}
      </style>
    </head>
    <body>
      <h1>🔍 Health Check Results</h1>

      <div class="summary">
        <h2>{health.system_name}</h2>
        <p><strong>Overall Status:</strong> <span class="overall-status">{health.overall_status.value.upper()}</span></p>
        <p>
          <strong>Components:</strong> {health.total_components} total |
          <span style="color:#4CAF50;">✓ {health.healthy_count} healthy</span> |
          <span style="color:#F44336;">✗ {health.unhealthy_count} unhealthy</span> |
          <span style="color:#FF9800;">⚠ {health.degraded_count} degraded</span>
        </p>
        <p style="color:#666;">
          Checked at: {health.checked_at.strftime('%Y-%m-%d %H:%M:%S')} |
          Duration: {health.check_duration_ms:.2f}ms
        </p>
      </div>

      <h2>Component Details</h2>
      <table>
        <thead>
          <tr>
            <th>#</th><th>Component</th><th>Level</th><th>Status</th>
            <th>Dependencies OK</th><th>Duration (ms)</th><th>Message</th>
          </tr>
        </thead>
        <tbody>
    """

    for i, comp in enumerate(health.components, 1):
        status_class = comp.status.value
        deps_ok = "✓" if comp.dependencies_healthy else "✗"
        deps_color = "#4CAF50" if comp.dependencies_healthy else "#F44336"

        html += f"""
          <tr>
            <td>{i}</td>
            <td><strong>{comp.name}</strong></td>
            <td>{comp.level}</td>
            <td><span class="status-badge {status_class}">{comp.status.value.upper()}</span></td>
            <td style="color:{deps_color}; font-weight:bold;">{deps_ok}</td>
            <td>{comp.check_duration_ms:.2f}</td>
            <td>{comp.message}</td>
          </tr>
        """

    html += f"""
        </tbody>
      </table>

      <h2>BFS Traversal Order</h2>
      <p style="font-family: monospace; background:#f5f5f5; padding:15px; border-radius:5px;">
        {" → ".join(health.traversal_order)}
      </p>
    </body>
    </html>
    """
    return html


@app.get("/graph")
async def get_graph():
    if current_checker is None:
        raise HTTPException(status_code=400, detail="No configuration loaded. POST to /config first.")
    img = generate_graph_image(current_checker.graph, current_checker.config.system_name)
    return Response(content=img, media_type="image/png")


@app.get("/graph/health")
async def get_graph_with_health():
    if current_checker is None:
        raise HTTPException(status_code=400, detail="No configuration loaded. POST to /config first.")

    health = await current_checker.check_system_health()
    health_results = {c.name: c.status for c in health.components}

    img = generate_graph_image(
        current_checker.graph,
        current_checker.config.system_name,
        health_results=health_results,
    )
    return Response(content=img, media_type="image/png")
