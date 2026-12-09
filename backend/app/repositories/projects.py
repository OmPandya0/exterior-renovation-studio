from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.project import Project


def create_project(session: Session, project: Project) -> Project:
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def list_projects(session: Session) -> list[Project]:
    return list(session.scalars(select(Project).order_by(Project.updated_at.desc())).all())


def get_project(session: Session, project_id: str) -> Project | None:
    return session.get(Project, project_id)


def count_projects_by_status(session: Session) -> dict[str, int]:
    rows = session.execute(
        select(Project.status, func.count(Project.id)).group_by(Project.status)
    ).all()
    return {status: count for status, count in rows}


def delete_project(session: Session, project: Project) -> None:
    session.delete(project)
    session.commit()

