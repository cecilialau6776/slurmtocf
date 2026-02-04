import configparser
import logging
import subprocess

from coldfront.core.allocation.models import AllocationAttributeType, AttributeType
from coldfront.core.field_of_science.models import FieldOfScience
from coldfront.core.project.models import (
    Project,
    ProjectStatusChoice,
    ProjectUser,
    ProjectUserRoleChoice,
    ProjectUserStatusChoice,
)
from coldfront.core.resource.models import AttributeType as RAT
from coldfront.core.resource.models import (
    Resource,
    ResourceAttribute,
    ResourceAttributeType,
    ResourceType,
)
from coldfront.core.user.models import User
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.shortcuts import get_object_or_404
from openpyxl import load_workbook

from coldfront_plugin_slurmtocf.utils import (
    create_allocation,
    get_pi,
    import_users,
    load_snow_data,
)

logger = logging.getLogger(__name__)

UserModel = get_user_model()


class Command(BaseCommand):
    help = "Import project info"

    def add_arguments(self, parser):
        parser.add_argument(
            "ini",
            help="Path to account.db (ini file) to import.",
        )
        parser.add_argument(
            "snow",
            help='Path to snow information to import. The sheet containing data should be named "Page 1"',
        )
        parser.add_argument("cluster_name", help="Name of the cluster.")
        parser.add_argument("--skip-users", action="store_true")
        parser.add_argument("--skip-projects", action="store_true")

    def handle(self, *args, **options):
        verbosity = int(options["verbosity"])
        skip_users = options["skip_users"]
        skip_projects = options["skip_projects"]
        config = configparser.ConfigParser()
        config.read(options["ini"])
        snow_data = load_workbook(filename=options["snow"], read_only=True)["Page 1"]
        snow_data = load_snow_data(snow_data)
        # self.stdout.write(f"{config.sections()}")

        # Get or create slurm resource
        slurm, created = Resource.objects.get_or_create(
            name="slurm", resource_type=ResourceType.objects.get(name="Cluster")
        )
        text = RAT.objects.get(name="Text")
        qos_list, created = ResourceAttributeType.objects.get_or_create(
            attribute_type=text, name="qos_list"
        )
        qoses = subprocess.getoutput(
            "sacctmgr show qos --parsable | awk -F'|' '/cluster/{print $1}'"
        ).split("\n")
        qoses = ",".join(qoses)
        ResourceAttribute.objects.get_or_create(
            value=qoses, resource=slurm, resource_attribute_type=qos_list
        )
        ResourceAttribute.objects.get_or_create(
            value=options["cluster_name"],
            resource=slurm,
            resource_attribute_type=ResourceAttributeType.objects.get(
                name="slurm_cluster"
            ),
        )
        slurm_qos, created = AllocationAttributeType.objects.get_or_create(
            attribute_type=AttributeType.objects.get(name="Attribute Expanded Text"),
            name="slurm_qos",
            is_private=True,
        )

        pusc_active = ProjectUserStatusChoice.objects.get(name="Active")

        users = set()
        projects = set()
        # Read in all users and import them
        for account in config["accounts"]["list"].split(" "):
            projects.add(account)
            if "users" in config[account]:
                for user in config[account]["users"].split(" "):
                    if user != "":
                        users.add(user)
        if not skip_users:
            import_users(users, self.stdout)

        # Create each project, association, and add users to both
        # projects.remove("unsorted")
        if not skip_projects:
            for account in projects:
                users = None
                pi = None
                if "users" in config[account]:
                    users = []
                    for username in config[account]["users"].split(" "):
                        try:
                            user = get_object_or_404(User, username=username)
                            users.append(user)
                        except:
                            continue
                    review = False
                    if "sponsor" in config[account]:
                        pi = config[account]["sponsor"]
                        try:
                            pi = User.objects.get(username=pi)
                        except:
                            pi = User.objects.get(username="root")
                            review = True
                    else:
                        pi = get_pi(config[account]["users"].split(" "))
                        try:
                            pi = User.objects.get(username=pi)
                        except:
                            pi = User.objects.get(username="root")
                            review = True
                        if pi is None:
                            pi = User.objects.get(username="root")
                            review = True

                    desc = ""
                    if "descr" in config[account]:
                        desc = config[account]["descr"]
                        if desc.isnumeric():
                            review = True
                        if desc.lower() in snow_data:
                            name = snow_data[desc]["pi"]
                            desc = snow_data[desc]["description"]
                            user = get_object_or_404(
                                User,
                                first_name=name.split(" ")[0],
                                last_name=name.split(" ")[-1],
                            )
                            if user is not None:
                                pi = user
                                print(f"chom: {user}")

                    status = ProjectStatusChoice.objects.get(name="Active")
                    if "expire" in config[account] and config[account]["expire"] == "1":
                        status = ProjectStatusChoice.objects.get(name="Archived")

                project = None
                if pi is None:
                    pi = User.objects.get(username="root")
                    review = True
                try:
                    project = Project.objects.filter(title=account).get()
                    project.pi = pi
                    project.description = desc
                    project.status = status
                    project.force_review = review
                except:
                    project = Project(
                        field_of_science=FieldOfScience.objects.get(
                            description="Other"
                        ),
                        title=account,
                        pi=pi,
                        description=desc,
                        status=status,
                        force_review=review,
                        requires_review=True,
                    )
                if project is not None:
                    project.save()
                    if users is not None:
                        for user in users:
                            role = (
                                ProjectUserRoleChoice.objects.get(name="Manager")
                                if pi is not None
                                and pi.username != "root"
                                and user.username == pi.username
                                else ProjectUserRoleChoice.objects.get(name="User")
                            )
                            puser = None
                            try:
                                puser = ProjectUser.objects.get(
                                    user=user, project=project
                                )
                            except:
                                puser = ProjectUser.objects.create(
                                    user=user,
                                    project=project,
                                    role=role,
                                    status=pusc_active,
                                )
                            puser.status = pusc_active
                            puser.role = role
                            puser.save()
                    if "qos" in config[account]:
                        qos = config[account]["qos"]
                    else:
                        qos = None
                    create_allocation(project, slurm, users, qos, slurm_qos)
        pus = ProjectUser.objects.filter(
            project=Project.objects.get(title="rc-admins")
        ).select_related("user")
        for pu in pus:
            pu.user.is_staff = True
            pu.user.is_superuser = True
            pu.user.save()
        User.objects.filter(username__contains="nopriv").update(
            is_staff=False, is_superuser=False
        )


# if sponsor field set, is pi
# assign jen to to projects with more than one non student account

# desc: if nothing, ""
# desc: zammad ticket number: zammad ticket number, both review flags
# desc: snow review number: grab data from...???
# desc: sctask is snow review number
