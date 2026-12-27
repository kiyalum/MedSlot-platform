from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from apps.bookings.models import AuditLog, Booking, LabResult, Order
from apps.catalog.models import TimeSlot


def _correlation_id(request):
    return (
        request.headers.get("X-Correlation-ID")
        or request.headers.get("X-Request-ID")
        or getattr(request, "request_id", "")
        or ""
    )


def _bookings_queryset_for_user(user):
    qs = Booking.objects.select_related("patient", "doctor", "procedure", "slot", "order").order_by("-created_at")
    role = getattr(user, "role", None)
    if user.is_superuser or role == "LabAdmin":
        return qs
    if role == "Doctor":
        return qs.filter(doctor=user)
    return qs.filter(patient=user)


@login_required
def booking_list_view(request):
    status_filter = (request.GET.get("status") or "").strip()
    bookings = _bookings_queryset_for_user(request.user)
    if status_filter:
        bookings = bookings.filter(status=status_filter)

    return render(
        request,
        "bookings/list.html",
        {
            "bookings": bookings,
            "status_filter": status_filter,
            "statuses": Booking.Status.choices,
        },
    )


@login_required
def booking_create_view(request, slot_id=None):
    role = getattr(request.user, "role", None)
    if role not in ("Patient", "LabAdmin") and not request.user.is_superuser:
        return HttpResponseForbidden(_("Створювати бронювання можуть лише пацієнти або адміністратори."))

    free_slots = TimeSlot.objects.select_related("procedure", "doctor").filter(is_booked=False).order_by("start_at")
    selected_slot = get_object_or_404(TimeSlot, pk=slot_id) if slot_id else None

    if request.method == "POST":
        chosen_id = request.POST.get("slot_id")
        slot = get_object_or_404(TimeSlot.objects.select_related("procedure", "doctor"), pk=chosen_id)

        with transaction.atomic():
            locked_slot = TimeSlot.objects.select_for_update().get(pk=slot.pk)
            if locked_slot.is_booked:
                messages.error(request, _("Цей слот уже зайнято."))
                return redirect("bookings:list")

            booking = Booking.objects.create(
                patient=request.user,
                doctor=locked_slot.doctor,
                procedure=locked_slot.procedure,
                slot=locked_slot,
                status=Booking.Status.CONFIRMED,
            )
            locked_slot.is_booked = True
            locked_slot.save(update_fields=["is_booked"])

            AuditLog.objects.create(
                actor=request.user,
                action="BOOKING_CREATED",
                object_type="Booking",
                object_id=str(booking.pk),
                correlation_id=_correlation_id(request),
            )

        messages.success(request, _("Бронювання #%s створено.") % booking.pk)
        return redirect("bookings:list")

    return render(
        request,
        "bookings/form.html",
        {"slots": free_slots, "selected_slot": selected_slot},
    )


@login_required
def booking_cancel_view(request, pk):
    if request.method != "POST":
        return HttpResponseForbidden(_("Дозволено лише POST-запит."))

    booking = get_object_or_404(Booking.objects.select_related("slot"), pk=pk)
    role = getattr(request.user, "role", None)
    is_owner = booking.patient_id == request.user.id or booking.doctor_id == request.user.id
    if not (request.user.is_superuser or role == "LabAdmin" or is_owner):
        return HttpResponseForbidden(_("Недостатньо прав для скасування цього бронювання."))

    with transaction.atomic():
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status"])
        slot = booking.slot
        slot.is_booked = False
        slot.save(update_fields=["is_booked"])

        AuditLog.objects.create(
            actor=request.user,
            action="BOOKING_CANCELLED",
            object_type="Booking",
            object_id=str(booking.pk),
            correlation_id=_correlation_id(request),
        )

    messages.warning(request, _("Бронювання #%s скасовано.") % booking.pk)
    return redirect("bookings:list")


@login_required
def order_detail_view(request, pk):
    order = get_object_or_404(
        Order.objects.select_related("booking__patient", "booking__doctor", "booking__procedure"),
        pk=pk,
    )
    role = getattr(request.user, "role", None)
    can_view = (
        request.user.is_superuser
        or role == "LabAdmin"
        or order.booking.patient_id == request.user.id
        or order.booking.doctor_id == request.user.id
    )
    if not can_view:
        return HttpResponseForbidden(_("Недостатньо прав для перегляду замовлення."))

    lab_result = LabResult.objects.filter(order=order).first()
    audit_logs = AuditLog.objects.filter(
        object_type__in=["Order", "Booking", "LabResult"],
        object_id__in=[str(order.pk), str(order.booking_id)] + ([str(lab_result.pk)] if lab_result else []),
    )[:20]

    return render(
        request,
        "bookings/lab_order_detail.html",
        {
            "order": order,
            "lab_result": lab_result,
            "audit_logs": audit_logs,
        },
    )
