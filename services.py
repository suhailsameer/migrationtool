import os
from taiga import TaigaAPI
from redminelib import Redmine


def get_taiga_service():
    """
    Return service used for Taiga API.
    """
    taiga_service = TaigaAPI(host=os.getenv("TAIGA_HOST"))
    user = os.getenv("TAIGA_USERNAME")
    password = os.getenv("TAIGA_PASSWORD")
    taiga_service.auth(username=user, password=password)
    return taiga_service


def get_redmine_service():
    """
    Returns service used for Redmine API.
    """
    redmine_service = Redmine(
        os.getenv("REDMINE_HOST"), key=os.getenv("REDMINE_API_KEY")
    )
    return redmine_service
