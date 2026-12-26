from rest_framework import serializers
from ..models import TelegramBot

class BotTokenSerializer(serializers.Serializer):
    token = serializers.CharField(
        help_text="API token for the Telegram bot to add.",
    )

class TelegramBotSerializer(serializers.ModelSerializer):
    class Meta:
        model = TelegramBot
        fields = [
                  "id",
                  "bot_id",
                  "username",
                  "name",
                  "created_at",
                  "updated_at"]

class UpdateBotSerializer(serializers.ModelSerializer):

    class Meta:
        model = TelegramBot
        fields = [
            "name",
        ]
        extra_kwargs = {
            "name": {
                "help_text": "Display name for this bot; 3 to 100 characters.",
            },
        }


    def validate_name(self, value):

        value = value.strip()

        if len(value) < 3:

            raise serializers.ValidationError(
                "Bot name must contain at least 3 characters."
            )

        if len(value) > 100:

            raise serializers.ValidationError(
                "Bot name cannot be longer than 100 characters."
            )

        return value