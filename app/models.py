from __future__ import annotations

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field


class HealthStatus(str, Enum):
    """Health status enumeration for components."""
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


class ComponentConfig(BaseModel):
    """Configuration for a single component."""
    name: str = Field(..., description="Unique name of the component")

    # Optional real HTTP health endpoint
    health_endpoint: str | None = Field(
        None,
        description="HTTP endpoint to check health (if not provided, simulated)"
    )

    dependencies: list[str] = Field(
        default_factory=list,
        description="List of component names this component depends on"
    )

    simulate_failure: bool = Field(
        False,
        description="If True, simulate this component as unhealthy"
    )

    simulate_degraded: bool = Field(
        False,
        description="If True, simulate this component as degraded"
    )

    check_delay_ms: int = Field(
        100,
        description="Simulated delay for health check in milliseconds"
    )


class SystemConfig(BaseModel):
    """Configuration for the entire system DAG."""
    system_name: str = Field(..., description="Name of the system")
    components: list[ComponentConfig] = Field(
        ...,
        description="List of component configurations"
    )


class ComponentHealth(BaseModel):
    """Health check result for a single component."""
    name: str
    status: HealthStatus
    message: str
    check_duration_ms: float
    checked_at: datetime
    level: int  # BFS level in the DAG
    dependencies_healthy: bool


class SystemHealth(BaseModel):
    """Overall system health check result."""
    system_name: str
    overall_status: HealthStatus
    total_components: int
    healthy_count: int
    unhealthy_count: int
    degraded_count: int
    check_duration_ms: float
    checked_at: datetime
    components: list[ComponentHealth]
    traversal_order: list[str]
