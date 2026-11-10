from django.contrib.auth.hashers import check_password
from rest_framework import serializers


def validate_password_history(user, password):
    if user.check_password(password) or any(check_password(password, encoded) for encoded in user.password_history.values_list("encoded_password", flat=True)):
        raise serializers.ValidationError({"new_password": "Choose a password you have not used in your last five password changes."})
