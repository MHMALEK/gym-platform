from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, select

from app.api.deps import ActiveClient, CurrentClient, DbSession, client_access
from app.models.client import Client
from app.models.client_coaching_plan import ClientCoachingPlan
from app.models.coach import Coach
from app.models.invoice import Invoice
from app.schemas.auth_session import ClientMeRead, ClientMeUpdate, ClientPortalInvoiceRead
from app.schemas.client import ClientCoachingPlanRead
from app.schemas.client_chat import ChatMessageCreate, ChatMessageListResponse, ChatMessagePostResponse, ChatMessageRead
from app.services.client_chat import (
    CHAT_MESSAGE_MAX_LEN,
    append_client_message,
    ensure_thread,
    get_thread_for_coach_client,
    list_messages,
)
from app.services.client_workout import coaching_plan_read
from app.services.client_feed import build_client_promotions, build_client_reminders
from app.services.invoice_pdf import render_invoice_pdf
from app.schemas.client_feed import ClientPromotionListResponse, ClientReminderListResponse
from app.schemas.client_training import (
    ClientWorkoutSessionCreate,
    ClientWorkoutSessionListResponse,
    ClientWorkoutSessionRead,
    ClientWorkoutSessionUpdate,
    WorkoutEntryLog,
)
from app.schemas.client_progress import (
    ClientProgressRead,
    PastDate,
    PhotoPose,
    ProgressEntryCreate,
    ProgressEntryRead,
    ProgressEntryUpdate,
    ProgressPhotoRead,
)
from app.services import client_progress, private_photos
from app.services.client_training import (
    create_client_session,
    entries_from_plan_items,
    list_client_sessions,
    read_client_session,
    update_client_session,
)

router = APIRouter(prefix="/client", tags=["client-portal"])


async def _coaching_plan_read(db: DbSession, client_id: int) -> ClientCoachingPlanRead:
    result = await db.execute(select(ClientCoachingPlan).where(ClientCoachingPlan.client_id == client_id))
    return await coaching_plan_read(db, result.scalar_one_or_none())


def _client_invoice_read(inv: Invoice) -> ClientPortalInvoiceRead:
    return ClientPortalInvoiceRead(
        id=inv.id,
        reference=inv.reference,
        amount=inv.amount,
        currency=inv.currency,
        due_date=inv.due_date,
        invoice_period_start=inv.invoice_period_start,
        invoice_period_end=inv.invoice_period_end,
        status=inv.status,
        notes=inv.notes,
        paid_at=inv.paid_at,
        payment_method=inv.payment_method if inv.status == "paid" else None,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


async def _me_read(db: DbSession, client: Client) -> ClientMeRead:
    coach_result = await db.execute(select(Coach).where(Coach.id == client.coach_id))
    coach = coach_result.scalar_one()
    access = client_access(client, coach)
    coaching_plan = await _coaching_plan_read(db, client.id) if access == "active" else None
    return ClientMeRead(
        id=client.id,
        name=client.name,
        email=client.email,
        coach_id=client.coach_id,
        coach_name=coach.name,
        coach_tagline=coach.tagline,
        coach_payment_instructions=coach.payment_instructions,
        status=client.status,
        account_status=client.account_status,
        phone=client.phone,
        height_cm=client.height_cm,
        weight_kg=client.weight_kg,
        goal=client.goal,
        access=access,
        coaching_plan=coaching_plan,
    )


@router.get("/me", response_model=ClientMeRead)
async def read_client_me(client: CurrentClient, db: DbSession):
    return await _me_read(db, client)


@router.patch("/me", response_model=ClientMeRead)
async def update_client_me(body: ClientMeUpdate, client: ActiveClient, db: DbSession):
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is None:
        raise HTTPException(status_code=422, detail="Name is required")
    for k, v in data.items():
        setattr(client, k, v)
    await db.commit()
    return await _me_read(db, client)


@router.get("/invoices", response_model=dict)
async def list_client_invoices(
    client: ActiveClient,
    db: DbSession,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: str | None = None,
):
    cond = [Invoice.client_id == client.id]
    if status:
        cond.append(Invoice.status == status)
    total = (await db.execute(select(func.count()).select_from(Invoice).where(*cond))).scalar_one()
    result = await db.execute(
        select(Invoice)
        .where(*cond)
        .order_by(Invoice.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = result.scalars().all()
    return {
        "items": [_client_invoice_read(x) for x in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/invoices/{invoice_id}", response_model=ClientPortalInvoiceRead)
async def get_client_invoice(invoice_id: int, client: ActiveClient, db: DbSession):
    result = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.client_id == client.id)
    )
    inv = result.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return _client_invoice_read(inv)


@router.get("/invoices/{invoice_id}/pdf")
async def download_client_invoice_pdf(invoice_id: int, client: ActiveClient, db: DbSession):
    result = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.client_id == client.id)
    )
    inv = result.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    coach_result = await db.execute(select(Coach).where(Coach.id == client.coach_id))
    coach = coach_result.scalar_one()
    pdf_bytes = render_invoice_pdf(invoice=inv, coach=coach, client_name=client.name)
    filename = f"invoice-{inv.reference or inv.id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reminders", response_model=ClientReminderListResponse)
async def list_client_reminders(client: ActiveClient, db: DbSession):
    items = await build_client_reminders(db, client)
    return ClientReminderListResponse(items=items)


@router.get("/promotions", response_model=ClientPromotionListResponse)
async def list_client_promotions(client: ActiveClient, db: DbSession):
    items = await build_client_promotions(db, client)
    return ClientPromotionListResponse(items=items)


@router.get("/training/log-template", response_model=list[WorkoutEntryLog])
async def training_log_template(client: ActiveClient, db: DbSession):
    plan = await _coaching_plan_read(db, client.id)
    return entries_from_plan_items(plan.workout_items)


@router.get("/training/sessions", response_model=ClientWorkoutSessionListResponse)
async def list_training_sessions(
    client: ActiveClient,
    db: DbSession,
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    items, total = await list_client_sessions(db, client.id, limit=limit, offset=offset)
    return ClientWorkoutSessionListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/training/sessions/{session_id}", response_model=ClientWorkoutSessionRead)
async def get_training_session(session_id: int, client: ActiveClient, db: DbSession):
    row = await read_client_session(db, client.id, session_id)
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    return row


@router.post("/training/sessions", response_model=ClientWorkoutSessionRead, status_code=201)
async def create_training_session(
    client: ActiveClient,
    db: DbSession,
    body: ClientWorkoutSessionCreate,
):
    return await create_client_session(db, client, body)


@router.patch("/training/sessions/{session_id}", response_model=ClientWorkoutSessionRead)
async def patch_training_session(
    session_id: int,
    client: ActiveClient,
    db: DbSession,
    body: ClientWorkoutSessionUpdate,
):
    from app.services.client_training import get_client_session

    row = await get_client_session(db, client.id, session_id)
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    return await update_client_session(db, row, body)


@router.get("/progress", response_model=ClientProgressRead)
async def get_progress(client: ActiveClient, db: DbSession):
    return await client_progress.read_progress(db, client.id)


@router.post("/progress/entries", response_model=ProgressEntryRead, status_code=201)
async def create_progress_entry(body: ProgressEntryCreate, client: ActiveClient, db: DbSession):
    return await client_progress.create_entry(db, client, body)


@router.patch("/progress/entries/{entry_id}", response_model=ProgressEntryRead)
async def update_progress_entry(entry_id: int, body: ProgressEntryUpdate, client: ActiveClient, db: DbSession):
    return await client_progress.update_entry(db, client, entry_id, body)


@router.delete("/progress/entries/{entry_id}", status_code=204)
async def delete_progress_entry(entry_id: int, client: ActiveClient, db: DbSession):
    await client_progress.delete_entry(db, client, entry_id)


@router.post("/progress/photos", response_model=ProgressPhotoRead, status_code=201)
async def upload_progress_photo(
    client: ActiveClient,
    db: DbSession,
    taken_on: Annotated[PastDate, Form()],
    pose: Annotated[PhotoPose, Form()] = "front",
    file: UploadFile = File(...),
):
    data = await file.read(private_photos.MAX_UPLOAD_BYTES + 1)
    return await client_progress.add_photo(db, client, data, taken_on, pose)


@router.get("/progress/photos/{photo_id}/image")
async def get_progress_photo_image(photo_id: int, client: ActiveClient, db: DbSession):
    return await client_progress.photo_response(db, client.id, photo_id)


@router.delete("/progress/photos/{photo_id}", status_code=204)
async def delete_progress_photo(photo_id: int, client: ActiveClient, db: DbSession):
    await client_progress.delete_photo(db, client.id, photo_id)


@router.get("/messages", response_model=ChatMessageListResponse)
async def list_client_messages(
    client: ActiveClient,
    db: DbSession,
    limit: int = Query(100, ge=1, le=200),
):
    thread = await get_thread_for_coach_client(db, coach_id=client.coach_id, client_id=client.id)
    if not thread:
        return ChatMessageListResponse(items=[])
    rows = await list_messages(db, thread_id=thread.id, limit=limit, after_id=None)
    return ChatMessageListResponse(items=[ChatMessageRead.model_validate(m) for m in rows])


@router.post("/messages", response_model=ChatMessagePostResponse, status_code=201)
async def post_client_message(
    client: ActiveClient,
    db: DbSession,
    body: ChatMessageCreate,
):
    if len(body.body) > CHAT_MESSAGE_MAX_LEN:
        raise HTTPException(
            status_code=400,
            detail=f"Message too long (max {CHAT_MESSAGE_MAX_LEN} characters).",
        )
    thread = await ensure_thread(db, coach_id=client.coach_id, client_id=client.id)
    msg = await append_client_message(db, thread_id=thread.id, body=body.body)
    await db.commit()
    return ChatMessagePostResponse(message=ChatMessageRead.model_validate(msg))
