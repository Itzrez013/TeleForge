from rest_framework import serializers
from .models import Notification,Security_and_Privacy
from persiantools import jdatetime

class NotificationSerializer(serializers.ModelSerializer):
    created_at = serializers.SerializerMethodField(
        help_text="Creation date formatted as a Jalali YYYY/MM/DD date.",
    )

    class Meta:
        model = Notification
        fields = ['title', 'text', 'created_at']
        extra_kwargs = {
            "title": {"help_text": "Notification title."},
            "text": {"help_text": "Notification body text."},
        }

    def get_created_at(self, obj) -> str:
        date = obj.created_at

        jalali_date = jdatetime.JalaliDate(date)

        return jalali_date.strftime('%Y/%m/%d')



class Security_and_PrivacySerializer(serializers.ModelSerializer):
    last_update = serializers.SerializerMethodField(
        help_text="Last update date formatted as a Jalali YYYY/MM/DD date.",
    )

    class Meta:
        model = Security_and_Privacy
        fields = ['title', 'text', 'last_update']
        extra_kwargs = {
            "title": {"help_text": "Security and privacy notice title."},
            "text": {"help_text": "Security and privacy notice body text."},
        }

    def get_last_update(self, obj) -> str:
        date = obj.last_update

        jalali_date = jdatetime.JalaliDate(date)

        return jalali_date.strftime('%Y/%m/%d')

