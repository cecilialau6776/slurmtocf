import logging
import os
import sys

from coldfront.core.allocation.models import (
    Allocation,
    AllocationAttribute,
    AllocationAttributeType,
    AllocationStatusChoice,
    AllocationUser,
    AllocationUserStatusChoice,
)
from coldfront_plugin_ldap_custom_mapping.utils import LDAPCustomMapping
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist

logger = logging.getLogger(__name__)
UserModel = get_user_model()


def load_snow_data(ws):
    data = {}
    for row in ws.rows:
        data[row[0].value.lower()] = {
            "pi": row[11].value.split(",")[0].strip(),
            "description": row[8].value,
        }
    return data


def is_student(username):
    return any(char.isdigit() for char in username)


def get_pi(usernames):
    if len(usernames) == 1:
        return usernames[0]
    usernames = list(filter(lambda x: not is_student(x), usernames))
    if len(usernames) == 1:
        return usernames[0]
    else:
        return None


def create_allocation(project, slurm, users, qos, slurm_qos):
    alloc = None
    try:
        alloc = Allocation.objects.get(project=project)
    except ObjectDoesNotExist:
        status = (
            AllocationStatusChoice.objects.get(name="Active")
            if project.status.name == "Active"
            else AllocationStatusChoice.objects.get(name="Expired")
        )
        alloc = Allocation(project=project, status=status)
        alloc.save()
    alloc.resources.add(slurm)
    alloc.save()
    if qos is not None:
        sqos, screated = AllocationAttribute.objects.get_or_create(
            allocation_attribute_type=slurm_qos, allocation=alloc, value=qos
        )
        sus, created = AllocationAttribute.objects.get_or_create(
            allocation_attribute_type=AllocationAttributeType.objects.get(name="slurm_user_specs"),
            allocation=alloc,
        )
        if created:
            sus.value = f"QOS='+{qos}'"
        else:
            sus.value = f"{sus.value[0:-1]},+{qos}'"
        sus.save()
    sam, created = AllocationAttribute.objects.get_or_create(
        allocation_attribute_type=AllocationAttributeType.objects.get(name="slurm_account_name"),
        allocation=alloc,
    )
    sam.value = project.title
    sam.save()
    if users is not None:
        active = AllocationUserStatusChoice.objects.get(name="Active")
        for user in users:
            auser, created = AllocationUser.objects.get_or_create(user=user, allocation=alloc, status=active)


def import_users(usernames, stdout):
    bad_users = set()
    stdout.write(f"{usernames}")
    # raise Exception()
    for username in usernames:
        try:
            user_dict_list = LDAPCustomMapping(username, "username").search_a_user(username, "username")
            stdout.write(f"{user_dict_list}")
            if len(user_dict_list) == 0:
                bad_users.add(username)
                stdout.write(f"{username}")
            else:
                user, created = UserModel._default_manager.get_or_create(**{UserModel.USERNAME_FIELD: username})
                ud = user_dict_list[0]
                user.first_name = ud["first_name"]
                user.last_name = ud["last_name"]
                user.email = ud["email"]
                user.save()
        except IndexError:
            exc_type, exc_obj, exc_tb = sys.exc_info()
            stdout.write(f"{username} failed to map.")
            fname = os.path.split(exc_tb.tb_frame.f_code.co_filename)[1]
            stdout.write(f"\t{fname}:{exc_tb.tb_lineno}")
            bad_users.add(username)

    stdout.write(f"{bad_users}")
