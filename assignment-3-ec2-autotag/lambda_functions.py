import time
import boto3
from datetime import datetime, timezone

ec2 = boto3.client("ec2")
cloudtrail = boto3.client("cloudtrail")

def get_instance_owner(instance_id):
    """Bonus: Extract the IAM user/role that launched the instance from CloudTrail."""
    # CloudTrail management events can take a few seconds to appear after instance state changes
    for attempt in range(3):
        try:
            response = cloudtrail.lookup_events(
                LookupAttributes=[
                    {"AttributeKey": "ResourceName", "AttributeValue": instance_id}
                ],
                MaxResults=10
            )
            for event in response.get("Events", []):
                if event.get("EventName") == "RunInstances":
                    return event.get("Username", "Unknown")
        except Exception as e:
            print(f"CloudTrail lookup attempt {attempt + 1} error: {e}")

        if attempt < 2:
            time.sleep(5)

    return "Unknown"

def lambda_handler(event, context):
    print(f"Received EventBridge event: {event}")

    detail = event.get("detail", {})
    instance_id = detail.get("instance-id")
    state = detail.get("state")

    if not instance_id:
        raise ValueError("No instance-id found in EventBridge event detail.")

    launch_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    owner = get_instance_owner(instance_id)

    tags = [
        {"Key": "LaunchDate", "Value": launch_date},
        {"Key": "Environment", "Value": "Dev-Automation"},
        {"Key": "Owner", "Value": owner}
    ]

    ec2.create_tags(
        Resources=[instance_id],
        Tags=tags
    )

    print(f"SUCCESS: Tagged instance {instance_id} (State: {state}) with {tags}")

    return {
        "instance_id": instance_id,
        "state": state,
        "applied_tags": tags
    }
