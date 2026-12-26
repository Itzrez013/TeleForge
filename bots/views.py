from django.shortcuts import get_object_or_404
from django.db import transaction
from rest_framework.views import APIView
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated,AllowAny
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    extend_schema,
    inline_serializer,
    OpenApiParameter,
    OpenApiResponse,
)

from django.conf import settings

from .serializers.bot import (BotTokenSerializer,TelegramBotSerializer,UpdateBotSerializer)
from .serializers.command import (TelegramBotCommandsSerializer,AddCommandSerializer,UpdateCommandSerializer)
from .serializers.response import (TelegramBotCommandResponseSerializer,AddResponseSerializer,UpdateResponseSerializer)

from .utils import get_bot_information
from .models import TelegramBot, CommandResponse, BotCommand
from .telegram import *


message_response = inline_serializer(
    name="BotActionResponse",
    fields={"message": serializers.CharField()},
)

error_response = OpenApiResponse(
    response=OpenApiTypes.OBJECT,
    description="The operation failed; the response contains an error message.",
)
unauthorized_response = OpenApiResponse(
    response=OpenApiTypes.OBJECT,
    description="A valid JWT access token is required.",
)
not_found_response = OpenApiResponse(
    response=OpenApiTypes.OBJECT,
    description="The requested bot, command, or response was not found.",
)

bot_id_parameter = OpenApiParameter(
    name="bot_id",
    type=OpenApiTypes.INT,
    location=OpenApiParameter.PATH,
    description="ID of the Telegram bot.",
)
command_id_parameter = OpenApiParameter(
    name="command_id",
    type=OpenApiTypes.INT,
    location=OpenApiParameter.PATH,
    description="ID of the bot command.",
)
response_id_parameter = OpenApiParameter(
    name="response_id",
    type=OpenApiTypes.INT,
    location=OpenApiParameter.PATH,
    description="ID of the command response.",
)


class TelegramWebhookChatSerializer(serializers.Serializer):
    id = serializers.IntegerField()


class TelegramWebhookMessageSerializer(serializers.Serializer):
    text = serializers.CharField(required=False)
    chat = TelegramWebhookChatSerializer(required=False)


class TelegramWebhookUpdateSerializer(serializers.Serializer):
    message = TelegramWebhookMessageSerializer(required=False)


class BaseBotMixin:

    def get_bot(self, bot_id):

        return get_object_or_404(
            TelegramBot,
            id=bot_id,
            owner=self.request.user
        )

    def get_command(self, bot_id, command_id):

        return get_object_or_404(
            BotCommand,
            id=command_id,
            bot__id=bot_id,
            bot__owner=self.request.user
        )

    def get_response(self, bot_id, command_id, response_id):

        return get_object_or_404(
            CommandResponse,
            id=response_id,
            command__id=command_id,
            command__bot__id=bot_id,
            command__bot__owner=self.request.user
        )

    def set_needs_sync(self,bot):

        bot.needs_sync = True
        bot.save(
            update_fields=["needs_sync"]
        )


class GetTokenView(APIView):

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Bots"],
        summary="Add a Telegram bot",
        description=(
            "Validates the Telegram API token and adds the bot to the "
            "authenticated user's account. The token is never returned."
        ),
        request=BotTokenSerializer,
        responses={
            201: inline_serializer(
                name="AddBotResponse",
                fields={
                    "message": serializers.CharField(),
                    "bot": TelegramBotSerializer(),
                },
            ),
            400: error_response,
            401: unauthorized_response,
        },
    )
    def post(self, request):

        serializer = BotTokenSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        token = serializer.validated_data["token"]

        data = get_bot_information(token)

        if not data:

            return Response(
                {
                    "error": "Invalid token."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        bot_id = data["id"]
        username = data.get("username")
        name = data.get("first_name")

        bot = TelegramBot.objects.filter(
            bot_id=bot_id
        ).first()

        if bot and bot.owner == request.user:

            return Response(
                {
                    "error":
                    "You have already added this bot."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        if bot:

            return Response(
                {
                    "error":
                    "This bot belongs to another user."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        bot = TelegramBot.objects.create(

            owner=request.user,
            token=token,
            bot_id=bot_id,
            username=username,
            name=name

        )

        return Response(

            {
                "message":
                "Bot added successfully.",

                "bot":
                TelegramBotSerializer(
                    bot
                ).data
            },

            status=status.HTTP_201_CREATED

        )

class BotDetailView(BaseBotMixin,APIView):

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Bots"],
        summary="Retrieve a bot and its commands",
        parameters=[bot_id_parameter],
        responses={
            200: inline_serializer(
                name="BotDetailResponse",
                fields={
                    "bot": TelegramBotSerializer(),
                    "commands": TelegramBotCommandsSerializer(many=True),
                },
            ),
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def get(self, request, bot_id):

        bot = self.get_bot(bot_id)

        commands = bot.commands.all()

        return Response(
            {
                "bot":
                TelegramBotSerializer(bot).data,

                "commands":
                TelegramBotCommandsSerializer(
                    commands,
                    many=True
                ).data
            }
        )

    @extend_schema(
        tags=["Bot commands"],
        summary="Create a command for a bot",
        parameters=[bot_id_parameter],
        request=AddCommandSerializer,
        responses={
            201: message_response,
            400: error_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def post(self, request, bot_id):

        bot = self.get_bot(bot_id)

        serializer = AddCommandSerializer(
            data=request.data,
            context={
                "bot": bot
            }
        )

        serializer.is_valid(
            raise_exception=True
        )

        with transaction.atomic():
            serializer.save(bot=bot)
            self.set_needs_sync(bot)

        return Response(
            {
                "message":
                "Bot command created successfully."
            },
            status=status.HTTP_201_CREATED
        )

    @extend_schema(
        tags=["Bots"],
        summary="Update a bot",
        parameters=[bot_id_parameter],
        request=UpdateBotSerializer(partial=True),
        responses={
            200: inline_serializer(
                name="UpdateBotResponse",
                fields={
                    "message": serializers.CharField(),
                    "bot": TelegramBotSerializer(),
                },
            ),
            400: error_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def patch(self,request,bot_id):

        bot = self.get_bot(bot_id)

        serializer = UpdateBotSerializer(

            bot,

            data=request.data,

            partial=True

        )

        serializer.is_valid(
            raise_exception=True
        )

        with transaction.atomic():
            bot = serializer.save()
            self.set_needs_sync(bot)

        return Response(

            {
                "message":
                "Bot updated successfully.",

                "bot":
                TelegramBotSerializer(
                    bot
                ).data
            },

            status=status.HTTP_200_OK

        )

    @extend_schema(
        tags=["Bots"],
        summary="Delete a bot",
        description="Permanently removes the bot and its commands and responses.",
        parameters=[bot_id_parameter],
        responses={
            200: message_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def delete(self, request, bot_id):

        bot = self.get_bot(bot_id)

        bot.delete()

        return Response(
            {
                "message":
                "Bot deleted successfully."
            },
            status=status.HTTP_200_OK
        )


class BotDeactivateView(BaseBotMixin,APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Bots"],
        summary="Deactivate and remove a bot",
        description=(
            "Removes the bot's Telegram commands and webhook before deleting "
            "it from this account."
        ),
        parameters=[bot_id_parameter],
        request=None,
        responses={
            200: message_response,
            502: error_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def post(self,request,bot_id):
        bot = self.get_bot(bot_id)

        if not deactivate_bot(bot):
            return Response(
                {"error": "Failed to deactivate bot."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        bot.delete()
        return Response(
            {
                "message": "Bot deactivated successfully."
            },
            status=status.HTTP_200_OK
        )

class BotSyncView(BaseBotMixin,APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Bots"],
        summary="Synchronize a bot with Telegram",
        description=(
            "Publishes the configured commands and webhook URL to Telegram."
        ),
        parameters=[bot_id_parameter],
        request=None,
        responses={
            200: message_response,
            400: error_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def post(self,request,bot_id):
        bot = self.get_bot(bot_id)

        if not sync_bot(bot, settings.WEBHOOK_URL):
            return Response(
                {"error": "Sync failed"},
                status=400
            )

        return Response(
            {
                "message": "Bot Synced successfully."
            },
            status=status.HTTP_200_OK
        )

class BotCommandDetailView(BaseBotMixin,APIView):

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Bot commands"],
        summary="Retrieve a command and its response",
        parameters=[bot_id_parameter, command_id_parameter],
        responses={
            200: inline_serializer(
                name="BotCommandDetailResponse",
                fields={
                    "command": TelegramBotCommandsSerializer(),
                    "command_responses": TelegramBotCommandResponseSerializer(
                        allow_null=True,
                    ),
                },
            ),
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def get(self, request, bot_id, command_id):

        command = self.get_command(
            bot_id,
            command_id
        )

        try:
            response = command.response
        except CommandResponse.DoesNotExist:
            response = None

        return Response(
            {
                "command":
                TelegramBotCommandsSerializer(
                    command
                ).data,

                "command_responses":
                TelegramBotCommandResponseSerializer(
                    response
                ).data
            }
        )

    @extend_schema(
        tags=["Command responses"],
        summary="Create a response for a command",
        description="Each command can have at most one response.",
        parameters=[bot_id_parameter, command_id_parameter],
        request=AddResponseSerializer,
        responses={
            201: inline_serializer(
                name="AddCommandResponse",
                fields={
                    "message": serializers.CharField(),
                    "response": TelegramBotCommandResponseSerializer(),
                },
            ),
            400: error_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def post(self, request, bot_id, command_id):

        command = self.get_command(
            bot_id,
            command_id
        )

        serializer = AddResponseSerializer(

            data=request.data,

            context={
                "command": command
            }

        )

        serializer.is_valid(
            raise_exception=True
        )

        with transaction.atomic():
            response = serializer.save(command=command)
            self.set_needs_sync(command.bot)

        return Response(

            {
                "message":
                "Response created successfully.",

                "response":
                TelegramBotCommandResponseSerializer(
                    response
                ).data
            },

            status=status.HTTP_201_CREATED

        )


    @extend_schema(
        tags=["Bot commands"],
        summary="Update a command",
        parameters=[bot_id_parameter, command_id_parameter],
        request=UpdateCommandSerializer(partial=True),
        responses={
            200: inline_serializer(
                name="UpdateBotCommandResponse",
                fields={
                    "message": serializers.CharField(),
                    "command": TelegramBotCommandsSerializer(),
                },
            ),
            400: error_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def patch(self, request, bot_id, command_id):

        command = self.get_command(
            bot_id,
            command_id
        )

        serializer = UpdateCommandSerializer(

            command,

            data=request.data,

            partial=True,

            context={
                "bot": command.bot
            }

        )

        serializer.is_valid(
            raise_exception=True
        )

        with transaction.atomic():
            command = serializer.save()
            self.set_needs_sync(command.bot)

        return Response(

            {
                "message":
                "Command updated successfully.",

                "command":
                TelegramBotCommandsSerializer(
                    command
                ).data
            },

            status=status.HTTP_200_OK

        )

    @extend_schema(
        tags=["Bot commands"],
        summary="Delete a command",
        parameters=[bot_id_parameter, command_id_parameter],
        responses={
            200: message_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def delete(self, request, bot_id, command_id):

        command = self.get_command(
            bot_id,
            command_id
        )

        with transaction.atomic():
            self.set_needs_sync(command.bot)
            command.delete()

        return Response(
            {
                "message":
                "Command deleted successfully."
            },
            status=status.HTTP_200_OK
        )

class CommandResponseDetailView(BaseBotMixin,APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Command responses"],
        summary="Retrieve a command response",
        parameters=[
            bot_id_parameter,
            command_id_parameter,
            response_id_parameter,
        ],
        responses={
            200: inline_serializer(
                name="CommandResponseDetail",
                fields={"response": TelegramBotCommandResponseSerializer()},
            ),
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def get(self,request,bot_id,command_id,response_id):
        response = self.get_response(
            bot_id,
            command_id,
            response_id
        )

        return Response(

            {
                "response":
                TelegramBotCommandResponseSerializer(
                    response
                ).data
            }

        )

    @extend_schema(
        tags=["Command responses"],
        summary="Update a command response",
        parameters=[
            bot_id_parameter,
            command_id_parameter,
            response_id_parameter,
        ],
        request=UpdateResponseSerializer(partial=True),
        responses={
            200: inline_serializer(
                name="UpdateCommandResponseDetail",
                fields={
                    "message": serializers.CharField(),
                    "response": TelegramBotCommandResponseSerializer(),
                },
            ),
            400: error_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def patch(self,request,bot_id,command_id,response_id):

        response = self.get_response(
            bot_id,
            command_id,
            response_id
        )

        serializer = UpdateResponseSerializer(

            response,

            data=request.data,

            partial=True

        )

        serializer.is_valid(
            raise_exception=True
        )

        with transaction.atomic():
            response = serializer.save()
            self.set_needs_sync(response.command.bot)

        return Response(

            {
                "message":
                "Response updated successfully.",

                "response":
                TelegramBotCommandResponseSerializer(
                    response
                ).data
            },

            status=status.HTTP_200_OK

        )

    @extend_schema(
        tags=["Command responses"],
        summary="Delete a command response",
        parameters=[
            bot_id_parameter,
            command_id_parameter,
            response_id_parameter,
        ],
        responses={
            200: message_response,
            401: unauthorized_response,
            404: not_found_response,
        },
    )
    def delete(
            self,
            request,
            bot_id,
            command_id,
            response_id
    ):

        response = self.get_response(
            bot_id,
            command_id,
            response_id
        )

        with transaction.atomic():
            self.set_needs_sync(response.command.bot)
            response.delete()

        return Response(
            {
                "message":
                "Response deleted successfully."
            },
            status=status.HTTP_200_OK
        )


class TelegramWebhookView(APIView):

    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Telegram webhook"],
        summary="Receive a Telegram bot update",
        description=(
            "Telegram calls this endpoint. Updates without a text command, "
            "commands for another bot, and unknown commands are acknowledged "
            "with an empty 200 response. A matching command requires "
            "`message.chat.id` and may trigger its configured response."
        ),
        parameters=[
            OpenApiParameter(
                name="X-Telegram-Bot-Api-Secret-Token",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.HEADER,
                required=True,
                description="Secret token configured on the Telegram webhook.",
            ),
        ],
        request=TelegramWebhookUpdateSerializer,
        responses={
            200: OpenApiResponse(description="Update acknowledged; no response body."),
            403: OpenApiResponse(description="The webhook secret header is missing."),
            404: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="The webhook secret does not match a configured bot.",
            ),
        },
        auth=[],
    )
    def post(self, request):

        secret = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token"
        )

        if not secret:
            return Response(status=403)

        bot = get_object_or_404(
            TelegramBot,
            webhook_secret=secret
        )

        message = request.data.get("message")

        if not message:
            return Response(status=200)

        text = message.get("text")

        if not text:
            return Response(status=200)

        parts = text.split(maxsplit=1)
        if not parts:
            return Response(status=200)

        command_name = parts[0]
        if "@" in command_name:
            command_name, bot_username = command_name.split("@", 1)
            if bot_username.casefold() != bot.username.casefold():
                return Response(status=200)

        chat_id = message["chat"]["id"]

        command = (
            BotCommand.objects
            .select_related("response")
            .filter(
                bot=bot,
                name=command_name.lower()
            )
            .first()
        )

        if not command:
            return Response(status=200)

        if not hasattr(command, "response"):
            return Response(status=200)

        send_message(
            bot,
            chat_id,
            command.response.text
        )

        return Response(status=200)