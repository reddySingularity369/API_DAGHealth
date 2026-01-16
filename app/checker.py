from __future__ import annotations

import asyncio
import logging
from collections import deque
from datetime import datetime

import httpx
import networkx as nx

from .models import (
    ComponentConfig,
    SystemConfig,
    ComponentHealth,
    SystemHealth,
    HealthStatus,
)

logger = logging.getLogger(__name__)


class DAGHealthChecker:
    """
    Health checker for DAG-based system components.

    - Builds DAG from config
    - Validates it is acyclic
    - Traverses using BFS-levels from roots
    - Checks health asynchronously (parallel per BFS level)
    """

    def __init__(self, config: SystemConfig):
        self.config = config
        self.graph = nx.DiGraph()
        self._build_graph()
        self._validate_dag()

    def _build_graph(self) -> None:
        # Add nodes
        for component in self.config.components:
            self.graph.add_node(component.name, config=component)

        # Add edges (dependency -> dependent)
        for component in self.config.components:
            for dep in component.dependencies:
                if dep not in self.graph.nodes:
                    raise ValueError(
                        f"Component '{component.name}' depends on unknown component '{dep}'"
                    )
                self.graph.add_edge(dep, component.name)

    def _validate_dag(self) -> None:
        if not nx.is_directed_acyclic_graph(self.graph):
            cycles = list(nx.simple_cycles(self.graph))
            raise ValueError(
                f"Graph contains cycles and is not a valid DAG. Cycles found: {cycles}"
            )

    def get_root_nodes(self) -> list[str]:
        return [n for n in self.graph.nodes if self.graph.in_degree(n) == 0]

    def bfs_traversal(self) -> list[tuple[str, int]]:
        """
        True BFS traversal that assigns minimum level (distance from nearest root).
        Returns list of (node, level) sorted by level then name.
        """
        roots = self.get_root_nodes()
        visited = set(roots)
        queue = deque((root, 0) for root in roots)
        levels: dict[str, int] = {}

        while queue:
            node, level = queue.popleft()
            levels[node] = min(levels.get(node, level), level)

            for child in self.graph.successors(node):
                if child not in visited:
                    visited.add(child)
                    queue.append((child, level + 1))

        # Ensure disconnected nodes are included
        for node in self.graph.nodes:
            if node not in levels:
                parent_levels = [
                    levels[p] for p in self.graph.predecessors(node)
                    if p in levels
                ]
                levels[node] = (max(parent_levels) + 1) if parent_levels else 0

        return sorted(levels.items(), key=lambda x: (x[1], x[0]))

    async def _http_check(self, url: str) -> tuple[bool, str]:
        try:
            async with httpx.AsyncClient(timeout=3.0, follow_redirects=True) as client:
                resp = await client.get(url)
                if resp.status_code >= 400:
                    return False, f"HTTP {resp.status_code}"
                return True, "HTTP health check OK"
        except Exception as e:
            return False, f"HTTP error: {type(e).__name__}: {e}"

    async def check_component_health(
        self,
        component: ComponentConfig,
        level: int,
        dependency_results: dict[str, HealthStatus],
    ) -> ComponentHealth:
        start_time = datetime.now()

        # Simulated delay
        await asyncio.sleep(component.check_delay_ms / 1000)

        # Check dependencies
        deps_healthy = all(
            dependency_results.get(dep) == HealthStatus.HEALTHY
            for dep in component.dependencies
        )

        if not deps_healthy:
            status = HealthStatus.UNHEALTHY
            message = "Component unhealthy due to failed dependencies"
        else:
            if component.simulate_failure:
                status = HealthStatus.UNHEALTHY
                message = "Component health check failed (simulated failure)"
            elif component.simulate_degraded:
                status = HealthStatus.DEGRADED
                message = "Component is degraded (simulated degradation)"
            elif component.health_endpoint:
                ok, msg = await self._http_check(component.health_endpoint)
                status = HealthStatus.HEALTHY if ok else HealthStatus.UNHEALTHY
                message = msg
            else:
                status = HealthStatus.HEALTHY
                message = "Component is healthy (simulated)"

        end_time = datetime.now()
        duration_ms = (end_time - start_time).total_seconds() * 1000

        return ComponentHealth(
            name=component.name,
            status=status,
            message=message,
            check_duration_ms=round(duration_ms, 2),
            checked_at=end_time,
            level=level,
            dependencies_healthy=deps_healthy,
        )

    async def check_system_health(self) -> SystemHealth:
        start_time = datetime.now()

        traversal = self.bfs_traversal()
        traversal_order = [node for node, _ in traversal]

        # Group by BFS level
        levels: dict[int, list[str]] = {}
        for node, level in traversal:
            levels.setdefault(level, []).append(node)

        results: dict[str, ComponentHealth] = {}
        dependency_status: dict[str, HealthStatus] = {}

        # Level-by-level, concurrent within the level
        for level in sorted(levels):
            coros = []
            for node_name in levels[level]:
                component = self.graph.nodes[node_name]["config"]
                coros.append(
                    self.check_component_health(
                        component=component,
                        level=level,
                        dependency_results=dependency_status,
                    )
                )

            level_results = await asyncio.gather(*coros)

            for r in level_results:
                results[r.name] = r
                dependency_status[r.name] = r.status

        all_results = list(results.values())

        healthy_count = sum(r.status == HealthStatus.HEALTHY for r in all_results)
        unhealthy_count = sum(r.status == HealthStatus.UNHEALTHY for r in all_results)
        degraded_count = sum(r.status == HealthStatus.DEGRADED for r in all_results)

        if unhealthy_count > 0:
            overall_status = HealthStatus.UNHEALTHY
        elif degraded_count > 0:
            overall_status = HealthStatus.DEGRADED
        else:
            overall_status = HealthStatus.HEALTHY

        duration_ms = (datetime.now() - start_time).total_seconds() * 1000

        return SystemHealth(
            system_name=self.config.system_name,
            overall_status=overall_status,
            total_components=len(all_results),
            healthy_count=healthy_count,
            unhealthy_count=unhealthy_count,
            degraded_count=degraded_count,
            check_duration_ms=round(duration_ms, 2),
            checked_at=datetime.now(),
            components=[results[n] for n in traversal_order],
            traversal_order=traversal_order,
        )
