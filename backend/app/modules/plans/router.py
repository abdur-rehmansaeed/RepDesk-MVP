"""Membership plans. A price change affects new memberships only."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator

from app.core.permissions import Desk, Owner
from app.core.values import Name, Rupees

router = APIRouter(prefix="/gyms/{slug}/plans", tags=["plans"])


class PlanBody(BaseModel):
    name: Name
    duration_value: Annotated[int, Field(ge=1, le=366)]
    duration_unit: Literal["day", "month"]
    fee: Rupees
    admission_fee: Rupees = 0
    includes_pt: bool = False

    @model_validator(mode="after")
    def not_too_long(self):
        if self.duration_unit == "month" and self.duration_value > 36:
            raise ValueError("A plan can be 36 months at most.")
        return self


class Plan(PlanBody):
    id: UUID
    archived: bool


class Archive(BaseModel):
    archived: bool


@router.get("")
def list_plans(ctx: Desk) -> list[Plan]:
    return ctx.all(
        "select *, archived_at is not null as archived from plans where gym_id = :gym"
        " order by archived_at is not null, fee, name"
    )


@router.post("", status_code=201)
def add_plan(ctx: Owner, body: PlanBody) -> dict[str, UUID]:
    plan_id = uuid4()
    ctx.run(
        "insert into plans (id, gym_id, name, duration_value, duration_unit, fee, admission_fee,"
        " includes_pt) values (:id, :gym, :name, :duration_value, :duration_unit, :fee,"
        " :admission_fee, :includes_pt)",
        id=plan_id,
        **body.model_dump(),
    )
    ctx.audit("plan_added", "plan", plan_id, **body.model_dump())
    return {"id": plan_id}


@router.put("/{plan_id}", status_code=204)
def change_plan(ctx: Owner, plan_id: UUID, body: PlanBody) -> None:
    ctx.one(
        "update plans set name = :name, duration_value = :duration_value, fee = :fee,"
        " duration_unit = :duration_unit, admission_fee = :admission_fee,"
        " includes_pt = :includes_pt where gym_id = :gym and id = :id returning id",
        id=plan_id,
        **body.model_dump(),
    )
    ctx.audit("plan_changed", "plan", plan_id, **body.model_dump())


@router.post("/{plan_id}/archive", status_code=204)
def archive_plan(ctx: Owner, plan_id: UUID, body: Archive) -> None:
    ctx.one(
        "update plans set archived_at = case when :archived then now() end"
        " where gym_id = :gym and id = :id returning id",
        id=plan_id,
        archived=body.archived,
    )
    ctx.audit("plan_archived" if body.archived else "plan_restored", "plan", plan_id)
