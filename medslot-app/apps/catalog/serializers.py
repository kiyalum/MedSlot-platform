from rest_framework import serializers

from apps.catalog.models import Procedure, TimeSlot


class ProcedureSerializer(serializers.ModelSerializer):
    class Meta:
        model = Procedure
        fields = ("id", "code", "name", "description", "duration_minutes", "is_active")


class TimeSlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimeSlot
        fields = ("id", "procedure", "doctor", "start_at", "end_at", "is_booked")
        read_only_fields = ("id", "is_booked")

    def validate(self, attrs):
        start_at = attrs.get("start_at", getattr(self.instance, "start_at", None))
        end_at = attrs.get("end_at", getattr(self.instance, "end_at", None))
        if start_at and end_at and end_at <= start_at:
            raise serializers.ValidationError("end_at must be after start_at.")
        return attrs
