#!/usr/bin/env python3
"""
Salesforce Analytics MCP — opinionated business-logic tools for win/loss,
churn, pipeline, and renewal analysis. Pairs with the Gong MCP for
cross-system revenue intelligence.

Uses the `sf` CLI for auth (same credentials as the official Salesforce MCP).

SETUP:
  Set the SF_TARGET_ORG environment variable to your Salesforce username
  (e.g. you@yourcompany.com). The setup script does this automatically.
"""

import os
import json
import subprocess
from datetime import datetime, timedelta
from typing import Optional
from fastmcp import FastMCP

TARGET_ORG = os.environ.get("SF_TARGET_ORG", "")

# ── CUSTOMIZE: Your org's custom field API names ───────────────────────────
# Replace these with your Salesforce org's actual custom field API names.
# To find them: SF Setup → Object Manager → Opportunity (or Account)
#               → Fields & Relationships → copy the "Field Name" column.
# Set any field to None to exclude it from queries.

# Opportunity custom fields
FIELD_LOSS_REASON        = "Loss_Reason__c"           # Why deals were lost (picklist)
FIELD_LOSS_REASON_DETAIL = None                        # Free-text loss detail (optional)
FIELD_COMPETITION        = "Competition__c"            # Competitors in the deal
FIELD_LOSS_COMPETITION   = "Loss_Competition__c"       # Competitor you lost to

# Account custom fields
FIELD_SUBSCRIPTION_PLAN  = "Subscription_Plan__c"     # Current product tier/plan name
FIELD_RENEWAL_PLAN_VALUE = "Growth"                    # Plan value used in get_renewal_risk
                                                        # filter (the tier name for paid customers)
# ─────────────────────────────────────────────────────────────────────────────


# ── SOQL helper ────────────────────────────────────────────────────────────────

def _soql(query: str) -> list:
    """Run a SOQL query via sf CLI. Returns the records list."""
    if not TARGET_ORG:
        raise RuntimeError(
            "SF_TARGET_ORG is not set. Set it to your Salesforce username "
            "(e.g. you@yourcompany.com) in the MCP server environment."
        )
    # Suppress sf CLI update-available warnings that print to stderr and can
    # cause a non-zero exit code even when the query itself succeeds.
    env = os.environ.copy()
    env["SF_AUTOUPDATE_DISABLE"] = "true"
    env["SFDX_AUTOUPDATE_DISABLE"] = "true"   # legacy env var name

    result = subprocess.run(
        ["sf", "data", "query", "--query", query, "--target-org", TARGET_ORG, "--json"],
        capture_output=True, text=True, timeout=60, env=env,
    )
    # Parse stdout first — sf can exit non-zero due to an update notice while
    # still returning valid JSON with the actual query result on stdout.
    try:
        data = json.loads(result.stdout.strip())
    except json.JSONDecodeError:
        raise RuntimeError(f"SOQL failed: {result.stderr or result.stdout}")
    if data.get("status") != 0:
        raise RuntimeError(f"SOQL error: {data.get('message', 'unknown')}")
    return data.get("result", {}).get("records", [])


def _strip_attrs(records: list) -> list:
    """Remove the noisy `attributes` field SF adds to every record."""
    out = []
    for r in records:
        clean = {k: v for k, v in r.items() if k != "attributes"}
        for k, v in clean.items():
            if isinstance(v, dict) and "records" in v:
                clean[k] = _strip_attrs(v["records"])
            elif isinstance(v, dict) and "attributes" in v:
                clean[k] = {kk: vv for kk, vv in v.items() if kk != "attributes"}
        out.append(clean)
    return out


def _date_iso(days_ago: int) -> str:
    return (datetime.utcnow() - timedelta(days=days_ago)).strftime("%Y-%m-%d")


def _opp_custom_fields() -> str:
    """Build the custom field portion of an Opportunity SELECT."""
    fields = [f for f in [
        FIELD_LOSS_REASON,
        FIELD_LOSS_REASON_DETAIL,
        FIELD_COMPETITION,
        FIELD_LOSS_COMPETITION,
    ] if f]
    return (", " + ", ".join(fields)) if fields else ""


def _acc_custom_fields() -> str:
    """Build the custom field portion of an Account SELECT (prefixed with Account.)."""
    if FIELD_SUBSCRIPTION_PLAN:
        return f", Account.{FIELD_SUBSCRIPTION_PLAN}"
    return ""


# ── MCP Tools ──────────────────────────────────────────────────────────────────

mcp = FastMCP("Salesforce Analytics")


@mcp.tool()
def get_closed_deals(
    outcome: str = "lost",
    days: int = 90,
    min_amount: float = 0,
    segment: Optional[str] = None,
) -> dict:
    """
    Return closed Won or Lost opportunities in a window.

    Pulls standard fields plus any custom fields configured at the top of
    this file (loss reason, competition, subscription plan, etc.).

    outcome: 'won' | 'lost'
    days: how far back to look at CloseDate
    min_amount: filter out small deals
    segment: optional Type partial match (e.g. 'Enterprise')
    """
    is_won = outcome.lower() == "won"
    stage_filter = "IsWon = TRUE" if is_won else "IsClosed = TRUE AND IsWon = FALSE"
    since = _date_iso(days)

    where = [stage_filter, f"CloseDate >= {since}", f"Amount >= {min_amount}"]
    if segment:
        seg_safe = segment.replace("'", "\\'")
        where.append(f"(Type LIKE '%{seg_safe}%')")

    custom_opp = _opp_custom_fields()
    custom_acc = _acc_custom_fields()

    soql = f"""
        SELECT Id, Name, Amount, CloseDate, StageName, Type{custom_opp},
               Account.Name, Account.Website{custom_acc},
               Owner.Name, Owner.Email,
               (SELECT Contact.Email, Contact.Name FROM OpportunityContactRoles
                WHERE IsPrimary = TRUE LIMIT 1)
        FROM Opportunity
        WHERE {' AND '.join(where)}
        ORDER BY CloseDate DESC
        LIMIT 200
    """
    records = _soql(soql)

    deals = []
    for r in _strip_attrs(records):
        account = r.get("Account") or {}
        owner = r.get("Owner") or {}
        website = account.get("Website") or ""
        domain = website.replace("https://", "").replace("http://", "").split("/")[0] if website else ""
        contact_role = r.get("OpportunityContactRoles")
        primary_contact = None
        if isinstance(contact_role, list) and contact_role:
            c = contact_role[0].get("Contact") or {}
            primary_contact = {"name": c.get("Name"), "email": c.get("Email")}

        deal = {
            "opp_id": r.get("Id"),
            "name": r.get("Name"),
            "account": account.get("Name"),
            "account_domain": domain,
            "amount": r.get("Amount"),
            "close_date": r.get("CloseDate"),
            "stage": r.get("StageName"),
            "type": r.get("Type"),
            "owner": owner.get("Name"),
            "owner_email": owner.get("Email"),
            "primary_contact": primary_contact,
        }
        # Attach custom fields if configured
        if FIELD_SUBSCRIPTION_PLAN:
            deal["subscription_plan"] = account.get(FIELD_SUBSCRIPTION_PLAN)
        if FIELD_LOSS_REASON:
            deal["loss_reason"] = r.get(FIELD_LOSS_REASON)
        if FIELD_LOSS_REASON_DETAIL:
            deal["loss_reason_details"] = r.get(FIELD_LOSS_REASON_DETAIL)
        if FIELD_COMPETITION:
            deal["competition"] = r.get(FIELD_COMPETITION)
        if FIELD_LOSS_COMPETITION:
            deal["loss_competition"] = r.get(FIELD_LOSS_COMPETITION)

        deals.append(deal)

    return {"outcome": outcome, "days": days, "min_amount": min_amount, "total": len(deals), "deals": deals}


@mcp.tool()
def get_account_summary(account_name: str) -> dict:
    """
    Pull a 360 view of an account: record, all opportunities, contacts,
    recent tasks — everything useful before reviewing Gong calls.

    account_name: substring match on Account.Name (case-insensitive)
    """
    name_safe = account_name.replace("'", "\\'")
    plan_field = f", {FIELD_SUBSCRIPTION_PLAN}" if FIELD_SUBSCRIPTION_PLAN else ""

    accounts = _soql(f"""
        SELECT Id, Name, Website, Industry, NumberOfEmployees, AnnualRevenue,
               Type{plan_field}, OwnerId, Owner.Name, Owner.Email, CreatedDate
        FROM Account
        WHERE Name LIKE '%{name_safe}%'
        LIMIT 5
    """)
    accounts = _strip_attrs(accounts)
    if not accounts:
        return {"error": f"No account matching '{account_name}'"}

    results = []
    for acc in accounts:
        acc_id = acc["Id"]
        opps = _soql(f"""
            SELECT Id, Name, Amount, CloseDate, StageName, IsClosed, IsWon,
                   Owner.Name, Type
            FROM Opportunity
            WHERE AccountId = '{acc_id}'
            ORDER BY CloseDate DESC NULLS FIRST
            LIMIT 50
        """)
        contacts = _soql(f"""
            SELECT Id, Name, Email, Title
            FROM Contact
            WHERE AccountId = '{acc_id}'
            ORDER BY LastModifiedDate DESC
            LIMIT 20
        """)
        tasks = _soql(f"""
            SELECT Id, Subject, ActivityDate, Status, Owner.Name
            FROM Task
            WHERE AccountId = '{acc_id}'
            ORDER BY ActivityDate DESC NULLS LAST
            LIMIT 20
        """)

        owner = acc.get("Owner") or {}
        entry = {
            "account_id": acc_id,
            "name": acc.get("Name"),
            "website": acc.get("Website"),
            "industry": acc.get("Industry"),
            "employees": acc.get("NumberOfEmployees"),
            "revenue": acc.get("AnnualRevenue"),
            "type": acc.get("Type"),
            "owner": owner.get("Name"),
            "owner_email": owner.get("Email"),
            "created": acc.get("CreatedDate"),
            "opportunities": _strip_attrs(opps),
            "contacts": _strip_attrs(contacts),
            "recent_tasks": _strip_attrs(tasks),
        }
        if FIELD_SUBSCRIPTION_PLAN:
            entry["subscription_plan"] = acc.get(FIELD_SUBSCRIPTION_PLAN)

        results.append(entry)

    return {"matches": len(results), "accounts": results}


@mcp.tool()
def get_stalled_opps(days_no_activity: int = 21, min_amount: float = 0) -> dict:
    """
    Open opportunities with no recent activity — at-risk pipeline.

    days_no_activity: opp is "stalled" if LastActivityDate is older than this
    min_amount: ignore small deals
    """
    cutoff = _date_iso(days_no_activity)
    records = _soql(f"""
        SELECT Id, Name, Amount, CloseDate, StageName,
               LastActivityDate, Account.Name, Account.Website,
               Owner.Name, Owner.Email
        FROM Opportunity
        WHERE IsClosed = FALSE
          AND Amount >= {min_amount}
          AND (LastActivityDate < {cutoff} OR LastActivityDate = NULL)
        ORDER BY Amount DESC NULLS LAST
        LIMIT 100
    """)

    opps = []
    for r in _strip_attrs(records):
        acc = r.get("Account") or {}
        owner = r.get("Owner") or {}
        website = acc.get("Website") or ""
        domain = website.replace("https://", "").replace("http://", "").split("/")[0] if website else ""
        opps.append({
            "opp_id": r.get("Id"),
            "name": r.get("Name"),
            "account": acc.get("Name"),
            "account_domain": domain,
            "amount": r.get("Amount"),
            "stage": r.get("StageName"),
            "close_date": r.get("CloseDate"),
            "last_activity": r.get("LastActivityDate"),
            "owner": owner.get("Name"),
            "owner_email": owner.get("Email"),
        })

    return {"days_no_activity": days_no_activity, "total": len(opps), "stalled_opps": opps}


@mcp.tool()
def get_churned_accounts(days: int = 180) -> dict:
    """
    Identify churned/cold accounts: closed-lost opp in window, no closed-won
    ever, and no currently-open opportunity.

    days: how far back to look at the closed-lost CloseDate
    """
    since = _date_iso(days)
    loss_field = f", {FIELD_LOSS_REASON}" if FIELD_LOSS_REASON else ""
    comp_field = f", {FIELD_COMPETITION}" if FIELD_COMPETITION else ""
    plan_field = f", Account.{FIELD_SUBSCRIPTION_PLAN}" if FIELD_SUBSCRIPTION_PLAN else ""

    cl_records = _soql(f"""
        SELECT AccountId, Account.Name, Account.Website, Account.Industry,
               Account.Type{plan_field},
               Account.Owner.Name, Account.Owner.Email,
               Account.LastActivityDate,
               Id, Name, Amount, CloseDate{loss_field}{comp_field}
        FROM Opportunity
        WHERE IsClosed = TRUE AND IsWon = FALSE
          AND CloseDate >= {since}
          AND AccountId != NULL
        ORDER BY CloseDate DESC
        LIMIT 500
    """)

    by_account: dict = {}
    for r in _strip_attrs(cl_records):
        acc_id = r.get("AccountId")
        if not acc_id:
            continue
        acc = r.get("Account") or {}
        entry = by_account.setdefault(acc_id, {
            "account_id": acc_id,
            "account": acc.get("Name"),
            "website": acc.get("Website"),
            "industry": acc.get("Industry"),
            "type": acc.get("Type"),
            "owner": (acc.get("Owner") or {}).get("Name"),
            "owner_email": (acc.get("Owner") or {}).get("Email"),
            "last_activity_date": acc.get("LastActivityDate"),
            "closed_lost_opps": [],
        })
        if FIELD_SUBSCRIPTION_PLAN:
            entry["subscription_plan"] = acc.get(FIELD_SUBSCRIPTION_PLAN)

        opp = {
            "opp_id": r.get("Id"),
            "name": r.get("Name"),
            "amount": r.get("Amount"),
            "close_date": r.get("CloseDate"),
        }
        if FIELD_LOSS_REASON:
            opp["loss_reason"] = r.get(FIELD_LOSS_REASON)
        if FIELD_COMPETITION:
            opp["competition"] = r.get(FIELD_COMPETITION)
        entry["closed_lost_opps"].append(opp)

    if not by_account:
        return {"days": days, "total": 0, "accounts": []}

    acc_ids = list(by_account.keys())
    excluded: set = set()
    for i in range(0, len(acc_ids), 200):
        chunk = acc_ids[i:i + 200]
        ids_str = ",".join(f"'{a}'" for a in chunk)
        excl = _soql(f"""
            SELECT AccountId FROM Opportunity
            WHERE AccountId IN ({ids_str})
              AND (IsWon = TRUE OR IsClosed = FALSE)
        """)
        for r in excl:
            if aid := r.get("AccountId"):
                excluded.add(aid)

    churned = [v for k, v in by_account.items() if k not in excluded]
    churned.sort(
        key=lambda x: max((o["close_date"] or "" for o in x["closed_lost_opps"]), default=""),
        reverse=True,
    )

    return {
        "days": days,
        "logic": "Closed-lost opp(s) in window + no closed-won + no open opp",
        "total": len(churned),
        "accounts": churned,
    }


@mcp.tool()
def get_renewal_risk(days_until_end: int = 30) -> dict:
    """
    Find accounts at risk of churn at renewal.

    Uses FIELD_RENEWAL_PLAN_VALUE to filter accounts by subscription tier,
    then checks for contracts ending within `days_until_end` days with no
    open renewal opportunity.

    Requires the standard Salesforce Contract object with an EndDate field.
    If your org tracks renewals differently, use soql_query instead.
    """
    today = datetime.utcnow().strftime("%Y-%m-%d")
    cutoff = (datetime.utcnow() + timedelta(days=days_until_end)).strftime("%Y-%m-%d")

    plan_filter = ""
    if FIELD_SUBSCRIPTION_PLAN and FIELD_RENEWAL_PLAN_VALUE:
        plan_filter = f"AND Account.{FIELD_SUBSCRIPTION_PLAN} = '{FIELD_RENEWAL_PLAN_VALUE}'"

    plan_select = ""
    if FIELD_SUBSCRIPTION_PLAN:
        plan_select = f", Account.{FIELD_SUBSCRIPTION_PLAN}"

    try:
        contracts = _soql(f"""
            SELECT Id, AccountId, ContractNumber, EndDate, Status,
                   Account.Name, Account.Website{plan_select},
                   Account.LastActivityDate,
                   Account.Owner.Name, Account.Owner.Email
            FROM Contract
            WHERE EndDate >= {today}
              AND EndDate <= {cutoff}
              AND Status = 'Activated'
              {plan_filter}
            ORDER BY EndDate ASC
            LIMIT 200
        """)
    except RuntimeError as e:
        return {
            "error": "Contract query failed — your org may not use the standard Contract object.",
            "details": str(e),
            "suggestion": (
                "Use soql_query to find renewal dates. Common alternatives: "
                "Account.Renewal_Date__c, a custom Renewal Opportunity stage, "
                "or a Subscription object."
            ),
        }

    if not contracts:
        return {"days_until_end": days_until_end, "total": 0, "accounts": []}

    acc_ids = list({r.get("AccountId") for r in contracts if r.get("AccountId")})
    open_renewals_by_account: dict = {}
    for i in range(0, len(acc_ids), 200):
        chunk = acc_ids[i:i + 200]
        ids_str = ",".join(f"'{a}'" for a in chunk)
        opps = _soql(f"""
            SELECT Id, Name, AccountId, StageName, Amount, CloseDate
            FROM Opportunity
            WHERE AccountId IN ({ids_str})
              AND IsClosed = FALSE
              AND (Name LIKE '%enew%' OR Type LIKE '%enewal%')
        """)
        for o in _strip_attrs(opps):
            open_renewals_by_account.setdefault(o["AccountId"], []).append(o)

    at_risk = []
    for r in _strip_attrs(contracts):
        acc = r.get("Account") or {}
        acc_id = r.get("AccountId")
        renewal_opps = open_renewals_by_account.get(acc_id, [])
        entry = {
            "account_id": acc_id,
            "account": acc.get("Name"),
            "website": acc.get("Website"),
            "contract_id": r.get("Id"),
            "contract_number": r.get("ContractNumber"),
            "contract_end_date": r.get("EndDate"),
            "contract_status": r.get("Status"),
            "last_activity_date": acc.get("LastActivityDate"),
            "owner": (acc.get("Owner") or {}).get("Name"),
            "owner_email": (acc.get("Owner") or {}).get("Email"),
            "open_renewal_opps": renewal_opps,
            "risk_flag": "HIGH — no open renewal opp" if not renewal_opps else "Renewal in progress",
        }
        if FIELD_SUBSCRIPTION_PLAN:
            entry["subscription_plan"] = acc.get(FIELD_SUBSCRIPTION_PLAN)
        at_risk.append(entry)

    high_risk = [a for a in at_risk if not a["open_renewal_opps"]]
    return {
        "days_until_end": days_until_end,
        "total": len(at_risk),
        "high_risk_count": len(high_risk),
        "accounts": at_risk,
    }


@mcp.tool()
def soql_query(query: str) -> dict:
    """
    Run an arbitrary SOQL query.
    Use when the structured tools don't cover your specific need.
    """
    records = _soql(query)
    return {"total": len(records), "records": _strip_attrs(records)}


@mcp.tool()
def get_current_user() -> dict:
    """
    Return the Salesforce user for whoever this MCP is authenticated as
    (SF_TARGET_ORG). Used by persona skills to scope queries to the current user.

    Returns id, name, email, title, department, profile, role, and a
    detected_role heuristic: 'leadership' | 'ae' | 'csm' | 'unknown'.
    """
    if not TARGET_ORG:
        return {"error": "SF_TARGET_ORG not set; cannot determine current user."}

    user_safe = TARGET_ORG.replace("'", "\\'")
    records = _soql(f"""
        SELECT Id, Username, Name, FirstName, LastName, Email,
               Title, Department, Profile.Name, UserRole.Name, IsActive
        FROM User
        WHERE Username = '{user_safe}'
        LIMIT 1
    """)
    if not records:
        return {"error": f"No SF user with Username='{TARGET_ORG}'. Is sf CLI authenticated?"}

    u = _strip_attrs(records)[0]
    profile = (u.get("Profile") or {}).get("Name")
    user_role = (u.get("UserRole") or {}).get("Name")
    title = (u.get("Title") or "").lower()

    if any(kw in title for kw in ["chief", "ceo", "cro", "cco", "cfo", "cmo",
                                    "vp ", "vp,", "head of", "director"]):
        detected_role = "leadership"
    elif any(kw in title for kw in ["account executive", " ae", "ae,"]):
        detected_role = "ae"
    elif any(kw in title for kw in ["customer success", " csm", "csm,",
                                     "cs manager", "renewal manager"]):
        detected_role = "csm"
    else:
        detected_role = "unknown"

    return {
        "id": u.get("Id"),
        "username": u.get("Username"),
        "name": u.get("Name"),
        "first_name": u.get("FirstName"),
        "last_name": u.get("LastName"),
        "email": u.get("Email"),
        "title": u.get("Title"),
        "department": u.get("Department"),
        "profile": profile,
        "role": user_role,
        "is_active": u.get("IsActive"),
        "detected_role": detected_role,
    }


if __name__ == "__main__":
    mcp.run()
