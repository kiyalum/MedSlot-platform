from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils.dateparse import parse_date
from django.utils.translation import get_language

from apps.catalog.cache import get_cached_slots, get_slots_version
from apps.catalog.models import Procedure, TimeSlot


@login_required
def catalog_list_view(request):
    code_query = (request.GET.get("code") or "").strip()
    procedure_id = request.GET.get("procedure") or ""
    date_str = (request.GET.get("date") or "").strip()
    only_free = request.GET.get("only_free") == "1"

    procedures = Procedure.objects.filter(is_active=True).order_by("code")
    if code_query:
        procedures = procedures.filter(code__icontains=code_query)

    parsed_date = parse_date(date_str) if date_str else None
    lang = get_language() or "uk"

    def _load_slots():
        qs = TimeSlot.objects.select_related("procedure", "doctor").order_by("start_at")
        if procedure_id.isdigit():
            qs = qs.filter(procedure_id=int(procedure_id))
        if parsed_date:
            qs = qs.filter(start_at__date=parsed_date)
        if only_free:
            qs = qs.filter(is_booked=False)
        return list(qs[:100])

    cache_meta = {"hit": None, "ttl_seconds": 300, "version": None}
    if procedure_id.isdigit() and parsed_date:
        proc_id_int = int(procedure_id)
        cache_miss = {"value": False}

        def _tracked_loader():
            cache_miss["value"] = True
            return _load_slots()

        slots = get_cached_slots(
            procedure_id=proc_id_int,
            date_str=date_str,
            lang=lang,
            loader_fn=_tracked_loader,
        )
        cache_meta["hit"] = not cache_miss["value"]
        cache_meta["version"] = get_slots_version(proc_id_int, date_str)
    else:
        slots = _load_slots()

    can_manage_slots = (
        request.user.is_superuser
        or getattr(request.user, "role", None) in ("Doctor", "LabAdmin")
    )

    return render(
        request,
        "catalog/list.html",
        {
            "procedures": procedures,
            "slots": slots,
            "filters": {
                "code": code_query,
                "procedure": procedure_id,
                "date": date_str,
                "only_free": only_free,
            },
            "cache_meta": cache_meta,
            "can_manage_slots": can_manage_slots,
        },
    )
