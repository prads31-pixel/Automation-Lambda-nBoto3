import boto3
from datetime import datetime, timezone, timedelta

s3 = boto3.client("s3")

BUCKET_NAME = "YOUR-BUCKET-NAME"

# TESTING: Set to timedelta(minutes=2) to test with recently uploaded files.
# FINAL SUBMISSION: Change back to timedelta(days=30).
RETENTION_PERIOD = timedelta(days=30)


def lambda_handler(event, context):
    now_utc = datetime.now(timezone.utc)
    cutoff_time = now_utc - RETENTION_PERIOD

    paginator = s3.get_paginator("list_objects_v2")
    pages = paginator.paginate(Bucket=BUCKET_NAME)

    deleted_keys = []
    retained_keys = []

    print(f"Starting cleanup for bucket: {BUCKET_NAME}")
    print(f"Current UTC time: {now_utc.isoformat()} | Cutoff time: {cutoff_time.isoformat()}")

    for page in pages:
        contents = page.get("Contents", [])
        for obj in contents:
            key = obj["Key"]
            last_modified = obj["LastModified"]  # Timezone-aware UTC datetime from Boto3

            if last_modified < cutoff_time:
                s3.delete_object(Bucket=BUCKET_NAME, Key=key)
                deleted_keys.append(key)
                print(f"DELETED: {key} (LastModified: {last_modified.isoformat()})")
            else:
                retained_keys.append(key)
                print(f"RETAINED: {key} (LastModified: {last_modified.isoformat()})")

    summary = {
        "bucket": BUCKET_NAME,
        "deleted_count": len(deleted_keys),
        "deleted_objects": deleted_keys,
        "retained_count": len(retained_keys)
    }
    print(f"Cleanup complete: {summary}")
    return summary
