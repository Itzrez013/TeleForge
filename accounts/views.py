import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    extend_schema,
    inline_serializer,
    OpenApiResponse,
    PolymorphicProxySerializer,
)
from .models import User, OTP
from .serializers import (
    RegisterSerializer,
    VerifyOTPSerializer,
    LoginSerializer,
    LogoutSerializer,
    ProfileSerializer,
)
from .utils import send_activation_email
from bots.serializers.bot import TelegramBotSerializer
from bots.models import TelegramBot


token_pair_response = inline_serializer(
    name="AuthenticationTokenPair",
    fields={
        "message": serializers.CharField(),
        "access": serializers.CharField(),
        "refresh": serializers.CharField(),
    },
)

login_response = PolymorphicProxySerializer(
    component_name="LoginResponse",
    serializers=[
        token_pair_response,
        inline_serializer(
            name="LoginVerificationRequired",
            fields={
                "message": serializers.CharField(),
                "verification_required": serializers.BooleanField(),
            },
        ),
    ],
    resource_type_field_name=None,
)


def _token_response(user, message):
    refresh = RefreshToken.for_user(user)
    return Response(
        {
            "message": message,
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        },
        status=status.HTTP_200_OK,
    )


class RegisterView(APIView):

    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Authentication"],
        summary="Register an account",
        description=(
            "Creates an inactive account and emails a six-digit activation "
            "code. The password must satisfy the configured Django password "
            "validators."
        ),
        request=RegisterSerializer,
        responses={
            201: inline_serializer(
                name="RegistrationResponse",
                fields={"message": serializers.CharField()},
            ),
            400: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="Input validation errors.",
            ),
        },
        auth=[],
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():

            user = serializer.save()

            random_code = secrets.randbelow(900000) + 100000

            OTP.objects.update_or_create(
                user=user,
                defaults={
                    "code": random_code,
                }
            )

        send_activation_email(
            email=user.email,
            random_code=random_code,
            subject="TeleForge Verification Code"
        )

        return Response(
            {
                "message":
                "Verification code has been sent successfully."
            },
            status=status.HTTP_201_CREATED
        )


class VerifyOTPAPIView(APIView):

    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Authentication"],
        summary="Verify an email activation code",
        description=(
            "Activates the account when the email and six-digit code match "
            "a code issued within the previous five minutes. Returns JWT "
            "access and refresh tokens on success."
        ),
        request=VerifyOTPSerializer,
        responses={
            200: token_pair_response,
            400: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="The code is invalid or expired.",
            ),
            404: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="The account or its activation code was not found.",
            ),
        },
        auth=[],
    )
    def post(self, request):
        serializer = VerifyOTPSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        code = serializer.validated_data["code"]

        try:
            user = User.objects.get(email=email)

        except User.DoesNotExist:

            return Response(
                {
                    "error": "User does not exist."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            otp = OTP.objects.get(user=user)

        except OTP.DoesNotExist:

            return Response(
                {
                    "error": "OTP code does not exist."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if timezone.now() > otp.sent_at + timedelta(minutes=5):

            otp.delete()

            return Response(
                {
                    "error": "OTP code has expired."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        if otp.code != code:

            return Response(
                {
                    "error": "OTP code is incorrect."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():

            user.is_active = True
            user.save()

            otp.delete()

        return _token_response(
            user,
            "Your account has been activated successfully.",
        )


class LoginView(APIView):

    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Authentication"],
        summary="Sign in",
        description=(
            "Authenticates with email and password. Active accounts receive "
            "JWT access and refresh tokens. An inactive account receives "
            "a verification-required response and may receive an activation "
            "code by email."
        ),
        request=LoginSerializer,
        responses={
            200: login_response,
            400: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="Credentials are incorrect or input is invalid.",
            ),
        },
        auth=[],
    )
    def post(self, request):
        serializer = LoginSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]

        try:
            user = User.objects.get(email=email)

        except User.DoesNotExist:

            return Response(
                {
                    "error":
                    "Email or password is incorrect."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        if not user.check_password(password):

            return Response(
                {
                    "error":
                    "Email or password is incorrect."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        if not user.is_active:

            otp, created = OTP.objects.get_or_create(
                user=user,
                defaults={
                    "code": secrets.randbelow(900000) + 100000
                }
            )

            if (
                not created and
                timezone.now()
                < otp.sent_at + timedelta(seconds=60)
            ):

                return Response(
                    {
                        "message":
                        "Your account is not active. Enter the verification code already sent to your email.",
                        "verification_required": True,
                    },
                    status=status.HTTP_200_OK
                )

            random_code = secrets.randbelow(900000) + 100000

            otp.code = random_code
            otp.save()

            send_activation_email(
                email=user.email,
                random_code=random_code,
                subject="TeleForge Verification Code"
            )

            return Response(
                {
                    "message":
                    "Your account is not active. A new verification code has been sent to your email.",
                    "verification_required": True,
                },
                status=status.HTTP_200_OK
            )

        return _token_response(user, "Welcome to TeleForge.")


class LogoutView(APIView):

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Authentication"],
        summary="Sign out",
        description="Blacklists the supplied refresh token for the authenticated user.",
        request=LogoutSerializer,
        responses={
            200: inline_serializer(
                name="LogoutResponse",
                fields={"message": serializers.CharField()},
            ),
            400: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="The refresh token is invalid or belongs to another user.",
            ),
            401: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="A valid JWT access token is required.",
            ),
        },
    )
    def post(self, request):
        serializer = LogoutSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.validated_data["refresh"].blacklist()

        return Response(
            {"message": "Logged out successfully."},
            status=status.HTTP_200_OK,
        )


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Account"],
        summary="Get the account dashboard",
        description=(
            "Returns the authenticated user's profile and their Telegram bots."
        ),
        responses={
            200: inline_serializer(
                name="DashboardResponse",
                fields={
                    "profile": ProfileSerializer(),
                    "user_bot_list": TelegramBotSerializer(many=True),
                },
            ),
            401: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="A valid JWT access token is required.",
            ),
        },
    )
    def get(self, request):
        bots = TelegramBot.objects.filter(owner=request.user)
        profile = ProfileSerializer(request.user).data
        bot_list = TelegramBotSerializer(bots,many=True).data
        return Response({"profile":profile,"user_bot_list":bot_list})


class DocumentedTokenRefreshView(TokenRefreshView):

    @extend_schema(
        tags=["Authentication"],
        summary="Refresh JWT tokens",
        description=(
            "Exchanges a refresh token for a new access token. Refresh tokens "
            "rotate on use; store the returned refresh token and discard the "
            "previous one."
        ),
        request=inline_serializer(
            name="TokenRefreshRequest",
            fields={"refresh": serializers.CharField()},
        ),
        responses={
            200: inline_serializer(
                name="TokenRefreshResponse",
                fields={
                    "access": serializers.CharField(),
                    "refresh": serializers.CharField(),
                },
            ),
            400: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="The refresh token is missing or invalid.",
            ),
            401: OpenApiResponse(
                response=OpenApiTypes.OBJECT,
                description="The refresh token is invalid, expired, or blacklisted.",
            ),
        },
        auth=[],
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)