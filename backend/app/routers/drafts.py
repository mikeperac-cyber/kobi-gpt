from fastapi import APIRouter, Depends

from app.core.clock import tr_today
from app.core.security import current_company, current_user
from app.models.form_draft import FormDraftIn, LeadGuess, MoneyGuess, clean_lead, clean_money
from app.services import agent_steps
from app.services.llm_service import generate_json

router = APIRouter(prefix="/drafts")


async def _draft(prompt: str, schema, clean, text: str, user: dict, company: dict) -> dict:
    """Pasted or dictated text -> a guess for a hand-filled form. An empty guess when the model fails (never an
    error): the producer just fills the form. Nothing is saved here; the producer checks and saves the form."""
    text = text.strip()
    ctx = {"ui_language": user.get("ui_language", "tr"), "text": text, "today": tr_today().isoformat()}

    async def call(t):
        return clean(await generate_json(prompt, ctx, schema, run_type=prompt, company_id=str(company["_id"]), timeout=t))

    draft, fb = await agent_steps.run_ai_step(None, prompt, company, call, schema, action="form_draft")
    return {"draft": draft.model_dump(), "source": "template" if fb else "llm"}


@router.post("/lead")
async def draft_lead(body: FormDraftIn, user: dict = Depends(current_user), company: dict = Depends(current_company)):
    return await _draft("draft_lead", LeadGuess, lambda g: clean_lead(g, body.text), body.text, user, company)


@router.post("/money_item")
async def draft_money_item(body: FormDraftIn, user: dict = Depends(current_user),
                           company: dict = Depends(current_company)):
    return await _draft("draft_money_item", MoneyGuess, clean_money, body.text, user, company)
