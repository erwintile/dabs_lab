import sys
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.jobs import JobSettings, PauseStatus

def read_exclusions(path="exclude.txt"):
    with open(path) as f:
        return [line.strip() for line in f
                if line.strip() and not line.lstrip().startswith("#")]

def main():
    # Reads DATABRICKS_HOST, DATABRICKS_CLIENT_ID, DATABRICKS_CLIENT_SECRET from env
    w = WorkspaceClient()
    failed = False
    for name in read_exclusions():
        matches = list(w.jobs.list(name=name))
        if len(matches) != 1:
            print(f"ERROR: '{name}' matched {len(matches)} jobs")
            failed = True
            continue
        job_id = matches[0].job_id
        trigger = w.jobs.get(job_id=job_id).settings.trigger
        if trigger is None:
            print(f"SKIP '{name}': no trigger configured")
            continue
        trigger.pause_status = PauseStatus.PAUSED
        w.jobs.update(job_id=job_id, new_settings=JobSettings(trigger=trigger))
        print(f"PAUSED '{name}' ({job_id})")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())