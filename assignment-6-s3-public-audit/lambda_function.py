import os
import boto3
from botocore.exceptions import ClientError
from datetime import datetime, timezone

s3 = boto3.client("s3")
sns = boto3.client("sns")

PUBLIC_GRANTEES = {
    "http://amazonaws.com",
    "http://amazonaws.com"
}

def check_bucket_exposure(bucket_name):
    """Inspect Block Public Access, Bucket Policy Status, and Bucket ACLs."""
    findings = []

    # 1. Check Public Access Block configuration
    try:
        pab = s3.get_public_access_block(Bucket=bucket_name)["PublicAccessBlockConfiguration"]
        if not all([
            pab.get("BlockPublicAcls", False),
            pab.get("IgnorePublicAcls", False),
            pab.get("BlockPublicPolicy", False),
            pab.get("RestrictPublicBuckets", False)
        ]):
            findings.append("Block Public Access is partially or completely disabled")
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchPublicAccessBlockConfiguration":
            findings.append("No Public Access Block configuration exists")
        else:
            findings.append(f"Could not inspect Public Access Block ({e.response['Error']['Code']})")

    # 2. Check Bucket Policy Public Status
    try:
        policy_status = s3.get_bucket_policy_status(Bucket=bucket_name)["PolicyStatus"]
        if policy_status.get("IsPublic", False):
            findings.append("Bucket policy grants public access (IsPublic=True)")
    except ClientError as e:
        if e.response["Error"]["Code"] != "NoSuchBucketPolicy":
            findings.append(f"Could not inspect Bucket Policy ({e.response['Error']['Code']})")

    # 3. Check Bucket ACLs for AllUsers / AuthenticatedUsers
    try:
        acl = s3.get_bucket_acl(Bucket=bucket_name)
        for grant in acl.get("Grants", []):
            uri = grant.get("Grantee", {}).get("URI", "")
            if uri in PUBLIC_GRANTEES:
                findings.append(f"Public ACL grant detected ({uri.split('/')[-1]}: {grant.get('Permission')})")
    except ClientError as e:
        findings.append(f"Could not inspect Bucket ACL ({e.response['Error']['Code']})")

    return findings

def lambda_handler(event, context):
    topic_arn = os.environ["SNS_TOPIC_ARN"]
    scan_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    buckets = s3.list_buckets().get("Buckets", [])
    exposed_buckets = {}

    for bucket in buckets:
        name = bucket["Name"]
        issues = check_bucket_exposure(name)
        if issues:
            exposed_buckets[name] = issues
            print(f"[NON-COMPLIANT] {name}: {issues}")
        else:
            print(f"[COMPLIANT] {name}: All public access controls enforced.")

    if exposed_buckets:
        report_lines = []
        for b_name, reasons in exposed_buckets.items():
            reason_str = "\n    * ".join(reasons)
            report_lines.append(f"- Bucket: {b_name}\n    * {reason_str}")

        subject = f"[AWS Security Alert] {len(exposed_buckets)} S3 Bucket(s) Exposed to Public Access"
        message = (
            f"AWS S3 Public Access Security Audit Report\n"
            f"==========================================\n"
            f"Scan Timestamp : {scan_time}\n"
            f"Buckets Scanned: {len(buckets)}\n"
            f"Exposed Buckets: {len(exposed_buckets)}\n\n"
            f"Findings:\n"
            f"{chr(10).join(report_lines)}\n\n"
            f"Remediation: Enable 'Block all public access' in the S3 Console immediately."
        )

        sns.publish(
            TopicArn=topic_arn,
            Subject=subject[:100],
            Message=message
        )
        print(f"SUCCESS: Security alert published to SNS for {len(exposed_buckets)} exposed bucket(s).")
    else:
        print("SUCCESS: All S3 buckets are private and compliant.")

    return {
        "scan_time": scan_time,
        "total_buckets_scanned": len(buckets),
        "exposed_buckets": exposed_buckets
    }
