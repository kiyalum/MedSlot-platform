import uuid

from django.db import transaction
from rest_framework import serializers

from apps.bookings.models import Booking, LabResult, Order
from apps.catalog.models import TimeSlot


class OrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ("id", "external_id", "status", "created_at")
        read_only_fields = ("id", "external_id", "status", "created_at")


class BookingSerializer(serializers.ModelSerializer):
    order = OrderSerializer(read_only=True)

    class Meta:
        model = Booking
        fields = (
            "id",
            "patient",
            "doctor",
            "procedure",
            "slot",
            "status",
            "created_at",
            "order",
        )
        read_only_fields = ("id", "patient", "created_at", "order")

    def validate(self, attrs):
        request = self.context["request"]
        user = request.user
        slot: TimeSlot | None = attrs.get("slot") or getattr(
            self.instance, "slot", None
        )
        procedure = attrs.get("procedure") or getattr(self.instance, "procedure", None)
        doctor = attrs.get("doctor") or getattr(self.instance, "doctor", None)

        # Створення бронювання
        if self.instance is None:
            if slot is None or procedure is None:
                raise serializers.ValidationError("slot and procedure are required.")
            if slot.is_booked:
                raise serializers.ValidationError({"slot": "Slot is already booked."})
            if slot.procedure_id != procedure.id:
                raise serializers.ValidationError(
                    {"slot": "Slot does not match the selected procedure."}
                )
            if doctor and slot.doctor_id != doctor.id:
                raise serializers.ValidationError(
                    {"doctor": "Doctor does not match the selected slot."}
                )
            if (
                user.role == "Patient"
                and "status" in attrs
                and attrs["status"] != Booking.Status.PENDING
            ):
                raise serializers.ValidationError(
                    {"status": "Patients cannot set non-PENDING status on creation."}
                )

        # Оновлення бронювання
        if self.instance is not None and "status" in attrs:
            new_status = attrs["status"]
            if user.role == "Patient" and new_status != Booking.Status.CANCELLED:
                raise serializers.ValidationError(
                    {"status": "Patients can only cancel their booking."}
                )
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        user = request.user
        slot: TimeSlot = validated_data["slot"]

        with transaction.atomic():
            locked_slot = TimeSlot.objects.select_for_update().get(pk=slot.pk)
            if locked_slot.is_booked:
                raise serializers.ValidationError({"slot": "Slot is already booked."})

            patient = (
                user
                if user.role == "Patient"
                else validated_data.get("patient") or user
            )
            booking = Booking.objects.create(
                patient=patient,
                doctor=locked_slot.doctor,
                procedure=locked_slot.procedure,
                slot=locked_slot,
                status=Booking.Status.PENDING,
            )
            locked_slot.is_booked = True
            locked_slot.save(update_fields=["is_booked"])

            Order.objects.create(
                booking=booking,
                external_id=f"ORD-{uuid.uuid4().hex[:10].upper()}",
                status=Order.Status.CREATED,
            )
            return booking

    def update(self, instance, validated_data):
        with transaction.atomic():
            new_status = validated_data.get("status", instance.status)
            booking = super().update(instance, validated_data)
            if new_status == Booking.Status.CANCELLED:
                slot = booking.slot
                if slot.is_booked:
                    slot.is_booked = False
                    slot.save(update_fields=["is_booked"])
            return booking


class LabResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = LabResult
        fields = (
            "id",
            "order",
            "status",
            "summary",
            "raw_payload",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "order", "raw_payload", "created_at", "updated_at")
