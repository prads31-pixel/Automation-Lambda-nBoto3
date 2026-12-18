import boto3
from datetime import datetime, timezone, timedelta

ec2 = boto3.client("ec2")

VOLUME_ID = "vol-01cb9805686fe83c3"
TAG_KEY = "CreatedBy"
TAG_VALUE = "Lambda-Backup"

# TESTING: Set to timedelta(minutes=2) to verify old snapshot cleanup.
# FINAL SUBMISSION: Change back to timedelta(days=30).
RETENTION_PERIOD = timedelta(minutes=2)

def lambda_handler(event, context):
    now_utc = datetime.now(timezone.utc)
    cutoff_time = now_utc - RETENTION_PERIOD
    timestamp_str = now_utc.strftime("%Y-%m-%d-%H-%M-%S")

    # 1. Create a new snapshot and apply tags immediately via TagSpecifications
    snapshot = ec2.create_snapshot(
        VolumeId=VOLUME_ID,
        Description=f"Automated backup of {VOLUME_ID} at {timestamp_str} UTC",
        TagSpecifications=[
            {
                "ResourceType": "snapshot",
                "Tags": [
                    {"Key": TAG_KEY, "Value": TAG_VALUE},
                    {"Key": "Name", "Value": f"Backup-{VOLUME_ID}-{timestamp_str}"}
                ]
            }
        ]
    )
    created_snapshot_id = snapshot["SnapshotId"]
    print(f"CREATED SNAPSHOT: {created_snapshot_id} for volume {VOLUME_ID}")

    # 2. List snapshots owned by this account with the CreatedBy=Lambda-Backup tag
    paginator = ec2.get_paginator("describe_snapshots")
    pages = paginator.paginate(
        OwnerIds=["self"],
        Filters=[
            {"Name": f"tag:{TAG_KEY}", "Values": [TAG_VALUE]}
        ]
    )

    deleted_snapshots = []
    retained_snapshots = []

    for page in pages:
        for snap in page.get("Snapshots", []):
            snap_id = snap["SnapshotId"]
            start_time = snap["StartTime"]  # Timezone-aware UTC datetime

            # Skip the snapshot we just created in this execution
            if snap_id == created_snapshot_id:
                retained_snapshots.append(snap_id)
                continue

            if start_time < cutoff_time:
                ec2.delete_snapshot(SnapshotId=snap_id)
                deleted_snapshots.append(snap_id)
                print(f"DELETED OLD SNAPSHOT: {snap_id} (StartTime: {start_time.isoformat()})")
            else:
                retained_snapshots.append(snap_id)
                print(f"RETAINED SNAPSHOT: {snap_id} (StartTime: {start_time.isoformat()})")

    result = {
        "volume_id": VOLUME_ID,
        "created_snapshot": created_snapshot_id,
        "deleted_snapshots": deleted_snapshots,
        "retained_snapshots": retained_snapshots
    }
    print(f"Execution summary: {result}")
    return result
