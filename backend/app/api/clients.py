from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentCoach, DbSession
from app.services.workout_blocks import strip_orphan_workout_blocks
from app.models.client import Client
from app.models.client_coaching_plan import ClientCoachingPlan
from app.models.client_subscription import ClientSubscription
from app.models.goal_type import GoalType
from app.models.invoice import Invoice
from app.models.nutrition_template import NutritionTemplate
from app.models.plan_template import PlanTemplate
from app.models.training_plan import TrainingPlan
from app.schemas.client import (
    ClientCoachingPlanRead,
    ClientCoachingPlanUpsert,
    ClientCreate,
    ClientInviteCreate,
    ClientPortalAccessRead,
    ClientRead,
    ClientUpdate,
    LastInvoiceListSummary,
    MembershipListSummary,
    SubscriptionPlanSummary,
)
from app.schemas.client_chat import (
    ChatMessageCreate,
    ChatMessageListResponse,
    ChatMessagePostResponse,
    ChatMessageRead,
)
from app.schemas.client_progress import ClientProgressRead
from app.services import client_invites, client_progress, push
from app.services.client_chat import (
    CHAT_MESSAGE_MAX_LEN,
    append_coach_message,
    ensure_thread,
    fetch_client_for_coach,
    get_thread_for_coach_client,
    list_messages,
)
from app.services.diet_meals_json import diet_meals_to_json_column, targets_to_json_column
from app.services.exercise_access import exercise_ids_allowed_for_coach
from app.services.workout_item_tree import validate_any_workout_item_writes
from app.services.client_workout import apply_plan, coaching_plan_read, parse_workout_items_raw, workout_fingerprint, workout_items_to_json
from app.schemas.workout_days import complete_days, days_to_json, parse_days_json

from app.schemas.goal_type import GoalTypeSummary
from app.schemas.plan_template import PlanTemplateRead
from app.schemas.subscription import (
    ClientSubscriptionCreate,
    ClientSubscriptionRead,
    ClientSubscriptionUpdate,
)

router = APIRouter(prefix="/clients", tags=["clients"])


def _client_selectinload_options():
    return (
        selectinload(Client.subscriptions).selectinload(ClientSubscription.plan_template),
        selectinload(Client.subscription_plan_template),
        selectinload(Client.goal_type_catalog),
    )


async def _fetch_last_invoice_by_client_ids(db: DbSession, client_ids: list[int]) -> dict[int, Invoice]:
    """Newest invoice per client (by created_at)."""
    if not client_ids:
        return {}
    result = await db.execute(
        select(Invoice)
        .where(Invoice.client_id.in_(client_ids))
        .order_by(Invoice.created_at.desc())
    )
    out: dict[int, Invoice] = {}
    for inv in result.scalars().all():
        if inv.client_id not in out:
            out[inv.client_id] = inv
    return out


def _membership_list_summary(c: Client) -> MembershipListSummary | None:
    today = date.today()
    # Do not use inspect.unloaded for subscriptions: with async sessions it can still
    # mark the collection as "unloaded" after selectinload, yielding subs=[] and hiding
    # active memberships on GET /clients.
    subs = list(c.subscriptions or [])
    active = [
        s
        for s in subs
        if s.status == "active"
        and getattr(s, "plan_template", None) is not None
    ]
    if active:
        s = max(active, key=lambda x: x.starts_at)
        pt = s.plan_template
        assert pt is not None
        ends = s.ends_at
        days_rem: int | None = None
        if ends is not None:
            days_rem = (ends.date() - today).days
        return MembershipListSummary(
            plan_name=pt.name,
            plan_code=pt.code,
            ends_at=ends,
            days_remaining=days_rem,
            source="active_subscription",
        )
    if c.subscription_plan_template is not None:
        pt = c.subscription_plan_template
        ends_at: datetime | None = None
        days_rem: int | None = None
        tid = c.subscription_plan_template_id
        if tid is not None:
            dated_for_plan = [
                s
                for s in subs
                if getattr(s, "plan_template", None) is not None
                and s.plan_template_id == tid
                and s.ends_at is not None
            ]
            if dated_for_plan:
                s_pick = max(dated_for_plan, key=lambda x: x.starts_at)
                ends_at = s_pick.ends_at
                assert ends_at is not None
                days_rem = (ends_at.date() - today).days
        return MembershipListSummary(
            plan_name=pt.name,
            plan_code=pt.code,
            ends_at=ends_at,
            days_remaining=days_rem,
            source="designated_only",
        )
    return None


def _last_invoice_summary(inv: Invoice | None) -> LastInvoiceListSummary | None:
    if inv is None:
        return None
    return LastInvoiceListSummary(
        id=inv.id,
        status=inv.status,
        is_paid=inv.status == "paid",
        due_date=inv.due_date,
        amount=inv.amount,
        currency=inv.currency,
        reference=inv.reference,
    )


def _resolved_subscription_type(c: Client) -> str | None:
    active = [
        s
        for s in (c.subscriptions or [])
        if s.status == "active" and getattr(s, "plan_template", None) is not None
    ]
    if active:
        return max(active, key=lambda x: x.starts_at).plan_template.name
    pt = c.subscription_plan_template
    if pt is not None:
        return pt.name
    return None


def _client_read(c: Client, *, last_invoice: Invoice | None = None) -> ClientRead:
    st = _resolved_subscription_type(c)
    pt_summary = None
    if c.subscription_plan_template is not None:
        pt = c.subscription_plan_template
        pt_summary = SubscriptionPlanSummary(
            id=pt.id,
            name=pt.name,
            code=pt.code,
            duration_days=pt.duration_days,
            price=pt.price,
            discount_price=pt.discount_price,
            currency=pt.currency,
            image_url=pt.image_url,
        )
    gt_summary = None
    if c.goal_type_catalog is not None:
        g = c.goal_type_catalog
        gt_summary = GoalTypeSummary(id=g.id, code=g.code, label=g.label)
    return ClientRead(
        id=c.id,
        coach_id=c.coach_id,
        has_account=bool(c.auth_uid),
        name=c.name,
        email=c.email,
        phone=c.phone,
        notes=c.notes,
        status=c.status,
        weight_kg=c.weight_kg,
        height_cm=c.height_cm,
        goal_type_id=c.goal_type_id,
        goal_type=gt_summary,
        goal=c.goal,
        subscription_plan_template_id=c.subscription_plan_template_id,
        subscription_plan_template=pt_summary,
        subscription_type=st,
        membership_summary=_membership_list_summary(c),
        last_invoice_summary=_last_invoice_summary(last_invoice),
        account_status=c.account_status,
        billing_preference=c.billing_preference,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


async def _ensure_subscription_plan_template(
    db: DbSession, coach_id: int, plan_template_id: int | None
) -> None:
    if plan_template_id is None:
        return
    r = await db.execute(
        select(PlanTemplate).where(
            PlanTemplate.id == plan_template_id,
            PlanTemplate.coach_id == coach_id,
        )
    )
    if r.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Plan template not found")


async def _ensure_goal_type(db: DbSession, goal_type_id: int | None) -> None:
    if goal_type_id is None:
        return
    r = await db.execute(
        select(GoalType).where(GoalType.id == goal_type_id, GoalType.is_active.is_(True))
    )
    if r.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Goal type not found")


@router.get("", response_model=dict)
async def list_clients(
    coach: CurrentCoach,
    db: DbSession,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: str | None = None,
    q: str | None = None,
):
    cond = [Client.coach_id == coach.id]
    if status:
        cond.append(Client.status == status)
    if q:
        like = f"%{q}%"
        cond.append(or_(Client.name.ilike(like), Client.email.ilike(like)))
    total = (await db.execute(select(func.count()).select_from(Client).where(*cond))).scalar_one()
    stmt = (
        select(Client)
        .options(*_client_selectinload_options())
        .where(*cond)
        .order_by(Client.name)
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(stmt)
    items = result.scalars().all()
    ids = [x.id for x in items]
    last_inv = await _fetch_last_invoice_by_client_ids(db, ids)
    return {
        "items": [_client_read(x, last_invoice=last_inv.get(x.id)) for x in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("", response_model=ClientRead, status_code=201)
async def create_client(body: ClientCreate, coach: CurrentCoach, db: DbSession):
    await _ensure_subscription_plan_template(db, coach.id, body.subscription_plan_template_id)
    await _ensure_goal_type(db, body.goal_type_id)
    c = Client(
        coach_id=coach.id,
        name=body.name,
        email=body.email,
        phone=body.phone,
        notes=body.notes,
        weight_kg=body.weight_kg,
        height_cm=body.height_cm,
        goal_type_id=body.goal_type_id,
        goal=body.goal,
        subscription_plan_template_id=body.subscription_plan_template_id,
        billing_preference=body.billing_preference,
        status=body.status or "active",
        account_status=body.account_status or "good_standing",
    )
    db.add(c)
    await db.commit()
    result = await db.execute(
        select(Client).options(*_client_selectinload_options()).where(Client.id == c.id)
    )
    row = result.scalar_one()
    last_map = await _fetch_last_invoice_by_client_ids(db, [row.id])
    return _client_read(row, last_invoice=last_map.get(row.id))


@router.get("/{client_id}", response_model=dict)
async def get_client(client_id: int, coach: CurrentCoach, db: DbSession):
    result = await db.execute(
        select(Client)
        .options(*_client_selectinload_options())
        .where(Client.id == client_id, Client.coach_id == coach.id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Client not found")
    active_subs = [s for s in c.subscriptions if s.status == "active"]
    last_map = await _fetch_last_invoice_by_client_ids(db, [c.id])
    return {
        "client": _client_read(c, last_invoice=last_map.get(c.id)),
        "active_subscriptions": len(active_subs),
        "subscriptions_preview": [
            ClientSubscriptionRead.model_validate(s).model_copy(
                update={"plan_template": PlanTemplateRead.model_validate(s.plan_template)}
            )
            for s in sorted(c.subscriptions, key=lambda x: x.starts_at, reverse=True)[:5]
        ],
    }


@router.patch("/{client_id}", response_model=ClientRead)
async def update_client(
    client_id: int,
    body: ClientUpdate,
    coach: CurrentCoach,
    db: DbSession,
):
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.coach_id == coach.id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Client not found")
    data = body.model_dump(exclude_unset=True)
    if "subscription_plan_template_id" in data:
        await _ensure_subscription_plan_template(db, coach.id, data["subscription_plan_template_id"])
    if "goal_type_id" in data:
        await _ensure_goal_type(db, data["goal_type_id"])
    for k, v in data.items():
        setattr(c, k, v)
    await db.commit()
    result = await db.execute(
        select(Client).options(*_client_selectinload_options()).where(Client.id == c.id)
    )
    c2 = result.scalar_one()
    last_map = await _fetch_last_invoice_by_client_ids(db, [c2.id])
    return _client_read(c2, last_invoice=last_map.get(c2.id))


@router.delete("/{client_id}", status_code=204)
async def delete_client(client_id: int, coach: CurrentCoach, db: DbSession):
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.coach_id == coach.id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Client not found")
    await client_progress.delete_all_photos(db, [c.id])
    await db.delete(c)
    await db.commit()


async def _require_client(db: DbSession, coach_id: int, client_id: int) -> Client:
    result = await db.execute(select(Client).where(Client.id == client_id, Client.coach_id == coach_id))
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Client not found")
    return c


async def _ensure_owned_training_plan_id(db: DbSession, coach_id: int, plan_id: int | None) -> None:
    if plan_id is None:
        return
    r = await db.execute(
        select(TrainingPlan.id).where(TrainingPlan.id == plan_id, TrainingPlan.coach_id == coach_id)
    )
    if r.scalar_one_or_none() is None:
        raise HTTPException(status_code=400, detail="Invalid training plan for assignment")


async def _ensure_owned_nutrition_template_id(db: DbSession, coach_id: int, template_id: int | None) -> None:
    if template_id is None:
        return
    r = await db.execute(
        select(NutritionTemplate.id).where(
            NutritionTemplate.id == template_id, NutritionTemplate.coach_id == coach_id
        )
    )
    if r.scalar_one_or_none() is None:
        raise HTTPException(status_code=400, detail="Invalid nutrition template for assignment")


async def _mark_in_sync_if_unchanged(db: DbSession, row: ClientCoachingPlan) -> None:
    """If the client's workout now equals its assigned plan, record it as in sync."""
    result = await db.execute(
        select(TrainingPlan).options(selectinload(TrainingPlan.items)).where(TrainingPlan.id == row.assigned_training_plan_id)
    )
    plan = result.scalar_one_or_none()
    if plan is None:
        return
    fresh = ClientCoachingPlan(client_id=row.client_id)
    apply_plan(fresh, plan)
    if workout_fingerprint(row) == fresh.workout_source_hash:
        row.workout_source_hash = fresh.workout_source_hash


def _portal_access(c: Client) -> ClientPortalAccessRead:
    if c.auth_uid:
        return ClientPortalAccessRead(connected=True, account_email=c.auth_email)
    if c.invite_code and c.invite_expires_at and c.invite_expires_at > datetime.utcnow():
        return ClientPortalAccessRead(
            connected=False, invite_code=c.invite_code, invite_expires_at=c.invite_expires_at
        )
    return ClientPortalAccessRead(connected=False)


@router.get("/{client_id}/portal-access", response_model=ClientPortalAccessRead)
async def get_portal_access(client_id: int, coach: CurrentCoach, db: DbSession):
    return _portal_access(await _require_client(db, coach.id, client_id))


@router.post("/{client_id}/invite", response_model=ClientPortalAccessRead)
async def create_personal_invite(client_id: int, body: ClientInviteCreate, coach: CurrentCoach, db: DbSession):
    """Personal sign-up link for this client; returns the current one unless `renew`."""
    client = await _require_client(db, coach.id, client_id)
    await client_invites.issue_invite(db, client, renew=body.renew)
    return _portal_access(client)


@router.delete("/{client_id}/account", response_model=ClientPortalAccessRead)
async def disconnect_client_account(client_id: int, coach: CurrentCoach, db: DbSession):
    """Disconnect the signed-in account from this client. The client's data is kept."""
    client = await _require_client(db, coach.id, client_id)
    await client_invites.disconnect_account(db, client)
    return _portal_access(client)


@router.get("/{client_id}/progress", response_model=ClientProgressRead)
async def get_client_progress(client_id: int, coach: CurrentCoach, db: DbSession):
    """Read-only for the coach: the client owns their measurements and photos."""
    await _require_client(db, coach.id, client_id)
    return await client_progress.read_progress(db, client_id)


@router.get("/{client_id}/progress/photos/{photo_id}/image")
async def get_client_progress_photo_image(client_id: int, photo_id: int, coach: CurrentCoach, db: DbSession):
    await _require_client(db, coach.id, client_id)
    return await client_progress.photo_response(db, client_id, photo_id)


@router.get("/{client_id}/coaching-plans", response_model=ClientCoachingPlanRead)
async def get_coaching_plans(client_id: int, coach: CurrentCoach, db: DbSession):
    await _require_client(db, coach.id, client_id)
    result = await db.execute(select(ClientCoachingPlan).where(ClientCoachingPlan.client_id == client_id))
    return await coaching_plan_read(db, result.scalar_one_or_none())


@router.put("/{client_id}/coaching-plans", response_model=ClientCoachingPlanRead)
async def upsert_coaching_plans(
    client_id: int,
    body: ClientCoachingPlanUpsert,
    coach: CurrentCoach,
    db: DbSession,
):
    await _require_client(db, coach.id, client_id)
    dump = body.model_dump(exclude_unset=True)
    result = await db.execute(select(ClientCoachingPlan).where(ClientCoachingPlan.client_id == client_id))
    row = result.scalar_one_or_none()
    if not row:
        row = ClientCoachingPlan(client_id=client_id)
        db.add(row)
    previous = (row.assigned_training_plan_id, row.assigned_nutrition_template_id)
    if "workout_plan" in dump:
        row.workout_plan = body.workout_plan
    if "workout_rich_html" in dump:
        row.workout_rich_html = body.workout_rich_html
    if "program_venue" in dump and body.program_venue is not None:
        row.program_venue = body.program_venue
    if "diet_plan" in dump:
        row.diet_plan = body.diet_plan
    if "diet_meals" in dump:
        meals = body.diet_meals
        if meals is not None:
            row.diet_meals_json = diet_meals_to_json_column(list(meals))
        else:
            row.diet_meals_json = None
    if "diet_targets" in dump:
        row.diet_targets_json = targets_to_json_column(body.diet_targets)
    if "workout_items" in dump:
        items = body.workout_items
        if items is not None:
            cleaned = strip_orphan_workout_blocks(items)
            try:
                validate_any_workout_item_writes(cleaned)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            ids = [x.exercise_id for x in cleaned]
            ok, err = await exercise_ids_allowed_for_coach(db, coach.id, ids)
            if not ok:
                raise HTTPException(status_code=400, detail=err)
            row.workout_items_json = workout_items_to_json(cleaned)
        else:
            row.workout_items_json = None
    if "workout_days" in dump or "workout_items" in dump:
        days = body.workout_days if "workout_days" in dump else parse_days_json(row.workout_days_json)
        day_idx = [int(x.get("day_index", 0) or 0) for x in parse_workout_items_raw(row.workout_items_json)]
        row.workout_days_json = days_to_json(complete_days(days or [], day_idx)) if row.workout_items_json else None
    if "assigned_training_plan_id" in dump:
        await _ensure_owned_training_plan_id(db, coach.id, body.assigned_training_plan_id)
        row.assigned_training_plan_id = body.assigned_training_plan_id
        if body.assigned_training_plan_id is None:
            row.workout_source_hash = None
    if "assigned_nutrition_template_id" in dump:
        await _ensure_owned_nutrition_template_id(db, coach.id, body.assigned_nutrition_template_id)
        row.assigned_nutrition_template_id = body.assigned_nutrition_template_id
    if row.assigned_training_plan_id is not None:
        await _mark_in_sync_if_unchanged(db, row)
    await db.commit()
    await db.refresh(row)
    # Only a newly assigned plan; the editor also saves here on every small change.
    if row.assigned_training_plan_id not in (None, previous[0]):
        await push.notify_clients([client_id], push.NEW_TRAINING_PLAN)
    elif row.assigned_nutrition_template_id not in (None, previous[1]):
        await push.notify_clients([client_id], push.NEW_NUTRITION_PLAN)
    return await coaching_plan_read(db, row)


# --- subscriptions ---


@router.post("/{client_id}/subscriptions", response_model=ClientSubscriptionRead, status_code=201)
async def create_subscription(
    client_id: int,
    body: ClientSubscriptionCreate,
    coach: CurrentCoach,
    db: DbSession,
):
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.coach_id == coach.id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Client not found")
    pt_result = await db.execute(
        select(PlanTemplate).where(
            PlanTemplate.id == body.plan_template_id,
            PlanTemplate.coach_id == coach.id,
        )
    )
    pt = pt_result.scalar_one_or_none()
    if not pt:
        raise HTTPException(status_code=404, detail="Plan template not found")
    ends_at = body.ends_at
    if ends_at is None and pt.duration_days:
        ends_at = body.starts_at + timedelta(days=pt.duration_days)
    sub = ClientSubscription(
        client_id=client_id,
        plan_template_id=body.plan_template_id,
        starts_at=body.starts_at,
        ends_at=ends_at,
        status="active",
        notes=body.notes,
        auto_renew=body.auto_renew,
    )
    db.add(sub)
    await db.commit()
    await db.refresh(sub)
    await db.refresh(sub, ["plan_template"])
    return ClientSubscriptionRead.model_validate(sub).model_copy(
        update={"plan_template": PlanTemplateRead.model_validate(sub.plan_template)}
    )


@router.get("/{client_id}/subscriptions", response_model=list[ClientSubscriptionRead])
async def list_subscriptions(client_id: int, coach: CurrentCoach, db: DbSession):
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.coach_id == coach.id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Client not found")
    subs = await db.execute(
        select(ClientSubscription)
        .options(selectinload(ClientSubscription.plan_template))
        .where(ClientSubscription.client_id == client_id)
        .order_by(ClientSubscription.starts_at.desc())
    )
    out = []
    for s in subs.scalars().all():
        out.append(
            ClientSubscriptionRead.model_validate(s).model_copy(
                update={"plan_template": PlanTemplateRead.model_validate(s.plan_template)}
            )
        )
    return out


@router.patch("/{client_id}/subscriptions/{sub_id}", response_model=ClientSubscriptionRead)
async def update_subscription(
    client_id: int,
    sub_id: int,
    body: ClientSubscriptionUpdate,
    coach: CurrentCoach,
    db: DbSession,
):
    result = await db.execute(
        select(Client).where(Client.id == client_id, Client.coach_id == coach.id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Client not found")
    sub_result = await db.execute(
        select(ClientSubscription)
        .options(selectinload(ClientSubscription.plan_template))
        .where(ClientSubscription.id == sub_id, ClientSubscription.client_id == client_id)
    )
    sub = sub_result.scalar_one_or_none()
    if not sub:
        raise HTTPException(status_code=404, detail="Subscription not found")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(sub, k, v)
    await db.commit()
    await db.refresh(sub)
    await db.refresh(sub, ["plan_template"])
    return ClientSubscriptionRead.model_validate(sub).model_copy(
        update={"plan_template": PlanTemplateRead.model_validate(sub.plan_template)}
    )


@router.get("/{client_id}/messages", response_model=ChatMessageListResponse)
async def list_client_chat_messages(
    client_id: int,
    coach: CurrentCoach,
    db: DbSession,
    limit: int = Query(100, ge=1, le=200),
    after_id: int | None = Query(None, ge=1),
):
    """Coach reads chat transcript for a roster client.

    - Without ``after_id``: returns up to ``limit`` most recent messages (oldest first).
    - With ``after_id``: returns messages with id greater than ``after_id`` (polling).
    """
    client_row = await fetch_client_for_coach(db, coach_id=coach.id, client_id=client_id)
    if not client_row:
        raise HTTPException(status_code=404, detail="Client not found")
    thread = await get_thread_for_coach_client(db, coach_id=coach.id, client_id=client_id)
    if not thread:
        return ChatMessageListResponse(items=[])
    rows = await list_messages(db, thread_id=thread.id, limit=limit, after_id=after_id)
    return ChatMessageListResponse(items=[ChatMessageRead.model_validate(m) for m in rows])


@router.post("/{client_id}/messages", response_model=ChatMessagePostResponse, status_code=201)
async def post_client_chat_message(
    client_id: int,
    coach: CurrentCoach,
    db: DbSession,
    body: ChatMessageCreate,
):
    """Coach sends a message in the thread (creates thread on first send)."""
    client_row = await fetch_client_for_coach(db, coach_id=coach.id, client_id=client_id)
    if not client_row:
        raise HTTPException(status_code=404, detail="Client not found")
    if len(body.body) > CHAT_MESSAGE_MAX_LEN:
        raise HTTPException(
            status_code=400,
            detail=f"Message too long (max {CHAT_MESSAGE_MAX_LEN} characters).",
        )
    thread = await ensure_thread(db, coach_id=coach.id, client_id=client_id)
    msg = await append_coach_message(db, thread_id=thread.id, body=body.body)
    await db.commit()
    await push.notify_clients(
        [client_id], push.Push(title=coach.name, body=push.preview(body.body), kind="message", url="/messages")
    )
    return ChatMessagePostResponse(message=ChatMessageRead.model_validate(msg))
