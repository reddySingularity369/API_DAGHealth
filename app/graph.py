from __future__ import annotations

import io
from typing import Optional

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import networkx as nx

from .models import HealthStatus


def generate_graph_image(
    graph: nx.DiGraph,
    system_name: str,
    health_results: Optional[dict[str, HealthStatus]] = None,
) -> bytes:
    fig, ax = plt.subplots(1, 1, figsize=(12, 8))

    try:
        pos = nx.nx_agraph.graphviz_layout(graph, prog="dot")
    except Exception:
        pos = nx.spring_layout(graph, k=2, iterations=50)

    node_colors = []
    for node in graph.nodes:
        if health_results and node in health_results:
            status = health_results[node]
            if status == HealthStatus.HEALTHY:
                node_colors.append("#4CAF50")
            elif status == HealthStatus.UNHEALTHY:
                node_colors.append("#F44336")
            elif status == HealthStatus.DEGRADED:
                node_colors.append("#FF9800")
            else:
                node_colors.append("#9E9E9E")
        else:
            node_colors.append("#2196F3")

    nx.draw(
        graph,
        pos,
        ax=ax,
        with_labels=True,
        node_color=node_colors,
        node_size=2000,
        font_size=10,
        font_weight="bold",
        font_color="white",
        edge_color="#666666",
        arrows=True,
        arrowsize=20,
        arrowstyle="-|>",
        connectionstyle="arc3,rad=0.1",
    )

    title = f"System: {system_name}"
    if health_results:
        title += " (Health Status)"
    ax.set_title(title, fontsize=14, fontweight="bold")

    legend_elements = [
        plt.Line2D([0], [0], marker="o", color="w", markerfacecolor="#4CAF50",
                   markersize=15, label="Healthy"),
        plt.Line2D([0], [0], marker="o", color="w", markerfacecolor="#F44336",
                   markersize=15, label="Unhealthy"),
        plt.Line2D([0], [0], marker="o", color="w", markerfacecolor="#FF9800",
                   markersize=15, label="Degraded"),
        plt.Line2D([0], [0], marker="o", color="w", markerfacecolor="#9E9E9E",
                   markersize=15, label="Unknown"),
    ]
    ax.legend(handles=legend_elements, loc="upper left")

    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=150, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()
