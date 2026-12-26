from django.shortcuts import render
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from drf_spectacular.utils import extend_schema
from .models import Notification,Security_and_Privacy
from .serializers import NotificationSerializer,Security_and_PrivacySerializer

# Create your views here.


class NotificationsView(ListAPIView):
    permission_classes = [AllowAny]
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer

    @extend_schema(
        tags=["Content"],
        summary="List notifications",
        description=(
            "Returns all notifications. Dates are Jalali calendar dates "
            "formatted as `YYYY/MM/DD`."
        ),
        responses={200: NotificationSerializer(many=True)},
        auth=[],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class SecurityandPrivacyView(ListAPIView):
    permission_classes = [AllowAny]
    queryset = Security_and_Privacy.objects.all()
    serializer_class = Security_and_PrivacySerializer

    @extend_schema(
        tags=["Content"],
        summary="List security and privacy notices",
        description=(
            "Returns all security and privacy notices. Dates are Jalali "
            "calendar dates formatted as `YYYY/MM/DD`."
        ),
        responses={200: Security_and_PrivacySerializer(many=True)},
        auth=[],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)