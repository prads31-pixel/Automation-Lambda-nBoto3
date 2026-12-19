import boto3
from datetime import datetime, timezone

ec2 = boto3.client("ec2")

SOURCE_VOLUME_ID = "vol-01cb9805686fe83c3"
INSTANCE_TYPE = "t3.micro"

def lambda_handler(event, context):
    # 1. Find all snapshots for the given volume owned by this account
    response = ec2.describe_snapshots(
        OwnerIds=["self"],
        Filters=[
            {"Name": "volume-id", "Values": [SOURCE_VOLUME_ID]},
            {"Name": "status", "Values": ["completed"]}
        ]
    )

    snapshots = response.get("Snapshots", [])
    if not snapshots:
        raise Exception(f"No completed snapshots found for volume {SOURCE_VOLUME_ID}")

    # Sort snapshots by StartTime descending to get the latest one
    latest_snapshot = sorted(snapshots, key=lambda s: s["StartTime"], reverse=True)[0]
    snapshot_id = latest_snapshot["SnapshotId"]
    print(f"Latest snapshot found: {snapshot_id} (StartTime: {latest_snapshot['StartTime'].isoformat()})")

    # 2. Register an AMI from the latest snapshot
    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    ami_name = f"Restored-AMI-{snapshot_id}-{timestamp_str}"

    ami_response = ec2.register_image(
        Name=ami_name,
        Description=f"DR AMI registered from snapshot {snapshot_id}",
        Architecture="x86_64",
        VirtualizationType="hvm",
        BootMode="uefi-preferred",
        RootDeviceName="/dev/xvda",
        BlockDeviceMappings=[
            {
                "DeviceName": "/dev/xvda",
                "Ebs": {
                    "SnapshotId": snapshot_id,
                    "DeleteOnTermination": True,
                    "VolumeType": "gp3"
                }
            }
        ]
    )
    ami_id = ami_response["ImageId"]
    print(f"Registered AMI: {ami_id} from snapshot {snapshot_id}")

    # 3. Launch a new t3.micro EC2 instance from the registered AMI
    run_response = ec2.run_instances(
        ImageId=ami_id,
        InstanceType=INSTANCE_TYPE,
        MinCount=1,
        MaxCount=1,
        TagSpecifications=[
            {
                "ResourceType": "instance",
                "Tags": [
                    {"Key": "Name", "Value": f"Restored-Instance-{timestamp_str}"},
                    {"Key": "RestoredFrom", "Value": snapshot_id}
                ]
            }
        ]
    )

    new_instance_id = run_response["Instances"][0]["InstanceId"]
    print(f"LAUNCHED NEW INSTANCE: {new_instance_id} from AMI {ami_id} (Snapshot: {snapshot_id})")

    return {
        "source_volume_id": SOURCE_VOLUME_ID,
        "latest_snapshot_id": snapshot_id,
        "registered_ami_id": ami_id,
        "restored_instance_id": new_instance_id
    }
