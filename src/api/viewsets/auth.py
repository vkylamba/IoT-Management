from rest_framework.response import Response
from rest_framework import viewsets

from rest_framework.authtoken.models import Token
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from api.permissions import IsDeviceUser
from api.auth_protection import (
    is_login_locked,
    lockout_payload,
    log_login_event,
    record_blocked_auth_request,
    record_login_attempt,
)
from django.contrib.auth import authenticate
from django.contrib.auth.signals import user_logged_in

from django.contrib.auth import get_user_model
from device.models import Permission, Subnet
from django.conf import settings

User = get_user_model()
PERMISSIONS_ADMIN = settings.PERMISSIONS_ADMIN


def _locked_auth_response():
    payload = lockout_payload()
    response = Response(status=settings.AXES_HTTP_RESPONSE_CODE, data=payload)
    retry_after = payload.get("retry_after_seconds")
    if retry_after:
        response["Retry-After"] = str(retry_after)
    return response


class AuthViewSet(viewsets.ViewSet):
    """
        View set to handle authentication.
    """
    permission_classes = ()
    authentication_classes = ()

    def sign_in(self, request, format=None):

        data = request.data

        username = data.get('username')
        password = data.get('password')

        error = None
        user_token = None
        user_data = None

        if is_login_locked(request, username=username):
            record_blocked_auth_request("login")
            log_login_event(
                "warning",
                "Blocked login request for locked user or IP",
                request,
                username=username,
            )
            return _locked_auth_response()

        user = authenticate(request=request, username=username, password=password)
        if user is None:
            if getattr(request, "axes_locked_out", False) or is_login_locked(request, username=username):
                record_blocked_auth_request("login")
                log_login_event(
                    "warning",
                    "Login locked after consecutive invalid attempts",
                    request,
                    username=username,
                )
                return _locked_auth_response()
            record_login_attempt("invalid")
            log_login_event(
                "warning",
                "Invalid login attempt",
                request,
                username=username,
            )
            resp_status = status.HTTP_400_BAD_REQUEST
            error = "Invalid username or password"
        else:
            # Token login does not call django.contrib.auth.login(), so emit the
            # signal ourselves to reset consecutive failure counters.
            user_logged_in.send(sender=user.__class__, request=request, user=user)
            record_login_attempt("success")
            log_login_event(
                "info",
                "Successful login",
                request,
                username=username,
            )
            token, _ = Token.objects.get_or_create(user=user)
            user_permissions = Permission.objects.filter(user=user)
            user_data = {
                'user_id': user.id,
                'name': user.get_full_name(),
                'email': user.email,
                'devices': user.device_list(),
                'isAdmin': PERMISSIONS_ADMIN in user_permissions,
                'isSuperuser': user.is_superuser,
                'user_permissions': [
                    x.name for x in user_permissions
                ]
            }
            user_token = token.key
            resp_status = status.HTTP_200_OK

        data = {
            "success": False if error else True,
            "error": error,
            "userData": user_data,
            "token": user_token
        }
        return Response(status=resp_status, data=data)

    def sign_up(self, request, format=None):

        data = request.data

        username = data.get('username')
        email = data.get('email')
        password = data.get('password1')
        password_confirmation = data.get('password2')
        error = None
        user_token = None
        user_data = None
        if is_login_locked(request, username=username):
            record_blocked_auth_request("register")
            log_login_event(
                "warning",
                "Blocked registration request for locked user or IP",
                request,
                username=username,
            )
            return _locked_auth_response()
        if username is None or password is None:
            error = "username or password not provided."
            resp_status = status.HTTP_400_BAD_REQUEST
        if password != password_confirmation:
            error = "Passwords do not match"
            resp_status = status.HTTP_422_UNPROCESSABLE_ENTITY
        elif User.objects.filter(username=username).exists():
            error = "User with this username already exists"
            resp_status = status.HTTP_422_UNPROCESSABLE_ENTITY

        if error is None:
            next_subnet_mask = Subnet.get_next()
            dev_user = User(
                username=username,
                email=email,
                description="User through website",
                subnet_mask=next_subnet_mask,
            )
            dev_user.save()
            dev_user.set_password(password_confirmation)
            dev_user.save()
            permission_user, created = Permission.objects.get_or_create(name='User')
            if created:
                permission_user.save()
            dev_user.permissions.add(permission_user)
            dev_user.save()
            user_data = {
                'name': dev_user.get_full_name(),
                'email': dev_user.email,
                'devices': dev_user.device_list(),
                'isAdmin': dev_user.has_permission(PERMISSIONS_ADMIN)
            }
            token = Token(user=dev_user)
            token.generate_key()
            token.save()
            user_token = token.key
            resp_status = status.HTTP_200_OK

        data = {
            "success": False if error else True,
            "error": error,
            "userData": user_data,
            "token": user_token
        }
        return Response(status=resp_status, data=data)


class VerifyAuthViewSet(viewsets.ViewSet):
    """
        View set to handle authentication.
    """
    permission_classes = (IsAuthenticated, IsDeviceUser)

    def verify_auth(self, request, format=None):

        user_data = {
            'name': request.user.get_full_name(),
            'email': request.user.email,
            'devices': request.user.device_list(),
            'isAdmin': request.user.has_permission(PERMISSIONS_ADMIN)
        }

        data = {
            "userData": user_data,
        }

        return Response(data=data)
