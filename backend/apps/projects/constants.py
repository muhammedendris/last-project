"""
Project / Task status enumerations and their legal state-transition maps
(SRS §3.7.3 — Project and Task life-cycles).

Transitions are data, not code branches: the model's ``transition_to`` method
consults these maps and raises ``WorkflowError`` for any illegal move.
"""
from django.db import models


class ProjectStatus(models.TextChoices):
    CREATED = "created", "Created"
    PLANNED = "planned", "Planned"
    IN_PROGRESS = "in_progress", "In Progress"
    ON_HOLD = "on_hold", "On Hold"
    COMPLETED = "completed", "Completed"
    CLOSED = "closed", "Closed"
    CANCELLED = "cancelled", "Cancelled"


# Created → Planned → In Progress → (On Hold ⇄ In Progress) → Completed → Closed
# Cancellable from Created, Planned and On Hold.
PROJECT_TRANSITIONS = {
    ProjectStatus.CREATED: {ProjectStatus.PLANNED, ProjectStatus.CANCELLED},
    ProjectStatus.PLANNED: {ProjectStatus.IN_PROGRESS, ProjectStatus.CANCELLED},
    ProjectStatus.IN_PROGRESS: {ProjectStatus.ON_HOLD, ProjectStatus.COMPLETED},
    ProjectStatus.ON_HOLD: {ProjectStatus.IN_PROGRESS, ProjectStatus.CANCELLED},
    ProjectStatus.COMPLETED: {ProjectStatus.CLOSED},
    ProjectStatus.CLOSED: set(),
    ProjectStatus.CANCELLED: set(),
}


class TaskStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    ASSIGNED = "assigned", "Assigned"
    IN_PROGRESS = "in_progress", "In Progress"
    REVIEW = "review", "Review"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


# Pending → Assigned → In Progress → Review → Completed
# Review can re-open to In Progress; cancellable from Pending/Assigned.
TASK_TRANSITIONS = {
    TaskStatus.PENDING: {TaskStatus.ASSIGNED, TaskStatus.CANCELLED},
    TaskStatus.ASSIGNED: {TaskStatus.IN_PROGRESS, TaskStatus.CANCELLED},
    TaskStatus.IN_PROGRESS: {TaskStatus.REVIEW},
    TaskStatus.REVIEW: {TaskStatus.COMPLETED, TaskStatus.IN_PROGRESS},
    TaskStatus.COMPLETED: set(),
    TaskStatus.CANCELLED: set(),
}


class MilestoneStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROACHING = "approaching", "Approaching"
    COMPLETED = "completed", "Completed"
    MISSED = "missed", "Missed"
