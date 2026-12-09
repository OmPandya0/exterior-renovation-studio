from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.project import ProjectStatus
from app.repositories.projects import count_projects_by_status
from app.schemas.project import DashboardStats

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stats", response_model=DashboardStats)
def dashboard_stats(session: Session = Depends(get_db)) -> DashboardStats:
    counts = count_projects_by_status(session)
    return DashboardStats(
        total_projects=sum(counts.values()),
        draft_projects=counts.get(ProjectStatus.DRAFT.value, 0),
        in_progress_projects=counts.get(ProjectStatus.IN_PROGRESS.value, 0),
        completed_projects=counts.get(ProjectStatus.COMPLETED.value, 0),
    )

