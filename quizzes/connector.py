from django.utils.crypto import salted_hmac


def connector_path(user):
    # Password changes also revoke the old private link.
    key = salted_hmac(
        "quizflow", f"{user.pk}:{user.password}", algorithm="sha256"
    ).hexdigest()
    return f"/mcp/{user.pk}/{key}"
