"""Small helpers shared by the app test modules (not a test module itself)."""
from django.contrib.auth.models import Permission, User
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

TEST_PASSWORD = 'senha-segura-123'


def create_user(username, *perms):
    """Create a user with TEST_PASSWORD and the given '<app_label>.<codename>' permissions.

    Also clears the cache so DRF throttle counters never leak between tests.
    """
    cache.clear()
    user = User.objects.create_user(username, password=TEST_PASSWORD)
    for perm in perms:
        app_label, codename = perm.split('.')
        user.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    return user


def obtain_tokens(username, password=TEST_PASSWORD):
    """Call the real JWT token endpoint and return the response."""
    return APIClient().post(
        reverse('token_obtain_pair'),
        {'username': username, 'password': password},
        format='json',
    )


def jwt_client(username, password=TEST_PASSWORD):
    """APIClient authenticated with a Bearer access token from the token endpoint."""
    response = obtain_tokens(username, password)
    assert response.status_code == 200, response.data
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')
    return client
