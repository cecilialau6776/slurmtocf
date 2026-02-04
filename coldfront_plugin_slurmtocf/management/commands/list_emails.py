import logging
import sys

from coldfront.core.project.models import (
    Project,
    ProjectStatusChoice,
    ProjectUser,
    ProjectUserStatusChoice,
)
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)

UserModel = get_user_model()


class Command(BaseCommand):
    help = "Output a list of active users' email addresses"

    def add_arguments(self, parser):
        parser.add_argument("-o", "--output", help="Output file path. Will overwrite an existing file.")
        parser.add_argument("--no-project-name", action="store_true")
        parser.add_argument(
            "--separator",
            help="Separator to use for list. Default with project names is comma(,) and newline without project names.",
            dest="sep",
        )

    def handle(self, *args, **options):
        # verbosity = int(options["verbosity"])
        no_project_name = options["no_project_name"]
        filename = options["output"]
        if options["sep"]:
            sep = options["sep"]
        elif no_project_name:
            sep = "\n"
        else:
            sep = ","
        if options["output"]:
            output = open(filename, "w")
        else:
            output = sys.stdout

        active_project = ProjectStatusChoice.objects.get(name="Active")
        active = ProjectUserStatusChoice.objects.get(name="Active")

        projects = {}
        # get project id list
        for project in Project.objects.filter(status=active_project).select_related():
            projects[project.id] = {}
            projects[project.id]["title"] = project.title
            projects[project.id]["users"] = []
            for project_user in ProjectUser.objects.filter(project_id=project.id, status=active).select_related():
                projects[project.id]["users"].append(project_user.user.email)

        if no_project_name:
            unique_emails = set()
            for pid in projects:
                unique_emails.update(projects[pid]["users"])
            print(sep.join(unique_emails), file=output)
        else:
            for pid in projects:
                if len(projects[pid]["users"]) == 0:
                    continue
                print(f"[{projects[pid]['title']}]", file=output)
                email_list_string = sep.join(projects[pid]["users"])
                print(f"emails = {email_list_string}", file=output)
                print(file=output)
