import logging
from services import get_taiga_service, get_redmine_service
from migration import (
    migrate_users,
    migrate_projects,
    migrate_project_members,
    migrate_issues,
    migrate_user_stories,
    migrate_issue_attachments,
    migrate_wiki_attachments,
    migrate_comments,
    link_attachments,
    migrate_wiki,
    link_attachments_wiki,
    migrate_userstory_tasks,
    update_issue_statuses,
    temp_admin_status_project,
    migrate_userstory_attachments,
    edit_home_wiki_page,
    migrate_user_story_comments,
    migrate_issues_by_project,
)

logger = logging.getLogger(__name__)


if __name__ == "__main__":
    logging.basicConfig(
        format="%(asctime)s [%(levelname)s]: %(message)s",
        datefmt="%d/%m/%Y %I:%M:%S %p",
        level=logging.DEBUG,
    )
    logging.getLogger("urllib3").setLevel(logging.INFO)
    taiga_service = get_taiga_service()
    redmine_service = get_redmine_service()
    migrate_users(taiga_service, redmine_service)
    migrate_projects(taiga_service, redmine_service)
    migrate_project_members(taiga_service, redmine_service)
    migrate_issues(taiga_service, redmine_service)
    update_issue_statuses(taiga_service, redmine_service)
    temp_admin_status_project(taiga_service, redmine_service)
    migrate_user_stories(taiga_service, redmine_service)
    migrate_issue_attachments(taiga_service, redmine_service)
    migrate_wiki(taiga_service, redmine_service)
    edit_home_wiki_page(taiga_service, redmine_service)
    migrate_wiki_attachments(taiga_service, redmine_service)
    migrate_comments(taiga_service, redmine_service)
    link_attachments(taiga_service, redmine_service)
    link_attachments_wiki(taiga_service, redmine_service)
    migrate_userstory_tasks(taiga_service, redmine_service)
    migrate_userstory_attachments(taiga_service, redmine_service)
    migrate_user_story_comments(taiga_service, redmine_service)
    migrate_issues_by_project(taiga_service, redmine_service, 'Customer Pulse')