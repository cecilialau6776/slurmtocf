# slurmtocf

A [ColdFront](https://coldfront.readthedocs.io/en/latest/) plugin for internal Research Computing use. Adds a command to import information from `account.db` and `snow.xlsx`. Also reads a signal to ensure QOS is properly set.

`account.db` is an ini file and used to be our source of truth for Slurm, and `snow.xlsx` was a dump of other data.

> [!WARNING]
> This plugin was never intended for use outside of Research Computing.
> It has been published for reference only.

## Configuration
Add the following to ColdFront's [local settings](https://coldfront.readthedocs.io/en/latest/config/#configuration-files):

```
INSTALLED_APPS += ["coldfront_plugin_slurmtocf"]
```

## Usage

## Synopsis
**coldfront import** ini snow cluster_name [--skip-users] [--skip-projects] |
**coldfront import** --version

### Required Parameters

ini

:   Path to the ini database file (accounts.db)

snow

:   Path to the snow data Excel file (snow_data.xlsx). Must be saved as a file from Excel 2010 or before. (File -> Save as -> Excel 2007-365 (.xlsx))

cluster_name

:   Name of the cluster as seen in slurm.conf

### Options

--version

:   Prints out the version and exits.

## Details

PI: If there is only one user in the account, that user is assigned to be the PI. If there is only one user with no numerics in their username (presumably a non-student user), that user is assigned PI. Otherwise, the PI is set to `root`.

Snow data: Description and PI are imported from snow data if the the ini file has a snow ticket number in its description. If there are multiple PIs (comma seperated), the first is used. To find the correct user, a query is created that searches for first and last name. First and last name are the first and last elements respectively of the space-separated name. If no user is returned from this search, the PI is set as described above.
