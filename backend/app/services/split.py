"""Splitting trip costs between friends: who paid, who owes, and the fewest transfers to settle up."""
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.expense import Expense
from app.models.trip import Trip

ME = "You"
MAX_COMPANIONS = 12


def clean_names(names: Optional[List[str]]) -> List[str]:
    seen, out = {ME.lower()}, []
    for n in names or []:
        n = " ".join(str(n).split())[:40]
        if n and n.lower() not in seen:
            seen.add(n.lower())
            out.append(n)
    return out[:MAX_COMPANIONS]


def people(trip: Trip) -> List[str]:
    return [ME] + list(trip.companions or [])


def resolve(trip: Trip, name: Optional[str]) -> Optional[str]:
    """Canonical spelling of a trip member, or None if they're not on the trip."""
    if not name:
        return ME
    for p in people(trip):
        if p.lower() == name.strip().lower():
            return p
    return None


def settle(db: Session, trip: Trip) -> dict:
    members = people(trip)
    paid: Dict[str, float] = {p: 0.0 for p in members}
    share: Dict[str, float] = {p: 0.0 for p in members}
    for e in db.query(Expense).filter(Expense.trip_id == trip.id).all():
        amount = float(e.amount)
        payer = resolve(trip, e.paid_by) or ME  # a payer later removed from the trip falls back to the owner
        among = [p for p in (e.split_between or members) if p in paid] or members
        paid[payer] += amount
        for p in among:
            share[p] += amount / len(among)

    net = {p: round(paid[p] - share[p], 2) for p in members}
    creditors = sorted(((p, v) for p, v in net.items() if v > 0.5), key=lambda x: -x[1])
    debtors = sorted(((p, -v) for p, v in net.items() if v < -0.5), key=lambda x: -x[1])
    transfers = []
    ci = di = 0
    creditors = [list(c) for c in creditors]
    debtors = [list(d) for d in debtors]
    # Greedy largest-first matching: at most (people - 1) transfers.
    while ci < len(creditors) and di < len(debtors):
        amt = min(creditors[ci][1], debtors[di][1])
        transfers.append({"from": debtors[di][0], "to": creditors[ci][0], "amount": round(amt)})
        creditors[ci][1] -= amt
        debtors[di][1] -= amt
        if creditors[ci][1] <= 0.5:
            ci += 1
        if debtors[di][1] <= 0.5:
            di += 1

    return {
        "people": members,
        "total": round(sum(paid.values()), 2),
        "paid": {p: round(v, 2) for p, v in paid.items()},
        "share": {p: round(v, 2) for p, v in share.items()},
        "net": net,
        "transfers": transfers,
    }
