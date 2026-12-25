"""IA EduCrea: institutional configuration and atomic accounting in AiUsage.

No personal credential access, provider conversation IDs, prompts or answers in this ledger.
Money is integer micro-USD; all ceilings use integer arithmetic, never binary floats.
"""
import asyncio
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import logging
import time
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import or_, select, text, func
from sqlalchemy.orm import Session

from ...config import get_settings
from ...models import AiUsage, AiBudgetAlert, BetaAdminAudit, IncludedAiLimits, User
from .pricing import Price, cost
from . import access
from .providers.base import ProviderError
from .providers.compatible import CompatibleProvider
from .providers.gemini import GeminiProvider

logger = logging.getLogger(__name__)
INSTITUTIONAL = ("gemini", "qwen", "deepseek", "azure")
AZURE_HOSTS = (".openai.azure.com", ".services.ai.azure.com")
AZURE_EFFORTS = ("", "none", "minimal", "low", "medium", "high")
PAUSED = "IA EduCrea no está disponible ahora. Puedes utilizar tu propia API."
EXHAUSTED = ("No tienes cuota mensual suficiente para esta generación de IA EduCrea. "
             "La cuota se renueva el 1 del próximo mes. Puedes seguir utilizando tu propia API.")
GLOBAL_LIMIT = ("IA EduCrea ha alcanzado su límite diario de la beta. "
                "Inténtalo mañana o utiliza tu propia API.")
FILTERED = ("El filtro de contenido ha rechazado este encargo. Reformúlalo y vuelve a intentarlo, "
            "o utiliza tu propia API.")
IMAGE_TASK = "image"
# Images have their own count-based limits (below): they never consume the text request limits or credits.
NOT_IMAGE = or_(AiUsage.task_type.is_(None), AiUsage.task_type != IMAGE_TASK)


def now_utc():
    return datetime.now(timezone.utc)


def period(now):
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return start.strftime("%Y-%m"), start, end


def quota_window(now):
    s = get_settings()
    if s.free_ai_weekly_credits is None:
        _, start, end = period(now)
        return "monthly", start, end, s.free_ai_monthly_credits
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=now.weekday())
    return "weekly", start, start + timedelta(days=7), s.free_ai_weekly_credits


def micro_usd(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > 1000000:
            raise ValueError()
        return int((amount * 1000000).to_integral_value(rounding=ROUND_CEILING))
    except (ValueError, InvalidOperation):
        raise HTTPException(503, PAUSED) from None


def credits(amount, conversion, minimum=0):
    return max(minimum, (amount * conversion + 999999) // 1000000)


@dataclass(frozen=True)
class Route:
    provider: str
    model: str
    endpoint: str
    price: Price
    key: str = field(repr=False)
    free: bool = False
    reasoning_effort: str | None = None  # None: the configured one
    max_output_tokens: int | None = None  # set per request by run(), from what the reservation could afford
    schema: dict | None = field(default=None, compare=False)  # Gemini only: answer shape, when it is not a proposal
    thinking: str = ""  # Gemini only: reasoning level; empty: the default of the model


# With much reasoning a few answers never arrive: the model thinks until the time or the output room runs out. Those are
# asked again once with little reasoning, early enough for the teacher not to be left waiting.
SLOW_EFFORTS = ("medium", "high")
FIRST_ATTEMPT_SECONDS = 150

# A generation never gets less room than this because of the remaining quota: it is refused instead.
MIN_OUTPUT_TOKENS = 4096


def affordable_output(maximum_input, price, spare_credits, spare_microusd):
    """Output room for one request: the configured limit, or less when the remaining quota or budget is short.

    Reserving the whole limit would block a teacher whose remaining quota covers the real cost many times over."""
    s = get_settings()
    most, least = s.free_ai_max_output_tokens, min(MIN_OUTPUT_TOKENS, s.free_ai_max_output_tokens)

    amount = cost(maximum_input, most, price)
    if amount and amount > spare_microusd:
        return least  # the budget is shared: do not let one request reserve all that is left

    def fits(output):
        return credits(cost(maximum_input, output, price), s.free_ai_credits_per_usd,
                       s.free_ai_min_credits_per_request) <= spare_credits
    if fits(most):
        return most
    low, high = least, most  # the caller's checks refuse the request when not even the minimum fits
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return low


def route(provider):
    if provider not in INSTITUTIONAL:
        raise HTTPException(503, PAUSED)
    s = get_settings()
    if not s.free_ai_enabled or not getattr(s, f"{provider}_enabled"):
        raise HTTPException(503, PAUSED)
    key = getattr(s, f"{provider}_api_key")
    model = getattr(s, f"{provider}_model")
    from .providers.registry import MODEL_ID
    if (not key or not key.get_secret_value().strip() or not model
            or not MODEL_ID.fullmatch(model)):
        raise HTTPException(503, PAUSED)
    price = Price(micro_usd(getattr(s, f"{provider}_input_cost_per_million")),
                  micro_usd(getattr(s, f"{provider}_output_cost_per_million")))
    if provider == "gemini":
        # Institutional Gemini is the free tier: spend is bounded by request limits, so paid rates are refused.
        if price.input_rate or price.output_rate:
            raise HTTPException(503, PAUSED)
        return Route(provider, model, "", price, key.get_secret_value(), free=True)
    base = getattr(s, f"{provider}_base_url").rstrip('/')
    try:
        url = urlsplit(base)
        _ = url.port
    except ValueError:
        raise HTTPException(503, PAUSED) from None
    if (not price.input_rate or not price.output_rate or url.scheme != "https"
            or not url.hostname or url.username or url.password or url.query or url.fragment):
        raise HTTPException(503, PAUSED)
    if provider == "azure" and (
            not url.hostname.endswith(AZURE_HOSTS) or url.path != "/openai/v1"
            or s.azure_reasoning_effort not in AZURE_EFFORTS or not azure_period_open(s, now_utc())
            or not micro_usd(s.azure_total_budget_usd)):
        raise HTTPException(503, PAUSED)
    return Route(provider, model, base + "/chat/completions", price, key.get_secret_value())


def azure_period_open(s, now):
    return bool(s.azure_budget_start and s.azure_budget_end
                and s.azure_budget_start <= now.date() < s.azure_budget_end)


def azure_spent(db):
    """Micro-USD spent or reserved on Azure since the budget started, whatever the calendar month."""
    start = get_settings().azure_budget_start
    if start is None:
        return 0
    begin = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
    return total_cost(db, begin, provider="azure")


def adapter(plan):
    if plan.provider == "gemini":
        s = get_settings()
        return GeminiProvider(schema=plan.schema, thinking=plan.thinking, timeout=s.free_ai_request_timeout_seconds,
                              max_output_tokens=plan.max_output_tokens or s.free_ai_max_output_tokens)
    if plan.provider == "azure":
        effort = get_settings().azure_reasoning_effort if plan.reasoning_effort is None else plan.reasoning_effort
        extra = {"reasoning_effort": effort} if effort else {}
    elif plan.provider == "qwen":
        extra = {"enable_thinking": False}
    else:
        extra = {"thinking": {"type": "disabled"}}
    return CompatibleProvider(plan.provider, endpoint=plan.endpoint,
                              max_output_tokens=plan.max_output_tokens or get_settings().free_ai_max_output_tokens, extra_payload=extra)


def resolve(selected):
    """Pick the institutional provider: preferred first, then the task role. No silent cross-role fallback."""
    preferred = get_settings().free_ai_primary_provider.strip().lower()
    order = [preferred, selected]
    if preferred == "azure" and get_settings().free_ai_azure_fallback_to_gemini:
        order.insert(1, "gemini")
    for name in dict.fromkeys(order):
        if name in INSTITUTIONAL:
            try:
                return route(name)
            except HTTPException:
                continue
    raise HTTPException(503, PAUSED)


def notice():
    """Public transparency notice: only while Azure is the configured primary service. No model, budget or usage."""
    s = get_settings()
    if s.free_ai_primary_provider.strip().lower() != "azure":
        return None
    try:
        route("azure")
    except HTTPException:
        return None
    fallback = s.free_ai_azure_fallback_to_gemini
    if fallback:
        try:
            route("gemini")
        except HTTPException:
            fallback = False
    return {"provider": "azure", "gemini_fallback": fallback,
            "credit": {lang: getattr(s, f"included_ai_credit_{lang}").strip() for lang in ("es", "va", "en")}}


def lock(db):
    # Release any authentication/context read transaction before acquiring the shared write lock.
    db.rollback()
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(1743004)"))
    elif db.bind.dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    else:
        raise HTTPException(503, PAUSED)


def ledger_cost(entry):
    return entry.actual_cost_microusd if entry.actual_cost_microusd is not None else entry.reserved_cost_microusd


def ledger_credits(entry):
    return entry.actual_credits if entry.actual_credits is not None else entry.reserved_credits


def expire(db, now):
    cutoff = now - timedelta(seconds=get_settings().free_ai_reservation_ttl_seconds)
    for item in db.scalars(select(AiUsage).where(AiUsage.mode == "included", AiUsage.status == "reserved",
                                               AiUsage.created_at < cutoff)):
        # A dead worker must not permanently block the user. Unknown institutional spend stays reserved.
        item.status = "expired"
        item.actual_credits = 0
        item.actual_cost_microusd = item.reserved_cost_microusd
        item.finished_at = now
    db.flush()


def _ledger_sum(db, actual, reserved, *conditions):
    # Added up by the database: this runs under the shared lock, so it must not load the whole month.
    db.flush()
    return int(db.scalar(select(func.coalesce(func.sum(func.coalesce(actual, reserved)), 0)).where(
        AiUsage.mode == "included", *conditions)))


def total_cost(db, start, provider=None):
    conditions = [AiUsage.created_at >= start] + ([AiUsage.provider == provider] if provider else [])
    return _ledger_sum(db, AiUsage.actual_cost_microusd, AiUsage.reserved_cost_microusd, *conditions)


def quota_used(db, user_id, start, end):
    # Include usage recorded before enabling weekly quotas; preserve monthly history.
    return _ledger_sum(db, AiUsage.actual_credits, AiUsage.reserved_credits, AiUsage.user_id == user_id,
                       AiUsage.created_at >= start, AiUsage.created_at < end)


def global_calls(db, now):
    return db.scalar(select(func.count()).select_from(AiUsage).where(
        AiUsage.mode == "included", AiUsage.created_at >= now - timedelta(days=1), NOT_IMAGE))


def alert(db, now):
    key, start, _ = period(now)
    threshold_alerts(db, key, total_cost(db, start),
                     micro_usd(get_settings().free_ai_global_monthly_budget_usd))
    s = get_settings()
    if azure_period_open(s, now):
        # Seven characters, like monthly keys: "AZ27-01" is the Azure budget that started in January 2027.
        threshold_alerts(db, s.azure_budget_start.strftime("AZ%y-%m"), azure_spent(db),
                         micro_usd(s.azure_total_budget_usd))


def threshold_alerts(db, key, spent, limit):
    for threshold in (50, 75, 90, 100):
        if limit and spent * 100 >= limit * threshold and not db.get(AiBudgetAlert, (key, threshold)):
            db.add(AiBudgetAlert(period_key=key, threshold=threshold))
            logger.warning("included_ai_budget_threshold period=%s threshold=%s", key, threshold)


def input_ceiling(prompt):
    """Conservative upper bound: at most one input token per UTF-8 byte, plus framing."""
    return len(prompt.encode()) + 1024


def reserve(db, user_id, plan, prompt, task_type="unknown", request_id=None):
    s = get_settings()
    maximum_input = input_ceiling(prompt)
    if maximum_input > s.free_ai_max_input_tokens:
        raise HTTPException(413, "El contenido supera el límite por petición de IA EduCrea.")
    now = now_utc()
    key, start, _ = period(now)
    lock(db)
    try:
        # Recheck the switches and configuration under the lock, before spending.
        access.require_access(db, user_id)
        route(plan.provider)
        if db.get(User, user_id) is None:
            raise HTTPException(401, "Sesión no válida")
        expire(db, now)
        quota_period, quota_start, quota_end, quota_limit = quota_window(now)
        spare_credits = quota_limit - quota_used(db, user_id, quota_start, quota_end)
        spare = [micro_usd(limit) - total_cost(db, begin) for begin, limit in (
            (now.replace(hour=0, minute=0, second=0, microsecond=0), s.free_ai_global_daily_budget_usd),
            (start, s.free_ai_global_monthly_budget_usd))]
        if plan.provider == "azure":
            spare.append(micro_usd(s.azure_total_budget_usd) - azure_spent(db))
        maximum_output = affordable_output(maximum_input, plan.price, spare_credits, min(spare))
        maximum_cost = cost(maximum_input, maximum_output, plan.price)
        maximum_credits = credits(maximum_cost, s.free_ai_credits_per_usd, s.free_ai_min_credits_per_request)
        if maximum_credits > spare_credits:
            message = ("No tienes cuota semanal suficiente para esta generación de IA EduCrea. "
                       "La cuota se renueva el lunes. Puedes seguir utilizando tu propia API.")
            raise HTTPException(429, message if quota_period == "weekly" else EXHAUSTED)
        active = db.scalar(select(func.count()).select_from(AiUsage).where(
            AiUsage.mode == "included", AiUsage.user_id == user_id, AiUsage.status == "reserved"))
        if active >= s.free_ai_max_concurrent_requests:
            raise HTTPException(429, "Ya tienes una generación de IA EduCrea en curso.")
        request_id = request_id or uuid4()
        # Per-user limits count logical requests: retries and the sections of one document share request_id.
        # They use timestamps, including requests across a month boundary.
        recent = list(db.scalars(select(AiUsage).where(AiUsage.mode == "included", AiUsage.user_id == user_id,
                                                      AiUsage.created_at >= now - timedelta(days=1), NOT_IMAGE)))
        started = any(i.request_id == request_id for i in recent)  # a document already admitted may finish
        for seconds, maximum in ((60, s.free_ai_minute_request_limit), (3600, s.free_ai_hourly_request_limit),
                                 (86400, s.free_ai_daily_request_limit)):
            cutoff = (now - timedelta(seconds=seconds)).replace(tzinfo=None)
            ids = {i.request_id for i in recent if i.created_at.replace(tzinfo=None) >= cutoff}
            if not started and len(ids) >= maximum:
                raise HTTPException(429, "Has alcanzado el límite temporal de IA EduCrea. Inténtalo más tarde.")
        if s.free_ai_global_daily_request_limit:
            # A shared free-tier key has one installation-wide daily ceiling: count provider calls, because the
            # provider bills every section and retry against its own daily quota.
            if global_calls(db, now) >= s.free_ai_global_daily_request_limit:
                raise HTTPException(429, GLOBAL_LIMIT)
        if maximum_cost:
            # Zero-cost free-tier routes are bounded by request limits above, not by USD budgets.
            for begin, limit in ((now.replace(hour=0, minute=0, second=0, microsecond=0),
                                   micro_usd(s.free_ai_global_daily_budget_usd)),
                                  (start, micro_usd(s.free_ai_global_monthly_budget_usd))):
                if not limit or total_cost(db, begin) + maximum_cost > limit:
                    raise HTTPException(503, PAUSED)
            if plan.provider == "azure" and azure_spent(db) + maximum_cost > micro_usd(s.azure_total_budget_usd):
                raise HTTPException(503, PAUSED)
        entry = AiUsage(user_id=user_id, provider=plan.provider, model=plan.model, mode="included",
            request_id=request_id, period_key=key, reserved_credits=maximum_credits,
            credits_per_usd=s.free_ai_credits_per_usd, minimum_credits=s.free_ai_min_credits_per_request,
            task_type=task_type, reserved_tokens=maximum_input + maximum_output,
            reserved_cost_microusd=maximum_cost, input_rate_microusd=plan.price.input_rate,
            output_rate_microusd=plan.price.output_rate, status="reserved", created_at=now)
        db.add(entry)
        db.flush()
        identifier = entry.id
        alert(db, now)
        db.commit()
        return identifier
    except BaseException:
        db.rollback()
        raise


def reconcile(db, identifier, usage=None, *, useful=False, unknown=False, latency_ms=0):
    lock(db)
    try:
        item = db.get(AiUsage, identifier, populate_existing=True)
        if item is None or item.status != "reserved":
            db.rollback()
            return
        known = usage is not None and "input_tokens" in usage and "output_tokens" in usage
        if known:
            item.input_tokens = max(0, int(usage["input_tokens"]))
            item.output_tokens = max(0, int(usage["output_tokens"]))
            item.actual_tokens = item.input_tokens + item.output_tokens
            item.actual_cost_microusd = cost(item.input_tokens, item.output_tokens,
                                            Price(item.input_rate_microusd, item.output_rate_microusd))
        else:
            item.actual_cost_microusd = item.reserved_cost_microusd if unknown or useful else 0
        requested = credits(item.actual_cost_microusd, item.credits_per_usd, item.minimum_credits) if useful else 0
        # Provider overruns are borne by EduCrea; record their entire cost, never overdraft user credits.
        item.actual_credits = min(requested, item.reserved_credits)
        if requested > item.reserved_credits or item.actual_cost_microusd > item.reserved_cost_microusd:
            logger.warning("included_ai_reservation_overrun request_id=%s", item.request_id)
        item.status = "completed" if useful else "failed"
        item.finished_at = now_utc()
        item.latency_ms = latency_ms
        alert(db, now_utc())
        db.commit()
        logger.info("included_ai_usage request_id=%s provider=%s model=%s status=%s credits=%s cost_microusd=%s latency_ms=%s",
                    item.request_id, item.provider, item.model, item.status, item.actual_credits,
                    item.actual_cost_microusd, latency_ms)
    except BaseException:
        db.rollback()
        raise


def summary(db, user_id):
    s = get_settings()
    key, start, end = period(now_utc())
    # Expire under the same lock as reservations; no provider data in the public response.
    lock(db)
    expire(db, now_utc())
    rows = list(db.scalars(select(AiUsage).where(AiUsage.mode == "included", AiUsage.user_id == user_id,
                                               AiUsage.period_key == key)))
    monthly_used = sum(map(ledger_credits, rows))
    quota_period, quota_start, quota_end, quota_limit = quota_window(now_utc())
    used = quota_used(db, user_id, quota_start, quota_end)
    access_status = access.status(db, user_id)
    authorized = access_status == "invited"
    available = s.free_ai_enabled and authorized
    try:
        routes = []
        for name in INSTITUTIONAL:
            try:
                routes.append(route(name))
            except HTTPException:
                pass
        if any(item.provider == "azure" for item in routes):
            if azure_spent(db) >= micro_usd(s.azure_total_budget_usd):
                routes = [item for item in routes if item.provider != "azure"]
            if s.free_ai_primary_provider.strip().lower() == "azure":
                # Azure serves every task; Gemini only counts when it is its declared fallback.
                reachable = {"azure", "gemini"} if s.free_ai_azure_fallback_to_gemini else {"azure"}
                routes = [item for item in routes if item.provider in reachable]
        available = available and bool(routes)
        if available and s.free_ai_global_daily_request_limit:
            available = global_calls(db, now_utc()) < s.free_ai_global_daily_request_limit
        if available and not any(item.free for item in routes):
            # USD budgets only apply when no zero-cost route can serve the request.
            for begin, limit in ((start, micro_usd(s.free_ai_global_monthly_budget_usd)),
                                (now_utc().replace(hour=0, minute=0, second=0, microsecond=0),
                                 micro_usd(s.free_ai_global_daily_budget_usd))):
                available = available and bool(limit) and total_cost(db, begin) < limit
    except HTTPException:
        available = False
    db.commit()
    return {"enabled": s.free_ai_enabled, "available": available, "authorized": authorized,
            "access_status": access_status, "period_key": key,
            "monthly_credits_limit": s.free_ai_monthly_credits, "monthly_credits_used": monthly_used,
            "quota_period": quota_period, "credits_limit": quota_limit, "credits_used": used,
            "remaining_credits": max(0, quota_limit - used), "renews_at": quota_end.isoformat()}


def history(db, user_id):
    rows = list(db.scalars(select(AiUsage).where(AiUsage.mode == "included", AiUsage.user_id == user_id)))
    periods = sorted({r.period_key for r in rows}, reverse=True)
    return [{"period_key": key, "credits_used": sum(ledger_credits(r) for r in rows if r.period_key == key)}
            for key in periods]


def metrics(db, period_key=None):
    key = period_key or period(now_utc())[0]
    rows = list(db.scalars(select(AiUsage).where(AiUsage.mode == "included", AiUsage.period_key == key)))
    users = {row.user_id for row in rows}
    used = sum(map(ledger_credits, rows))
    _, quota_start, quota_end, quota_limit = quota_window(now_utc())
    return {"period_key": key, "active_users": len(users), "credits_used": used,
            "average_credits_per_user": used / len(users) if users else 0,
            "estimated_cost_microusd": sum(map(ledger_cost, rows)),
            "monthly_budget_microusd": micro_usd(get_settings().free_ai_global_monthly_budget_usd),
            "monthly_budget_used_percent": (100 * sum(map(ledger_cost, rows)) /
                micro_usd(get_settings().free_ai_global_monthly_budget_usd)
                if micro_usd(get_settings().free_ai_global_monthly_budget_usd) else 0),
            "exhausted_users": sum(quota_used(db, user, quota_start, quota_end) >= quota_limit for user in users),
            "providers": {name: {"requests": len([r for r in rows if r.provider == name]),
                "cost_microusd": sum(ledger_cost(r) for r in rows if r.provider == name)}
                for name in INSTITUTIONAL},
            "azure_total_budget_microusd": micro_usd(get_settings().azure_total_budget_usd),
            "azure_total_spent_microusd": azure_spent(db),
            "errors": sum(r.status in {"failed", "expired"} for r in rows),
            "average_latency_ms": sum(r.latency_ms or 0 for r in rows) / len(rows) if rows else 0}


async def run(db, user_id, selected, prompt, finish, *, task_type="unknown", streaming=True, request_id=None,
              schema=None, thinking=""):
    """Use the existing adapters and proposal validator. Only useful results charge user credits.

    At most one optional technical fallback (DeepSeek -> Qwen or Azure -> Gemini), never after streamed text and never on
    authentication/configuration/validation errors. Each attempt records cost; one logical rate-limit request.
    schema and thinking only reach Gemini: the JSON shape when the answer is not a proposal, and how much it reasons.
    Pass the same request_id to several runs that belong to one document so they count once for the user.
    """
    access.require_access(db, user_id)
    request_id = request_id or uuid4()
    chosen = resolve(selected)
    names = [chosen.provider]
    retry_effort = "low" if chosen.provider == "azure" and get_settings().azure_reasoning_effort in SLOW_EFFORTS else None
    if retry_effort:
        names.append("azure")
    if chosen.provider == "deepseek" and get_settings().free_ai_deepseek_fallback_to_qwen:
        try:
            route("qwen")
            names.append("qwen")
        except HTTPException:
            pass
    if chosen.provider == "azure" and get_settings().free_ai_azure_fallback_to_gemini:
        try:
            route("gemini")
            names.append("gemini")
        except HTTPException:
            pass
    exhausted = False  # the previous attempt ran out of time or output room
    for index, name in enumerate(names):
        again = retry_effort is not None and index == 1
        if again and not exhausted:
            continue
        try:
            plan = route(name)
            if again:
                plan = replace(plan, reasoning_effort=retry_effort)
            reservation = reserve(db, user_id, plan, prompt, task_type, request_id)
            reserved_tokens = db.scalar(select(AiUsage.reserved_tokens).where(AiUsage.id == reservation))
            db.rollback()  # do not keep a read transaction open while the provider answers
            plan = replace(plan, max_output_tokens=reserved_tokens - input_ceiling(prompt), schema=schema, thinking=thinking)
        except HTTPException as exc:
            # Out of Azure budget: nothing was sent, so the declared fallback may serve the request.
            if name == "azure" and exc.status_code == 503 and index + 1 < len(names) and names[-1] != "azure":
                continue
            raise
        usage = None
        parts = []
        started = time.monotonic()
        settled = False
        started_provider = False
        try:
            yield "status", {"stage": "generating", "provider": "educrea", "retry": index > 0}
            seconds = get_settings().free_ai_request_timeout_seconds
            async with asyncio.timeout(min(seconds, FIRST_ATTEMPT_SECONDS) if retry_effort and index == 0 else seconds):
                provider = adapter(plan)
                started_provider = True
                if streaming:
                    response_bytes = 0
                    async for chunk in provider.stream(plan.key, plan.model, prompt):
                        if chunk.usage:
                            usage = chunk.usage
                        if chunk.text:
                            parts.append(chunk.text)
                            response_bytes += len(chunk.text.encode())
                            if response_bytes > 512 * 1024:
                                raise HTTPException(502, "La respuesta de IA EduCrea es demasiado grande.")
                            yield "token", {"text": chunk.text}
                else:
                    result = await provider.generate(plan.key, plan.model, prompt)
                    parts = [result.text]
                    usage = result.usage or None
                value = finish("".join(parts), usage or {})
            reconcile(db, reservation, usage, useful=True,
                      latency_ms=int((time.monotonic() - started) * 1000))
            settled = True
            yield "result", value
            return
        except (ProviderError, HTTPException, TimeoutError) as exc:
            reported = getattr(exc, "usage", None) or usage
            reconcile(db, reservation, reported, unknown=isinstance(exc, TimeoutError) or bool(parts)
                      or getattr(exc, "consumed_unknown", False),
                      latency_ms=int((time.monotonic() - started) * 1000))
            settled = True
            transient = isinstance(exc, TimeoutError) or (isinstance(exc, ProviderError) and exc.status_code in (429, 503, 504))
            exhausted = (isinstance(exc, TimeoutError) or getattr(exc, "truncated", False)
                         or getattr(exc, "status_code", None) == 504)
            if retry_effort and index == 0 and exhausted and not parts:
                continue
            if transient and not parts and index + 1 < len(names) and names[-1] != name:
                continue
            if isinstance(exc, HTTPException):
                raise
            if getattr(exc, "filtered", False):
                raise HTTPException(422, FILTERED) from None
            raise HTTPException(503 if transient else 502, "IA EduCrea no ha podido completar la generación. Inténtalo más tarde.") from None
        finally:
            if not settled:
                # Cancellation and unexpected failures release user credits, preserve unknown institutional spend.
                reconcile(db, reservation, usage, unknown=started_provider,
                          latency_ms=int((time.monotonic() - started) * 1000))


if __name__ == "__main__":
    import json
    from ...db import SessionLocal
    with SessionLocal() as session:
        print(json.dumps(metrics(session)))


# --- Images with IA EduCrea -------------------------------------------------------------------------------------
# Invited accounts generate images with the institutional Gemini key. Each image has a fixed catalog price borne by
# EduCrea and recorded in AiUsage (mode «included», task_type «image»); spend is bounded by a weekly count per account
# and a daily count for the whole installation. A useful image also takes `included_image_credits` from the account's
# credits: it uses the quota up much faster than text, and the interface says so before generating.

def week_window(now):
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=now.weekday())
    return start, start + timedelta(days=7)


def _image_rows(db, since, user_id=None):
    query = select(AiUsage).where(AiUsage.mode == "included", AiUsage.task_type == IMAGE_TASK,
                                  AiUsage.created_at >= since)
    if user_id is not None:
        query = query.where(AiUsage.user_id == user_id)
    # A rejected request costs nothing and gives the slot back; one Google may have billed keeps counting.
    return [row for row in db.scalars(query) if row.status != "failed" or (row.actual_cost_microusd or 0) > 0]


def image_model():
    """The image model institutional images use, or None when the feature is off or misconfigured."""
    s = get_settings()
    from .images import catalog
    from .providers.registry import MODEL_ID
    model = s.included_image_model.strip()
    key = s.gemini_api_key.get_secret_value().strip() if s.gemini_api_key else ""
    if not s.included_images_enabled or not s.gemini_enabled or not key or not MODEL_ID.fullmatch(model):
        return None
    return model if model in catalog().get("gemini", {}) else None


def image_key():
    s = get_settings()
    if image_model() is None:
        raise HTTPException(503, PAUSED)
    return s.gemini_api_key.get_secret_value().strip()


def image_limits_info(db):
    """Effective image quotas: the administrator override when set, otherwise the environment value."""
    s = get_settings()
    row = db.get(IncludedAiLimits, 1)
    weekly_custom = row.images_weekly_limit if row else None
    daily_custom = row.images_global_daily_limit if row else None
    return {"weekly_limit": weekly_custom if weekly_custom is not None else s.included_images_weekly_limit,
            "global_daily_limit": (daily_custom if daily_custom is not None
                                   else s.included_images_global_daily_limit),
            "weekly_custom": weekly_custom, "global_daily_custom": daily_custom,
            "enabled": image_model() is not None}


def image_limits(db):
    info = image_limits_info(db)
    return info["weekly_limit"], info["global_daily_limit"]


def set_image_limits(db, weekly, daily, actor_id=None):
    """Persist the administrator's quotas. Audit only the action, never the author's identity in the value."""
    lock(db)
    try:
        row = db.get(IncludedAiLimits, 1)
        if row is None:
            row = IncludedAiLimits(id=1, updated_at=now_utc())
            db.add(row)
        row.images_weekly_limit = weekly
        row.images_global_daily_limit = daily
        row.updated_at = now_utc()
        db.add(BetaAdminAudit(actor_id=actor_id, action="image_limits_updated"))
        db.commit()
        return image_limits_info(db)
    except BaseException:
        db.rollback()
        raise


def image_status(db, user_id):
    """Remaining institutional images for this account, or None when it cannot use them."""
    model = image_model()
    if model is None or access.status(db, user_id) != "invited":
        return None
    weekly_limit, global_daily_limit = image_limits(db)
    start, end = week_window(now_utc())
    used = len(_image_rows(db, start, user_id))
    remaining = max(0, weekly_limit - used)
    today = now_utc().replace(hour=0, minute=0, second=0, microsecond=0)
    available = (min(remaining, max(0, global_daily_limit - len(_image_rows(db, today))))
                 if global_daily_limit else remaining)
    per_image = get_settings().included_image_credits
    if per_image:
        available = min(available, max(0, _credits_left(db, user_id)) // per_image)
    return {"credits_per_image": per_image, "model": model, "weekly_limit": weekly_limit, "used": used,
            "remaining": remaining, "available_remaining": available, "renews_at": end.isoformat()}


def _credits_left(db, user_id):
    _, start, end, limit = quota_window(now_utc())
    return limit - quota_used(db, user_id, start, end)


def reserve_image(db, user_id, model, maximum_cost):
    s = get_settings()
    now = now_utc()
    key, _, _ = period(now)
    lock(db)
    try:
        access.require_access(db, user_id)
        if image_model() != model:
            raise HTTPException(503, PAUSED)
        expire(db, now)
        active = db.scalar(select(func.count()).select_from(AiUsage).where(
            AiUsage.mode == "included", AiUsage.user_id == user_id, AiUsage.status == "reserved"))
        if active >= s.free_ai_max_concurrent_requests:
            raise HTTPException(429, "Ya tienes una generación de IA EduCrea en curso.")
        start, _ = week_window(now)
        weekly_limit, global_daily_limit = image_limits(db)
        if len(_image_rows(db, start, user_id)) >= weekly_limit:
            raise HTTPException(429, "Has usado todas las imágenes de IA EduCrea de esta semana. "
                                     "Se renuevan el lunes. Puedes usar tu propia clave de Gemini.")
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if global_daily_limit and \
                len(_image_rows(db, today)) >= global_daily_limit:
            raise HTTPException(429, "IA EduCrea ha alcanzado hoy su límite de imágenes de la beta. "
                                     "Inténtalo mañana o usa tu propia clave de Gemini.")
        if s.included_image_credits > _credits_left(db, user_id):
            raise HTTPException(429, "No te quedan créditos de IA EduCrea suficientes para generar una imagen. "
                                     "Usa un pictograma o una imagen de los bancos libres, que no gastan créditos.")
        entry = AiUsage(user_id=user_id, provider="gemini", model=model, mode="included", request_id=uuid4(),
                        period_key=key, reserved_credits=s.included_image_credits,
                        credits_per_usd=s.free_ai_credits_per_usd, minimum_credits=s.included_image_credits, task_type=IMAGE_TASK, reserved_tokens=0,
                        reserved_cost_microusd=maximum_cost, status="reserved", created_at=now)
        db.add(entry)
        db.flush()
        identifier = entry.id
        alert(db, now)
        db.commit()
        return identifier
    except BaseException:
        db.rollback()
        raise


def reconcile_image(db, identifier, cost_microusd, *, useful):
    lock(db)
    try:
        item = db.get(AiUsage, identifier, populate_existing=True)
        if item is None or item.status != "reserved":
            db.rollback()
            return
        item.actual_cost_microusd = cost_microusd
        item.actual_credits = item.reserved_credits if useful else 0
        item.actual_tokens = 0
        item.status = "completed" if useful else "failed"
        item.finished_at = now_utc()
        alert(db, now_utc())
        db.commit()
        logger.info("included_ai_image request_id=%s model=%s status=%s cost_microusd=%s",
                    item.request_id, item.model, item.status, cost_microusd)
    except BaseException:
        db.rollback()
        raise
