from rest_framework import serializers


REPORT_TYPES = (
    "project-progress",
    "budget-variance",
    "workforce-attendance",
    "material-stock",
    "project-performance",
)


class ReportFilterSerializer(serializers.Serializer):
    project_id = serializers.IntegerField(required=False, min_value=1)
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)

    def validate(self, attrs):
        start_date = attrs.get("start_date")
        end_date = attrs.get("end_date")
        if start_date and end_date and start_date > end_date:
            raise serializers.ValidationError(
                {"end_date": "End date must be on or after the start date."}
            )
        return attrs


class ReportExportSerializer(ReportFilterSerializer):
    report_type = serializers.ChoiceField(choices=REPORT_TYPES)
    export_format = serializers.ChoiceField(choices=("xlsx", "pdf"), default="xlsx")
