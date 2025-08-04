  # PM-Migration

  

This will provide the means to migrate between Taiga and Redmine.

  

## Requisites

- Docker and Docker compose must be installed on your system.

- Make sure that a local instance of Taiga is running in Docker on port **9000**.

- Make sure that a local instance of Redmine is running in Docker on port **3000**.

- Account with admin privileges for both Taiga and Redmine.


  
## Pre-Migration

- Users that are not to be migrated needs to be setup as non-active users in the Taiga superadmin panel.
	- Navigate to the superadmin panel, ``http://your.taiga.url/admin/``.
	- Login to the panel.
	- Click on the users tab.
	- Find users based on name or email.
	- Click on `is_active` checkbox to toggle their status.
	- Active users will be migrated, non-active users will not be migrated.
- Enable creation of new issues with custom status in Redmine.
	- Navigate to ``http://your.redmine.url/admin/``.
	- Click on Workflows.
	- Select `product owner` for role and `all` for trackers.
	- Enable all checkboxes for *New Issue*.
- A new tracker needs to be made to track User Story in Redmine.
	- Navigate to  ``http://your.redmine.url/admin/``
	- Click on Trackers.
	- Click on New tracker.
	- Create a new tracker with name **User Story** with default settings.
- New Statuses need to be made to match the statuses in Taiga.
	- Navigate to ``http://your.redmine.url/admin/``
	- Click on issue statuses.
	- Create a new status with name `Postponed`.
	- Create a new status with name `Ready for test`.
	- Navigate to the Trackers page and create a new tracker with name of your choice (eg: Task).
	- Navigate to the Worlflow page and select `all` roles and the tracker which was just made.
	- Edit the workflow and enable the row and columns of the new statuses which was made.

## Post-Migration

- After migration, users will receive an email containing their new password.

- Logging in for the first time, users will receive a prompt to change the password.

  
  
## Installation

  

```sh
pip  install  -r  requirements.txt

```

  

## Environment variables

  

Set the following environment variables in the shell,

  
| Name            | Type   | Default | Description                                        |
|-----------------|--------|---------|----------------------------------------------------|
| TAIGA_USERNAME  | string | (base)  | The username used to authenticate with Taiga.      |
| TAIGA_PASSWORD  | string | (base)  | The password used to authenticate with Taiga.      |
| REDMINE_API_KEY | string | (base)  | Redmine API key used to connect to Redmine instance. |
| REDMINE_HOST    | string | (base)  | Base URL of the Redmine instance (e.g., http://localhost:9000).|
| TAIGA_HOST      | string | (base)  | Base URL of the Taiga instance (e.g., http://localhost:9000). |


  

## Run
Navigate to folder \src and run ``main.py``
```sh

cd  src/

python  main.py

```
