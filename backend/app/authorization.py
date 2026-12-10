"""Project-derived authorization for workspace resources."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.auth import Principal
from app.models import Dataset, Project


def require_project_access(session: Session, project_id: int, owner: Principal) -> Project:
    project = session.get(Project, project_id)
    if project is None or project.user_id != owner.id:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def require_dataset_access(session: Session, dataset_id: int, owner: Principal) -> Dataset:
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    project = session.get(Project, dataset.project_id)
    if project is None or project.user_id != owner.id:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset
