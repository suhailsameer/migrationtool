import logging
import requests
import os
import re
import shutil
from urllib.parse import urlparse
from datetime import datetime
from config import (
    TAIGA_TO_REDMINE_PRIORITY,
    TAIGA_TO_REDMINE_TRACKER,
    TAIGA_TO_REDMINE_STATUS,
)

logger = logging.getLogger(__name__)


def migrate_users(taiga_service, redmine_service):
    """
    Migrate users from Taiga to Redmine.
    """

    for user in taiga_service.users.list():
        redmine_logins = {
            user.login.lower(): user for user in redmine_service.user.filter(status=1)
        }
        detailed_user = taiga_service.users.get(user.id)
        username = detailed_user.username

        count = 1
        while username.lower() in redmine_logins:
            username = f"{username}_{count}".lower()
            count += 1

        existing_email_users = redmine_service.user.filter(mail=detailed_user.email)

        if existing_email_users:
            logger.warning(
                f"Email {detailed_user.email} already exists in Redmine (login={existing_email_users[0].login})."
            )
            continue

        logger.info(f"Migrating user: {detailed_user.username}")
        new_redmine_user = redmine_service.user.new()
        new_redmine_user.login = username
        new_redmine_user.firstname = (
            detailed_user.full_name.split()[0] if detailed_user.full_name else "Test"
        )
        new_redmine_user.lastname = (
            detailed_user.full_name.split()[1]
            if detailed_user.full_name and len(detailed_user.full_name.split()) > 1
            else "User"
        )
        new_redmine_user.mail = detailed_user.email
        new_redmine_user.generate_password = True
        new_redmine_user.must_change_passwd = True
        new_redmine_user.save()
        logger.info(f"Created Redmine user: {new_redmine_user.login}")


def migrate_projects(taiga_service, redmine_service):
    """
    Migrate projects from Taiga to Redmine.
    """
    all_projects = redmine_service.project.all()
    redmine_project_identifiers = [project.identifier for project in all_projects]

    redmine_trackers = [tracker.id for tracker in redmine_service.tracker.all()]

    for project in taiga_service.projects.list():
        if project.slug in redmine_project_identifiers:
            existing_project = redmine_service.project.get(project.slug)
            logger.warning(
                f"Project {project.name} already exists in Redmine. (Taiga ID = {project.id}, Redmine ID = {existing_project.id})"
            )
            continue
        logger.info(f"Migrating project: {project.name}")
        new_redmine_project = redmine_service.project.new()
        new_redmine_project.name = project.name
        new_redmine_project.identifier = project.slug
        new_redmine_project.description = (
            project.description or "No description provided"
        )
        new_redmine_project.tracker_ids = redmine_trackers
        new_redmine_project.is_public = not (project.is_private)
        new_redmine_project.save()
        logger.info(f"Created Redmine project: {new_redmine_project.name}")


def migrate_issues(taiga_service, redmine_service):
    """
    Migrate issues from Taiga to Redmine.
    """
    redmine_priorities = {
        priority.name: priority.id
        for priority in redmine_service.enumeration.filter(resource="issue_priorities")
    }
    redmine_trackers = {
        tracker.name: tracker.id for tracker in redmine_service.tracker.all()
    }
    redmine_statuses = {
        status.name.lower(): status.id for status in redmine_service.issue_status.all()
    }
    redmine_users = redmine_service.user.filter(status=1)
    redmine_users_map = {user.mail.lower(): user.id for user in redmine_users}

    for taiga_project in taiga_service.projects.list():
        logger.info(f"Migrating issues for project: {taiga_project.name}")
        redmine_project = redmine_service.project.get(taiga_project.slug)

        existing_memberships = redmine_service.project_membership.filter(
            project_id=redmine_project.id
        )
        redmine_project_members = [
            membership.user.id for membership in existing_memberships
        ]
        taiga_issues = taiga_service.issues.list(project=taiga_project.id)
        if not taiga_issues:
            logger.warning(f"No issues found for project: {taiga_project.name}")
            continue

        for taiga_issue in taiga_issues:
            all_redmine_issues = redmine_service.issue.filter(
                project_id=redmine_project.id,
                status_id="*",
            )
            existing_issues = [
                issue for issue in all_redmine_issues
                if issue.subject.strip().lower() == taiga_issue.subject.strip().lower()
            ]

            if existing_issues:
                logger.warning(
                    f"Issue '{taiga_issue.subject}' already exists in Redmine. (Taiga Issue ID = {taiga_issue.id}, Redmine Issue ID = {existing_issues[0].id})"
                )
                continue

            detailed_issue = taiga_service.issues.get(taiga_issue.id)
            assigned_user = detailed_issue.assigned_to_extra_info
            assigned_watchers = detailed_issue.watchers
            assigned_due_date = detailed_issue.due_date

            taiga_severities = taiga_service.severities.list(project=taiga_project.id)
            severity_id_to_name = {s.id: s.name for s in taiga_severities}
            taiga_severity = taiga_issue.severity
            taiga_severity_name = severity_id_to_name.get(taiga_severity, "Normal")
            redmine_priority_name = TAIGA_TO_REDMINE_PRIORITY.get(taiga_severity_name)
            redmine_priority_id = redmine_priorities.get(redmine_priority_name)

            taiga_types = taiga_service.issue_types.list(project=taiga_project.id)
            type_id_to_name = {t.id: t.name for t in taiga_types}
            taiga_type_name = type_id_to_name.get(taiga_issue.type, "Bug")
            redmine_tracker_name = TAIGA_TO_REDMINE_TRACKER.get(taiga_type_name, "Bug")
            redmine_tracker_id = redmine_trackers.get(redmine_tracker_name)

            taiga_status_name = taiga_issue.status_extra_info["name"]
            redmine_status_name = TAIGA_TO_REDMINE_STATUS.get(taiga_status_name.lower(), "new")
            redmine_status_id = redmine_statuses.get(redmine_status_name.lower())

            logger.info(
                f"Migrating issue: {taiga_issue.subject}, project: {taiga_project.name}, taiga issue id: {taiga_issue.id}, status: {taiga_status_name}"
            )

            new_redmine_issue = redmine_service.issue.new()
            new_redmine_issue.project_id = redmine_project.id
            new_redmine_issue.subject = detailed_issue.subject
            new_redmine_issue.description = (
                detailed_issue.description or "No description provided"
            )
            new_redmine_issue.priority_id = redmine_priority_id
            new_redmine_issue.tracker_id = redmine_tracker_id
            new_redmine_issue.status_id = redmine_status_id

            if assigned_user:
                taiga_assigned_user = taiga_service.users.get(assigned_user["id"])
                redmine_user_id = redmine_users_map.get(
                    taiga_assigned_user.email.lower()
                )
                if redmine_user_id and redmine_user_id in redmine_project_members:
                    new_redmine_issue.assigned_to_id = redmine_user_id
                elif redmine_user_id:
                    logger.warning(
                        f"Assigned user {taiga_assigned_user.username} exists in Redmine but is not a member of the project {taiga_project.name}. Skipping assignment."
                    )
                else:
                    logger.warning(
                        f"Assigned user {taiga_assigned_user.username} ({taiga_assigned_user.email}) does not exist in Redmine. Skipping."
                    )
            if assigned_watchers:
                watcher_user_ids = []
                for watcher_id in assigned_watchers:
                    taiga_watcher = taiga_service.users.get(watcher_id)
                    redmine_watcher_id = redmine_users_map.get(
                        taiga_watcher.email.lower()
                    )
                    if redmine_watcher_id and redmine_watcher_id in redmine_project_members:
                        watcher_user_ids.append(redmine_watcher_id)
                    elif redmine_watcher_id:
                        logger.warning(
                            f"Watcher {taiga_watcher.username} exists in Redmine but is not a member of the project {taiga_project.name}. Skipping."
                        )
                    else:
                        logger.warning(
                            f"Watcher {taiga_watcher.username} ({taiga_watcher.email}) does not exist in Redmine. Skipping."
                        )
                if watcher_user_ids:
                    new_redmine_issue.watcher_user_ids = watcher_user_ids
            if assigned_due_date:
                assigned_due_date = datetime.strptime(
                    assigned_due_date, "%Y-%m-%d"
                ).date()
                if assigned_due_date >= datetime.today().date():
                    new_redmine_issue.due_date = assigned_due_date
            new_redmine_issue.save()
            logger.info(f"Created Redmine issue: {new_redmine_issue.subject}")


def migrate_project_members(taiga_service, redmine_service):
    """
    Migrate project members from Taiga to Redmine.
    """
    redmine_users = redmine_service.user.filter(status="*")
    redmine_users_map = {user.mail.lower(): user.id for user in redmine_users}

    redmine_roles = redmine_service.role.all()
    redmine_roles_map = {role.name.lower(): role.id for role in redmine_roles}

    for taiga_project in taiga_service.projects.list():
        logger.info(f"Mapping users to project: {taiga_project.name}")
        memberships = taiga_service.projects.get_by_slug(
            taiga_project.slug
        ).list_memberships()

        if not memberships:
            logger.warning(f"No memberships found for project: {taiga_project.name}")
            continue

        redmine_project = redmine_service.project.get(taiga_project.slug)
        existing_memberships = redmine_service.project_membership.filter(
            project_id=taiga_project.slug
        )
        existing_user_ids = [membership.user.id for membership in existing_memberships]

        for membership in memberships:
            if not getattr(membership, "user", None):
                logger.warning(
                    f"Membership for project {taiga_project.name} does not have a user. Skipping."
                )
                continue
            taiga_user = taiga_service.users.get(membership.user)
            redmine_user_id = redmine_users_map.get(taiga_user.email.lower())

            if redmine_user_id is None:
                logger.warning(
                    f"User {taiga_user.username} ({taiga_user.email}) does not exist in Redmine(inactive). Skipping migration for this user."
                )
                continue

            if getattr(membership, "is_admin", False):
                redmine_role_id = redmine_roles_map.get("admiral")
                redmine_role_name = "Admiral"
            else:
                redmine_role_id = redmine_roles_map.get("captain")
                redmine_role_name = "Captain"

            if redmine_user_id in existing_user_ids:
                logger.warning(
                    f"User {taiga_user.username} already exists in project {taiga_project.name} with role {redmine_role_name}. (Redmine ID: {redmine_user_id})"
                )
                continue
            new_member = redmine_service.project_membership.new()
            new_member.project_id = redmine_project.id
            new_member.user_id = redmine_user_id
            new_member.role_ids = [redmine_role_id]
            new_member.save()
            logger.info(
                f"Added user {taiga_user.username} to project {taiga_project.name} with role {redmine_role_name} (Redmine ID: {redmine_role_id})"
            )


def migrate_user_stories(taiga_service, redmine_service):
    """
    Migrate user stories from Taiga to Redmine.
    """
    redmine_trackers = {
        tracker.name: tracker.id for tracker in redmine_service.tracker.all()
    }
    redmine_statuses = {
        status.name.lower(): status.id for status in redmine_service.issue_status.all()
    }
    redmine_users = redmine_service.user.filter(status=1)
    redmine_users_map = {user.mail.lower(): user.id for user in redmine_users}

    for taiga_project in taiga_service.projects.list():
        logger.info(f"Migrating user stories for project: {taiga_project.name}")
        redmine_project = redmine_service.project.get(taiga_project.slug)

        existing_memberships = redmine_service.project_membership.filter(
            project_id=redmine_project.id
        )
        redmine_project_members = [
            membership.user.id for membership in existing_memberships
        ]

        taiga_userstories = taiga_service.user_stories.list(project=taiga_project.id)
        if not taiga_userstories:
            logger.warning(f"No user stories found for project: {taiga_project.name}")
            continue

        for taiga_userstory in taiga_userstories:
            existing_issues = redmine_service.issue.filter(
                project_id=redmine_project.id,
                subject=taiga_userstory.subject,
                status_id="*",
            )

            if existing_issues:
                logger.warning(
                    f"User story '{taiga_userstory.subject}' already exists in Redmine. (Taiga User Story ID = {taiga_userstory.id}, Redmine Issue ID = {existing_issues[0].id})"
                )
                continue

            taiga_status_name = taiga_userstory.status_extra_info["name"]
            redmine_status_name = TAIGA_TO_REDMINE_STATUS.get(taiga_status_name.lower(), "New")
            redmine_status_id = redmine_statuses.get(redmine_status_name.lower())

            logger.debug(
                f"Taiga User Story: {taiga_userstory.subject}, Taiga Status: {taiga_status_name}, Redmine Status: {redmine_status_name}"
            )

            detailed_userstory = taiga_service.user_stories.get(taiga_userstory.id)
            assigned_user = detailed_userstory.assigned_to_extra_info
            assigned_watchers = detailed_userstory.watchers

            logger.info(
                f"Migrating user story: {taiga_userstory.subject}, project: {taiga_project.name}, taiga issue id: {taiga_userstory.id}, status: {taiga_status_name}"
            )

            new_redmine_user_story = redmine_service.issue.new()
            new_redmine_user_story.project_id = redmine_project.id
            new_redmine_user_story.subject = detailed_userstory.subject
            new_redmine_user_story.description = (
                detailed_userstory.description or "No description provided"
            )
            new_redmine_user_story.tracker_id = redmine_trackers.get("User Story")
            new_redmine_user_story.status_id = redmine_status_id
            if assigned_user:
                taiga_assigned_user = taiga_service.users.get(assigned_user["id"])
                redmine_user_id = redmine_users_map.get(
                    taiga_assigned_user.email.lower()
                )
                logger.debug(
                    f'Assigned user: {taiga_assigned_user.username}, Redmine User ID: {redmine_user_id}, Project Members: {redmine_project_members}'
                )
                if redmine_user_id and redmine_user_id in redmine_project_members:
                    new_redmine_user_story.assigned_to_id = redmine_user_id
                elif redmine_user_id:
                    logger.warning(
                        f"Assigned user {taiga_assigned_user.username} exists in Redmine but is not a member of the project {taiga_project.name}. Skipping assignment."
                    )
                else:
                    logger.warning(
                        f"Assigned user {taiga_assigned_user.username} ({taiga_assigned_user.email}) does not exist in Redmine. Skipping."
                    )
            if assigned_watchers:
                watcher_user_ids = []
                for watcher_id in assigned_watchers:
                    taiga_watcher = taiga_service.users.get(watcher_id)
                    redmine_watcher_id = redmine_users_map.get(
                        taiga_watcher.email.lower()
                    )
                    if redmine_watcher_id and redmine_watcher_id in redmine_project_members:
                        watcher_user_ids.append(redmine_watcher_id)
                    elif redmine_watcher_id:
                        logger.warning(
                            f"Watcher {taiga_watcher.username} exists in Redmine but is not a member of the project {taiga_project.name}. Skipping."
                        )
                    else:
                        logger.warning(
                            f"Watcher {taiga_watcher.username} ({taiga_watcher.email}) does not exist in Redmine. Skipping."
                        )
                if watcher_user_ids:
                    new_redmine_user_story.watcher_user_ids = watcher_user_ids
            logger.debug(
                f"New Redmine User Story: {new_redmine_user_story.subject}\nProject ID: {new_redmine_user_story.project_id}\nAssigned: (ID: {new_redmine_user_story.assigned_to_id})\nWatchers: {new_redmine_user_story.watcher_user_ids}\nStatus: {taiga_status_name}({new_redmine_user_story.status_id})\nTracker: {new_redmine_user_story.tracker_id}\nDescription: {new_redmine_user_story.description}"
            )
            new_redmine_user_story.save()
            logger.info(f"Created Redmine user story: {new_redmine_user_story.subject}")


def migrate_issue_attachments(taiga_service, redmine_service):
    """
    Migrate attachments linked to issues from Taiga to Redmine.
    """
    attachments = taiga_service.issue_attachments.list()
    os.makedirs("attachments", exist_ok=True)
    for attachment in attachments:
        download_url = attachment.url
        filename = attachment.name
        taiga_issue_id = attachment.object_id

        response = requests.get(download_url, stream=True, timeout=5)
        file_path = os.path.join("attachments", filename)
        with open(file_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        taiga_issue = taiga_service.issues.get(taiga_issue_id)
        redmine_project = redmine_service.project.get(
            taiga_service.projects.get(taiga_issue.project).slug
        )
        all_redmine_issues = redmine_service.issue.filter(
            project_id=redmine_project.id,
            status_id="*",
        )
        redmine_issues = [
            issue for issue in all_redmine_issues
            if issue.subject.strip().lower() == taiga_issue.subject.strip().lower()
        ]
    
        logger.debug(
            f"Attachment for Taiga Issue\nSubject: '{taiga_issue.subject}' (ID: {taiga_issue.id})\nRedmine Project '{redmine_project.name}' (ID: {redmine_project.id})\nAttachment Name: '{filename}'"
        )

        redmine_issue = redmine_issues[0]

        existing_attachments = getattr(redmine_issue, "attachments", [])
        if any(att.filename == filename for att in existing_attachments):
            logger.warning(
                f"Attachment '{filename}' already exists in Redmine issue '{redmine_issue.subject}' (ID: {redmine_issue.id})."
            )
            continue

        redmine_service.issue.update(
            redmine_issue.id,
            uploads=[{"path": file_path, "filename": filename}],
        )
        logger.info(
            f"Attachment '{filename}' for Taiga issue ID {taiga_issue_id} migrated to Redmine issue ID {redmine_issue.id} and name '{redmine_issue.subject}'"
        )
    shutil.rmtree("attachments", ignore_errors=True)


def migrate_userstory_attachments(taiga_service, redmine_service):
    """
    Migrate attachments linked to user stories from Taiga to Redmine.
    """
    attachments = taiga_service.user_story_attachments.list()
    os.makedirs("attachments", exist_ok=True)
    for attachment in attachments:
        download_url = attachment.url
        filename = attachment.name
        taiga_userstory_id = attachment.object_id

        response = requests.get(download_url, stream=True, timeout=5)
        file_path = os.path.join("attachments", filename)
        with open(file_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        taiga_userstory = taiga_service.user_stories.get(taiga_userstory_id)
        redmine_project = redmine_service.project.get(
            taiga_service.projects.get(taiga_userstory.project).slug
        )
        redmine_issues = redmine_service.issue.filter(
            project_id=redmine_project.id,
            subject=taiga_userstory.subject,
            status_id="*",
        )
    
        logger.debug(
            f"Attachment for Taiga User Story\nSubject: '{taiga_userstory.subject}' (ID: {taiga_userstory.id})\nRedmine Project '{redmine_project.name}' (ID: {redmine_project.id})\nAttachment Name: '{filename}'"
        )

        redmine_issue = redmine_issues[0]

        existing_attachments = getattr(redmine_issue, "attachments", [])
        if any(att.filename == filename for att in existing_attachments):
            logger.warning(
                f"Attachment '{filename}' already exists in Redmine issue '{redmine_issue.subject}' (ID: {redmine_issue.id})."
            )
            continue

        redmine_service.issue.update(
            redmine_issue.id,
            uploads=[{"path": file_path, "filename": filename}],
        )
        logger.info(
            f"Attachment '{filename}' for Taiga issue ID {taiga_userstory_id} migrated to Redmine issue ID {redmine_issue.id} and name '{redmine_issue.subject}'"
        )
    shutil.rmtree("attachments", ignore_errors=True)


def migrate_wiki_attachments(taiga_service, redmine_service):
    """
    Migrate inline image/file attachments in Taiga wiki pages to Redmine.
    """
    os.makedirs("attachments", exist_ok=True)
    for taiga_project in taiga_service.projects.list():
        logger.info(f"Migrating wiki attachments for project: {taiga_project.name}")
        taiga_wiki_pages = taiga_service.wikipages.list(project=taiga_project.id)
        if not taiga_wiki_pages:
            logger.warning(f"No wiki pages found for project: {taiga_project.name}")
            continue

        redmine_project = redmine_service.project.get(taiga_project.slug)
        for taiga_page in taiga_wiki_pages:
            attachments = taiga_page.list_attachments()
            if not attachments:
                logger.warning(
                    f"No attachments found for Taiga wiki page '{taiga_page.slug}'. Skipping attachment migration."
                )
                continue

            redmine_wiki_pages = redmine_service.wiki_page.filter(
                project_id=redmine_project.id, title=taiga_page.slug
            )
            redmine_wiki_pages = [
                page
                for page in redmine_wiki_pages
                if getattr(page, "title", "").lower() == taiga_page.slug.lower()
            ]

            redmine_wiki_page = redmine_wiki_pages[0]

            for attachment in attachments:
                download_url = attachment.url
                filename = attachment.name 
                response = requests.get(download_url, stream=True, timeout=5)
                file_path = os.path.join("attachments", filename)
                with open(file_path, "wb") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                filesize = os.path.getsize(file_path)
                existing_attachments = getattr(redmine_wiki_page, "attachments", [])
                if any(att.filename == filename for att in existing_attachments):
                    logger.warning(
                        f"Attachment '{filename}' already exists in Redmine wiki page '{redmine_wiki_page.title}'."
                    )
                    continue

                logger.debug(
                    f"""Attachment for Taiga Issue
                    Subject: '{redmine_wiki_page.title}'
                    Redmine Project '{redmine_project.name}' (ID: {redmine_project.id})
                    Attachment Name: '{filename}'
                    Filesize: {filesize /1024} KB
                    """
                )   

                redmine_service.wiki_page.update(
                    redmine_wiki_page.title,
                    project_id=redmine_project.id,
                    text=redmine_wiki_page.text,
                    uploads=[{"path": file_path, "filename": filename}],
                )
                logger.info(
                    f"Attachment '{filename}' for Taiga wiki page '{taiga_page.slug}' migrated to Redmine wiki page '{redmine_wiki_page.title}'"
                )
    shutil.rmtree("attachments", ignore_errors=True)


def migrate_comments(taiga_service, redmine_service):
    """
    Migrate comments from Taiga issues to Redmine issues.
    """
    all_redmine_issues = redmine_service.issue.filter(
        status_id="*",
        include = ['journals']
    )
    redmine_issues_map = {
        issue.subject.strip().lower(): issue for issue in all_redmine_issues
    }
    for taiga_issue in taiga_service.issues.list():
        redmine_issue = redmine_issues_map.get(
            taiga_issue.subject.strip().lower()
        )
        taiga_issue_history = taiga_service.history.issue.get(taiga_issue.id)

        if not taiga_issue_history:
            logger.warning(
                f"No comments found for Taiga issue '{taiga_issue.subject}'. Skipping comments migration."
            )
            continue

        if not redmine_issue:
            logger.warning(
                f"Redmine issue for Taiga issue '{taiga_issue.subject}' not found. Skipping comments migration."
            )
            continue
    
        logger.debug(
            f"""Migrating Comments for issue:
            Taiga Issue: {taiga_issue.subject}, ID: {taiga_issue.id}
            Taiga Project: {taiga_issue.project_extra_info['name']}, ID: {taiga_issue.project}
            Redmine Issue: {redmine_issue.subject if redmine_issue else 'Not Found'}, ID: {redmine_issue.id if redmine_issue else 'N/A'}
            Redmine Project: {redmine_issue.project.name if redmine_issue else 'N/A'}, ID: {redmine_issue.project.id if redmine_issue else 'N/A'}"""    
        )
        existing_comments = {
            journal.notes.strip() for journal in redmine_issue.journals if getattr(journal, "notes", None)
        }
        for history in taiga_issue_history:
            if not history["comment"]:
                continue

            if history["comment"].strip() in existing_comments:
                logger.warning(
                    f"Comment trying to migrate already exists in Redmine issue ID {redmine_issue.id}. Skipping."
                )
                continue

            logger.info(
                f"Migrating comments for Taiga issue '{taiga_issue.subject}' to Redmine issue ID {redmine_issue.id}."
            )
            redmine_service.issue.update(
                redmine_issue.id,
                notes=history["comment"],
            )


def link_attachments(taiga_service, redmine_service):
    """
    Link attachments from Taiga issues comments to Redmine issues.
    """

    all_redmine_issues = redmine_service.issue.filter(
        status_id="*",
        include = ['journals']
    )
    redmine_issues_map = {
        issue.subject.strip().lower(): issue for issue in all_redmine_issues
    }

    for taiga_issue in taiga_service.issues.list():
        redmine_issue = redmine_issues_map.get(
            taiga_issue.subject.strip().lower()
        )
        taiga_issue_history = taiga_service.history.issue.get(taiga_issue.id)

        if not redmine_issue:
            logger.warning(
                f"Redmine issue for Taiga issue '{taiga_issue.subject}' not found. Skipping attachment linking."
            )
            continue

        if not taiga_issue_history:
            logger.warning(
                f"No comments found for Taiga issue '{taiga_issue.subject}'. Skipping attachment linking."
            )
            continue
        for history in taiga_issue_history:
            if not history["comment"]:
                continue
            comment = history["comment"]
            original_comment = comment
            matches = re.findall(r"!\[\]\((.*?)\)", comment)

            for match in matches:
                parsed_url = urlparse(match)
                filename = os.path.basename(parsed_url.path)
                escaped_url = re.escape(match)
                comment = re.sub(
                    rf"!\[\]\({escaped_url}\)", f"![]({filename})", comment
                )

            if comment != original_comment:
                for journal in redmine_issue.journals:
                    if journal.notes == original_comment:
                        journal.save(notes=comment)
                        logger.info(
                            f"Updated Redmine issue '{redmine_issue.subject}' (ID: {redmine_issue.id}) with migrated image references in comment."
                        )


def migrate_wiki(taiga_service, redmine_service):
    """
    Migrate wiki pages from Taiga to Redmine.
    """
    for taiga_project in taiga_service.projects.list():
        logger.info(f"Migrating wiki pages for project: {taiga_project.name}")
        redmine_project = redmine_service.project.get(taiga_project.slug)

        taiga_wiki_pages = taiga_service.wikipages.list(project=taiga_project.id)
        if not taiga_wiki_pages:
            logger.warning(f"No wiki pages found for project: {taiga_project.name}")
            continue

        for taiga_page in taiga_wiki_pages:
            existing_wiki_pages = redmine_service.wiki_page.filter(
                project_id=redmine_project.id, title=taiga_page.slug
            )
            page_exists = any(
                getattr(page, "title", "").lower() == taiga_page.slug.lower()
                for page in existing_wiki_pages
            )

            if page_exists:
                logger.warning(
                    f"Wiki page '{taiga_page.slug}' already exists in Redmine. (Taiga Page ID = {taiga_page.id})"
                )
                continue

            content = taiga_page.content
            if not content or content.strip() == "":
                content = "Empty Page"

            new_redmine_wiki_page = redmine_service.wiki_page.new()
            new_redmine_wiki_page.project_id = redmine_project.id
            new_redmine_wiki_page.title = taiga_page.slug
            new_redmine_wiki_page.text = content
            new_redmine_wiki_page.save()
            logger.info(f"Created Redmine wiki page: {new_redmine_wiki_page.title}")


def link_attachments_wiki(taiga_service, redmine_service):
    """
    Migrate inline images in wiki pages from Taiga to Redmine.
    """
    for taiga_project in taiga_service.projects.list():
        logger.info(
            f"Linking inline images for wiki pages in project: {taiga_project.name}"
        )
        redmine_project = redmine_service.project.get(taiga_project.slug)

        taiga_wiki_pages = taiga_service.wikipages.list(project=taiga_project.id)
        if not taiga_wiki_pages:
            logger.warning(f"No wiki pages found for project: {taiga_project.name}")
            continue

        for taiga_page in taiga_wiki_pages:
            redmine_wiki_pages = redmine_service.wiki_page.filter(
                project_id=redmine_project.id, title=taiga_page.slug
            )
            redmine_wiki_pages = [
                page
                for page in redmine_wiki_pages
                if getattr(page, "title", "").lower() == taiga_page.slug.lower()
            ]

            redmine_wiki_page = redmine_wiki_pages[0]

            original_text = redmine_wiki_page.text
            updated_text = original_text
            matches = re.findall(r"!\[\]\((.*?)\)", original_text)
            for match in matches:
                parsed_url = urlparse(match)
                filename = os.path.basename(parsed_url.path)
                escaped_url = re.escape(match)
                updated_text = re.sub(
                    rf"!\[\]\({escaped_url}\)", f"![]({filename})", updated_text
                )

            if updated_text != original_text:
                redmine_service.wiki_page.update(
                    redmine_wiki_page.title,
                    project_id=redmine_project.id,
                    text=updated_text,
                )
                logger.info(
                    f"Updated Redmine wiki page '{redmine_wiki_page.title}' with migrated image references."
                )


def migrate_userstory_tasks(taiga_service, redmine_service):
    """
    Migrate user story tasks from Taiga to Redmine.
    """
    redmine_statuses = {
        status.name.lower(): status.id for status in redmine_service.issue_status.all()
    }
    redmine_users = redmine_service.user.filter(status=1)
    redmine_users_map = {user.mail.lower(): user.id for user in redmine_users}
    all_redmine_issues = redmine_service.issue.filter(
        status_id="*",
    )
    redmine_issues_map = {
        issue.subject.strip().lower(): issue for issue in all_redmine_issues
    }    

    for taiga_project in taiga_service.projects.list():
        logger.info(f"Migrating user story tasks for project: {taiga_project.name}")
        redmine_project = redmine_service.project.get(taiga_project.slug)

        existing_memberships = redmine_service.project_membership.filter(
            project_id=redmine_project.id
        )
        redmine_project_members = [
            membership.user.id for membership in existing_memberships
        ]
    
        taiga_tasks = taiga_service.tasks.list(project=taiga_project.id)
        if not taiga_tasks:
            logger.warning(f"No user stories found for project: {taiga_project.name}")
            continue

        for taiga_task in taiga_tasks:
            detailed_task = taiga_service.tasks.get(taiga_task.id)
            logger.debug(
                f"""Migrating Taiga Task
                Task Subject: {taiga_task.subject}, ID: {taiga_task.id}
                Project: {taiga_project.name}
                User Story ID: {detailed_task.user_story}
                """
            )
            if detailed_task.user_story:
                detailed_user_story = taiga_service.user_stories.get(
                    detailed_task.user_story
                )
                subject = detailed_user_story.subject.strip().lower()
                parent_issue = redmine_issues_map.get(subject)
                if parent_issue and parent_issue.status.name.lower() in ["closed", "resolved"]:
                    logger.warning(
                        f"Skipping assignment for task '{detailed_task.subject}' because parent issue '{subject}' is closed in Redmine."
                    )
                    continue

            existing_task = redmine_service.issue.filter(
                project_id=redmine_project.id, subject=taiga_task.subject
            )
            if existing_task:
                logger.warning(
                    f"Task '{detailed_task.subject}' already exists in Redmine. (Taiga Task ID = {detailed_task.id}, Redmine Task ID = {existing_task[0].id})"
                )
                continue

            assigned_user = detailed_task.assigned_to_extra_info
            assigned_watchers = detailed_task.watchers
            assigned_due_date = detailed_task.due_date

            taiga_status_name = detailed_task.status_extra_info["name"]
            redmine_status_name = TAIGA_TO_REDMINE_STATUS.get(taiga_status_name.lower(), "New")
            redmine_status_id = redmine_statuses.get(redmine_status_name.lower())

            logger.info(
                f"Migrating task: {taiga_task.subject}, project: {taiga_project.name}, user story: {detailed_user_story.subject}, ID: {detailed_task.id}, status: {taiga_status_name}"
            )

            new_task = redmine_service.issue.new()
            new_task.project_id = redmine_project.id
            new_task.subject = detailed_task.subject
            new_task.description = (
                detailed_task.description or "No description provided"
            )
            new_task.status_id = redmine_status_id
            if detailed_task.user_story:
                new_task.parent_issue_id = parent_issue.id
            if assigned_user:
                taiga_assigned_user = taiga_service.users.get(assigned_user["id"])
                redmine_user_id = redmine_users_map.get(
                    taiga_assigned_user.email.lower()
                )
                if redmine_user_id and redmine_user_id in redmine_project_members:
                    new_task.assigned_to_id = redmine_user_id
                elif redmine_user_id:
                    logger.warning(
                        f"Assigned user {taiga_assigned_user.username} exists in Redmine but is not a member of the project {taiga_project.name}. Skipping assignment."
                    )
                else:
                    logger.warning(
                        f"Assigned user {taiga_assigned_user.username} ({taiga_assigned_user.email}) does not exist in Redmine. Skipping."
                    )
            if assigned_watchers:
                watcher_user_ids = []
                for watcher_id in assigned_watchers:
                    taiga_watcher = taiga_service.users.get(watcher_id)
                    redmine_watcher_id = redmine_users_map.get(
                        taiga_watcher.email.lower()
                    )
                    if redmine_watcher_id and redmine_watcher_id in redmine_project_members:
                        watcher_user_ids.append(redmine_watcher_id)
                    elif redmine_watcher_id:
                        logger.warning(
                            f"Watcher {taiga_watcher.username} exists in Redmine but is not a member of the project {taiga_project.name}. Skipping."
                        )
                    else:
                        logger.warning(
                            f"Watcher {taiga_watcher.username} ({taiga_watcher.email}) does not exist in Redmine. Skipping."
                        )
                if watcher_user_ids:
                    new_task.watcher_user_ids = watcher_user_ids
            if assigned_due_date:
                assigned_due_date = datetime.strptime(
                    assigned_due_date, "%Y-%m-%d"
                ).date()
                if assigned_due_date >= datetime.today().date():
                    new_task.due_date = assigned_due_date
            new_task.save()


def update_issue_statuses(taiga_service, redmine_service):
    """
    Update issue statuses in Redmine based on Taiga statuses for all projects and issues.
    """
    redmine_statuses = {
        status.name.lower(): status.id for status in redmine_service.issue_status.all()
    }

    for taiga_project in taiga_service.projects.list():
        logger.info(f"Updating issue statuses for project: {taiga_project.name}")
        redmine_project = redmine_service.project.get(taiga_project.slug)

        taiga_issues = taiga_service.issues.list(project=taiga_project.id)
        if not taiga_issues:
            logger.warning(f"No issues found for project: {taiga_project.name}")
            continue

        for taiga_issue in taiga_issues:
            taiga_status_name = taiga_issue.status_extra_info["name"]
            redmine_status_name = TAIGA_TO_REDMINE_STATUS.get(
                taiga_status_name.lower(), "new"
            )
            redmine_status_id = redmine_statuses.get(redmine_status_name.lower())

            redmine_issues = redmine_service.issue.filter(
                project_id=redmine_project.id,
                subject=taiga_issue.subject,
                status_id="*",
            )
            if not redmine_issues:
                logger.warning(
                    f"Redmine issue for Taiga issue '{taiga_issue.subject}' not found. Skipping."
                )
                continue

            redmine_issue = redmine_issues[0]
            logger.debug(
                f"Taiga Issue: {taiga_issue.subject}, Taiga Status: {taiga_status_name}, Redmine Status: {redmine_status_name}"
            )
            if redmine_issue.status.id != redmine_status_id:
                logger.info(
                    f"Updating Redmine issue '{redmine_issue.subject}' (ID: {redmine_issue.id}) status from {redmine_issue.status} to {redmine_status_name}."
                )
                redmine_service.issue.update(
                    redmine_issue.id,
                    status_id=redmine_status_id,
                )


def temp_admin_status_project(taiga_service, redmine_service):
    """
    Temporarily make project members admins in their respective Redmine projects.
    """
    redmine_roles = redmine_service.role.all()
    redmine_roles_map = {role.name.lower(): role.id for role in redmine_roles}

    for taiga_project in taiga_service.projects.list():
        logger.info(f"Providing temporary admin status: {taiga_project.name}")
        redmine_project = redmine_service.project.get(taiga_project.slug)
        memberships = redmine_project.memberships
        for membership in memberships:
            redmine_user_id = membership.user.id
            if not redmine_user_id:
                logger.warning(
                    f"{membership.user.username} does not exist in Redmine. Skipping."
                )
                continue
            roles = membership.roles
            if roles[0].name.lower() == "admiral":
                logger.warning(
                    f"{membership.user.name} already has admin status in Redmine project {taiga_project.name}. Skipping."
                )
                continue

            logger.info(
                f"Updating {membership.user.name} with temporary admin status in Redmine project {taiga_project.name}."
            )
            redmine_service.project_membership.update(
                membership.id,
                role_ids=[roles[0].id, redmine_roles_map.get("admiral")],
            )


def edit_home_wiki_page(taiga_service, redmine_service):
    """
    Edit the home wiki page in Redmine to include a link to the Taiga project.
    """
    for taiga_project in taiga_service.projects.list():
        logger.info(f"Editing home wiki page for project: {taiga_project.name}")
        redmine_project = redmine_service.project.get(taiga_project.slug)

        pages = redmine_service.wiki_page.filter(
            project_id=redmine_project.id
        )

        page_titles = [page.title.lower() for page in pages]

        if 'wiki' not in page_titles:
            home_page = redmine_service.wiki_page.new()
            home_page.project_id = redmine_project.id
            home_page.title = "Wiki"
            home_page.text = "-"
            home_page.save()
        else:
            logger.warning(
                f"Home wiki page already exists for project: {taiga_project.name}"
            )

        redmine_wiki_pages = redmine_project.wiki_pages
        for page in redmine_wiki_pages:
            if page.title != 'Wiki':
                redmine_service.wiki_page.update(
                    page.title,
                    project_id=redmine_project.id,
                    text=page.text,
                    parent_title = "Wiki"
                ) 

        content_line = f"Link to project: \n{{{{child_pages}}}}"

        index_page = redmine_service.wiki_page.get(
            'Wiki', project_id=redmine_project.id
        )
        index_page.text = content_line
        index_page.save()


def migrate_user_story_comments(taiga_service, redmine_service):
    """
    Migrate comments from Taiga user stories to Redmine issues.
    """
    all_redmine_issues = redmine_service.issue.filter(
        status_id="*",
        include = ['journals']
    )
    redmine_issues_map = {
        issue.subject.strip().lower(): issue for issue in all_redmine_issues
    }
    
    for taiga_userstory in taiga_service.user_stories.list():
        redmine_issue = redmine_issues_map.get(
            taiga_userstory.subject.strip().lower()
        )
        taiga_userstory_history = taiga_service.history.user_story.get(taiga_userstory.id)

        if not taiga_userstory_history:
            logger.warning(
                f"No comments found for Taiga user story '{taiga_userstory.subject}'. Skipping comments migration."
            )
            continue

        if not redmine_issue:
            logger.warning(
                f"Redmine issue for Taiga user story '{taiga_userstory.subject}' not found. Skipping comments migration."
            )
            continue

        logger.debug(
            f"""Migrating Comments for user story:
            Taiga User Story: {taiga_userstory.subject}, ID: {taiga_userstory.id}
            Taiga Project: {taiga_userstory.project_extra_info['name']}, ID: {taiga_userstory.project}
            Redmine Issue: {redmine_issue.subject if redmine_issue else 'Not Found'}, ID: {redmine_issue.id if redmine_issue else 'N/A'}
            Redmine Project: {redmine_issue.project.name if redmine_issue else 'N/A'}, ID: {redmine_issue.project.id if redmine_issue else 'N/A'}"""
        )

        existing_comments = {
            journal.notes.strip() for journal in redmine_issue.journals if getattr(journal, "notes", None)
        }
        
        for history in taiga_userstory_history:
            if not history["comment"]:
                continue

            if history["comment"].strip() in existing_comments:
                logger.warning(
                    f"Comment trying to migrate already exists in Redmine issue ID {redmine_issue.id}. Skipping."
                )
                continue

            logger.info(
                f"Migrating comments for Taiga issue '{taiga_userstory.subject}' to Redmine issue ID {redmine_issue.id}."
            )
            redmine_service.issue.update(
                redmine_issue.id,
                notes=history["comment"],
            )


def migrate_issues_by_project(taiga_service, redmine_service, taiga_project_name):
    """
    Migrate issues for a specific Taiga project to Redmine.
    """
    redmine_priorities = {
        priority.name: priority.id
        for priority in redmine_service.enumeration.filter(resource="issue_priorities")
    }
    redmine_trackers = {
        tracker.name: tracker.id for tracker in redmine_service.tracker.all()
    }
    redmine_statuses = {
        status.name.lower(): status.id for status in redmine_service.issue_status.all()
    }
    redmine_users = redmine_service.user.filter(status=1)
    redmine_users_map = {user.mail.lower(): user.id for user in redmine_users}

    taiga_project = next(
        (p for p in taiga_service.projects.list() if p.name == taiga_project_name), None
    )
    if not taiga_project:
        logger.warning(f"Taiga project '{taiga_project_name}' not found.")
        return
    
    redmine_project = redmine_service.project.get(taiga_project.slug)
    existing_memberships = redmine_service.project_membership.filter(
        project_id=redmine_project.id
    )
    redmine_project_members = [
        membership.user.id for membership in existing_memberships
    ]
    
    taiga_issues = taiga_service.issues.list(project=taiga_project.id)
    if not taiga_issues:
        logger.warning(f"No issues found for project: {taiga_project.name}")
        return

    for taiga_issue in taiga_issues:
        detailed_issue = taiga_service.issues.get(taiga_issue.id)
        logger.debug(
            f"""Migrating Taiga Issue
            Issue Subject: {taiga_issue.subject}, ID: {taiga_issue.id}
            Project: {taiga_project.name}
            """
        )
        existing_issue = redmine_service.issue.filter(
            project_id=redmine_project.id, subject=taiga_issue.subject
        )
        if existing_issue:
            logger.warning(
                f"Issue '{detailed_issue.subject}' already exists in Redmine. (Taiga Issue ID = {detailed_issue.id}, Redmine Issue ID = {existing_issue[0].id})"
            )
            continue

        detailed_issue = taiga_service.issues.get(taiga_issue.id)
        assigned_user = detailed_issue.assigned_to_extra_info
        assigned_watchers = detailed_issue.watchers
        assigned_due_date = detailed_issue.due_date

        taiga_severities = taiga_service.severities.list(project=taiga_project.id)
        severity_id_to_name = {s.id: s.name for s in taiga_severities}
        taiga_severity = taiga_issue.severity
        taiga_severity_name = severity_id_to_name.get(taiga_severity, "Normal")
        redmine_priority_name = TAIGA_TO_REDMINE_PRIORITY.get(taiga_severity_name)
        redmine_priority_id = redmine_priorities.get(redmine_priority_name)

        taiga_types = taiga_service.issue_types.list(project=taiga_project.id)
        type_id_to_name = {t.id: t.name for t in taiga_types}
        taiga_type_name = type_id_to_name.get(taiga_issue.type, "Bug")
        redmine_tracker_name = TAIGA_TO_REDMINE_TRACKER.get(taiga_type_name, "Bug")
        redmine_tracker_id = redmine_trackers.get(redmine_tracker_name)

        taiga_status_name = taiga_issue.status_extra_info["name"]
        redmine_status_name = TAIGA_TO_REDMINE_STATUS.get(taiga_status_name.lower(), "new")
        redmine_status_id = redmine_statuses.get(redmine_status_name.lower())

        logger.info(
            f"Migrating issue: {taiga_issue.subject}, project: {taiga_project.name}, taiga issue id: {taiga_issue.id}, status: {taiga_status_name}"
        )

        new_redmine_issue = redmine_service.issue.new()
        new_redmine_issue.project_id = redmine_project.id
        new_redmine_issue.subject = detailed_issue.subject
        new_redmine_issue.description = (
            detailed_issue.description or "No description provided"
        )
        new_redmine_issue.priority_id = redmine_priority_id
        new_redmine_issue.tracker_id = redmine_tracker_id
        new_redmine_issue.status_id = redmine_status_id

        if assigned_user:
            taiga_assigned_user = taiga_service.users.get(assigned_user["id"])
            redmine_user_id = redmine_users_map.get(
                taiga_assigned_user.email.lower()
            )
            if redmine_user_id and redmine_user_id in redmine_project_members:
                new_redmine_issue.assigned_to_id = redmine_user_id
            elif redmine_user_id:
                logger.warning(
                    f"Assigned user {taiga_assigned_user.username} exists in Redmine but is not a member of the project {taiga_project.name}. Skipping assignment."
                )
            else:
                logger.warning(
                    f"Assigned user {taiga_assigned_user.username} ({taiga_assigned_user.email}) does not exist in Redmine. Skipping."
                )
        if assigned_watchers:
            watcher_user_ids = []
            for watcher_id in assigned_watchers:
                taiga_watcher = taiga_service.users.get(watcher_id)
                redmine_watcher_id = redmine_users_map.get(
                    taiga_watcher.email.lower()
                )
                if redmine_watcher_id and redmine_watcher_id in redmine_project_members:
                    watcher_user_ids.append(redmine_watcher_id)
                elif redmine_watcher_id:
                    logger.warning(
                        f"Watcher {taiga_watcher.username} exists in Redmine but is not a member of the project {taiga_project.name}. Skipping."
                    )
                else:
                    logger.warning(
                        f"Watcher {taiga_watcher.username} ({taiga_watcher.email}) does not exist in Redmine. Skipping."
                    )
            if watcher_user_ids:
                new_redmine_issue.watcher_user_ids = watcher_user_ids
        if assigned_due_date:
            assigned_due_date = datetime.strptime(
                assigned_due_date, "%Y-%m-%d"
            ).date()
            if assigned_due_date >= datetime.today().date():
                new_redmine_issue.due_date = assigned_due_date
        new_redmine_issue.save()
        logger.info(f"Created Redmine issue: {new_redmine_issue.subject}")
        migrate_comments_by_issue(taiga_service, redmine_service, taiga_issue.id, new_redmine_issue.id)


def migrate_comments_by_issue(taiga_service, redmine_service, taiga_issue_id, redmine_issue_id):
    """
    Migrate comments from a specific Taiga issue to a specific Redmine issue.
    """
    taiga_issue = taiga_service.issues.get(taiga_issue_id)
    redmine_issue = redmine_service.issue.get(redmine_issue_id)

    if not taiga_issue or not redmine_issue:
        logger.warning(
            f"Taiga issue ID {taiga_issue_id} or Redmine issue ID {redmine_issue_id} not found."
        )
        return

    taiga_issue_history = taiga_service.history.issue.get(taiga_issue.id)
    if not taiga_issue_history:
        logger.warning(f"No comments found for Taiga issue '{taiga_issue.subject}'.")
        return

    existing_comments = {
        journal.notes.strip() for journal in redmine_issue.journals if getattr(journal, "notes", None)
    }

    for history in taiga_issue_history:
        if not history["comment"]:
            continue

        if history["comment"].strip() in existing_comments:
            logger.warning(
                f"Comment already exists in Redmine issue ID {redmine_issue.id}. Skipping."
            )
            continue

        logger.info(
            f"Migrating comment for Taiga issue '{taiga_issue.subject}' to Redmine issue ID {redmine_issue.id}."
        )
        redmine_service.issue.update(
            redmine_issue.id,
            notes=history["comment"],
        )