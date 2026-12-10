"""Weekly buyer searches (paid plans): switch on from a finished finder search, list, switch off."""
from fastapi import APIRouter, Depends

from app.core.db import get_db
from app.core.security import current_company, owned
from app.core.serialize import to_json
from app.models.saved_search import ActiveIn, SaveSearchIn
from app.services import saved_search_service as svc

router = APIRouter(prefix="/saved-searches")


@router.get("")
async def list_searches(company: dict = Depends(current_company)):
    return to_json(await svc.list_for(company))


@router.post("", status_code=201)
async def save_search(body: SaveSearchIn, company: dict = Depends(current_company)):
    job = await owned("jobs", body.job_id, str(company["_id"]))
    return to_json(await svc.save_from_job(get_db(), company, job))


@router.patch("/{search_id}")
async def set_active(search_id: str, body: ActiveIn, company: dict = Depends(current_company)):
    saved = await owned("saved_searches", search_id, str(company["_id"]))
    return to_json(await svc.set_active(get_db(), company, saved, body.active))
